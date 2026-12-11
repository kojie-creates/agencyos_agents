# innerlight_agencyos/main.py
"""
Entry point for the AgencyOS Compliance Engine System.
This module initializes all services and starts the Runner Service message processor.

Per ADR-002 (Agent Runner) and ADR-009 (StateService RPC Contract), this orchestrates:
  - MessageBus: RabbitMQ connection management
  - ComplianceValidator: Validates incoming messages against governance rules
  - EvidenceStore: Generates proof receipts for state changes
  - StateService: Atomically commits state transitions
  - KnowledgeLinker: Syncs state changes to external vaults

The Runner Service subscribes to the compliance_validated queue (fed by the validator service) and processes messages
through the full pipeline defined in ADR-009.
"""

import os
import logging
from datetime import datetime
import asyncio
import json
import pika
from typing import Optional

from src.core.db_gateway import SupabaseDatabaseGateway
from src.services.message_bus_client.MessageBusClient import MessageBusClient
from src.services.compliance_validator.ComplianceValidator import ComplianceValidator
from src.services.evidence_store.EvidenceStore import EvidenceStore
from src.services.knowledge_linker.KnowledgeLinker import KnowledgeLinker
from src.services.state_service.StateEntry import StateService

# Import our enhanced Runner Service from compliance_engine module
from src.services.compliance_engine.runner_service import RunnerService

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


class ServiceOrchestrator:
    """
    Orchestrates all AgencyOS services with proper dependency injection.
    Follows ADR-002 decoupling pattern and ADR-009 transactional contract.
    """

    def __init__(self):
        self.message_bus = None
        self.validator = None
        self.evidence_store = None
        self.state_service = None
        self.knowledge_linker = None
        self.runner = None

    def initialize_message_bus(self, host: Optional[str] = None, port: int = 5672):
        """Initialize RabbitMQ message bus client.

        Args:
            host: RabbitMQ host (overrides env var)
            port: RabbitMQ port
        """
        from pika.credentials import PlainCredentials

        # Force use passed host parameter, never fall back to localhost
        connection_host = host if host else os.getenv("RABBITMQ_HOST")

        # Use vhost from environment (default to / if not set)
        connection_vhost = os.getenv("RABBITMQ_VHOST", "/")

        config = {
            "host": connection_host,
            "port": port,
            "virtual_host": connection_vhost,
            "credentials": PlainCredentials(
                username=os.getenv("RABBITMQ_USER", "isig_admin"),  # Use admin user
                password=os.getenv(
                    "RABBITMQ_PASSWORD",
                    "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f",
                ),  # Empty if not provided
            ),
        }
        logger.info(
            f"[ORCHESTRATOR] Initializing MessageBusClient at {connection_host}:{port} (vhost: {connection_vhost})"
        )
        self.message_bus = MessageBusClient(connection_params=config)

    def initialize_validator(self, db_gateway):
        """Initialize ComplianceValidator with database gateway."""
        logger.info(
            "[ORCHESTRATOR] Initializing ComplianceValidator with DatabaseGateway"
        )
        self.validator = ComplianceValidator(db_gateway=db_gateway)

    def initialize_evidence_store(self, db_gateway):
        """Initialize EvidenceStore with database gateway."""
        logger.info("[ORCHESTRATOR] Initializing EvidenceStore with DatabaseGateway")
        self.evidence_store = EvidenceStore(db_gateway=db_gateway)

    def initialize_state_service(self, db_gateway):
        """Initialize StateService with database gateway (manages its own transaction boundaries)."""
        logger.info("[ORCHESTRATOR] Initializing StateService")
        self.state_service = StateService(db_gateway=db_gateway)
        if self.evidence_store:
            self.state_service.inject_evidence(self.evidence_store)

    def initialize_knowledge_linker(self):
        """Initialize KnowledgeLinker for state change notifications."""
        staging_dir = os.getenv("VAULT_STAGING_DIR", "temp_vault_staging")
        logger.info(
            f"[ORCHESTRATOR] Initializing KnowledgeLinker with staging dir: {staging_dir}"
        )
        self.knowledge_linker = KnowledgeLinker(staging_dir=staging_dir)

    def wire_runner_service(self, rabbit_params: dict):
        """Wire all services into RunnerService (ADR-002 implementation)."""

        # Create runner service instance
        runner = RunnerService(rabbit_params=rabbit_params)

        if self.validator:
            runner.inject_validator(self.validator)
            logger.info("[ORCHESTRATOR] Wired ComplianceValidator")

        if self.evidence_store:
            runner.inject_evidence(self.evidence_store)
            logger.info("[ORCHESTRATOR] Wired EvidenceStore")

        if self.state_service:
            runner.inject_state(self.state_service)
            logger.info("[ORCHESTRATOR] Wired StateService")

        if self.knowledge_linker:
            runner.inject_knowledge_linker(self.knowledge_linker)
            logger.info("[ORCHESTRATOR] Wired KnowledgeLinker")

        self.runner = runner
        logger.info("[ORCHESTRATOR] RunnerService fully wired with all dependencies")
        return runner

    async def start_runner(self):
        """Start the Runner Service message consumer."""
        if not self.runner:
            raise RuntimeError(
                "RunnerService not initialized. Call wire_runner_service() first."
            )

        logger.info("[ORCHESTRATOR] Starting Runner Service")

        # Connect to RabbitMQ (will fall back to offline mode if unavailable)
        await self.runner.connect()

        # Check connection status and log appropriately
        if hasattr(self.runner, "_offline_mode") and self.runner._offline_mode:
            logger.warning("[ORCHESTRATOR] Running in OFFLINE MODE")
        else:
            logger.info(
                "[ORCHESTRATOR] Connected to RabbitMQ - ready for message processing"
            )

        # Start consuming messages (blocks until shutdown)
        try:
            await self.runner.consume_messages()
        except asyncio.CancelledError:
            logger.info("[ORCHESTRATOR] Runner consumer cancelled")
        except Exception as e:
            logger.error(f"[ORCHESTRATOR] Runner error: {e}")

    async def shutdown(self):
        """Graceful shutdown of all services."""
        logger.info("[ORCHESTRATOR] Initiating graceful shutdown")

        if self.runner:
            await self.runner.shutdown()

        if hasattr(self, "message_bus") and self.message_bus:
            if hasattr(self.message_bus, "connection") and self.message_bus.connection:
                try:
                    self.message_bus.connection.close()
                except Exception as e:
                    logger.warning(
                        f"[ORCHESTRATOR] Error closing message bus connection: {e}"
                    )

        logger.info("[ORCHESTRATOR] Shutdown complete")


