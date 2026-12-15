"""Unbound-key test (WQ-AGENT-PING-001-IMPL, item 4 decision).

Publishes to agents.direct with a routing key that has no binding. The
alternate exchange (agents.unroutable) should catch it. Expected:
  agents.unroutable.q  +1
  agents.atlas.dlq     +0

Rules (from the decision):
  - Does not use the ping client (the ping client always declares the binding).
  - Does not add a binding or declare topology for the test key.
  - Leaves its message in agents.unroutable.q. Owner clears it (Mira).

Usage (env loaded from .env):
  python unbound_key_test.py
"""

import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone

import pika

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from topology import (  # noqa: E402
    EXCHANGE_DIRECT,
    Q_ATLAS_DLQ,
    Q_UNROUTABLE,
    connect_from_env,
)

UNBOUND_KEY = "agents.unbound-test"
SETTLE_S = 2.0


def _count(channel, queue: str) -> int:
    return channel.queue_declare(queue=queue, durable=True, passive=True).method.message_count


def run() -> dict:
    connection, channel = connect_from_env()
    try:
        before_unroutable = _count(channel, Q_UNROUTABLE)
        before_dlq = _count(channel, Q_ATLAS_DLQ)

        correlation_id = str(uuid.uuid4())
        body = json.dumps(
            {
                "correlation_id": correlation_id,
                "type": "unbound-test",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).encode("utf-8")

        # Not mandatory: the alternate exchange takes the message, so no UnroutableError.
        channel.basic_publish(
            exchange=EXCHANGE_DIRECT,
            routing_key=UNBOUND_KEY,
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                correlation_id=correlation_id,
            ),
        )

        time.sleep(SETTLE_S)

        after_unroutable = _count(channel, Q_UNROUTABLE)
        after_dlq = _count(channel, Q_ATLAS_DLQ)
    finally:
        connection.close()

    delta_unroutable = after_unroutable - before_unroutable
    delta_dlq = after_dlq - before_dlq
    result = {
        "correlation_id": correlation_id,
        "routing_key": UNBOUND_KEY,
        "unroutable_delta": delta_unroutable,
        "dlq_delta": delta_dlq,
        "status": "PASS" if delta_unroutable == 1 and delta_dlq == 0 else "FAIL",
    }
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    run()
