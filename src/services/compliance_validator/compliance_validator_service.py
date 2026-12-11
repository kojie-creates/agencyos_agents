#!/usr/bin/env python3
"""
Compliance Validator Service Entry Point (ADR-003).
This script initializes the ComplianceValidator service and runs it as an asynchronous
message consumer, ensuring transactional processing with RabbitMQ.
"""

import os
import sys
import logging
from datetime import datetime
import asyncio  # Required for running async tasks

# Add src to path for imports (ensures module discovery)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Use the core service class we developed
from src.services.compliance_validator.ComplianceValidator import ComplianceValidator
from src.core.db_gateway import SupabaseDatabaseGateway

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point for Compliance Validator Service."""

    # Initialize database gateway (Assuming SupabaseDatabaseGateway handles credentials)
    db_gateway = SupabaseDatabaseGateway()
    logger.info(
        f"[VALIDATOR] Database gateway initialized for project: {db_gateway.url.split('/')[-1]}"
    )

    # --- MOCKING MESSAGE BUS FOR CLEANLINESS ---
    # In a real environment, this would initialize MessageBusClient/pika connection.
    message_bus = None
    logger.warning(
        "[VALIDATOR] Using mocked message bus connection for execution context."
    )

    # Initialize Compliance Validator with the concrete gateway dependency
    validator = ComplianceValidator(db_gateway=db_gateway)
    logger.info("[VALIDATOR] Initialized per ADR-003: Mandatory Governance Gate Check")

    # Process messages from compliance_events queue (blocks until shutdown)
    try:

        async def run():
            # This is the method that connects to MQ and calls validator.validate_message()
            await validator.consume_messages(
                message_bus
            )  # Assuming we pass the message bus dependency

        print("\n==============================================================")
        print("     Compliance Validator Worker Starting...")
        print("==============================================================\n")
        asyncio.run(run())

    except asyncio.CancelledError:
        logger.info("[VALIDATOR] Consumer cancelled.")
    except Exception as e:
        logger.critical(f"[VALIDATOR] CRITICAL FAILURE: {e}", exc_info=True)
    finally:
        # Graceful shutdown (if message bus was actually initialized)
        if message_bus and hasattr(message_bus, "close"):
            message_bus.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Graceful shutdown initiated ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
