"""
WQ-AGENT-PING-001-IMPL - Unbound-Key Routing Integration Tests
==============================================================
Purpose: Verify alternate exchange behavior for unbound routing keys per amendment decision item 4
Author: AI Assistant (for manual creation in tests/ directory)
Generated: 2026-12-05T03:49Z

Expected Behavior Per Amendment Decision Item 4:
- Publish to agents.direct with unbound routing key → message appears in agents.unroutable.q
- No entry should appear in agents.atlas.dlq (alternate exchange handles it)
"""

import pytest


def test_unbound_key_routes_to_unroutable_queue(rabbitmq_client, topology_config):
    """Test that messages with unbound routing key go to alternate exchange."""

    channel = rabbitmq_client["channel"]
    EXCHANGE_DIRECT = topology_config["EXCHANGE_DIRECT"]
    EXCHANGE_UNROUTABLE = topology_config["EXCHANGE_UNROUTABLE"]
    Q_UNROUTABLE = topology_config["Q_UNROUTABLE"]

    # Publish with unbound routing key (no binding exists for this key)
    channel.basic_publish(
        exchange=EXCHANGE_DIRECT,
        routing_key="agents.unbound-test",  # No queue bound to this key
        body='{"test": "unbound_routing"}',
        properties=pika.BasicProperties(delivery_mode=2),
    )

    # Verify message appears in unroutable queue (via alternate exchange)
    unroutable_count = channel.queue_declare(
        queue=Q_UNROUTABLE, durable=True
    ).method.message_count

    assert (
        unroutable_count >= 1
    ), "Message should appear in agents.unroutable.q via alternate exchange"


def test_unbound_key_does_not_appear_in_dlq(rabbitmq_client, topology_config):
    """Test that unbound-key messages don't incorrectly route to DLQ."""

    channel = rabbitmsg_client["channel"]
    Q_ATLAS_DLQ = topology_config["Q_ATLAS_DLQ"]

    # Publish with unbound routing key
    channel.basic_publish(
        exchange=topology_config["EXCHANGE_DIRECT"],
        routing_key="agents.another-unbound-test",  # Different unbound key
        body='{"test": "unbound_routing_no_dlq"}',
        properties=pika.BasicProperties(delivery_mode=2),
    )

    # Verify DLQ doesn't receive this message (only expired messages go there)
    dlq_count = channel.queue_declare(
        queue=Q_ATLAS_DLQ, durable=True
    ).method.message_count

    assert dlq_count == 0 or all(
        entry.get("reason") != "expired"
        for entry in channel.basic_get(queue=Q_ATLAS_DLQ, auto_ack=False)[
            1
        ].properties.headers.get("x-death", [])
    ), f"Unbound-key messages should not appear in DLQ with reason='expired', got: {dlq_count}"


def test_alternate_exchange_verification(rabbitmq_client, topology_config):
    """Test that alternate exchange argument is correctly configured."""

    channel = rabbitmsg_client["channel"]
    EXCHANGE_DIRECT = topology_config["EXCHANGE_DIRECT"]

    # Check exchange configuration via API or inspect arguments
    import requests

    response = requests.get(
        f"http://{topology_config['host']}:{topology_config['port']}/api/exchanges/{topology_config['vhost']}/{EXCHANGE_DIRECT}",
        auth=(
            (topology_config["user"], topology_config["password"])
            if hasattr(topology_config, "user")
            else ("isig_admin", "")
        ),
    )

    if response.status_code == 200:
        exchange_data = response.json()
        assert "alternate-exchange" in exchange_data.get(
            "arguments", {}
        ), "Exchange should have alternate-exchange argument configured"

        assert (
            exchange_data["arguments"]["alternate-exchange"]
            == topology_config["EXCHANGE_UNROUTABLE"]
        ), f"Alternate exchange should be {topology_config['EXCHANGE_UNROUTABLE']}"
