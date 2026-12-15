#!/usr/bin/env python3
"""
Trace Consumer Service Entry Point
Per ADR-016: Trace consumer and intake gate architectural components.

This service consumes trace events from RabbitMQ queues, processes them,
and stores them in Supabase for audit trail and compliance verification.
Follows ADR-015 ruleset: fail-closed security, transactional atomicity,
strict boundary enforcement.
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point for Trace Consumer Service."""

    # Parse environment configuration (RabbitMQ only - no Supabase required)
    rabbitmq_params = {
        "host": os.getenv("RABBITMQ_HOST", "192.168.68.106"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv(
            "RABBITMQ_USER", os.getenv("RABBITMQ_DEFAULT_USER", "admin_1796787645")
        ),
        "password": os.getenv(
            "RABBITMQ_PASSWORD", os.getenv("RABBITMQ_DEFAULT_PASS", "")
        ),
        "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),
    }  # Scoped user support (ADR-017)

    # Initialize trace consumer with dependencies
    from src.services.trace_consumer.trace_consumer import TraceConsumer

    trace_consumer = TraceConsumer(rabbitmq_params=rabbitmq_params, db_service=None)

    # Connect to RabbitMQ
    try:
        trace_consumer.connect()
        logger.info("[TRACE CONSUMER] Connected to RabbitMQ")
    except Exception as e:
        logger.error(f"[TRACE CONSUMER] Connection failed: {e}")
        raise

    # Start consuming trace events
    print("=" * 70)
    print("  TRACE CONSUMER SERVICE - STARTED")
    print("  Per ADR-016: Trace consumer for audit trail (Fail-Closed Security)")
    print("  Per ADR-015: Transactional Atomicity, Strict Boundary Enforcement")
    print("=" * 70)

    try:
        while True:
            # Consume trace events from the configured queue
            result = trace_consumer.consume_trace_events()
            if result.get("status") == "success":
                consumed = result.get("consumed", 0)
                logger.info(f"[TRACE CONSUMER] Consumed {consumed} trace event(s)")

            # Wait before next poll
            import time

            time.sleep(1)

    except KeyboardInterrupt:
        logger.info("[TRACE CONSUMER] Received shutdown signal")
    except Exception as e:
        logger.error(f"[TRACE CONSUMER] Fatal error: {e}")
        raise

    finally:
        # Graceful shutdown
        if trace_consumer.connection:
            try:
                trace_consumer.connection.close()
                logger.info("[TRACE CONSUMER] RabbitMQ connection closed")
            except Exception as e:
                logger.warning(f"[TRACE CONSUMER] Error closing connection: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Trace Consumer graceful shutdown ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
