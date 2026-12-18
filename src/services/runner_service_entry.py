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

# Add src/services to Python path for module imports (compliance_engine is in src/services/)
# Dockerfile copies everything to /agencyos_agents/src/services/, so we need:
sys.path.insert(0, '/agencyos_agents/src/services')
sys.path.insert(1, '/agencyos_agents/src')

import logging
from datetime import datetime, timezone
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

logger = logging.getLogger(__name__)

app = Flask(__name__)

# Initialize Prometheus metrics (auto-instruments request count and duration)
metrics = PrometheusMetrics(app, app_name="agencyos_runner_service")


@app.route('/health')
def health_check():
    """Health check endpoint for liveness and readiness probes."""
    return jsonify({
        "status": "healthy",
        "service": "runner_service",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/ready')
def ready_check():
    """Readiness check endpoint."""
    return jsonify({
        "status": "ready",
        "service": "runner_service",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/metrics')
def metrics_endpoint():
    """Basic metrics endpoint for Prometheus."""
    return jsonify({
        "service_name": "runner_service",
        "version": "4.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "health_status": 1,
        "uptime_seconds": int(datetime.now(timezone.utc).timestamp() * 1000)
    }), 200


def _generate_timestamp() -> str:
    """Generates ISO 8601 timestamp per user specification."""
    from datetime import datetime, timezone
    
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
        "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),  # Windows-compatible path without leading slash (ADR-018)
    }
    
    logger.info(f"[RUNNER] RabbitMQ params: host={rabbit_params['host']}, port={rabbit_params['port']}, vhost={rabbit_params['vhost']}")
    
    logger.info("[RUNNER] Initializing Runner Service...")
    logger.info(f"[RUNNER] RabbitMQ Host: {rabbit_params['host']}:{rabbit_params['port']}")
    logger.info(f"[RUNNER] VHost: {rabbit_params['vhost']}")
    logger.info(f"[RUNNER] User: {rabbit_params['user']}")
    
    # Import and create runner service using absolute import
    try:
        from compliance_engine.runner_service import RunnerService
        
        runner_service = RunnerService(rabbit_params=rabbit_params)
        
        # Start Flask health server in daemon thread (ADR-016 - HTTP endpoints on port 8080)
        import threading
        flask_thread = threading.Thread(
            target=app.run,
            kwargs={"host": "0.0.0.0", "port": 8080, "debug": False},
            daemon=True
        )
        flask_thread.start()
        logger.info("[RUNNER] Flask health server started on port 8080")
        
        # Start consuming messages from validated queue (blocking)
        try:
            runner_service.consume_messages()
        except KeyboardInterrupt:
            logger.info("[RUNNER] Shutdown signal received")
        finally:
            runner_service.shutdown()
    
    except ImportError as e:
        print(f"[ERROR] Failed to import RunnerService: {e}")
        print("[INFO] Please ensure compliance_engine.runner_service is available")
        sys.exit(1)


if __name__ == "__main__":
    main()
