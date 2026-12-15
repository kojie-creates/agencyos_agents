#!/usr/bin/env python3
"""
Evidence Store Service Entry Point (standalone)
Per ADR-004: Evidence Store Interface
"""

import os
import logging
from datetime import datetime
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
        f"[EVIDENCE STORE] Database gateway initialized for project: {db_gateway.url.split('/')[-1]}"
    )

    # Initialize store
    evidence_store = EvidenceStore(db_gateway=db_gateway)
    logger.info("[EVIDENCE STORE] Service ready - awaiting evidence requests")

    # Keep service running (in real deployment, this would listen for messages)
    while True:
        try:
            # Simulate listening - in production would connect to message bus
            import time

            time.sleep(1)
        except KeyboardInterrupt:
            logger.info("[EVIDENCE STORE] Shutting down gracefully")
            break


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
