#!/usr/bin/env python3
"""
Intake Gateway Service (ADR-016 ADR-002 Compliant)
Centralized message reception, validation, and routing to downstream consumers.

Per ADR-016: All intake messages flow through this gateway before any processing.
Per ADR-002: Blocking pattern for pika 1.5.x compatibility.
"""

import os
import sys  # ← Added for signal handling
import json
import uuid
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from src.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope


logger = logging.getLogger(__name__)


class IntakeGatewayService:
    """
    Centralized message intake gateway per ADR-016.
    
    All external messages enter here first. Responsibilities:
    1. Accept raw input from clients/integrations
    2. Validate structural requirements
    3. Construct standardized envelopes
    4. Route to appropriate downstream queues based on ADR-016 config
    
    Blocking pattern for pika 1.5.x compatibility (ADR-002).
    """

    def __init__(self, rabbitmq_params: Dict[str, Any], exchange_name: str = "agents.direct"):
        """
        Initialize intake gateway service.
        
        Args:
            rabbitmq_params: Connection parameters (host, port, user, password, vhost)
            exchange_name: RabbitMQ exchange to publish to (default: agents.direct)
        """
        self.rabbitmq_params = rabbitmq_params
        self.exchange_name = exchange_name
        self._queue_name = None
        self._connection = None
        self._channel = None

    def _connect(self):
        """Establish RabbitMQ connection with scoped user support."""
        try:
            from pika import ConnectionParameters, BlockingConnection, PlainCredentials
            
            username = self.rabbitmq_params.get("user") or os.getenv("RABBITMQ_USER")
            password = self.rabbitmq_params.get("password") or os.getenv("RABBITMQ_PASSWORD", "")

            if not username:
                username = "isig_admin"
            elif not password:
                password = os.getenv("RABBITMQ_TEST_PASSWORD", "testing123")

            params = ConnectionParameters(
                host=self.rabbitmq_params.get("host", os.getenv("RABBITMQ_HOST", "localhost")),
                port=int(self.rabbitmq_params.get("port", os.getenv("RABBITMQ_PORT", 5672))),
                virtual_host=self.rabbitmq_params.get("vhost", "/"),
                credentials=PlainCredentials(username, password),
                heartbeat=300,
            )

            self._connection = BlockingConnection(params)
            self._channel = self._connection.channel()
            
            # Declare exchange (idempotent)
            self._channel.exchange_declare(
                exchange=self.exchange_name,
                exchange_type="direct",
                durable=True
            )
            
            logger.info(f"[INTAKE-GATEWAY] Connected to RabbitMQ on exchange: {self.exchange_name}")
            return True

        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Connection failed: {e}")
            self._connection = None
            self._channel = None
            raise

    def _disconnect(self):
        """Close RabbitMQ connection."""
        if self._channel is not None:
            try:
                self._channel.close()
            except Exception as e:
                logger.warning(f"[INTAKE-GATEWAY] Error closing channel: {e}")
        
        if self._connection and getattr(self._connection, "is_open", False):
            try:
                self._connection.close()
            except Exception as e:
                logger.warning(f"[INTAKE-GATEWAY] Error closing connection: {e}")

    def _declare_queue(self, queue_name: str):
        """Declare a durable queue with TTL and DLQ bindings (ADR-016)."""
        if self._channel is None:
            self._connect()
        
        try:
            # ADR-016: Queue with TTL (1 hour) and dead-letter routing
            self._channel.queue_declare(
                queue=queue_name,
                durable=True,
                arguments={
                    "x-message-ttl": 3600000,  # 1 hour TTL for message lifecycle
                    "x-dead-letter-exchange": "",
                    "x-dead-letter-routing-key": queue_name + ".dlq",
                }
            )
            
            logger.info(f"[INTAKE-GATEWAY] Declared queue: {queue_name}")
        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to declare queue: {e}")

    def _construct_envelope(self, raw_input: Dict[str, Any]) -> AgencyOSMessageEnvelope:
        """
        Construct standardized message envelope from raw input (ADR-016).
        
        This is the central transformation logic - all external input becomes
        an internal AgencyOSMessageEnvelope with proper metadata.
        """
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        message_id = str(uuid.uuid4())
        correlation_id = str(uuid.uuid4())
        
        validated_data = {
            "envelope_version": "1.0.0",
            "validation_status": "SUCCESS",
            "validated_fields": list(raw_input.keys()),
            "created_at": timestamp,
            "source_context": raw_input.get("source_context", {}),
            "message_type": raw_input.get("message_type", "intake_gateway.default"),
        }

        envelope = AgencyOSMessageEnvelope(
            envelope_version="1.0.0",
            message_id=message_id,
            correlation_id=correlation_id,
            created_at=timestamp,
            from_service="IntakeGateway",
            to_service="agents.direct",  # Central routing exchange
            source_agent_id=None,  # Set by downstream services
            message_content=validated_data,
        )

        return envelope

    def process_request(self, raw_input: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point for Intake Gateway (blocking pattern).
        
        Process flow per ADR-016:
        1. Validate structural input requirements
        2. Construct AgencyOSMessageEnvelope
        3. Determine routing configuration from ADR-016 registry
        4. Publish to appropriate queue with DLQ support
        
        Args:
            raw_input: Raw external input (e.g., {"raw_input": "...", "source_context": {...}})
            
        Returns:
            Response dict with status, envelope metadata, or error details
        """
        logger.info(f"[INTAKE-GATEWAY] Received request. Message ID: {raw_input}")
        
        # Phase 1: Structural Validation (ADR-016 minimum requirements)
        if "raw_input" not in raw_input or not isinstance(raw_input.get("raw_input"), str):
            error_response = {
                "envelope_version": "1.0.0",
                "status": "REJECTED",
                "error_code": "INPUT_FORMAT_ERROR",
                "details": "Missing or invalid 'raw_input' field",
                "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "from_service": "IntakeGateway",
            }
            logger.warning(f"[INTAKE-GATEWAY] Rejected - missing raw_input: {raw_input}")
            return error_response

        # Phase 2: Envelope Construction (ADR-016 transformation)
        envelope = self._construct_envelope(raw_input)
        
        # Convert envelope to dict for serialization
        envelope_dict = {k: v for k, v in envelope.__dict__.items()}
        message_body = json.dumps(envelope_dict).encode("utf-8")

        # Phase 3 & 4: Determine routing and publish (ADR-016 centralized routing)
        message_type = raw_input.get("message_type", "intake_gateway.default")
        
        try:
            from src.services.routing_config import routing_config
            
            routing_config_obj = routing_config.determine_routing_configuration(message_type)
            
            # Declare queue for this message type (idempotent)
            self._declare_queue(routing_config_obj["queue_name"])
            
            # Publish to exchange with ADR-016 routing keys
            self._channel.basic_publish(
                exchange=self.exchange_name,
                routing_key=routing_config_obj["routing_key"],
                body=message_body,
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent - survive restarts
                    correlation_id=envelope_dict.get("correlation_id"),
                    content_type="application/json",
                    message_id=envelope_dict.get("message_id"),
                )
            )
            
            logger.info(
                f"[INTAKE-GATEWAY] Published message {envelope_dict['message_id']} "
                f"to queue: {routing_config_obj['queue_name']}, routing_key: {routing_config_obj['routing_key']}"
            )

        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to publish message: {e}")
            error_response = {
                "envelope_version": envelope_dict.get("envelope_version", "1.0.0"),
                "status": "REJECTED",
                "error_code": "ROUTING_ERROR",
                "details": str(e),
                "created_at": envelope_dict.get("created_at"),
                "from_service": "IntakeGateway",
            }
            return error_response
        
        success_response = {
            "envelope_version": envelope_dict.get("envelope_version", "1.0.0"),
            "status": "ACCEPTED",
            "message_id": envelope_dict.get("message_id"),
            "correlation_id": envelope_dict.get("correlation_id"),
            "from_service": "IntakeGateway",
        }
        
        return success_response


if __name__ == "__main__":
    """Test script for Intake Gateway Service."""
    
    from pika import ConnectionParameters
    
    # Initialize service with connection params
    gateway = IntakeGatewayService({
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "isig_admin"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
        "vhost": os.getenv("RABBITMQ_VHOST", "/"),
    })
    
    # Test successful intake
    test_input = {
        "raw_input": "Hello, this is a test message from the Intake Gateway.",
        "source_context": {
            "source_ip": "192.168.1.100",
            "source_system": "ExternalAPI",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        "message_type": "@athena",  # Routes to @athena queue via ADR-016
    }
    
    print("Testing Intake Gateway Service...")
    response = gateway.process_request(test_input)
    print(json.dumps(response, indent=2))
