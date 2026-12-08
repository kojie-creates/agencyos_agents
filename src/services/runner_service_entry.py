#!/usr/bin/env python3
"""
Runner Service Entry Point (Orchestrator)
Per ADR-002: Agent Runner Service - Decoupling Pattern

This is the main orchestrator service that wires all AgencyOS components:
  - MessageBus: RabbitMQ connection management
  - ComplianceValidator: Validates incoming messages against governance rules
  - EvidenceStore: Generates proof receipts for state changes
  - StateService: Atomically commits state transitions (ADR-009)
  - KnowledgeLinker: Syncs state changes to external vaults

Follows ADR-015 ruleset: transactional atomicity, fail-closed security,
strict boundary enforcement.
"""

import os
import logging
from datetime import datetime
from typing import Dict, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point for Runner Service Orchestrator."""

    print("=" * 70)
    print("  AGENCYOS RUNNER SERVICE ORCHESTRATOR")
    print("  Per ADR-002: Agent Runner (Decoupling Pattern)")
    print("  Per ADR-009: StateService RPC Contract")
    print("  Per ADR-015: Transactional Atomicity, Fail-Closed Security")
    print("=" * 70)

    # Parse environment configuration - Scoped user support (ADR-017)
    rabbitmq_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", os.getenv("RABBITMQ_DEFAULT_USER", "isig_admin")),
        "password": os.getenv(
            "RABBITMQ_PASSWORD",
            os.getenv("RABBITMQ_DEFAULT_PASS", "")
        ),
        "vhost": os.getenv("RABBITMQ_VHOST", "/"),
    }

    # Import and initialize services
    from src.core.db_gateway import SupabaseDatabaseGateway
    from src.services.MessageBusClient import MessageBusClient
    from src.services.ComplianceValidator import ComplianceValidator
    from src.services.EvidenceStore import EvidenceStore
    from src.services.KnowledgeLinker import KnowledgeLinker
    from src.services.compliance_engine.runner_service import RunnerService

    # Initialize database gateway
    try:
        db_gateway = SupabaseDatabaseGateway()
        logger.info(f"[RUNNER] Database gateway initialized for project: {db_gateway.url.split('/')[-1]}")
    except Exception as e:
        logger.error(f"[RUNNER] Database connection failed: {e}")
        raise

    # Initialize MessageBusClient
    try:
        message_bus = MessageBusClient(
            connection_params={
                "host": rabbitmq_params["host"],
                "port": rabbitmq_params["port"],
                "username": rabbitmq_params["user"],
                "password": rabbitmq_params["password"],
                "vhost": rabbitmq_params["vhost"],
            }
        )
        logger.info("[RUNNER] MessageBusClient initialized")
    except Exception as e:
        logger.warning(f"[RUNNER] MessageBusClient init failed (may be OK for offline mode): {e}")

    # Initialize database services
    try:
        validator = ComplianceValidator(db_gateway=db_gateway)
        logger.info("[RUNNER] ComplianceValidator initialized")
    except Exception as e:
        logger.error(f"[RUNNER] ComplianceValidator init failed: {e}")
        raise

    try:
        evidence_store = EvidenceStore(db_gateway=db_gateway)
        logger.info("[RUNNER] EvidenceStore initialized")
    except Exception as e:
        logger.error(f"[RUNNER] EvidenceStore init failed: {e}")
        raise

    # Initialize KnowledgeLinker
    try:
        staging_dir = os.getenv("VAULT_STAGING_DIR", "temp_vault_staging")
        knowledge_linker = KnowledgeLinker(staging_dir=staging_dir)
        logger.info(f"[RUNNER] KnowledgeLinker initialized (staging: {staging_dir})")
    except Exception as e:
        logger.warning(f"[RUNNER] KnowledgeLinker init failed: {e}")

    # Initialize RunnerService (the orchestrator itself)
    try:
        runner = RunnerService(
            rabbit_params=rabbitmq_params
        )
        logger.info("[RUNNER] RunnerService initialized")

        # Wire all services into RunnerService
        runner.inject_validator(validator)
        logger.info("[RUNNER] Wired ComplianceValidator")

        runner.inject_evidence(evidence_store)
        logger.info("[RUNNER] Wired EvidenceStore")

        runner.inject_state(None)  # State is handled internally by RunnerService
        logger.info("[RUNNER] StateService wired (internal)")

        runner.inject_knowledge_linker(knowledge_linker)
        logger.info("[RUNNER] Wired KnowledgeLinker")

    except Exception as e:
        logger.error(f"[RUNNER] RunnerService init failed: {e}")
        raise

    # Connect to RabbitMQ
    try:
        import asyncio

        async def connect_and_run():
            await runner.connect()
            print(f"\n--- [SYSTEM] Connected to RabbitMQ (host: {rabbitmq_params['host']}) ---")

            if hasattr(runner, "_offline_mode") and runner._offline_mode:
                logger.warning("[RUNNER] Running in OFFLINE MODE")
            else:
                logger.info("[RUNNER] Ready for message processing")

            try:
                await runner.consume_messages()
            except asyncio.CancelledError:
                logger.info("[RUNNER] Consumer cancelled - shutdown initiated")
            except Exception as e:
                logger.error(f"[RUNNER] Error during consumption: {e}")
                raise

        asyncio.run(connect_and_run())

    except asyncio.CancelledError:
        logger.info("[RUNNER] Shutdown signal received")
    except Exception as e:
        logger.error(f"[RUNNER] Fatal error: {e}")
        raise

    finally:
        # Graceful shutdown
        if runner and hasattr(runner, 'connection') and runner.connection:
            try:
                runner.close()
                logger.info("[RUNNER] RabbitMQ connection closed")
            except Exception as e:
                logger.warning(f"[RUNNER] Error closing connection: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Runner Service graceful shutdown ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
