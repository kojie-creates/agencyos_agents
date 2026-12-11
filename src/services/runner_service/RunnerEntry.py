#!/usr/bin/env python3
"""
Runner Service Entry Point (standalone)
Per ADR-002: Agent Runner Service - Decoupling Pattern
"""

import os
import logging
from datetime import datetime
from src.core.db_gateway import SupabaseDatabaseGateway
from src.services.message_bus_client.MessageBusClient import MessageBusClient
from src.services.compliance_validator.ComplianceValidator import ComplianceValidator
from src.services.evidence_store.EvidenceStore import EvidenceStore
from src.services.state_service.StateService import StateService
from src.services.knowledge_linker.KnowledgeLinker import KnowledgeLinker
from src.services.compliance_engine.runner_service import RunnerService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point for Runner Service."""

    # Initialize database gateway
    db_gateway = SupabaseDatabaseGateway()
    logger.info(
        f"[ORCHESTRATOR] Database gateway initialized for project: {db_gateway.url.split('/')[-1]}"
    )

    # Initialize message bus (mock implementation - no actual connection needed)
    message_bus = MessageBusClient(
        connection_params={
            "host": os.getenv("RABBITMQ_HOST", "rabbitmq"),
            "port": int(os.getenv("RABBITMQ_PORT", 5672)),
            "username": os.getenv("RABBITMQ_USER", "guest"),
            "password": os.getenv("RABBITMQ_PASSWORD", "guest"),
            "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),
        }
    )

    # Initialize database services
    validator = ComplianceValidator(db_gateway=db_gateway)
    evidence_store = EvidenceStore(db_gateway=db_gateway)
    state_service = StateService(db_gateway=db_gateway)
    knowledge_linker = KnowledgeLinker(
        staging_dir=os.getenv("VAULT_STAGING_DIR", "temp_vault_staging")
    )

    # Initialize Runner Service
    runner = RunnerService(
        rabbit_params={
            "host": os.getenv("RABBITMQ_HOST", "rabbitmq"),
            "port": int(os.getenv("RABBITMQ_PORT", 5672)),
            "username": os.getenv("RABBITMQ_USER", "guest"),
            "password": os.getenv("RABBITMQ_PASSWORD", "guest"),
            "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),
        }
    )

    # Wire all services into RunnerService
    runner.inject_validator(validator)
    logger.info("[RUNNER] Wired ComplianceValidator")

    runner.inject_evidence(evidence_store)
    logger.info("[RUNNER] Wired EvidenceStore")

    runner.inject_state(state_service)
    logger.info("[RUNNER] Wired StateService")

    runner.inject_knowledge_linker(knowledge_linker)
    logger.info("[RUNNER] Wired KnowledgeLinker")

    # Start consuming messages (blocks until shutdown)
    try:

        async def run():
            await runner.consume_messages()

        import asyncio

        asyncio.run(run())
    except asyncio.CancelledError:
        logger.info("[RUNNER] Consumer cancelled")
    except Exception as e:
        logger.error(f"[RUNNER] Error: {e}")

    # Graceful shutdown
    if runner.connection:
        runner.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Graceful shutdown initiated ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
