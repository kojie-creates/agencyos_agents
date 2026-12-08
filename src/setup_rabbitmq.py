#!/usr/bin/env python
"""
RabbitMQ Topology Setup Script for AgencyOS Compliance Engine.

Per ADR-016: Centralizes and enforces the mapping between message types
and their physical transport configuration via a declarative setup pattern.

This script can be run multiple times safely (idempotent).
Usage: python src/setup_rabbitmq.py
"""

import pika
from pika.exceptions import AMQPChannelError, AMQPConnectionError
import os
import logging
from typing import Optional, Dict, Any

# Configure logging for clear progress messages
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def get_scoped_credentials() -> Optional[pika.PlainCredentials]:
    """
    Get credentials using scoped user pattern (ADR-017).
    Tries scoped user from environment first, falls back to isig_admin.

    Returns:
        pika.PlainCredentials if successful, None if no valid credentials found.

    Raises:
        RuntimeError if both scoped and fallback fail.
    """
    # Try scoped user first (ADR-017 pattern)
    scoped_user = os.getenv("RABBITMQ_USER")
    scoped_password = os.getenv("RABBITMQ_PASSWORD")

    if scoped_user and scoped_password:
        logger.info("[CREDENTIALS] Using scoped user credentials")
        return pika.PlainCredentials(scoped_user, scoped_password)

    # Fallback to legacy isig_admin (ADR-017 migration pattern)
    fallback_user = os.getenv("RABBITMQ_DEFAULT_USER", "isig_admin")
    fallback_password = os.getenv(
        "RABBITMQ_DEFAULT_PASS",
        os.getenv("RABBITMQ_PASSWORD"),  # Also check RABBITMQ_PASSWORD for fallback
    )

    if fallback_user and fallback_password:
        logger.info("[CREDENTIALS] Using isig_admin fallback credentials")
        return pika.PlainCredentials(fallback_user, fallback_password)

    logger.error("[CREDENTIALS] No valid credentials found - scoped or fallback")
    raise RuntimeError(
        "No RabbitMQ credentials configured. Set RABBITMQ_USER/RABBITMQ_PASSWORD "
        "(scoped) or RABBITMQ_DEFAULT_USER/RABBITMQ_DEFAULT_PASS (fallback)."
    )


def connect_to_rabbitmq(
    host: str = "localhost", port: int = 5672, vhost: str = "/"
) -> pika.BlockingConnection:
    """
    Establish a connection to RabbitMQ using scoped or fallback credentials.

    Args:
        host: RabbitMQ host (overrides RABBITMQ_HOST env var)
        port: RabbitMQ port (defaults to 5672)
        vhost: Virtual host name (defaults to "/")

    Returns:
        Active pika.BlockingConnection to RabbitMQ

    Raises:
        AMQPConnectionError: If connection fails
    """
    # Get credentials using scoped pattern with isig_admin fallback
    credentials = get_scoped_credentials()

    config = {
        "host": host,
        "port": port,
        "virtual_host": vhost,
        "credentials": credentials,
    }

    print(f" config established : {config}")

    logger.info(
        f"[CONNECTION] Connecting to RabbitMQ at {host}:{port} (vhost: {vhost})"
    )

    try:
        connection = pika.BlockingConnection(pika.ConnectionParameters(**config))
        channel = connection.channel()

        # Declare default exchange on the channel (best practice)
        channel.exchange_declare(
            exchange="agents.direct",
            exchange_type="direct",
            durable=True,
        )
        logger.info("[CONNECTION] Successfully connected to RabbitMQ")

        return connection

    except AMQPConnectionError as e:
        logger.error(f"[CONNECTION] Failed to connect to RabbitMQ: {e}")
        raise


