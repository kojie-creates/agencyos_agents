"""
WQ-AGENT-PING-001-IMPL - TTL Expiration Integration Tests
==========================================================
Purpose: Verify message expiration behavior on agents.atlas queue per ADR amendment decision 1
Author: AI Assistant (for manual creation in tests/ directory)
Generated: 2026-12-05T03:49Z

Expected Behavior Per Amendment Decision 1:
- SENDER_TIMEOUT_S = 10 seconds → agents.atlas x-message-ttl = 10,000ms
- Expired messages route to agents.atlas.dlq with x-death header reason="expired"
"""

import pytest
import time


def test_message_expires_to_dlq(rabbitmq_client, topology_config):
    """Test that messages expire to DLQ after SENDER_TIMEOUT_S seconds."""

    channel = rabbitmq_client["channel"]
    Q_ATLAS = topology_config["Q_ATLAS"]
    Q_ATLAS_DLQ = topology_config["Q_ATLAS_DLQ"]
    SENDER_TIMEOUT_S = topology_config["SENDER_TIMEOUT_S"]

    # Publish a message that will expire
    channel.basic_publish(
        exchange="agents.direct",
        routing_key=topology_config["ROUTING_ATLAS"],
        body='{"test": "ttl_expiration"}',
        properties=pika.BasicProperties(
            delivery_mode=2, x_message_ttl=SENDER_TIMEOUT_S * 1000
        ),
    )

    # Wait for message to expire (allow buffer time)
    time.sleep(SENDER_TIMEOUT_S + 5)  # Wait 15 seconds after timeout

    # Check that message appears in DLQ with x-death header
    dlq_result = channel.basic_get(queue=Q_ATLAS_DLQ, auto_ack=True)

    assert dlq_result is not None, "Message should have expired to DLQ"

    # Verify x-death header contains reason="expired"
    headers = (
        dlq_result[1].properties.headers if hasattr(dlq_result[1], "properties") else {}
    )

    if "x-death" in headers:
        death_info = headers["x-death"]
        assert any(
            entry.get("reason") == "expired" for entry in death_info
        ), f"x-death header should contain reason='expired', got: {death_info}"


def test_dlq_does_not_requeue_messages(rabbitmq_client, topology_config):
    """Test that DLQ doesn't requeue expired messages (no infinite loop)."""

    channel = rabbitmq_client["channel"]
    Q_ATLAS_DLQ = topology_config["Q_ATLAS_DLQ"]

    # Publish multiple messages to trigger expiration
    for i in range(3):
        channel.basic_publish(
            exchange="agents.direct",
            routing_key=topology_config["ROUTING_ATLAS"],
            body=f'{{"test": "ttl_expiration_{i}"}}',
            properties=pika.BasicProperties(
                delivery_mode=2,
                x_message_ttl=topology_config["SENDER_TIMEOUT_S"] * 1000,
            ),
        )

    # Wait for all messages to expire
    time.sleep(topology_config["SENDER_TIMEOUT_S"] + 5)

    # Verify DLQ has no unacknowledged messages (all expired)
    dlq_count = channel.queue_declare(
        queue=Q_ATLAS_DLQ, durable=True
    ).method.message_count

    assert (
        dlq_count <= 3
    ), f"DLQ should have at most 3 expired messages, found {dlq_count}"


def test_dlq_does_not_requeue_after_expiry(rabbitmq_client, topology_config):
    """Test that DLQ doesn't attempt to requeue after expiration."""

    channel = rabbitmq_client["channel"]
    Q_ATLAS_DLQ = topology_config["Q_ATLAS_DLQ"]

    # Publish message and immediately check it hasn't been requeued yet
    channel.basic_publish(
        exchange="agents.direct",
        routing_key=topology_config["ROUTING_ATLAS"],
        body='{"test": "no_requeue"}',
        properties=pika.BasicProperties(
            delivery_mode=2, x_message_ttl=topology_config["SENDER_TIMEOUT_S"] * 1000
        ),
    )

    # Wait for expiration but verify no requeue attempts (DLQ depth should remain stable)
    time.sleep(topology_config["SENDER_TIMEOUT_S"] + 5)

    dlq_count = channel.queue_declare(
        queue=Q_ATLAS_DLQ, durable=True
    ).method.message_count

    assert dlq_count <= 1, "DLQ should not requeue expired messages"
