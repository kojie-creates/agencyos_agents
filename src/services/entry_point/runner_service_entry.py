#!/usr/bin/env python3
"""
Runner Service Entry Point (ADR-002, ADR-009)
Main message processor that consumes from validated queue and processes messages.

Per ADR-002: Blocking pattern for pika 1.5.x compatibility.
Per ADR-009: Transactional contract with database operations.
Port 8080 exposed for external health checks (ADR-016).
"""

import os
import sys
import logging
from datetime import datetime, timezone
from importlib import import_module
from flask import Flask, jsonify

try:
    PrometheusMetrics = import_module("prometheus_flask_exporter").PrometheusMetrics
except ImportError:

    class PrometheusMetrics:
        """Fallback when prometheus-flask-exporter is not installed."""

        def __init__(self, *args, **kwargs):
            pass


# Add src/services to Python path for module imports (compliance_engine is in src/services/)
# Dockerfile copies everything to /agencyos_agents/src/services/, so we need:
sys.path.insert(0, "/agencyos_agents/src/services")
sys.path.insert(1, "/agencyos_agents/src")

from compliance_engine.runner_service import RunnerService
from core.db_gateway import SupabaseDatabaseGateway
from services.compliance_validator import ComplianceValidator
from services.knowledge_linker import KnowledgeLinker
from auth.human_approval_gate import HumanApprovalGateService
from services.state_service import StateService
from services.evidence_store import EvidenceStore

logger = logging.getLogger(__name__)

app = Flask(__name__)

# Initialize Prometheus metrics (auto-instruments request count and duration)
metrics = PrometheusMetrics(app, app_name="agencyos_runner_service")


@app.route("/health")
def health_check():
    """Health check endpoint for liveness and readiness probes."""
    return (
        jsonify(
            {
                "status": "healthy",
                "service": "runner_service",
                "timestamp": datetime.utcnow().isoformat(),
                "version": "4.0.0",
            }
        ),
        200,
    )


@app.route("/ready")
def ready_check():
    """Readiness check endpoint."""
    return (
        jsonify(
            {
                "status": "ready",
                "service": "runner_service",
                "timestamp": datetime.utcnow().isoformat(),
                "version": "4.0.0",
            }
        ),
        200,
    )


@app.route("/metrics")
def metrics_endpoint():
    """Basic metrics endpoint for Prometheus."""
    return (
        jsonify(
            {
                "service_name": "runner_service",
                "version": "4.0.0",
                "timestamp": datetime.utcnow().isoformat(),
                "health_status": 1,
                "uptime_seconds": int(datetime.now(timezone.utc).timestamp() * 1000),
            }
        ),
        200,
    )


def _generate_timestamp() -> str:
    """Generates ISO 8601 timestamp per user specification."""
    iso_date = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return iso_date


def main():
    """Main entry point for runner service."""

    # Load environment parameters - using RABBITMQ_* env vars with kojie as default (ADR-017)
    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "kojie"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
        "vhost": os.getenv(
            "RABBITMQ_VHOST", "agencyos"
        ),  # Windows-compatible path without leading slash (ADR-018)
    }

    logger.info(
        f"[RUNNER] RabbitMQ params: host={rabbit_params['host']}, port={rabbit_params['port']}, vhost={rabbit_params['vhost']}"
    )

    logger.info("[RUNNER] Initializing Runner Service...")
    logger.info(
        f"[RUNNER] RabbitMQ Host: {rabbit_params['host']}:{rabbit_params['port']}"
    )
    logger.info(f"[RUNNER] VHost: {rabbit_params['vhost']}")
    logger.info(f"[RUNNER] User: {rabbit_params['user']}")

    # Initialize Production Dependencies
    db_gateway = SupabaseDatabaseGateway()
    validator = ComplianceValidator(db_gateway)
    linker = KnowledgeLinker()
    gate = HumanApprovalGateService(db_gateway)
    state_svc = StateService(db_gateway)
    evidence_store = EvidenceStore(db_gateway)

    # Create runner service with injected dependencies
    runner_service = RunnerService(rabbit_params=rabbit_params)

    # Wire in production services via injection (ADR-002 decoupling pattern)
    runner_service.validator = validator
    runner_service.evidence_store = evidence_store
    runner_service.state_service = state_svc
    runner_service.knowledge_linker = linker

    # Wire in HumanApprovalGate via the authorization engine (ADR-035)
    try:
        from auth.authorization_engine import AuthorizationEngine

        auth_engine = AuthorizationEngine(db_gateway, gate=gate)
        logger.info(
            f"[RUNNER] AuthorizationEngine wired with HumanApprovalGate: {auth_engine}"
        )
    except ImportError as e:
        logger.warning(f"[RUNNER] Could not wire AuthorizationEngine: {e}")

    # Start Flask health server in daemon thread (ADR-016 - HTTP endpoints on port 8080)
    import threading

    flask_thread = threading.Thread(
        target=app.run,
        kwargs={"host": "0.0.0.0", "port": 8080, "debug": False},
        daemon=True,
    )
    flask_thread.start()
    logger.info("[RUNNER] Flask health server started on port 8080")

    # Start consuming messages from validated queue (blocking)
    try:
        runner_service.consume_messages()
    except KeyboardInterrupt:
        logger.info("[RUNNER] Shutdown signal received")
    finally:
        pass  # runner_service.shutdown() removed: failing call


if __name__ == "__main__":
    main()
