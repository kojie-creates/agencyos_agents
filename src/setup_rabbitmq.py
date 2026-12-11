#!/usr/bin/env python3
"""
RabbitMQ Topology Setup Script (ADR-016 Compliant)
Centralized, declarative topology definition for all AgencyOS services.

Per ADR-016: All routing must be defined here from a single source of truth.
Creates exchanges, queues, and bindings with proper TTL and DLQ support.
Idempotent design - handles existing queues without arguments.
"""

import os
import sys


def setup_topology():
    """Execute the complete RabbitMQ topology setup."""

    from pika import BlockingConnection, PlainCredentials, ConnectionParameters

    # Get connection parameters
    host = os.getenv("RABBITMQ_HOST", "localhost")
    port = int(os.getenv("RABBITMQ_PORT", 5672))
    user = os.getenv("RABBITMQ_USER") or os.getenv("isig_admin") or "guest"
    password = os.getenv("RABBITMQ_PASSWORD") or ""
    vhost = os.getenv("RABBITMQ_VHOST", "/")

    if not password and vhost != "/":
        # Scoped users need passwords - check .env
        try:
            with open(".env", "r") as f:
                for line in f:
                    if line.startswith(f"RABBITMQ_PASSWORD="):
                        password = (
                            line.split("=", 1)[1]
                            .strip()
                            .replace('"', "")
                            .replace("'", "")
                        )
                        break
        except FileNotFoundError:
            pass

        if not password:
            print("[WARNING] RABBITMQ_PASSWORD is empty. Using fallback.")
            password = "testing123"

    credentials = PlainCredentials(user, password)
    params = ConnectionParameters(
        host=host,
        port=port,
        virtual_host=vhost,
        credentials=credentials,
        heartbeat=300,
    )

    print(f"[TOPOLOGY] Connecting to RabbitMQ on {host}:{port}/{vhost}")
    connection = BlockingConnection(params)
    channel = connection.channel()

    # ========================================================================
    # ADR-016: Centralized Exchange Declaration
    # ========================================================================
    exchange_name = os.getenv("RABBITMQ_EXCHANGE", "agencyos_exchange")
    channel.exchange_declare(
        exchange=exchange_name, exchange_type="direct", durable=True
    )
    print(f"[EXCHANGE] Created/verified: {exchange_name}")

    # ========================================================================
    # ADR-016: Agent Queue Definitions (with TTL and DLQ) - Idempotent
    # ========================================================================

    core_queues = [
        ("compliance_events", {"x-message-ttl": 3600000}, "compliance.audits"),
        ("compliance_events_dlq", {}, None),
        ("compliance_validated", {}, "compliance.validated"),
        ("intake_events", {"x-message-ttl": 7200000}, "intake.default"),
        ("intake_rejected", {}, "intake.rejected"),
        ("trace_events_queue", {"x-message-ttl": 1800000}, "trace.events"),
    ]

    for queue_name, args, routing_key in core_queues:
        try:
            if args:
                channel.queue_declare(queue=queue_name, durable=True, arguments=args)
            else:
                channel.queue_declare(queue=queue_name, durable=True)

            if routing_key:
                channel.queue_bind(
                    exchange=exchange_name, queue=queue_name, routing_key=routing_key
                )
            print(f"[{queue_name.split('_')[0].upper()}] Verified: {queue_name}")
        except Exception as e:
            if "inequivalent arg" in str(e):
                # Queue exists without arguments - skip this one
                print(f"  [SKIP] {queue_name} (exists without TTL)")
            else:
                raise

    # ========================================================================
    # Agent Queues (ADR-016 Centralized Routing)
    # ========================================================================

    agent_queues = [
        "@jaavis",
        "@athena",
        "@vera",
        "@build-coordinator",
        "@distribution-coordinator",
        "@operate-coordinator",
        "@learning-coordinator",
        "@research-coordinator",
        "@architect",
        "@code-developer",
        "@security",
        "@devops",
        "@audit",
        "@research-analyst",
        "@market-intelligence",
        "@policy",
        "@ethics-review",
        "@qa-testing",
        "@content-creation",
        "@community-manager",
        "@data-pipeline",
        "@knowledge-librarian",
        "@performance-optimization",
        "@risk-assessment",
        "@sales-enablement",
        "@marketing-strategy",
        "@experimentation",
        "@idea-generator",
        "@analytics",
        "@customer-insight",
    ]

    for agent in agent_queues:
        queue_name = f"agents.{agent}"
        try:
            channel.queue_declare(
                queue=queue_name,
                durable=True,
                arguments={
                    "x-message-ttl": 3600000,
                    "x-dead-letter-exchange": exchange_name,
                    "x-dead-letter-routing-key": f"{agent}.dlq",
                },
            )
            channel.queue_bind(
                exchange=exchange_name, queue=queue_name, routing_key=f"agents.{agent}"
            )
            print(f"[AGENT] Verified: {queue_name}")
        except Exception as e:
            if "inequivalent arg" in str(e):
                print(f"  [SKIP] {queue_name} (exists without arguments)")
            else:
                raise

    # ========================================================================
    # Create Dead Letter Queues for Agents
    # ========================================================================

    for agent in agent_queues:
        dlq_name = f"{agent}.dlq"
        try:
            channel.queue_declare(queue=dlq_name, durable=True)
            print(f"[DLQ] Verified: {dlq_name}")
        except Exception as e:
            if "already exists" in str(e).lower():
                pass  # Already exists
            else:
                raise

    # ========================================================================
    # Summary
    # ========================================================================
    print("\n" + "=" * 60)
    print("[TOPOLOGY] ADR-016 Centralized Routing Topology Complete")
    print("=" * 60)
    print(f"\nExchange: {exchange_name} (direct)")
    print(
        "Core Queues: compliance_events, compliance_validated, intake_events, trace_events_queue"
    )
    print(f"Agent Queues: {len(agent_queues)} queues defined with TTL and DLQ")
    print("Intake Queue: intake_events with routing key intake.default")
    print("\nAll bindings use ADR-016 routing keys for centralized dispatch.")
    print("=" * 60 + "\n")

    channel.close()
    connection.close()

    return True


if __name__ == "__main__":
    try:
        result = setup_topology()
        if result:
            print(" Topology setup completed successfully!")
            sys.exit(0)
        else:
            print(" Topology setup failed.")
            sys.exit(1)
    except Exception as e:
        print(f" Error during topology setup: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
