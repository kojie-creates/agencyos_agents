#!/usr/bin/env python3
"""
Intake Gate Entry Point Service (Blocking Pattern for pika 1.5.x)
Per ADR-002: Decoupling Pattern - Message Reception, Validation, and Routing

This service handles the reception, validation, and routing of raw input messages
to appropriate downstream consumers via RabbitMQ using blocking pattern for compatibility.
"""

import os
import json
import uuid
import pika
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from src.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
from src.services.routing_config import routing_config


class IntakeGateService:
    """
    Handles reception, validation, and routing of raw input messages.
    Uses blocking pattern for pika 1.5.x compatibility (not async).
    """

    def __init__(self, rabbitmq_connection_params: Dict[str, str]):
        """Initialize service with connection parameters."""
        self.rabbitmq_params = rabbitmq_connection_params
        print("IntakeGateService initialized.")

    def _generate_timestamp(self) -> str:
        """Generate timestamp in ISO 8601 format (strict)."""
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _validate_structural_input(
        self, raw_data: Dict[str, Any]
    ) -> Optional[Dict[str, str]]:
        """Initial structural check on raw input data."""
        if "raw_input" not in raw_data or not isinstance(raw_data["raw_input"], str):
            return {
                "error_code": "INPUT_FORMAT_ERROR",
                "reason": "Missing or invalid 'raw_input'.",
            }
        return None

    def process_request(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point for Intake Gate (blocking pattern).
        Handles request reception, validation, envelope construction, and routing.
        Returns success/error response dict.
        """
        # Phase 1: Initial Structural Validation
        validation_error = self._validate_structural_input(raw_data)
        if validation_error:
            print(f"Validation Failed: {validation_error['reason']}")
            return {
                "envelope_version": "1.0.0",
                "created_at": self._generate_timestamp(),
                "status": "REJECTED",
                "error_code": validation_error["error_code"],
                "details": validation_error.get("reason", ""),
                "raw_input": raw_data,
            }

        # Phase 2: Envelope Construction
        validated_data = {
            "envelope_version": "1.0.0",
            "validation_status": "SUCCESS",
            "validated_fields": list(raw_data.keys()),
            "created_at": self._generate_timestamp(),
        }

        envelope = AgencyOSMessageEnvelope(
            envelope_version="1.0.0",
            message_id=str(uuid.uuid4()),
            correlation_id=str(uuid.uuid4()),
            created_at=validated_data["created_at"],
            from_service="IntakeGate",
            to_service="compliance_engine",
            source_agent_id=None,
            message_content=validated_data,
        )

        envelope_dict = {k: v for k, v in envelope.__dict__.items()}  # Convert to dict
        message_body = json.dumps(envelope_dict, indent=2).encode("utf-8")

        # Phase 3: Message Publishing (Blocking Pattern)
        connection = None
        channel = None
        username = password = None

        try:
            # Establish blocking connection with scoped user support (ADR-017)
            username = self.rabbitmq_params.get("user") or os.getenv("RABBITMQ_USER")
            password = self.rabbitmq_params.get("password") or os.getenv("RABBITMQ_PASSWORD", "")

            if not username:
                username = "isig_admin"
            elif not password:
                password = os.getenv("RABBITMQ_TEST_PASSWORD", "testing123")  # Fallback for testing

            params = pika.ConnectionParameters(
                host=os.getenv("RABBITMQ_HOST", "localhost"),
                port=int(os.getenv("RABBITMQ_PORT", "5672")),
                username=username,
                password=password,
                virtual_host=os.getenv("RABBITMQ_VHOST", "agencyos"),
            )

            connection = pika.BlockingConnection(params)
            channel = connection.channel()

            # Determine routing configuration (ADR-016)
            message_type = raw_data.get("message_type") or self.rabbitmq_params.get("queue", "")
            if not message_type:
                message_type = "intake_gateway.default"

            routing_config_obj = routing_config.determine_routing_configuration(message_type)

            # Declare queue (durable with TTL for trace events - ADR-016)
            channel.queue_declare(
                queue=routing_config_obj["queue_name"],
                durable=True,
                arguments={
                    "x-message-ttl": 3600000,  # 1 hour TTL
                    "x-dead-letter-exchange": "",
                    "x-dead-letter-routing-key": routing_config_obj["queue_name"] + ".dlq",
                }
            )

            # Publish message to exchange (ADR-016 centralized routing)
            channel.basic_publish(
                exchange=routing_config_obj["exchange"],
                routing_key=routing_config_obj["routing_key"],
                body=message_body,
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent
                    correlation_id=envelope_dict["correlation_id"],
                    content_type="application/json",
                    message_id=envelope_dict["message_id"],
                ),
            )

            print(f"Successfully published message {envelope_dict['message_id']} to {routing_config_obj['queue_name']}")

        except Exception as e:
            print(f"ERROR: Failed to publish: {e}")
            raise ConnectionError(f"RabbitMQ Publish Failure: {e}")
        finally:
            if connection and getattr(connection, 'is_open', False):
                connection.close()

        return {"status": "ACCEPTED", **envelope_dict}


# Example Usage (Testing)
if __name__ == "__main__":
    gate = IntakeGateService({
        "host": "localhost",
        "port": "5672",
        "user": "isig_admin",
        "password": "testing123"
    })

    print("\n--- Test Case 1: Successful Input ---")
    valid_input = {
        "raw_input": "This is a perfectly formed message.",
        "source_context": {"source_ip": "192.168.1.1", "source_system": "ExternalAPI"},
    }
    result_success = gate.process_request(valid_input)
    print(json.dumps(result_success, indent=2))

    print("\n--- Test Case 2: Failed Input (Missing raw_input) ---")
    invalid_input = {"source_context": {"source_ip": "192.168.1.1"}}
    result_failure = gate.process_request(invalid_input)
    print(json.dumps(result_failure, indent=2))
