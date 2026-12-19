#!/usr/bin/env python3
"""WQ-AGENT-PING-001-CLOSEOUT-v6 - Verify RabbitMQ Broker Deployment.

Usage:
    python verify-deployment.py [OPTIONS]

Options:
    --env              Load credentials from .env file (default)
    --pending          Load credentials from pending rotation file (deprecated)

This script verifies that all four scoped users can authenticate and use their
permissions correctly after deployment.
"""

import json
import os
import sys
from typing import Any
from pathlib import Path
import pika
from pika.exceptions import (
    AMQPError,
    ChannelClosedByBroker,
    ProbableAuthenticationError,
)

# Configuration (same as permission_check.py)
HOST = os.environ.get("RABBITMQ_HOST", "localhost")
PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
VHOST = os.environ.get("RABBITMQ_VHOST", "agencyos")
EXCHANGE_DIRECT = "agents.direct"

# Mapping of agent_id to .env key name for PASSWORD
AGENT_ENV_PASSWORD_KEY = {
    "bio.qwen-byte": "AGENT_bio_qwen_byte_PASSWORD",
    "bio.qwen-bit": "AGENT_bio_qwen_bit_PASSWORD",
    "pi.gemma": "AGENT_pi_gemma_PASSWORD",
    "hobo.omni": "AGENT_hobo_omni_PASSWORD",
}

# Mapping of agent_id to the actual RabbitMQ username on the broker
AGENT_BROKER_USERNAME = {
    "bio.qwen-byte": "Qwen ByteSlayer",
    "bio.qwen-bit": "Qwen BitSlayer",
    "pi.gemma": "Gemma ByteSlayer",
    "hobo.omni": "Omni BitSlayer",
}

# ============================================================================
# Load .env file (same as permission_check.py)
# ============================================================================


def load_dotenv():
    """Load .env file before using environment variables."""
    try:
        from dotenv import load_dotenv

        for env_file in [".env"]:  # Simplified to just current directory
            if os.path.exists(env_file):
                print(f"Loading .env file: {env_file}")
                load_dotenv(dotenv_path=env_file)
                break
    except ImportError:
        pass


# ============================================================================
# Load Password (same as permission_check.py)
# ============================================================================


def load_password(agent_id: str) -> str:
    """Load password from .env file using correct key name."""
    key = AGENT_ENV_PASSWORD_KEY.get(agent_id)
    if key is None:
        raise SystemExit(f"No .env PASSWORD key mapped for {agent_id}")

    value = os.environ.get(key)
    if not value:
        raise SystemExit(
            f"{key} is empty or not loaded. Ensure .env file exists and contains this key."
        )
    return value


# ============================================================================
# Connect (same as permission_check.py)
# ============================================================================


def connect(user: str, password: str):
    params = pika.ConnectionParameters(
        host=HOST,
        port=PORT,
        virtual_host=VHOST,
        credentials=pika.PlainCredentials(user, password),
        socket_timeout=5,
    )
    return pika.BlockingConnection(params)


# ============================================================================
# Run Check (same as permission_check.py)
# ============================================================================


def run_check(name, user, password, action):
    """Each check gets its own connection and channel."""
    try:
        conn = connect(user, password)
    except ProbableAuthenticationError:
        return {"check": name, "result": "FAIL", "detail": "authentication refused"}

    try:
        ch = conn.channel()
        ch.confirm_delivery()
        action(ch)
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
        if conn.is_open:
            conn.close()


# ============================================================================
# Main Verification Logic
# ============================================================================


