import os
import json
import asyncio
import uuid
import pika
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from dataclasses import asdict
from src.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
from src.services.routing_config import routing_config

# Constants for ADR-016 routing integration
QUEUE_NAME: str = "intake_gateway.default"
try:
    from pika.adapters.asyncio_connection import AsyncIOConnection
except ImportError:
    from pika.adapters.asyncio.connection import AsyncIOConnection


class IntakeGateService:
    """
    Handles the reception, validation, and routing of raw input messages
    to the appropriate downstream consumers via RabbitMQ.
    """

    def __init__(self, rabbitmq_connection_params: Dict[str, str]):
        """
        Initializes the service with necessary connection parameters.
        In a real application, this would establish the actual RabbitMQ connection.
        """
        self.rabbitmq_params = rabbitmq_connection_params
        print("IntakeGateService initialized.")

    def _generate_timestamp(self) -> str:
        """
        Generates the current time in strict ISO 8601 format, as required.
        """
        iso_date = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        # print(f"Generated ISO 8601 Timestamp: {iso_date}")
        return iso_date

    def _validate_structural_input(
        self, raw_data: Dict[str, Any]
    ) -> Optional[Dict[str, str]]:
        """
        Performs the initial structural check on the raw input data.
        Returns an error dictionary if validation fails, otherwise None.
        """
        # --- PHASE 1: Structural Check Logic ---
        if "raw_input" not in raw_data or not isinstance(raw_data["raw_input"], str):
            return {
                "error_code": "INPUT_FORMAT_ERROR",
                "reason": "Missing or invalid 'raw_input'.",
            }

        else:
            return None  # Return None if validation passes structurally

    async def process_request(
        self, raw_data: Dict[str, Any]  
    ) -> Dict[str, Any]:
        """
        Main entry point for the Intake Gate endpoint logic (async).
        Handles request reception, validation, and routing decision.
        """
        # 1. Initial Structural Validation (Phase 1)
        validation_error = self._validate_structural_input(raw_data)
        if validation_error:
            print(f"Validation Failed: {validation_error['reason']}")
            # In a real framework, this would raise an HTTPException(400, details=...)
            return {
                "envelope_version": "1.0.0",
                "created_at": self._generate_timestamp(),
                "status": "REJECTED",
                "error_code": validation_error["error_code"],
                "details": validation_error.get(
                    "reason", "No specific details provided."
                ),
                "raw_input": raw_data,  # Include raw input for context
            }
        else:

            validated_data = {
                "envelope_version": "1.0.0",
                "validation_status": "SUCCESS",
                "validated_fields": list(raw_data.keys()),
                "created_at": self._generate_timestamp(),
            }
            # print(f"Validation Successful. Validated Data: {validated_data}")
            # print("Validation Successful. Proceeding to envelope construction.")

        # 2. Envelope Construction (Phase 2)

        # Construct the final envelope using the canonical class
        envelope = AgencyOSMessageEnvelope(
            envelope_version=str(validated_data.get("envelope_version", "1.0.0")),
            message_id=str(uuid.uuid4()),  # Generated uniquely
            correlation_id=str(uuid.uuid4()),  # Generated uniquely
            created_at=validated_data["created_at"],  # Enforced ISO 8601 format
            from_service="IntakeGate",
            to_service="compliance_engine",  # Hardcoded for this flow
            source_agent_id=None,  # To be populated later if an agent is involved.
            message_content=validated_data,  # The validated input data
        )

        from dataclasses import asdict

        envelope_dict = asdict(
            envelope
        )  # Convert dataclass to dict for JSON serialization
        message_body = json.dumps(envelope_dict, indent=2).encode("utf-8")
        connection: Optional[AsyncIOConnection] = None
        channel = None

        # 3. Message Publishing (Phase 3 - ADR-016 Routing Configuration)
        try:
            # 1. Establish Async Connection with scoped user support (ADR-017)
            username = self.rabbitmq_params.get("user") or os.getenv("RABBITMQ_USER")
            password = self.rabbitmq_params.get("password") or os.getenv("RABBITMQ_PASSWORD", "")
            
            # Fallback to isig_admin only if no scoped credentials provided (migration pattern)
            if not username:
                username = "isig_admin"
            elif not password:
                password = os.getenv("RABBITMQ_PASSWORD", "")
            
            params = pika.ConnectionParameters(
                host=self.rabbitmq_params.get("host", "localhost"),
                port=int(self.rabbitmq_params.get("port", 5672)),
                username=username,
                password=password,
                virtual_host=self.rabbitmq_params.get("vhost", "/"),
            )
            connection = AsyncIOConnection(params)
            await connection.connect()
            channel = await connection.channel()

            # 2. Determine routing configuration using ADR-016 centralized pattern
            # Extract message type from raw_data or use default queue name
            message_type = raw_data.get("message_type")
            
            if not message_type:
                message_type = self.rabbitmq_params.get("queue", QUEUE_NAME)
            
            routing_config_obj = routing_config.determine_routing_configuration(message_type)

            # Declare queue with ADR-015 fail-closed security and ADR-016 routing
            await channel.queue_declare(
                queue=routing_config_obj["queue_name"],
                durable=True,
                arguments={
                    "x-message-ttl": 3600000,  # 1 hour TTL for trace events
                    "x-dead-letter-exchange": "",  # Empty DLQ for trace events
                    "x-dead-letter-routing-key": routing_config_obj["queue_name"] + ".dlq",
                }
            )

            # Publish message with ADR-016 centralized routing configuration
            await channel.basic_publish(
                exchange=routing_config_obj["exchange"],
                routing_key=routing_config_obj["routing_key"],
                body=message_body,
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Make message persistent
                    correlation_id=envelope_dict["correlation_id"],
                    content_type="application/json",
                    message_id=envelope_dict["message_id"],
                ),
            )
            print(
                f"Successfully published message ID: {envelope_dict['message_id']} "
                f"to queue: {routing_config_obj['queue_name']} "
                f"with routing key: {routing_config_obj['routing_key']} "
                f"(exchange: {routing_config_obj['exchange']})"
            )

        except Exception as e:
            print(f"ERROR: Failed to publish message to RabbitMQ: {e}")
            raise ConnectionError(f"RabbitMQ Publish Failure: {e}")
        finally:
            if connection and getattr(connection, 'is_open', False):
                await connection.close()

        # 4. Success Response - Return full envelope structure
        # return {
        #    "envelope_version": envelope_dict["envelope_version"],
        #    "created_at": envelope_dict["created_at"],
        #    "from_service": envelope_dict["from_service"],
        #    "to_service": envelope_dict["to_service"],
        #    "message_id": envelope_dict["message_id"],
        #    "correlation_id": envelope_dict["correlation_id"],
        #    "message_content": validated_data,
        #    "status": "ACCEPTED",
        # }

        return {
            "status": "ACCEPTED",
            **envelope_dict,
        }  # Merge envelope dict with status


# Example Usage (for testing purposes)
if __name__ == "__main__":
    async def main():
        gate = IntakeGateService({"host": "localhost", "port": "5672", "user": "guest"})

        # --- Test Case 1: Successful Input ---
        valid_input = {
            "raw_input": "This is a perfectly formed message.",
            "source_context": {"source_ip": "192.168.1.1", "source_system": "ExternalAPI"},
        }
        print("\n--- Testing Successful Path ---")
        result_success = await gate.process_request(valid_input)
        print(json.dumps(result_success, indent=2))

        # --- Test Case 2: Failed Input (Missing raw_input) ---
        invalid_input = {"source_context": {"source_ip": "192.168.1.1"}}
        print("\n--- Testing Failure Path ---")
        result_failure = await gate.process_request(invalid_input)
        print(json.dumps(result_failure, indent=2))

    asyncio.run(main())
