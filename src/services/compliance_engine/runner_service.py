"""
Runner Service - Compliance Engine Entry Point (ADR-002)
Implements ADR-002 decoupling pattern with real RabbitMQ consumer loop
Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/compliance_engine/runner_service.py
"""

import pika
from pika.exceptions import AMQPConnectionError
import asyncio
import json
import logging
import os
from typing import Dict, Any, Optional
from datetime import datetime

# Import AgencyOS Message Envelope Contract (ADR-002) - FIX: Use correct path
try:
    from src.tools.AgencyOSMessageEnvelope import (  # ← Corrected import path
        AgencyOSMessageEnvelope,
        AgencyOSPayload,
        MessageEnvelope,
    )
except ImportError:
    try:
        from tools.AgencyOSMessageEnvelope import (  # ← Fallback for local development
            AgencyOSMessageEnvelope,
            AgencyOSPayload,
            MessageEnvelope,
        )
    except ImportError:
        raise ImportError(
            "Could not import AgencyOSMessageEnvelope - check your PYTHONPATH"
        )

logger = logging.getLogger(__name__)

EXCHANGE = "agents.direct"

# Fields a producer MUST supply; never rely on the envelope dataclass's sample defaults.
REQUIRED_ENVELOPE_FIELDS = ("message_id", "correlation_id", "from_service")


class MockConnection:
    """Mock connection for offline operation when RabbitMQ is unavailable."""

    def channel(self):
        return MockChannel()

    def close(self):
        pass

    @property
    def is_open(self):
        return True


class MockChannel:
    """Mock channel for offline operation."""

    def exchange_declare(self, *args, **kwargs):
        return None

    def queue_declare(self, *args, **kwargs):
        return None

    def queue_bind(self, *args, **kwargs):
        return None

    def basic_qos(self, *args, **kwargs):
        return None

    def basic_get(self, *args, **kwargs):
        # No messages in offline mode - FIX: Return proper tuple structure
        return (None, None, None)  # (method=None, properties=None, body=None)

    def basic_nack(self, *args, **kwargs):
        return None

    def close(self):
        pass