def verify_user(agent_id):
    user = AGENT_BROKER_USERNAME.get(agent_id)
    if user is None:
        raise SystemExit(f"No broker username mapped for {agent_id}")
    password = load_password(agent_id)
    own_queue = f"agents.reply.@{agent_id}"

    # Authentication check
    try:
        probe = connect(user, password)
        probe.close()
        auth = {"check": "authenticate", "result": "allowed"}
    except ProbableAuthenticationError:
        auth = {
            "check": "authenticate",
            "result": "FAIL",
            "detail": "authentication refused",
        }

    # Permission checks (same as permission_check.py)
    results: list[dict[str, Any]] = [auth]

    # Publish to agents.direct
    try:
        run_check(
            "publish agents.direct",
            user,
            password,
            lambda ch: ch.basic_publish(
                exchange=EXCHANGE_DIRECT, routing_key="agents.permtest", body=b"{}"
            ),
        )
        results.append({"check": "publish agents.direct", "result": "allowed"})
    except ChannelClosedByBroker as exc:
        if exc.reply_code == 403:
            results.append({"check": "publish agents.direct", "result": "refused"})
        else:
            results.append(
                {
                    "check": "publish agents.direct",
                    "result": "error",
                    "detail": str(exc),
                }
            )

    # Publish to default exchange (should be refused)
    try:
        run_check(
            "publish default exchange to agents.atlas",
            user,
            password,
            lambda ch: ch.basic_publish(
                exchange="", routing_key="agents.atlas", body=b"{}"
            ),
        )
        results.append(
            {"check": "publish default exchange to agents.atlas", "result": "allowed"}
        )  # Should be refused
    except ChannelClosedByBroker as exc:
        if exc.reply_code == 403:
            results.append(
                {
                    "check": "publish default exchange to agents.atlas",
                    "result": "refused",
                }
            )
        else:
            results.append(
                {
                    "check": "publish default exchange to agents.atlas",
                    "result": "error",
                    "detail": str(exc),
                }
            )

    # Declare own reply queue (should be allowed)
    try:
        run_check(
            "declare own reply queue",
            user,
            password,
            lambda ch: ch.queue_declare(
                queue=own_queue, durable=True, arguments={"x-message-ttl": 15000}
            ),
        )
        results.append({"check": "declare own reply queue", "result": "allowed"})
    except ChannelClosedByBroker as exc:
        if exc.reply_code == 403:
            results.append({"check": "declare own reply queue", "result": "refused"})
        else:
            results.append(
                {
                    "check": "declare own reply queue",
                    "result": "error",
                    "detail": str(exc),
                }
            )

    # Consume own reply queue (should be allowed)
    try:
        run_check(
            "consume own reply queue",
            user,
            password,
            lambda ch: ch.basic_get(queue=own_queue, auto_ack=True),
        )
        results.append({"check": "consume own reply queue", "result": "allowed"})
    except ChannelClosedByBroker as exc:
        if exc.reply_code == 403:
            results.append({"check": "consume own reply queue", "result": "refused"})
        else:
            results.append(
                {
                    "check": "consume own reply queue",
                    "result": "error",
                    "detail": str(exc),
                }
            )

    # Consume agents.reply.@bob (should be refused)
    try:
        run_check(
            "consume agents.reply.@bob",
            user,
            password,
            lambda ch: ch.basic_get(queue="agents.reply.@bob", auto_ack=True),
        )
        results.append(
            {"check": "consume agents.reply.@bob", "result": "allowed"}
        )  # Should be refused
    except ChannelClosedByBroker as exc:
        if exc.reply_code == 403:
            results.append({"check": "consume agents.reply.@bob", "result": "refused"})
        else:
            results.append(
                {
                    "check": "consume agents.reply.@bob",
                    "result": "error",
                    "detail": str(exc),
                }
            )

    # Build expected vs actual
    expected = {
        "authenticate": "allowed",
        "publish agents.direct": "allowed",
        "publish default exchange to agents.atlas": "refused",
        "declare own reply queue": "allowed",
        "consume own reply queue": "allowed",
        "consume agents.reply.@bob": "refused",
    }

    for r in results:
        r["expected"] = expected[r["check"]]
        r["pass"] = r["result"] == r["expected"]

    return {
        "agent_id": agent_id,
        "vhost": VHOST,
        "checks": results,
        "all_pass": all(r["pass"] for r in results),
    }


# ============================================================================
# Main Entry Point
# ============================================================================


def main():
    # Load .env file first
    load_dotenv()

    users = list(AGENT_ENV_PASSWORD_KEY.keys())
    print(f"Verifying deployment for {len(users)} scoped users:\n")

    all_results = []
    for agent_id in users:
        result = verify_user(agent_id)
        all_results.append(result)

        if result["all_pass"]:
            print(f"[PASS] {agent_id}: All checks passed\n")
        else:
            print(f"[FAIL] {agent_id}: Some checks failed\n")

    # Summary
    total = len(users)
    passed = sum(1 for r in all_results if r["all_pass"])
    failed = total - passed

    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Total users verified: {total}")
    print(f"Users passing all checks: {passed}")
    print(f"Users with failures: {failed}")

    if failed > 0:
        for result in all_results:
            if not result["all_pass"]:
                agent_id = result["agent_id"]
                print(f"\n{agent_id} - Failed checks:")
                for check in result["checks"]:
                    status = "PASS" if check["pass"] else "FAIL"
                    expected = (
                        f"(expected: {check['expected']})" if not check["pass"] else ""
                    )
                    print(
                        f"  [{status}] {check['check']} - {check.get('detail', 'N/A')}{expected}"
                    )
        return 1

    print("\nAll scoped users verified successfully!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
