"""Ping client (WQ-AGENT-PING-001-IMPL).

Sends one ping to agents.atlas and waits for the matching pong.
Only this client publishes to agents.audit (ADR decision 3).

Usage (inside a container with the .env loaded):
  python ping_client.py @bob
"""

import json
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import pika
from pika.exceptions import UnroutableError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from topology import (  # noqa: E402
    EXCHANGE_AUDIT,
    EXCHANGE_DIRECT,
    REPLY_PREFIX,
    REPLY_TTL_S,
    ROUTING_ATLAS,
    SENDER_TIMEOUT_S,
    connect_from_env,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [PING] %(message)s")
logger = logging.getLogger("ping_client")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _audit(channel, correlation_id: str, leg: str, payload: dict) -> None:
    record = {
        "correlation_id": correlation_id,
        "leg": leg,
        "timestamp": _now(),
        "payload": payload,
    }
    channel.basic_publish(
        exchange=EXCHANGE_AUDIT,
        routing_key="",
        body=json.dumps(record).encode("utf-8"),
        properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
    )


def send_ping(from_handle: str, timeout_s: float = SENDER_TIMEOUT_S) -> dict:
    reply_queue = f"{REPLY_PREFIX}{from_handle}"
    correlation_id = str(uuid.uuid4())

    connection, channel = connect_from_env()
    try:
        # Sender declares its own reply queue before any request (ADR implementation constraint).
        channel.queue_declare(
            queue=reply_queue,
            durable=True,
            arguments={"x-message-ttl": REPLY_TTL_S * 1000},
        )

        request = {
            "correlation_id": correlation_id,
            "reply_to": reply_queue,
            "from_handle": from_handle,
            "to_handle": "@atlas",
            "type": "ping",
            "timestamp": _now(),
        }
        _audit(channel, correlation_id, "request", request)

        try:
            channel.basic_publish(
                exchange=EXCHANGE_DIRECT,
                routing_key=ROUTING_ATLAS,
                body=json.dumps(request).encode("utf-8"),
                properties=pika.BasicProperties(
                    delivery_mode=2,
                    content_type="application/json",
                    correlation_id=correlation_id,
                ),
                mandatory=True,
            )
        except UnroutableError:
            _audit(channel, correlation_id, "request_unroutable", {})
            logger.error("request unroutable; it is in agents.unroutable.q")
            return {"status": "unroutable", "correlation_id": correlation_id}

        result = {"status": "timeout", "correlation_id": correlation_id}
        # inactivity_timeout yields (None, None, None) when nothing arrives in time.
        for method, _props, body in channel.consume(
            reply_queue, inactivity_timeout=timeout_s, auto_ack=False
        ):
            if method is None:
                break
            reply = json.loads(body.decode("utf-8"))
            channel.basic_ack(method.delivery_tag)
            if reply.get("correlation_id") == correlation_id:
                _audit(channel, correlation_id, "reply", reply)
                result = {"status": "ok", "reply": reply}
                break
            logger.warning("skipping reply with other correlation_id")
        channel.cancel()
        return result
    finally:
        connection.close()


if __name__ == "__main__":
    handle = sys.argv[1] if len(sys.argv) > 1 else "@bob"
    outcome = send_ping(handle)
    print(json.dumps(outcome, indent=2))