def declare_exchange(channel) -> None:
    """
    Declare the central exchange for AgencyOS.

    Per ADR-016: Exchange is typed as 'direct' with durable=True
    for persistence across broker restarts.

    Args:
        channel: Active RabbitMQ channel
    """
    logger.info("--- [RabbitMQ Setup] Declaring Central Exchange ---")

    EXCHANGE_NAME = "agencyos_exchange"
    exchange_type = "direct"  # Per ADR-016 specification

    try:
        # Check if exchange already exists (idempotent check)
        channel.queue_declare(
            queue=f"{EXCHANGE_NAME}_test",
            durable=False,
            auto_delete=True,
        )  # Trigger server response to know we're connected

        channel.exchange_declare(
            exchange=EXCHANGE_NAME,
            exchange_type=exchange_type,
            durable=True,
        )

        logger.info(
            f"[EXCHANGE] Declared '{EXCHANGE_NAME}' (type: {exchange_type}, durable: True)"
        )

    except AMQPChannelError:
        # Exchange or queue already exists with sufficient permissions
        logger.info(
            f"[EXCHANGE] Exchange '{EXCHANGE_NAME}' already exists - skipping declaration"
        )

    finally:
        channel.queue_delete(queue=f"{EXCHANGE_NAME}_test", if_unused=True)


def declare_queues(channel) -> Dict[str, Any]:
    """
    Declare all required queues with proper durability settings.

    Per ADR-016: Queues are durable to survive broker restarts.
    DLQ (traces_dlq) is used for dead-letter handling of expired messages.

    Args:
        channel: Active RabbitMQ channel

    Returns:
        Dictionary mapping queue names to their metadata
    """
    logger.info("--- [RabbitMQ Setup] Declaring Core Queues ---")

    # Queue declarations per ADR-016 and Agent Bus Interface DRAFT
    QUEUE_CONFIGS = {
        "intake_events": {
            "description": "Raw intake events from external sources",
            "durable": True,
        },
        "compliance_events": {
            "description": "Compliance audit results queue",
            "durable": True,
        },
        "agents_direct_queue": {
            "description": "Direct messages to agents/atlas",
            "durable": True,
        },
        "agents_atlas_ttl_queue": {
            "description": "Atlas agent queue with TTL for expiration handling",
            "durable": True,
        },
        "traces_dlq": {
            "description": "Dead-letter queue for expired/traced messages",
            "durable": True,
        },
    }

    queues_declared: Dict[str, Any] = {}

    for queue_name, config in QUEUE_CONFIGS.items():
        try:
            # Use queue_declare to create if doesn't exist (idempotent)
            channel.queue_declare(
                queue=queue_name,
                durable=config["durable"],
            )
            logger.info(
                f"[QUEUE] Declared queue: '{queue_name}' ({config['description']})"
            )
            queues_declared[queue_name] = {
                "status": "declared",
                "durable": config["durable"],
                "auto_delete": False,
            }

        except AMQPChannelError:
            logger.warning(
                f"[QUEUE] Queue '{queue_name}' already exists - skipping declaration"
            )
            queues_declared[queue_name] = {
                "status": "exists",
                "durable": config["durable"],
                "auto_delete": False,
            }

    return queues_declared


def bind_queues_to_exchange(channel) -> Dict[str, Any]:
    """
    Bind each queue to the central exchange with appropriate routing keys.

    Per ADR-016: Binding keys determine message routing from exchange to queue.

    Args:
        channel: Active RabbitMQ channel

    Returns:
        Dictionary mapping queue names to their binding configuration
    """
    logger.info("--- [RabbitMQ Setup] Declaring Bindings ---")

    EXCHANGE_NAME = "agencyos_exchange"

    # Binding configuration per ADR-016 and Agent Bus Interface DRAFT
    BINDING_CONFIGS = {
        "intake_events": {
            "routing_key": "intake.raw_input",
            "description": "Routes raw input events to intake processing",
        },
        "compliance_events": {
            "routing_key": "compliance.audits",
            "description": "Routes compliance audit messages",
        },
        "agents_direct_queue": {
            "routing_key": "agents.direct",
            "description": "Direct routing for agent messages",
        },
        "agents_atlas_ttl_queue": {
            "routing_key": "agents.atlas",
            "description": "Routes atlas agent messages (with TTL)",
        },
    }

    bindings: Dict[str, Any] = {}

    for queue_name, bind_config in BINDING_CONFIGS.items():
        try:
            channel.queue_bind(
                exchange=EXCHANGE_NAME,
                queue=queue_name,
                routing_key=bind_config["routing_key"],
            )
            logger.info(
                f"[BIND] Bound {queue_name} -> '{EXCHANGE_NAME}' with key '{bind_config['routing_key']}' "
                f"({bind_config['description']})"
            )
            bindings[queue_name] = {
                "status": "bound",
                "exchange": EXCHANGE_NAME,
                "routing_key": bind_config["routing_key"],
            }

        except AMQPChannelError:
            logger.warning(
                f"[BIND] Binding for '{queue_name}' already exists - skipping"
            )
            bindings[queue_name] = {
                "status": "exists",
                "exchange": EXCHANGE_NAME,
                "routing_key": bind_config["routing_key"],
            }

    return bindings


