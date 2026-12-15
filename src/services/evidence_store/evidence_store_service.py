#!/usr/bin/env python3
"""
Evidence Store Service Entry Point
Per ADR-004: Generate Proof Receipts for State Changes (Immutable Evidence)
"""

import os
import sys
import logging
from datetime import datetime

# Add src to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.core.db_gateway import SupabaseDatabaseGateway
from src.services.evidence_store.EvidenceStore import EvidenceStore

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point for Evidence Store Service."""

    # Initialize database gateway
    db_gateway = SupabaseDatabaseGateway()
    logger.info(
        f"[EVIDENCE] Database gateway initialized for project: {db_gateway.url.split('/')[-1]}"
    )

    # Initialize Evidence Store
    evidence_store = EvidenceStore(db_gateway=db_gateway)
    logger.info("[EVIDENCE] Initialized per ADR-004: Immutable Proof Receipts")

    # Process messages and generate proof receipts (blocks until shutdown)
    try:

        async def run():
            await getattr(evidence_store, "consume_messages")()

        import asyncio

        asyncio.run(run())
    except asyncio.CancelledError:
        logger.info("[EVIDENCE] Consumer cancelled")
    except Exception as e:
        logger.error(f"[EVIDENCE] Error: {e}")

    # Graceful shutdown
    pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Graceful shutdown initiated ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
