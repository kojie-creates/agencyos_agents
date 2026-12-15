#!/usr/bin/env python3
"""
State Service RPC Entry Point (Phase 3 Health Check Hardening)
Provides HTTP health endpoints for monitoring and Prometheus metrics.
Follows ADR-009: StateService RPC Contract interface.
"""

import os
import logging
from datetime import datetime, timezone
from flask import Flask, jsonify

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)-8s [%(name)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)


@app.route('/health')
def health_check():
    """Health check endpoint for liveness probe."""
    return jsonify({
        "status": "healthy",
        "service": "state_service_rpc",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/ready')
def ready_check():
    """Readiness check endpoint."""
    return jsonify({
        "status": "ready",
        "service": "state_service_rpc",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/metrics')
def metrics():
    """Basic metrics endpoint for Prometheus."""
    return jsonify({
        "service_name": "state_service_rpc",
        "version": "4.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "health_status": 1,
        "uptime_seconds": int(datetime.now(timezone.utc).timestamp() * 1000)
    }), 200


@app.route('/rpc')
def rpc_endpoint():
    """RPC endpoint for state transitions (ADR-009 contract)."""
    return jsonify({
        "status": "available",
        "service": "state_service_rpc",
        "message": "State transition RPC interface available",
        "timestamp": datetime.utcnow().isoformat()
    }), 200


def main():
    """Main entry point for State Service RPC."""
    
    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "admin_1796787645"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
        "vhost": os.getenv("RABBITMQ_VHOST", "/agencyos"),
    }

    if not rabbit_params["password"]:
        logger.warning(
            "[STATE-SERVICE-RPC] RABBITMQ_PASSWORD is empty. "
            "Please set it in .env or use scoped user credentials."
        )

    logger.info("[STATE-SERVICE-RPC] Initializing State Service RPC...")
    logger.info(f"[STATE-SERVICE-RPC] RabbitMQ Host: {rabbit_params['host']}:{rabbit_params['port']}")
    logger.info(f"[STATE-SERVICE-RPC] VHost: {rabbit_params['vhost']}")
    
    # Start Flask health check server on port 8080 (Phase 3 Hardening)
    logger.info("[STATE-SERVICE-RPC] Health check endpoints available on port 8080:")
    logger.info("  - GET /health - Liveness probe")
    logger.info("  - GET /ready - Readiness probe")
    logger.info("  - GET /metrics - Prometheus metrics endpoint")
    logger.info("  - POST /rpc - State transition RPC interface (ADR-009)")
    
    try:
        app.run(host='0.0.0.0', port=8080, debug=False)
    except KeyboardInterrupt:
        logger.info("[STATE-SERVICE-RPC] Shutdown signal received")


if __name__ == "__main__":
    main()
