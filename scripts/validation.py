#!/usr/bin/env python3
"""
Compliance Validator Service Entry Point (validation.py)
Per ADR-003: Mandatory Governance Gate Check for All Incoming Messages

Queue topology (pipeline: validator gates, engine executes):

    producers -> agencyos_exchange (direct)
        rk compliance_events   -> [compliance_events]    -> VALIDATOR (this service)
        rk compliance_validated-> [compliance_validated] -> ENGINE (main.py / RunnerService)
        rk compliance_events_dlq-> [compliance_events_dlq]  (no consumer; inspect manually)

    pass   : publish original message + validation_report to compliance_validated, ack
    reject : publish original body to the DLQ with x-failed-stage / x-reason headers, ack
    The validator is the ONLY consumer of compliance_events.

Wire format: {"envelope": {...AgencyOSMessageEnvelope fields...}, "message_content": {...}}
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

# Import pika types for explicit usage (blocking client) — fail-closed: no mock fallback
import pika

# Add app + src to path for imports (Docker container and local runs)
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "src"))
sys.path.insert(0, "/app")

from src.core.db_gateway import SupabaseDatabaseGateway
from src.core.exceptions import ComplianceValidationError
from src.services.compliance_validator.ComplianceValidator import ComplianceValidator
from src.services.message_bus_client.MessageBusClient import MessageBusClient
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


EXCHANGE = "agencyos_exchange"
INGRESS_QUEUE = os.getenv("RABBITMQ_QUEUE", "compliance_events")
VALIDATED_QUEUE = os.getenv("RABBITMQ_VALIDATED_QUEUE", "compliance_validated")
DLQ_QUEUE = f"{INGRESS_QUEUE}_dlq"
RETRY_QUEUE = f"{INGRESS_QUEUE}_unprocessed"  # declared, not yet used (retry deferred)

# Fields a producer MUST supply. Missing ones are rejected rather than silently
# defaulted (the envelope dataclass ships sample defaults).
REQUIRED_ENVELOPE_FIELDS = ("message_id", "correlation_id", "from_service")


def build_envelope(message: Dict[str, Any]) -> AgencyOSMessageEnvelope:
    """Build the canonical envelope from the wire message or raise ValueError."""
    env = message.get("envelope")
    if not isinstance(env, dict):
        raise ValueError("Missing 'envelope' object")
    missing = [f for f in REQUIRED_ENVELOPE_FIELDS if not env.get(f)]
    if missing:
        raise ValueError(f"Envelope missing required fields: {missing}")
    known = {
        k: v
        for k, v in env.items()
        if k in AgencyOSMessageEnvelope.__dataclass_fields__
    }
    return AgencyOSMessageEnvelope(**known)


def publish(channel, routing_key: str, body: bytes, properties=None):
    """Publish via the shared direct exchange."""
    channel.basic_publish(
        exchange=EXCHANGE,
        routing_key=routing_key,
        body=body,
        properties=properties
        or pika.BasicProperties(delivery_mode=2, content_type="application/json"),
    )


def dead_letter(channel, body: bytes, stage: str, reason: str):
    """Send the untouched original body to the DLQ with failure context."""
    props = pika.BasicProperties(
        delivery_mode=2,
        headers={"x-failed-stage": stage, "x-reason": reason[:4000]},
    )
    publish(channel, DLQ_QUEUE, body, props)


def make_callback(validator: ComplianceValidator, loop: asyncio.AbstractEventLoop):
    """Create the pika consumer callback (sync) that drives the async validator."""

    def on_message_received(ch, method, properties, body):
        tag = method.delivery_tag

        # --- Parse + envelope contract ---
        try:
            message = json.loads(body.decode("utf-8"))
            if not isinstance(message, dict):
                raise ValueError("Message must be a JSON object")
            envelope = build_envelope(message)
        except ValueError as e:  # includes JSONDecodeError and UnicodeDecodeError
            logger.error(f"[VALIDATOR] Unparseable message -> DLQ: {e}")
            dead_letter(ch, body, "validator-parse", str(e))
            ch.basic_ack(delivery_tag=tag)
            return

        msg_id = envelope.message_id

        # --- ADR-003 gate ---
        try:
            report = loop.run_until_complete(
                validator.validate_message(
                    envelope, message.get("message_content") or {}
                )
            )
        except ComplianceValidationError as e:
            logger.warning(f"[VALIDATOR] Message {msg_id} REJECTED: {e}")
            dead_letter(
                ch, body, "validator-rejected", json.dumps(e.violations, default=str)
            )
            ch.basic_ack(delivery_tag=tag)
            return
        except Exception as e:
            logger.error(
                f"[VALIDATOR] Unexpected error validating {msg_id} -> DLQ: {type(e).__name__}: {e}"
            )
            dead_letter(ch, body, "validator-error", f"{type(e).__name__}: {e}")
            ch.basic_ack(delivery_tag=tag)
            return

        # --- Pass: forward to the engine with the report attached ---
        validated = dict(message)
        validated["validation_report"] = {
            "is_compliant": report.is_compliant,
            "violations": report.violations,
            "warnings": report.warnings,
            "validated_at": datetime.now(timezone.utc).isoformat(),
        }
        publish(ch, VALIDATED_QUEUE, json.dumps(validated, default=str).encode("utf-8"))
        ch.basic_ack(delivery_tag=tag)
        logger.info(f"[VALIDATOR] Message {msg_id} validated -> {VALIDATED_QUEUE}")

    return on_message_received


def main():
    """Main entry point for Compliance Validator Service."""

    # 1. Initialize database gateway
    db_gateway = SupabaseDatabaseGateway()
    logger.info(
        f"[VALIDATOR] Database gateway initialized for project: {db_gateway.url.rstrip('/').split('/')[-1]}"
    )

    # Get RabbitMQ connection parameters from environment
    rabbit_host = os.getenv("RABBITMQ_HOST", "rabbitmq")
    rabbit_port = int(os.getenv("RABBITMQ_PORT", 5672))
    rabbit_user = os.getenv(
        "RABBITMQ_USER", os.getenv("RABBITMQ_DEFAULT_USER", "rabbitmq_user")
    )
    rabbit_pass = os.getenv(
        "RABBITMQ_PASSWORD",
        os.getenv("RABBITMQ_PASS", os.getenv("RABBITMQ_DEFAULT_PASS", "rabbitmq_pass")),
    )
    rabbit_vhost = os.getenv("RABBITMQ_VHOST", "/")

    # 2. Initialize message bus with real RabbitMQ connection (Resilience Layer)
    from pika.credentials import PlainCredentials

    message_bus = MessageBusClient(
        connection_params={
            "host": rabbit_host,
            "port": rabbit_port,
            "virtual_host": rabbit_vhost,
            "heartbeat": 300,  # validation runs inside the consumer callback
            "credentials": PlainCredentials(username=rabbit_user, password=rabbit_pass),
        }
    )

    try:
        message_bus.connect()
    except Exception as e:
        logger.error(f"[VALIDATOR] Failed to connect to RabbitMQ: {e}")
        sys.exit(1)

    # 3. Initialize Validator Service Core Logic
    validator = ComplianceValidator(db_gateway=db_gateway)
    logger.info("[VALIDATOR] Initialized per ADR-003: Mandatory Governance Gate Check")

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    exit_code = 0
    try:
        # 4. Declare topology (idempotent; the engine declares the same objects)
        ch = message_bus.channel
        ch.exchange_declare(exchange=EXCHANGE, exchange_type="direct", durable=True)
        for q in (INGRESS_QUEUE, VALIDATED_QUEUE, DLQ_QUEUE, RETRY_QUEUE):
            ch.queue_declare(queue=q, durable=True)
        for q in (INGRESS_QUEUE, VALIDATED_QUEUE, DLQ_QUEUE):
            ch.queue_bind(exchange=EXCHANGE, queue=q, routing_key=q)

        logger.info(f"[VALIDATOR] Declared ingress queue: {INGRESS_QUEUE}")
        logger.info(f"[VALIDATOR] Declared validated queue: {VALIDATED_QUEUE}")
        logger.info(f"[VALIDATOR] Declared dead letter queue: {DLQ_QUEUE}")

        # 5. Consume (manual ack: the callback acks only after routing the message on)
        ch.basic_qos(prefetch_count=1)
        ch.basic_consume(
            queue=INGRESS_QUEUE,
            on_message_callback=make_callback(validator, loop),
            auto_ack=False,
        )

        logger.info(f"[VALIDATOR] Starting to consume from queue: {INGRESS_QUEUE}")
        ch.start_consuming()

    except KeyboardInterrupt:
        logger.info("[VALIDATOR] Interrupted by user")
    except Exception as e:
        logger.error(f"[VALIDATOR] Fatal error in main loop: {e}")
        exit_code = 1  # non-zero so the container restart policy engages visibly
    finally:
        # 6. Graceful shutdown
        message_bus.close()
        loop.close()

    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    print(
        f"\n[INFO] Report file: PROJECT_PHASE_STATUS_AND_CONNECTIVITY_REPORT_2026-11-30.md"
    )
    print(f"[INFO] Timestamp: {datetime.now(timezone.utc).isoformat()} (UTC)")

    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Graceful shutdown initiated ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
        raise
    finally:
        print("\n[SYSTEM SHUTDOWN COMPLETE]")
