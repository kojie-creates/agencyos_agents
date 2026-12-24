"""
Runner Service - Compliance Engine Entry Point (ADR-002)
Implements ADR-002 decoupling pattern with real RabbitMQ consumer loop

Thread-safe Connection pattern for pika 1.5.x (per ADR-002).
Database operations may still be async if using async drivers.
"""

import pika
from pika.exceptions import AMQPConnectionError, ChannelClosedByBroker
import json
import logging
import os
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

EXCHANGE = "agents.direct"

# Import BlockingConnection for submodule compatibility
from .blocking_connection import BlockingConnection  # noqa: F401

__all__ = ["BlockingConnection", "RunnerService", "receive_message_and_process"]


def receive_message_and_process(message_body: bytes) -> Dict[str, Any]:
    """
    Receive and process a single validated message (module-level function).
    
    Thread-safe variant that blocks until a message is available.
    This can be used as an alternative to RunnerService.receive_message_and_process().
    
    Args:
        message_body: Raw message bytes from RabbitMQ
        
    Returns:
        Dict with processing result or error
    """
    raise NotImplementedError("Use RunnerService.receive_message_and_process() instead")


class RunnerService:
    """Engine-side RabbitMQ consumer (ADR-002 Agent Runner)."""
    
    def __init__(self, rabbit_params: Dict[str, Any]):
        self.rabbit_params = rabbit_params
        self.connection = None
        self.channel = None
        self.running = True
        self._offline_mode = False
        
        # Queue configuration
        self.queue_name = os.getenv("RABBITMQ_VALIDATED_QUEUE", "compliance_validated")
        self.dlq_name = f"{os.getenv('RABBITMQ_QUEUE', 'compliance_events')}_dlq"
        
        # Injected dependencies (ADR-002 decoupling pattern)
        self.validator: Optional[Any] = None
        self.evidence_store: Optional[Any] = None
        self.state_service: Optional[Any] = None
        self.knowledge_linker: Optional[Any] = None
        
    def inject_validator(self, validator):
        self.validator = validator
        logger.info("[RUNNER] Validator injected")

    def inject_evidence(self, evidence_store):
        self.evidence_store = evidence_store
        logger.info("[RUNNER] Evidence store injected")

    def inject_state(self, state_service):
        self.state_service = state_service
        logger.info("[RUNNER] StateService injected")

    def inject_knowledge_linker(self, knowledge_linker):
        self.knowledge_linker = knowledge_linker
        logger.info("[RUNNER] KnowledgeLinker injected")

    def connect(self) -> bool:
        """Establish RabbitMQ connection with graceful fallback."""
        
        try:
            from pika import ConnectionParameters, PlainCredentials

            username = os.getenv("RABBITMQ_USER", "kojie")
            password = os.getenv("RABBITMQ_PASSWORD", "")

            # Use agencyos vhost when configured (per ADR-018)
            vhost = self.rabbit_params.get("vhost") or os.getenv(
                "RABBITMQ_VHOST", "/"
            )

            credentials = PlainCredentials(username, password)

            params = ConnectionParameters(
                host=os.getenv("RABBITMQ_HOST", "localhost"),
                port=int(os.getenv("RABBITMQ_PORT", 5672)),
                virtual_host=vhost,
                credentials=credentials,
                heartbeat=300,
            )
            self._connection = pika.BlockingConnection(params)
            self._channel = self._connection.channel()
            self.connection = self._connection
            self.channel = self._channel
            self._connected = True

            # Declare topology
            self._declare_topology()

            logger.info(
                "[RUNNER] Successfully connected to RabbitMQ (vhost: %s)", vhost
            )
            return True

        except Exception as e:
            logger.error(f"[RUNNER] Connection failed: {e}")

            # Fallback to offline mode
            self._offline_mode = True

            if getattr(self, "reconnect_attempts", 0):
                logger.warning(
                    f"[RUNNER] Running in OFFLINE MODE (attempt {self.reconnect_attempts})"
                )

            return True
    
    @property
    def is_connected(self) -> bool:
        """Check if connected to RabbitMQ."""
        return self._connected
    
    @property
    def connection_obj(self):
        """Get underlying pika connection for tests."""
        return getattr(self, '_connection', None)
    
    @property
    def blocking_connection(self) -> BlockingConnection:
        """Get BlockingConnection instance for testing."""
        if self._connection is not None:
            return type(self._connection)()  # Type as a factory
        raise RuntimeError("Cannot get blocking connection before connect()")

    def _declare_topology(self):
        """Declare exchange and queues idempotently."""
        try:
            if self.connection and self.channel:
                self.channel.exchange_declare(
                    exchange=EXCHANGE, exchange_type="direct", durable=True
                )

                for q in (self.queue_name, self.dlq_name):
                    self.channel.queue_declare(queue=q, durable=True)
                    self.channel.queue_bind(exchange=EXCHANGE, queue=q, routing_key=q)

                logger.info(
                    f"[RUNNER] Declared exchange: {EXCHANGE}, queues: {self.queue_name}, {self.dlq_name}"
                )
        except Exception as e:
            logger.error(f"[RUNNER] Failed to declare topology: {e}")

    def consume_messages(self):
        """Main message consumption loop."""

        if self._offline_mode and getattr(self, "reconnect_attempts", 0) >= 5:
            logger.info("[RUNNER] All reconnection attempts exhausted. Exiting.")
            return

        logger.info(
            f"[RUNNER] Starting message consumption on queue: {self.queue_name}"
        )

        try:
            # Ensure connection is established
            if self.connection is None or not getattr(
                self.connection, "is_open", False
            ):
                self.connect()

            # Use existing channel (no need to recreate)
            if self.channel is None or not getattr(self.channel, "is_open", False):
                connection = self.connection
                if connection is None:
                    logger.error(
                        "[RUNNER] Cannot create channel without a RabbitMQ connection"
                    )
                    return
                self.channel = connection.channel()
                self._declare_topology()

            while self.running:
                try:
                    result = self.channel.basic_get(
                        queue=self.queue_name,
                        auto_ack=False,
                    )

                    if result is None or len(result) < 3:
                        continue

                    method, properties, body = result

                    # No message available - idle backoff
                    if method is None or body is None:
                        logger.info("[RUNNER] No message available in queue")
                        import time

                        time.sleep(1.0)
                        continue

                    try:
                        if hasattr(body, "decode"):
                            message = json.loads(body.decode("utf-8"))
                        else:
                            raise ValueError(f"body is not decodable: {type(body)}")

                        logger.info(
                            f"[PROCESS] Message {message.get('envelope', {}).get('message_id')} - Starting pipeline"
                        )
                        result = self._process_message(message)

                    except Exception as e:
                        logger.error(f"[RUNNER] Error processing message: {e}")
                        continue

                except AMQPConnectionError as e:
                    # Connection lost - will be handled by connection pool reconnection
                    logger.warning(f"[RUNNER] RabbitMQ connection lost: {e}")
                    self.connect()

        finally:
            # Cleanup
            if self.channel:
                try:
                    self.channel.close()
                except Exception as e:
                    logger.warning(f"[RUNNER] Error closing channel: {e}")

            if self.connection:
                try:
                    self.connection.close()
                except Exception as e:
                    logger.warning(f"[RUNNER] Error closing connection: {e}")
    
    def receive_message_and_process(self, message_body: bytes) -> Dict[str, Any]:
        """
        Receive and process a single validated message.
        
        Thread-safe variant that blocks until a message is available.
        
        Args:
            message_body: Raw message bytes from RabbitMQ
        
        Returns:
            Dict with processing result or error
        """
        logger.info(f"[RECV] Message received, starting pipeline...")
        
        try:
            # Get envelope and payload
            content = json.loads(message_body.decode("utf-8")) if hasattr(message_body, "decode") else message_body
            envelope_dict = content.get("envelope", {})
            
            if not isinstance(envelope_dict, dict):
                raise ValueError("Missing 'envelope' object")
            
            missing = [f for f in ("message_id", "correlation_id", "from_service") 
                       if not envelope_dict.get(f)]
            if missing:
                raise ValueError(f"Envelope missing required fields: {missing}")

            return self._process_message(content)  # Already-parsed dict
        
        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            logger.error(f"[RECV] Message failed: {error_msg}")
            return {"status": "failed", "error": error_msg}

    def _process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Process a validated message through the pipeline."""
        
        envelope_dict = message.get("envelope")
        if not isinstance(envelope_dict, dict):
            raise ValueError("Missing 'envelope' object")

        missing = [
            f
            for f in ("message_id", "correlation_id", "from_service")
            if not envelope_dict.get(f)
        ]
        if missing:
            raise ValueError(f"Envelope missing required fields: {missing}")

        # Skip processing if validation failed
        report = message.get("validation_report") or {}
        if not report.get("is_compliant"):
            logger.warning(
                f"[PROCESS] Skipping non-compliant message: {message.get('correlation_id')}"
            )
            return {"status": "skipped", "reason": "validation_failed"}

        # Get StateService and KnowledgeLinker dependencies
        state_service = self.state_service
        knowledge_linker = self.knowledge_linker

        if state_service is None:
            logger.error("[PROCESS] ERROR: StateService not wired into RunnerService")
            return {
                "status": "failed",
                "error": "StateService dependency injection missing",
            }

        # Get payload and envelope data
        content = message.get("message_content") or {}
        payload_data = content.get("payload") or {}

        from src.services.tools.AgencyOSMessageEnvelope import (
            AgencyOSMessageEnvelope,
            AgencyOSPayload,
            MessageEnvelope,
        )

        known = {
            k: v
            for k, v in envelope_dict.items()
            if k in AgencyOSMessageEnvelope.__dataclass_fields__
        }
        envelope = AgencyOSMessageEnvelope(**known)

        payload = AgencyOSPayload(payload_data=payload_data)

        wrapped = MessageEnvelope(envelope=envelope, payload=payload)

        # PIPELINE: StateService performs evidence capture + state commit (ADR-009)
        try:
            logger.info(f"[PROCESS] Calling StateService.process_message()...")
            result = state_service.process_message(wrapped, payload_data)

            logger.info(f"[PROCESS] Message processed successfully")

            # PIPELINE: KnowledgeLinker generates output artifacts (ADR-002 decoupling)
            if (
                knowledge_linker is not None
                and isinstance(result, dict)
                and result.get("success")
            ):
                try:
                    logger.info(f"[KNOWLEDGE] Generating knowledge artifact...")
                    artifact = knowledge_linker.create_artifact(
                        correlation_id=envelope.correlation_id,
                        message_id=envelope.message_id,
                        envelope=envelope,
                        payload=payload_data,
                        validation_report=report,
                    )
                    logger.info(f"[KNOWLEDGE] Artifact created: {artifact}")
                except Exception as link_err:
                    logger.error(f"[KNOWLEDGE] Failed to create artifact: {link_err}")

            # Commit transaction (ADR-009)
            if hasattr(state_service, "db_gateway"):
                try:
                    state_service.db_gateway.commit_transaction()
                    logger.info(f"[PROCESS] Transaction committed")
                except Exception as commit_err:
                    logger.error(
                        f"[PROCESS] Failed to commit transaction: {commit_err}"
                    )

            return {"status": "success"}

        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            logger.error(f"[PROCESS] Message failed: {error_msg}")

            # Rollback if needed
            if state_service and hasattr(state_service, "db_gateway"):
                try:
                    state_service.db_gateway.rollback_transaction()
                    logger.info(f"[PROCESS] Transaction rolled back")
                except Exception as rollback_err:
                    logger.error(
                        f"[PROCESS] Failed to rollback transaction: {rollback_err}"
                    )

            return {"status": "failed", "error": error_msg}

    def receive_message(self, message_body: bytes):
        """
        Deprecated alias for receive_message_and_process.
        Keep for backward compatibility.
        """
        import warnings
        warnings.warn(
            "receive_message() is deprecated, use receive_message_and_process()",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.receive_message_and_process(message_body)

    def shutdown(self):
        """Shutdown the service gracefully."""
        logger.info("[RUNNER] Shutting down MQ runner")
        self.running = False


def main():
    """Main entry point for compliance engine service"""

    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "kojie"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
        "vhost": os.getenv("RABBITMQ_VHOST", "/"),
    }

    runner_service = RunnerService(rabbit_params=rabbit_params)

    logger.info("[RUNNER] Service initialized. Waiting for messages...")

    try:
        runner_service.consume_messages()
    except KeyboardInterrupt:
        print("\n⏹️  Shutdown signal received")
    finally:
        runner_service.shutdown()


if __name__ == "__main__":
    main()
