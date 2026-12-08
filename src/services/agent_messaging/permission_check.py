"""Permission checks for scoped agent users (WQ-AGENT-PING-001-USERPROV).

For one being, connects with that being's own credentials and checks:
  1. authenticates to ISIG_AgentGateway_v4
  2. publish to agents.direct                       -> must be allowed
  3. publish via default exchange to agents.atlas   -> must be refused (403)
  4. declare agents.atlas                           -> must be refused (403)
  5. declare own reply queue agents.reply.@<id>     -> must be allowed
  6. consume own reply queue                        -> must be allowed
  7. consume agents.reply.@bob                      -> must be refused (403)

Passwords are read from the .env file directly, never printed.

Usage:
  python permission_check.py <agent_id>
  e.g. python permission_check.py pi.gemma

Side effects: check 2 leaves one message in agents.unroutable.q (unbound key).
Check 5 creates the being's own reply queue, as a real sender would.
"""

import json
import os
import asyncio
import sys
from pathlib import Path

# FIX: Load .env file before using environment variables
try:
    from dotenv import load_dotenv

    # Try to load from current directory or project root
    for env_file in [".env", "C:/Users/felix/Desktop/workspace/agencyos_agents/.env"]:
        if os.path.exists(env_file):
            print(f"Loading .env file: {env_file}")  # Debug output
            load_dotenv(dotenv_path=env_file)
            break
except ImportError:
    pass

try:
    from pika.adapters.asyncio_connection import AsyncIOConnection
except ImportError:
    from pika.adapters.asyncio.connection import AsyncIOConnection
from pika.exceptions import (
    AMQPError,
    ChannelClosedByBroker,
    ProbableAuthenticationError,
)

HOST = os.environ.get("RABBITMQ_HOST", "localhost")
PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
VHOST = "ISIG_AgentGateway_v4"
EXCHANGE_DIRECT = "agents.direct"
REPLY_TTL_MS = 15000


# Mapping of agent_id to .env key name for PASSWORD (not AGENT_ID)
AGENT_ENV_PASSWORD_KEY = {
    "bio.qwen-byte": "AGENT_bio_qwen_byte_PASSWORD",
    "bio.qwen-bit": "AGENT_bio_qwen_bit_PASSWORD",
    "pi.gemma": "AGENT_pi_gemma_PASSWORD",
    "hobo.omni": "AGENT_hobo_omni_PASSWORD",
}


def load_password(agent_id: str) -> str:
    """Load password from .env file using correct key name."""
    key = AGENT_ENV_PASSWORD_KEY.get(agent_id)
    if key is None:
        raise SystemExit(f"No .env PASSWORD key mapped for {agent_id}")

    value = os.environ.get(key)
    if not value:
        # Debug: print what we're looking for
        print(f"DEBUG: Looking for key '{key}' in environment")
        all_keys = [k for k in os.environ.keys() if "PASSWORD" in k]
        print(f"DEBUG: Found PASSWORD keys: {all_keys}")

        raise SystemExit(
            f"{key} is empty or not loaded. Ensure .env file exists and contains this key."
        )
    return value


async def connect(user: str, password: str):
    params = pika.ConnectionParameters(
        host=HOST,
        port=PORT,
        virtual_host=VHOST,
        credentials=pika.PlainCredentials(user, password),
        socket_timeout=5,
    )
    connection = AsyncIOConnection(params)
    await connection.connect()
    return connection


async def run_check(name, user, password, action):
    """Each check gets its own connection and channel, so a refusal can't leak into the next check (async)."""
    try:
        conn = await connect(user, password)
    except ProbableAuthenticationError:
        return {"check": name, "result": "FAIL", "detail": "authentication refused"}
    try:
        ch = await conn.channel()
        await ch.confirm_delivery()
        action(ch)
        # Async call: surfaces any broker-side channel close from the action above.
        ch.basic_qos(prefetch_count=1)
        return {"check": name, "result": "allowed"}
    except ChannelClosedByBroker as exc:
        if exc.reply_code == 403:
            return {"check": name, "result": "refused"}
        return {
            "check": name,
            "result": "error",
            "detail": f"{exc.reply_code} {exc.reply_text}",
        }
    except AMQPError as exc:
        return {"check": name, "result": "error", "detail": str(exc)}
    finally:
        if getattr(conn, 'is_open', False):
            await conn.close()


async def main(agent_id: str) -> int:
    user = agent_id
    password = load_password(agent_id)
    own_queue = f"agents.reply.@{agent_id}"

    # Authentication is proven by any successful connect; check 1 reports it directly.
    try:
        probe = await connect(user, password)
        await probe.close()
        auth = {"check": "authenticate", "result": "allowed"}
    except ProbableAuthenticationError:
        auth = {
            "check": "authenticate",
            "result": "FAIL",
            "detail": "authentication refused",
        }

    results = [
        auth,
        await run_check(
            "publish agents.direct",
            user,
            password,
            lambda ch: ch.basic_publish(
                exchange=EXCHANGE_DIRECT,
                routing_key="agents.permtest",
                body=b"{}",
            ),
        ),
        await run_check(
            "publish default exchange to agents.atlas",
            user,
            password,
            lambda ch: ch.basic_publish(
                exchange="", routing_key="agents.atlas", body=b"{}"
            ),
        ),
        await run_check(
            "declare agents.atlas",
            user,
            password,
            lambda ch: ch.queue_declare(queue="agents.atlas", durable=True),
        ),
        await run_check(
            "declare own reply queue",
            user,
            password,
            lambda ch: ch.queue_declare(
                queue=own_queue,
                durable=True,
                arguments={"x-message-ttl": REPLY_TTL_MS},
            ),
        ),
        await run_check(
            "consume own reply queue",
            user,
            password,
            lambda ch: ch.basic_get(queue=own_queue, auto_ack=True),
        ),
        await run_check(
            "consume agents.reply.@bob",
            user,
            password,
            lambda ch: ch.basic_get(queue="agents.reply.@bob", auto_ack=True),
        ),
    ]

    expected = {
        "authenticate": "allowed",
        "publish agents.direct": "allowed",
        "publish default exchange to agents.atlas": "refused",
        "declare agents.atlas": "refused",
        "declare own reply queue": "allowed",
        "consume own reply queue": "allowed",
        "consume agents.reply.@bob": "refused",
    }
    for r in results:
        r["expected"] = expected[r["check"]]
        r["pass"] = r["result"] == r["expected"]

    print(
        json.dumps(
            {
                "agent_id": agent_id,
                "vhost": VHOST,
                "checks": results,
                "all_pass": all(r["pass"] for r in results),
            },
            indent=2,
        )
    )
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python permission_check.py <agent_id>")
    exit_code = asyncio.run(main(sys.argv[1]))
    sys.exit(exit_code)
