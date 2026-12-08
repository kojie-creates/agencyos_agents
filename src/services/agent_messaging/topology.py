"""Shared AMQP topology for agent-to-agent messaging (WQ-AGENT-PING-001-IMPL).

Both the responder and the ping client call declare_topology() on connect.
The arguments are identical in both places. A mismatch raises a broker
precondition error, which is the intended failure.

Environment (same names as docker-compose.yml):
  RABBITMQ_HOST, RABBITMQ_PORT, RABBITMQ_USER, RABBITMQ_PASSWORD, RABBITMQ_VHOST
"""

import os
import asyncio
try:
    from pika.adapters.asyncio_connection import AsyncIOConnection
except ImportError:
    from pika.adapters.asyncio.connection import AsyncIOConnection
import pika

EXCHANGE_DIRECT = "agents.direct"
EXCHANGE_UNROUTABLE = "agents.unroutable"
EXCHANGE_AUDIT = "agents.audit"

Q_ATLAS = "agents.atlas"
Q_ATLAS_DLQ = "agents.atlas.dlq"
Q_UNROUTABLE = "agents.unroutable.q"
Q_AUDIT = "agents.audit.q"

ROUTING_ATLAS = "agents.atlas"
REPLY_PREFIX = "agents.reply."

# Amendment (ADR-amendment-decision): one timeout constant drives all TTLs.
# Ping TTL equals the sender timeout; reply TTL adds a 5 s margin.
SENDER_TIMEOUT_S = 10
REPLY_TTL_S = SENDER_TIMEOUT_S + 5


async def declare_topology(channel) -> None:
    """Idempotent. Safe to call from any service, in any start order (async)."""
    await channel.exchange_declare(
        exchange=EXCHANGE_UNROUTABLE, exchange_type="fanout", durable=True
    )
    await channel.exchange_declare(
        exchange=EXCHANGE_DIRECT,
        exchange_type="direct",
        durable=True,
        arguments={"alternate-exchange": EXCHANGE_UNROUTABLE},
    )
    await channel.exchange_declare(
        exchange=EXCHANGE_AUDIT, exchange_type="fanout", durable=True
    )

    await channel.queue_declare(
        queue=Q_ATLAS,
        durable=True,
        arguments={
            "x-message-ttl": SENDER_TIMEOUT_S * 1000,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": Q_ATLAS_DLQ,
        },
    )
    for queue in (Q_ATLAS_DLQ, Q_UNROUTABLE, Q_AUDIT):
        await channel.queue_declare(queue=queue, durable=True)

    await channel.queue_bind(
        queue=Q_ATLAS, exchange=EXCHANGE_DIRECT, routing_key=ROUTING_ATLAS
    )
    await channel.queue_bind(queue=Q_UNROUTABLE, exchange=EXCHANGE_UNROUTABLE)
    await channel.queue_bind(queue=Q_AUDIT, exchange=EXCHANGE_AUDIT)


async def connect_from_env():
    """Open a connection with publisher confirms and the shared topology declared (async)."""
    params = pika.ConnectionParameters(
        host=os.environ["RABBITMQ_HOST"],
        port=int(os.environ.get("RABBITMQ_PORT", "5672")),
        virtual_host=os.environ.get("RABBITMQ_VHOST", "/"),
        credentials=pika.PlainCredentials(
            os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"]
        ),
        heartbeat=60,
        blocked_connection_timeout=30,
    )
    connection = AsyncIOConnection(params)
    await connection.connect()
    channel = await connection.channel()
    # Confirms make a successful publish mean "the broker persisted it".
    # With mandatory=True they also make an unroutable publish raise UnroutableError.
    await channel.confirm_delivery()
    await declare_topology(channel)
    return connection, channel
