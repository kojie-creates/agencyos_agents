"""Atlas responder (WQ-AGENT-PING-001-IMPL).

Consumes agents.atlas. One ping in, one pong out. No model calls.
  - malformed request      -> agents.atlas.dlq, ack, no reply
  - reply unroutable       -> original request to agents.atlas.dlq, ack, never requeue
  - handler exception      -> agents.atlas.dlq, ack
  - reply publish failure  -> nack with requeue (broker-side failure, not message-side)
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone

import pika
from pika.exceptions import AMQPError, UnroutableError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from topology import (  # noqa: E402
    Q_ATLAS,
    Q_ATLAS_DLQ,
    REPLY_PREFIX,
    connect_from_env,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [ATLAS] %(message)s")
logger = logging.getLogger("atlas_responder")

REQUIRED_FIELDS = (
    "correlation_id",
    "reply_to",
    "from_handle",
    "to_handle",
    "type",
    "timestamp",
)


def _dead_letter(channel, body: bytes, reason: str) -> None:
    channel.basic_publish(
        exchange="",
        routing_key=Q_ATLAS_DLQ,
        body=body,
        properties=pika.BasicProperties(
            delivery_mode=2, headers={"x-reason": reason[:4000]}
        ),
    )


def _validate(msg: dict) -> None:
    missing = [f for f in REQUIRED_FIELDS if not msg.get(f)]
    if missing:
        raise ValueError(f"missing fields: {missing}")
    if msg["to_handle"] != "@atlas":
        raise ValueError(f"to_handle is {msg['to_handle']!r}, expected '@atlas'")
    if msg["type"] != "ping":
        raise ValueError(f"type is {msg['type']!r}, expected 'ping'")
    if not str(msg["reply_to"]).startswith(REPLY_PREFIX):
        raise ValueError(f"reply_to must start with {REPLY_PREFIX!r}")


def on_request(channel, method, properties, body: bytes) -> None:
    try:
        msg = json.loads(body.decode("utf-8"))
        if not isinstance(msg, dict):
            raise ValueError("body is not a JSON object")
        _validate(msg)
    except Exception as exc:
        logger.warning("malformed request -> DLQ: %s", exc)
        _dead_letter(channel, body, f"malformed: {exc}")
        channel.basic_ack(method.delivery_tag)
        return

    try:
        pong = {
            "correlation_id": msg["correlation_id"],
            "from_handle": "@atlas",
            "type": "pong",
            "status": "ok",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        # Default exchange: routing key is the reply queue name.
        # mandatory=True + publisher confirms: UnroutableError if no such queue.
        channel.basic_publish(
            exchange="",
            routing_key=msg["reply_to"],
            body=json.dumps(pong).encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                correlation_id=msg["correlation_id"],
            ),
            mandatory=True,
        )
    except UnroutableError:
        logger.error("reply unroutable (%s) -> DLQ", msg["reply_to"])
        _dead_letter(channel, body, f"reply_unroutable: {msg['reply_to']}")
        channel.basic_ack(method.delivery_tag)
        return
    except AMQPError as exc:
        logger.error("reply publish failed, requeue: %s", exc)
        channel.basic_nack(method.delivery_tag, requeue=True)
        return
    except Exception as exc:
        logger.exception("handler error -> DLQ: %s", exc)
        _dead_letter(channel, body, f"handler_error: {exc}")
        channel.basic_ack(method.delivery_tag)
        return

    channel.basic_ack(method.delivery_tag)
    logger.info("pong sent for correlation_id=%s", msg["correlation_id"])


def main() -> None:
    connection, channel = connect_from_env()
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(
        queue=Q_ATLAS, on_message_callback=on_request, auto_ack=False
    )
    logger.info("consuming %s", Q_ATLAS)
    try:
        channel.start_consuming()
    finally:
        connection.close()


if __name__ == "__main__":
    main()