async def main():
    """Main entry point for AgencyOS Compliance Engine."""
    print("=" * 70)
    print("  AGENCYOS COMPLIANCE ENGINE SYSTEM - BOOTSTRAP")
    print("  Per ADR-002: Agent Runner Service (Decoupling Pattern)")
    print("  Per ADR-009: StateService RPC Contract")
    print("=" * 70)

    try:
        # Create orchestrator
        orchestrator = ServiceOrchestrator()

        # Initialize all services
        # Use .env configuration (localhost for dev mode)
        rabbitmq_host = os.getenv("RABBITMQ_HOST")

        if not rabbitmq_host:
            logger.warning("[SYSTEM] RABBITMQ_HOST not set - defaulting to localhost")
            rabbitmq_host = "localhost"

        orchestrator.initialize_message_bus(
            host=rabbitmq_host,
            port=int(os.getenv("RABBITMQ_PORT", 5672)),
        )

        # Initialize database gateway
        db_gateway = SupabaseDatabaseGateway()
        logger.info(f"[ORCHESTRATOR] Database gateway initialized")

        print(
            f"\n--- [SYSTEM] Initializing RabbitMQ connection (host: {rabbitmq_host}) ---"
        )

        # Wire in database services
        orchestrator.initialize_validator(db_gateway)
        orchestrator.initialize_evidence_store(db_gateway)

        # Initialize StateService with database gateway
        # Note: StateService manages its own transaction boundaries via runner_service
        orchestrator.initialize_state_service(db_gateway)

        print("\n--- [SYSTEM] Initializing KnowledgeLinker ---")
        orchestrator.initialize_knowledge_linker()

        print("\n--- [SYSTEM] Starting Runner Service ---")

        # Wire all services into RunnerService before starting
        rabbit_params = {
            "host": os.getenv("RABBITMQ_HOST", "localhost"),
            "port": int(os.getenv("RABBITMQ_PORT", 5672)),
            "user": os.getenv("RABBITMQ_USER", "isig_admin"),
            "password": os.getenv(
                "RABBITMQ_PASSWORD", "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f"
            ),
            "vhost": os.getenv("RABBITMQ_VHOST", "/"),
        }

        orchestrator.wire_runner_service(rabbit_params)

        # Start runner with graceful error handling for offline mode
        try:
            await orchestrator.start_runner()

        except Exception as e:
            logger.warning(
                f"[CRITICAL] Runner service failed to start: {e}"
                "\nSystem continuing in offline/degraded mode..."
            )
            # Continue execution in offline mode - core functionality still available

    except Exception as e:
        logger.error(f"[CRITICAL] System shutdown: {e}")
        raise
    finally:
        await orchestrator.shutdown()


if __name__ == "__main__":
    import asyncio

    print(
        f"\n[INFO] Report file: PROJECT_PHASE_STATUS_AND_CONNECTIVITY_REPORT_2026-11-30.md"
    )
    print(f"[INFO] Timestamp: {datetime.utcnow().isoformat()}Z (UTC)")

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Graceful shutdown initiated ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
        raise
    finally:
        print("\n[SYSTEM SHUTDOWN COMPLETE]")

# ================================================== #
# End of main.py - AgencyOS Compliance Engine Orchestrator
# ================================================== #
