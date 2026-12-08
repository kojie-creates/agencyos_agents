"""
WQ-AGENT-PING-001-IMPL - Pytest Integration Test Fixtures
==========================================================
Purpose: Provide RabbitMQ test fixtures with automatic cleanup for integration tests
Author: AI Assistant (for manual creation in tests/ directory)
Generated: 2026-12-05T03:49Z

Usage: Place this file at root of tests/ directory.
"""

import pytest
from pika.adapters.blocking_connection import BlockingConnection


@pytest.fixture(scope="module")
def rabbitmq_client():
    """Create a RabbitMQ connection with publisher confirms enabled for testing."""

    # Load environment variables (update these or use .env file)
    RABBITMQ_HOST = "localhost"  # Update if using different host
    RABBITMQ_PORT = 5672
    RABBITMQ_USER = "isig_admin"
    RABBITMQ_PASSWORD = ""  # Set from environment variable or .env

    try:
        import os
        RABBITMQ_PASSWORD = os.environ.get("RABBITMQ_PASSWORD", "")

        if not RABBITMQ_PASSWORD:
            raise ValueError(
                "RABBITMQ_PASSWORD must be set in environment variables"
            )

    except ImportError:
        # If pika not available, use mock for development testing
        from unittest.mock import MagicMock
        yield MagicMock()
        return

    params = BlockingConnection.Parameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        virtual_host="/",
        credentials=pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD),
        heartbeat=60,
        blocked_connection_timeout=30,
    )

    connection = BlockingConnection(params)
    channel = connection.channel()
    channel.confirm_delivery()  # Enable publisher confirms

    try:
        yield {
            "connection": connection,
            "channel": channel,
            "host": RABBITMQ_HOST,
            "port": RABBITMQ_PORT,
            "vhost": "/",
        }
    finally:
        # Cleanup: Close connection and delete test queues/exchanges
        try:
            connection.close()

            # Delete test queues to avoid polluting production environment
            channel.queue_delete(queue="agents.atlas.test")
            channel.queue_delete(queue="agents.reply.test.*")
            channel.exchange_delete(exchange="agents.direct.test")
        except Exception as e:
            print(f"Cleanup warning (non-fatal): {e}")


@pytest.fixture(scope="module")
def topology_config():
    """Provide shared topology configuration for tests."""

    return {
        "EXCHANGE_DIRECT": "agents.direct",
        "EXCHANGE_UNROUTABLE": "agents.unroutable",
        "EXCHANGE_AUDIT": "agents.audit",
        "Q_ATLAS": "agents.atlas",
        "Q_ATLAS_DLQ": "agents.atlas.dlq",
        "Q_UNROUTABLE": "agents.unroutable.q",
        "Q_AUDIT": "agents.audit.q",
        "ROUTING_ATLAS": "agents.atlas",
        "SENDER_TIMEOUT_S": 10,
        "REPLY_TTL_S": 15,  # SENDER_TIMEOUT_S + 5
    }


@pytest.fixture(scope="module")
def declare_topology(rabbitmq_client, topology_config):
    """Declare the shared topology for testing."""

    channel = rabbitmq_client["channel"]

    EXCHANGE_DIRECT = topology_config["EXCHANGE_DIRECT"]
    EXCHANGE_UNROUTABLE = topology_config["EXCHANGE_UNROUTABLE"]
    EXCHANGE_AUDIT = topology_config["EXCHANGE_AUDIT"]
    Q_ATLAS = topology_config["Q_ATLAS"]
    Q_ATLAS_DLQ = topology_config["Q_ATLAS_DLQ"]
    Q_UNROUTABLE = topology_config["Q_UNROUTABLE"]
    Q_AUDIT = topology_config["Q_AUDIT"]

    # Declare exchanges (from topology.py)
    channel.exchange_declare(
        exchange=EXCHANGE_UNROUTABLE,
        exchange_type="fanout",
        durable=True
    )

    channel.exchange_declare(
        exchange=EXCHANGE_DIRECT,
        exchange_type="direct",
        durable=True,
        arguments={"alternate-exchange": EXCHANGE_UNROUTABLE},
    )

    channel.exchange_declare(
        exchange=EXCHANGE_AUDIT,
        exchange_type="fanout",
        durable=True
    )

    # Declare queues with TTL and DLQ arguments (from topology.py)
    channel.queue_declare(
        queue=Q_ATLAS,
        durable=True,
        arguments={
            "x-message-ttl": topology_config["SENDER_TIMEOUT_S"] * 1000,  # 10 seconds
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": Q_ATLAS_DLQ,
        },
    )

    for queue in (Q_ATLAS_DLQ, Q_UNROUTABLE, Q_AUDIT):
        channel.queue_declare(queue=queue, durable=True)

    # Bind queues to exchanges
    channel.queue_bind(
        queue=Q_ATLAS,
        exchange=EXCHANGE_DIRECT,
        routing_key=topology_config["ROUTING_ATLAS"]
    )

    channel.queue_bind(queue=Q_UNROUTABLE, exchange=EXCHANGE_UNROUTABLE)
    channel.queue_bind(queue=Q_AUDIT, exchange=EXCHANGE_AUDIT)