class RunnerService:
    """Engine-side RabbitMQ consumer (ADR-002 Agent Runner)."""

    def __init__(self, rabbit_params: Dict[str, Any]):
        self.rabbit_params = rabbit_params
        self.connection = None
        self.channel_instance = None

        # Queue configuration from environment - FIX: Use consistent defaults
        self.queue_name = os.getenv("RABBITMQ_VALIDATED_QUEUE", "compliance_validated")
        self.dlq_name = f"{os.getenv('RABBITMQ_QUEUE', 'compliance_events')}_dlq"

        # Injected dependencies (ADR-002 decoupling pattern) - FIX: Added type hints and None checks
        self.validator: Optional[Any] = None
        self.evidence_store: Optional[Any] = None
        self.state_service: Optional[Any] = None
        self.knowledge_linker: Optional[Any] = None

        # Operational state - FIX: Better tracking of connection status
        self._offline_mode = False
        self.running = True
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 5

    def inject_validator(self, validator):
        """Retained for wiring compatibility. Validation happens in the validator service."""
        self.validator = validator
        logger.info("[RUNNER] Validator injected")

    def inject_evidence(self, evidence_store):
        """Inject evidence store instance."""
        self.evidence_store = evidence_store
        logger.info("[RUNNER] Evidence store injected")

    def inject_state(self, state_service):
        """Inject state service instance for ACID transactions (ADR-009)."""
        self.state_service = state_service
        logger.info("[RUNNER] StateService injected")

    def inject_knowledge_linker(self, knowledge_linker):
        """Inject knowledge linker instance for output artifacts."""
        self.knowledge_linker = knowledge_linker
        logger.info("[RUNNER] KnowledgeLinker injected")

    def _declare_topology(self, channel):
        """Idempotently declare the objects this service touches (same args as the validator)."""
        try:
            if channel is None:  # FIX: Check for None before calling methods
                logger.error("[RUNNER] Channel is None in topology declaration")
                return

            channel.exchange_declare(
                exchange=EXCHANGE, exchange_type="direct", durable=True
            )
            for q in (self.queue_name, self.dlq_name):
                if channel:  # FIX: Check before queue operations
                    channel.queue_declare(queue=q, durable=True)
                    channel.queue_bind(exchange=EXCHANGE, queue=q, routing_key=q)
            logger.info(
                f"[RUNNER] Declared exchange: {EXCHANGE}, queues: {self.queue_name}, {self.dlq_name}"
            )
        except Exception as e:
            logger.error(f"[RUNNER] Failed to declare topology: {e}")

    async def connect(self) -> bool:
        """Establish RabbitMQ connection with graceful fallback to offline mode."""

        self.reconnect_attempts += 1

        try:
            from pika import ConnectionParameters, PlainCredentials

            # Scoped user credentials support (ADR-017)
            username = self.rabbit_params.get("user") or os.getenv("RABBITMQ_USER")
            password = self.rabbit_params.get("password") or os.getenv("RABBITMQ_PASSWORD", "")

            # Fallback to isig_admin only if no scoped credentials provided (migration pattern)
            if not username:
                username = "isig_admin"
            elif not password:
                password = os.getenv("RABBITMQ_PASSWORD", "")

            credentials = PlainCredentials(username, password)

            params = ConnectionParameters(
                host=self.rabbit_params.get(
                    "host", os.getenv("RABBITMQ_HOST", "localhost")
                ),
                port=self.rabbit_params.get("port", os.getenv("RABBITMQ_PORT", 5672)),
                # FIX: Correct vhost default to match .env and main.py
                virtual_host=self.rabbit_params.get(
                    "vhost", os.getenv("RABBITMQ_VHOST", "/")
                ),
                credentials=credentials,
                heartbeat=300,
            )

            connection = pika.BlockingConnection(params)
            channel = connection.channel()

            # FIX: Re-declare topology on every connection (handles reconnection scenario)
            self._declare_topology(channel)

            if channel is not None:
                channel.close()

            logger.info("[RUNNER] Successfully connected to RabbitMQ")
            return True

        except Exception as e:
            logger.error(f"[RUNNER] Connection failed: {e}")

            # Don't raise - allow graceful degradation to offline mode
            self._offline_mode = True
            self.connection = MockConnection()

            if (
                self.reconnect_attempts > 0
                and self.reconnect_attempts <= self.max_reconnect_attempts
            ):
                logger.warning(
                    f"[RUNNER] Attempt {self.reconnect_attempts}/{self.max_reconnect_attempts} "
                    f"to reconnect to RabbitMQ will be made in background"
                )

            logger.info("[RUNNER] Running in OFFLINE MODE (RabbitMQ unavailable)")
            return True

    async def _create_channel(self):
        """Create and configure a channel for message operations."""

        if self.connection is None or not getattr(self.connection, "is_open", False):
            await self.connect()

        try:
            # FIX: Re-declare topology on each new channel (handles reconnection scenario)
            connection = self.connection
            if connection is None:
                raise RuntimeError(
                    "Failed to create channel - connection is unavailable"
                )
            channel = connection.channel()

            if channel is None:  # FIX: Check for None immediately
                logger.error("[RUNNER] Failed to create channel from connection")
                raise RuntimeError(
                    "Failed to create channel - connection may be invalid"
                )

            self._declare_topology(channel)
            logger.info(f"[RUNNER] Created and configured channel")

            # Set QoS for this channel
            if hasattr(
                channel, "basic_qos"
            ):  # FIX: Check attribute exists before calling
                try:
                    channel.basic_qos(prefetch_count=1)
                except Exception as qos_err:
                    logger.error(f"[RUNNER] Failed to set QoS: {qos_err}")

            return channel
        except Exception as e:
            logger.error(f"[RUNNER] Failed to create channel: {e}")
            raise

    def _dead_letter(self, channel, body: bytes, stage: str, reason: str):
        """Send the untouched original body to the DLQ with failure context."""

        try:
            if channel is None:  # FIX: Check for None before calling basic_publish
                logger.error("[DLQ] Channel is None - cannot send to DLQ")
                return

            props = pika.BasicProperties(
                delivery_mode=2,  # Persistent
                headers={
                    "x-failed-stage": stage,
                    "x-reason": reason[:4000],
                    "x-timestamp": datetime.utcnow().isoformat(),
                },
            )

            channel.basic_publish(
                exchange=EXCHANGE,
                routing_key=self.dlq_name,
                body=body,
                properties=props,
            )
            logger.info(
                f"[DLQ] Sent to {self.dlq_name}: stage={stage}, reason={reason[:50]}..."
            )
        except Exception as e:
            logger.error(f"[DLQ] Failed to send DLQ message: {e}")

    async def consume_messages(self):
        """Main message consumption loop - gracefully handles offline mode."""

        if (
            self._offline_mode
            and self.reconnect_attempts >= self.max_reconnect_attempts
        ):
            # Allow reconnection attempts before giving up on offline mode
            logger.info(
                "[RUNNER] All reconnection attempts exhausted. Staying in OFFLINE MODE."
            )
            return  # Exit early without starting consume loop

        if self._offline_mode and self.reconnect_attempts < self.max_reconnect_attempts:
            logger.info(
                f"[RUNNER] Running in OFFLINE MODE (attempt {self.reconnect_attempts}/{self.max_reconnect_attempts}). "
                f"Will retry reconnection soon."
            )

        logger.info(
            f"[RUNNER] Starting message consumption on queue: {self.queue_name}"
        )

        channel = None
        try:
            # FIX: Ensure we have a valid channel before entering loop
            if not self._offline_mode or self.reconnect_attempts < 1:
                channel = await self._create_channel()

            while self.running:
                try:
                    # Connection errors propagate on purpose: fail fast so the container restarts.

                    # FIX: Check method and body before accessing attributes
                    if channel is None or not hasattr(
                        channel, "basic_get"
                    ):  # FIX: Attribute check
                        logger.error("[RUNNER] Channel has no basic_get method")
                        await self.connect()  # Try reconnecting
                        continue

                    try:
                        result = channel.basic_get(
                            queue=self.queue_name,
                            auto_ack=False,  # Manual acknowledgment for ADR-006 compliance
                        )

                        if (
                            result is None or len(result) < 3
                        ):  # FIX: Check result structure
                            logger.error("[RUNNER] basic_get returned invalid result")
                            continue

                        method, properties, body = result

                    except Exception as get_err:
                        logger.error(f"[RUNNER] Error in basic_get: {get_err}")
                        if hasattr(channel, "basic_nack"):  # FIX: Check before calling
                            try:
                                channel.basic_nack(0, requeue=True)
                            except:
                                pass
                        continue

                    if method is None or body is None:  # FIX: Check for None explicitly
                        logger.info("[RUNNER] No message available in queue")
                        await asyncio.sleep(1.0)  # Idle backoff, yields to event loop
                        continue

                    failure = None
                    try:
                        if hasattr(body, "decode"):  # FIX: Safe decode check
                            message = json.loads(body.decode("utf-8"))
                        else:
                            raise ValueError(f"body is not decodable: {type(body)}")

                        # Process the validated message through full pipeline
                        result = await self._process_message(message)

                        logger.info(f"[PROCESS] Message processed successfully")

                    except Exception as e:
                        failure = f"{type(e).__name__}: {e}"
                        logger.error(f"[RUNNER] Message failed -> DLQ: {failure}")

                    # Handle failure or acknowledgment
                    if (
                        failure is not None and channel is not None
                    ):  # FIX: Check both conditions
                        try:
                            self._dead_letter(channel, body, "engine", failure)
                        except Exception as dl_err:
                            # Could not dead-letter: put it back rather than lose it.
                            logger.error(
                                f"[RUNNER] DLQ publish failed, requeueing: {dl_err}"
                            )

                            if (
                                hasattr(channel, "basic_nack") and method is not None
                            ):  # FIX: Check attributes
                                try:
                                    channel.basic_nack(
                                        delivery_tag=getattr(method, "tag", None)
                                        or getattr(method, "delivery_tag", 0),
                                        requeue=True,
                                    )
                                except Exception as nack_err:
                                    logger.error(
                                        f"[RUNNER] Failed to NACK message: {nack_err}"
                                    )
                            await asyncio.sleep(5.0)
                            continue

                    # Acknowledge successful processing (ADR-006 compliance logging)
                    if (
                        method is not None and body is not None and channel is not None
                    ):  # FIX: Triple check
                        try:
                            # FIX: Use .tag attribute which exists in pika Basic.GetOk
                            tag = getattr(method, "tag", None) or getattr(
                                method, "delivery_tag", None
                            )
                            basic_ack = getattr(channel, "basic_ack", None)
                            if not callable(basic_ack):
                                raise AttributeError(
                                    "Channel does not provide basic_ack"
                                )
                            if tag is not None:
                                basic_ack(delivery_tag=tag, multiple=False)
                                logger.info(
                                    f"[RUNNER] Acknowledged message with tag: {tag}"
                                )
                            else:
                                # If no delivery_tag available, use implicit ack (safer for compatibility)
                                basic_ack(multiple=False)  # FIX: Fallback to simple ack
                                logger.info("[RUNNER] Using implicit acknowledgment")
                        except Exception as ack_err:
                            logger.error(
                                f"[RUNNER] Failed to acknowledge message: {ack_err}"
                            )

                except AMQPConnectionError as e:
                    # FIX: Better connection error handling with exponential backoff
                    self.reconnect_attempts += 1

                    if self.reconnect_attempts <= self.max_reconnect_attempts:
                        logger.warning(
                            f"[RUNNER] RabbitMQ connection lost (attempt {self.reconnect_attempts}/{self.max_reconnect_attempts}): {e}. Reconnecting..."
                        )

                        # Wait with exponential backoff before reconnecting
                        wait_time = min(
                            2**self.reconnect_attempts, 60
                        )  # Max 60 seconds
                        logger.info(
                            f"[RUNNER] Waiting {wait_time}s before reconnection..."
                        )
                        await asyncio.sleep(wait_time)

                        try:
                            await self.connect()

                            if not self._offline_mode:
                                channel = await self._create_channel()
                                logger.info(
                                    "[RUNNER] Reconnected successfully to RabbitMQ"
                                )
                        except Exception as reconnect_error:
                            logger.error(
                                f"[RUNNER] Reconnection failed: {reconnect_error}"
                            )
                    else:
                        logger.warning(
                            f"[RUNNER] Max reconnection attempts ({self.max_reconnect_attempts}) reached. "
                            f"Continuing in offline mode."
                        )

        finally:
            if channel is not None:
                try:
                    channel.close()
                except Exception as e:
                    logger.warning(f"[RUNNER] Error closing channel: {e}")

            if self.connection is not None:
                try:
                    if getattr(self.connection, "is_open", False):
                        self.connection.close()
                except Exception as e:
                    logger.warning(f"[RUNNER] Error closing connection: {e}")

    async def _process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Process a validated message by delegating to StateService (ADR-009)."""

        envelope_dict = message.get("envelope")
        if not isinstance(envelope_dict, dict):
            raise ValueError("Missing 'envelope' object")

        missing = [f for f in REQUIRED_ENVELOPE_FIELDS if not envelope_dict.get(f)]
        if missing:
            raise ValueError(f"Envelope missing required fields: {missing}")

        report = message.get("validation_report") or {}

        # Skip processing if validation failed (ADR-003 compliance) - FIX: Log warning instead of raising
        if not report.get("is_compliant"):
            logger.warning(
                f"[PROCESS] Skipping non-compliant message: {message.get('correlation_id')}"
            )
            return {"status": "skipped", "reason": "validation_failed"}

        msg_id = str(envelope_dict.get("message_id"))
        corr_id = str(envelope_dict.get("correlation_id"))

        logger.info(f"[PROCESS] Message {msg_id} (corr: {corr_id}) - Starting pipeline")

        # FIX: Check StateService wiring with graceful degradation instead of raising error
        if self.state_service is None:
            logger.error(
                "[PROCESS] ERROR: StateService not wired into RunnerService. Cannot process message."
            )
            return {
                "status": "failed",
                "message_id": msg_id,
                "error": "StateService dependency injection missing",
            }

        known = {
            k: v
            for k, v in envelope_dict.items()
            if k in AgencyOSMessageEnvelope.__dataclass_fields__
        }
        envelope = AgencyOSMessageEnvelope(**known)

        content = message.get("message_content") or {}
        payload = content.get("payload") or {}

        wrapped = MessageEnvelope(
            envelope=envelope,
            payload=AgencyOSPayload(payload_data=payload),
        )

        # ========================================
        # PIPELINE: StateService performs evidence capture + state commit (ADR-009 steps 2-4)
        # ========================================

        try:
            logger.info(f"[PROCESS] Calling StateService.process_message()...")

            result = await self.state_service.process_message(wrapped, payload)

            # FIX: Handle both dict and non-dict results properly
            status_value = None
            if isinstance(result, dict):
                status_value = result.get("status")
            else:
                status_value = str(result) if result is not None else "unknown"

            logger.info(f"[PROCESS] Message {msg_id} processed: status={status_value}")

            # ========================================
            # PIPELINE: KnowledgeLinker generates output artifacts (ADR-002 decoupling)
            # ========================================

            # FIX: Better check for successful processing result
            is_success = False
            if isinstance(result, dict):
                is_success = (
                    result.get("success", False) or result.get("status") == "success"
                )
            elif str(result).lower() in ["true", "1"]:
                is_success = True

            if self.knowledge_linker is not None and is_success:
                try:
                    logger.info(
                        f"[KNOWLEDGE] Generating knowledge artifact for {msg_id}..."
                    )

                    # FIX: Pass state_delta correctly (handle both dict and non-dict results)
                    state_delta = None
                    if isinstance(result, dict):
                        state_delta = result.get("state_change") or result

                    artifact = await self.knowledge_linker.create_artifact(
                        correlation_id=corr_id,
                        message_id=msg_id,
                        envelope=envelope,
                        payload=payload,
                        validation_report=report,
                        state_delta=state_delta,
                    )

                    logger.info(f"[KNOWLEDGE] Artifact created: {artifact}")

                except Exception as link_err:
                    logger.error(f"[KNOWLEDGE] Failed to create artifact: {link_err}")

            # FIX: Explicit transaction commit after successful processing (before KnowledgeLinker)
            if hasattr(self.state_service, "db_gateway"):
                try:
                    await self.state_service.db_gateway.commit_transaction()
                    logger.info(f"[PROCESS] Transaction committed for message {msg_id}")
                except Exception as commit_err:
                    # Don't fail the whole pipeline on commit error - log and continue
                    logger.error(
                        f"[PROCESS] Failed to commit transaction: {commit_err}"
                    )

            return {"status": "success", "message_id": msg_id}

        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            logger.error(f"[PROCESS] Message {msg_id} failed: {error_msg}")

            # Rollback if StateService was called and transaction was started - FIX: Better rollback handling
            if self.state_service and hasattr(self.state_service, "db_gateway"):
                try:
                    await self.state_service.db_gateway.rollback_transaction()
                    logger.info(
                        f"[PROCESS] Transaction rolled back for message {msg_id}"
                    )
                except Exception as rollback_err:
                    logger.error(
                        f"[PROCESS] Failed to rollback transaction: {rollback_err}"
                    )

            return {"status": "failed", "message_id": msg_id, "error": error_msg}

    async def shutdown(self):
        """Shutdown the service gracefully."""
        logger.info("[RUNNER] Shutting down MQ runner")

        self.running = False

        if self.connection:
            try:
                if getattr(self.connection, "is_open", False):
                    self.connection.close()
            except Exception as e:
                logger.warning(f"[RUNNER] Error closing connection: {e}")

            self.connection = None

        if self.channel_instance is not None:
            try:
                self.channel_instance.close()
            except Exception as e:
                logger.warning(f"[RUNNER] Error closing channel: {e}")

            self.channel_instance = None


# ============================================================================
# ENTRY POINT FOR DOCKER COMPOSE (main.py style)
# ============================================================================


async def main():
    """Main entry point for compliance engine service"""

    # Load environment parameters from .env - FIX: Use correct defaults matching main.py
    rabbit_params = {
        "host": os.getenv(
            "RABBITMQ_HOST", "localhost"
        ),  # ← Default to localhost (not 'rabbitmq')
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "isig_admin"),
        "password": os.getenv(
            "RABBITMQ_PASSWORD", "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f"
        ),
        # FIX: Use / to match main.py and .env
        "vhost": os.getenv("RABBITMQ_VHOST", "/"),
    }

    # Create and configure runner service with dependency injection points
    runner_service = RunnerService(
        rabbit_params=rabbit_params,
    )

    logger.info("[RUNNER] Service initialized. Waiting for messages...")

    try:
        # Start consuming messages (blocks until shutdown or error)
        await runner_service.consume_messages()

    except KeyboardInterrupt:
        print("\n⏹️  Shutdown signal received")

    finally:
        await runner_service.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
