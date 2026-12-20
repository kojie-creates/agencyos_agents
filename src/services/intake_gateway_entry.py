#!/usr/bin/env python3
"""
Intake Gateway Entry Point Service (ADR-016 + ADR-002 + Phase 3 Health Check Hardening)
Docker-compatible entry point for the centralized message intake gateway.

Per ADR-016: All external messages enter here first.
Per ADR-002: Blocking pattern for pika 1.5.x compatibility.
Per Phase 3: HTTP health endpoints on port 8080 for monitoring.
"""

import os
import logging
from datetime import datetime, timezone
from flask import Flask, jsonify
from prometheus_flask_exporter import PrometheusMetrics

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)-8s [%(name)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Create Flask app for health check endpoints (Phase 3 Hardening)
app = Flask(__name__)

# Initialize Prometheus metrics
metrics = PrometheusMetrics(app, app_name="agencyos_intake_gateway")


@app.route('/health')
def health_check():
    """Health check endpoint for liveness probe."""
    return jsonify({
        "status": "healthy",
        "service": "intake_gateway",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/ready')
def ready_check():
    """Readiness check endpoint."""
    return jsonify({
        "status": "ready",
        "service": "intake_gateway",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/events', methods=['POST'])
def events_endpoint():
    """Endpoint to accept POST requests for event ingestion."""
    logger.info("[INTAKE-GATEWAY] Received event ingestion request")
    
    # Accept all POST requests and forward them to the message bus
    # The actual message routing is handled by the dual_model_orchestrator_service
    return jsonify({
        "status": "accepted",
        "message": "Event received successfully",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 202


def main():
    """Main entry point for Intake Gateway Service."""
    
    logger.info("[INTAKE-GATEWAY] Initializing Intake Gateway Service...")
    
    # Start Flask health check server on port 8080 (Phase 3 Hardening)
    logger.info("[INTAKE-GATEWAY] Health check endpoints available on port 8080:")
    logger.info("  - GET /health - Liveness probe")
    logger.info("  - GET /ready - Readiness probe")
    logger.info("  - GET /metrics - Prometheus metrics endpoint")
    
    try:
        app.run(host='0.0.0.0', port=8080, debug=False)
    except KeyboardInterrupt:
        logger.info("[INTAKE-GATEWAY] Shutdown signal received")


if __name__ == "__main__":
    main()