def setup_topology_idempotently(connection: pika.BlockingConnection) -> Dict[str, Any]:
    """
    Perform full topology setup in an idempotent manner.

    Can be run multiple times safely - existing resources are preserved.
    Progress messages indicate what's being configured vs already present.

    Args:
        connection: Active RabbitMQ connection with channel

    Returns:
        Dictionary containing setup status for all components
    """
    logger.info("\n" + "=" * 70)
    logger.info("[SETUP] Starting RabbitMQ Topology Setup (Idempotent Mode)")
    logger.info("=" * 70 + "\n")

    channel = connection.channel()

    # Step 1: Declare the central exchange
    declare_exchange(channel)

    # Step 2: Declare all queues
    queues_declared = declare_queues(channel)

    # Step 3: Bind queues to exchange
    bindings = bind_queues_to_exchange(channel)

    # Summary report
    logger.info("\n" + "=" * 70)
    logger.info("[SETUP] Topology Setup Summary")
    logger.info("=" * 70)
    logger.info(
        f"[EXCHANGE] {len([q for q in queues_declared if queues_declared[q]['status'] == 'declared'])} new, {len([q for q in queues_declared if queues_declared[q]['status'] == 'exists'])} existing"
    )

    # Count newly bound queues
    newly_bound = len([q for q in bindings if bindings[q]["status"] == "bound"])
    binding_exists = len([q for q in bindings if bindings[q]["status"] == "exists"])
    logger.info(f"[BINDINGS] {newly_bound} new, {binding_exists} existing")

    logger.info("=" * 70)
    logger.info("[SETUP] Topology setup complete - system ready\n")

    return {
        "exchange": "agencyos_exchange",
        "queues_declared": queues_declared,
        "bindings": bindings,
        "status": "success",
    }


def shutdown_connection(connection: pika.BlockingConnection) -> None:
    """Gracefully close the RabbitMQ connection."""
    if connection.is_open:
        try:
            connection.close()
            logger.info("[CONNECTION] RabbitMQ connection closed gracefully")
        except Exception as e:
            logger.warning(f"[CONNECTION] Error closing connection: {e}")


def main():
    """Main entry point for the topology setup script."""
    # Get configuration from environment variables
    # When running in Docker container, use localhost for Docker networking

    # hardcoded.
    RABBITMQ_HOST = "localhost"
    RABBITMQ_PORT = 5672
    RABBITMQ_VHOST = "/"

    logger.info("--- [SYSTEM] RabbitMQ Topology Setup Script ---")

    print(f"rabbitmq_host: {RABBITMQ_HOST}")
    print(f"rabbitmq_vhost: {RABBITMQ_VHOST}")
    print(f"rabbitmq_port: {RABBITMQ_PORT}")

    logger.info(
        f"Host: {RABBITMQ_HOST}, Port: {RABBITMQ_PORT}, VHost: {RABBITMQ_VHOST}"
    )

    try:
        # Connect to RabbitMQ using scoped credentials (with isig_admin fallback)
        connection = connect_to_rabbitmq(
            host=RABBITMQ_HOST,
            port=RABBITMQ_PORT,
            vhost=RABBITMQ_VHOST,
        )

        # Perform idempotent topology setup
        result = setup_topology_idempotently(connection)

        # Gracefully close connection
        shutdown_connection(connection)

        logger.info(
            "\n✅ RabbitMQ topology setup complete - system ready for message processing"
        )

        return result

    except AMQPConnectionError as e:
        logger.error(
            "\n❌ CRITICAL ERROR: Could not connect to RabbitMQ for topology setup."
        )
        logger.error("Please ensure the RabbitMQ service is running and accessible.")
        logger.error(f"Details: {e}")
        raise

    except Exception as e:
        logger.error(f"\n❌ Unexpected error during topology setup: {e}")
        raise


if __name__ == "__main__":
    main()
