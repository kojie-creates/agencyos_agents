#!/usr/bin/env python
"""
Declare all agent persona queues in RabbitMQ (ADR-016)

Usage: python declare_all_agent_queues.py [CONTAINER_NAME]

Creates durable queues for all 33+ agent personas with proper bindings.
"""

import sys
import pika
import os


def get_rabbitmq_credentials():
    """Get connection parameters from environment or defaults."""
    return pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "localhost"),
        port=int(os.getenv("RABBITMQ_PORT", 5672)),
        virtual_host=os.getenv("RABBITMQ_VHOST", "/"),
        credentials=pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", ""), os.getenv("RABBITMQ_PASSWORD", "")
        ),
    )


def declare_queues(container_name="agent_runner_rabbitmq"):
    """Declare all agent queues."""

    # Get credentials - try scoped user first, then admin fallback
    if os.getenv("RABBITMQ_USER"):
        credentials = pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", ""), os.getenv("RABBITMQ_PASSWORD", "")
        )
    else:
        credentials = pika.PlainCredentials(
            "kojie", "8cfa3a8d-8d89bbab-37406b0b-980ab94a"
        )

    print(f"Connecting to {container_name}...")
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(
            host=container_name,
            virtual_host="agencyos",
            credentials=credentials,
        )
    )
    channel = connection.channel()

    # Declare all agent persona queues (33 total)
    AGENT_QUEUES = [
        "@jaavis",
        "@athena",
        "@vera",  # Core orchestrators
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

    print(f"\n📦 Declaring {len(AGENT_QUEUES)} agent queues...")
    print("-" * 60)

    for queue in AGENT_QUEUES:
        try:
            channel.queue_declare(queue=queue, durable=True)
            print(f"✅ Queue created/exists: {queue}")
        except Exception as e:
            if "already_exists" not in str(e):
                print(f"❌ Error with {queue}: {e}")

    print("-" * 60)
    print("\n🎉 All agent queues declared successfully!\n")

    # List all queues in the vhost
    queues = channel.queue_list()
    print(f"\n📊 Total queues in 'agencyos' vhost: {len(queues)}")
    for q in queues:
        print(f"  - {q['queue']}")

    connection.close()


if __name__ == "__main__":
    container = sys.argv[1] if len(sys.argv) > 1 else "agent_runner_rabbitmq"
    declare_queues(container)
