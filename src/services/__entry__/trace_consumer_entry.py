#!/usr/bin/env python3
"""
Trace Consumer Entry Point (Phase 3 Health Check Hardening)
Provides HTTP health endpoints for monitoring and Prometheus metrics.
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
        "service": "trace_consumer",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/ready')
def ready_check():
    """Readiness check endpoint."""
    return jsonify({
        "status": "ready",
        "service": "trace_consumer",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "4.0.0"
    }), 200


@app.route('/metrics')
def metrics():
    """Basic metrics endpoint for Prometheus."""
    return jsonify({
        "service_name": "trace_consumer",
        "version": "4.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "health_status": 1,
        "uptime_seconds": int(datetime.now(timezone.utc).timestamp() * 1000)
    }), 200


def main():
    """Main entry point for Trace Consumer Service."""
    
    # Debug logging
    import sys
    print(f"[DEBUG] Python version: {sys.version}", file=sys.stderr)
    print(f"[DEBUG] Current working directory: {os.getcwd()}", file=sys.stderr)
    print(f"[DEBUG] PYTHONPATH: {os.environ.get('PYTHONPATH', 'not set')}", file=sys.stderr)
    # Parse environment configuration (RabbitMQ + Supabase for database)
    rabbitmq_params = {
        "host": os.getenv("RABBITMQ_HOST"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv(
            "RABBITMQ_USER", os.getenv("RABBITMQ_DEFAULT_USER", "")
        ),
        "password": os.getenv(
            "RABBITMQ_PASSWORD", os.getenv("RABBITMQ_DEFAULT_PASS", "")
        ),
        "vhost": os.getenv("RABBITMQ_VHOST", ""),
    }

    # Initialize trace consumer with dependencies
    from src.services.trace_consumer.trace_consumer import TraceConsumer

    trace_consumer = TraceConsumer(rabbitmq_params=rabbitmq_params)

    # Connect to RabbitMQ
    try:
        trace_consumer.connect()
        logger.info("[TRACE CONSUMER] Connected to RabbitMQ")
    except Exception as e:
        logger.error(f"[TRACE CONSUMER] Connection failed: {e}")
        raise

    # Connect to RabbitMQ
    try:
        trace_consumer.connect()
        logger.info("[TRACE CONSUMER] Connected to RabbitMQ")
    except Exception as e:
        logger.error(f"[TRACE CONSUMER] Connection failed: {e}")
        raise

    # Start Flask health server in daemon thread (ADR-016 - HTTP endpoints on port 8080)
    import threading
    flask_thread = threading.Thread(
        target=app.run,
        kwargs={"host": "0.0.0.0", "port": 8080, "debug": False},
        daemon=True
    )
    flask_thread.start()
    logger.info("[TRACE CONSUMER] Flask health server started on port 8080")

    # Start consuming trace events
    print("=" * 70)
    print("  TRACE CONSUMER SERVICE - STARTED")
    print("  Per ADR-016: Trace consumer for audit trail (Fail-Closed Security)")
    print("  Per ADR-015: Transactional Atomicity, Strict Boundary Enforcement")
    print("=" * 70)

    try:
        while True:
            # Consume trace events from the configured queue
            result = trace_consumer.consume_trace_events()
            if result.get("status") == "success":
                consumed = result.get("consumed", 0)
                logger.info(f"[TRACE CONSUMER] Consumed {consumed} trace event(s)")

            # Wait before next poll
            import time

            time.sleep(1)

    except KeyboardInterrupt:
        logger.info("[TRACE CONSUMER] Received shutdown signal")
    except Exception as e:
        logger.error(f"[TRACE CONSUMER] Fatal error: {e}")
        raise

    finally:
        # Graceful shutdown - close database connection if connected
        if trace_consumer.db_connection:
            try:
                trace_consumer.db_connection.close()
                logger.info("[TRACE CONSUMER] Database connection closed")
            except Exception as e:
                logger.warning(f"[TRACE CONSUMER] Error closing connection: {e}")
        
        if trace_consumer.connection:
            try:
                trace_consumer.connection.close()
                logger.info("[TRACE CONSUMER] RabbitMQ connection closed")
            except Exception as e:
                logger.warning(f"[TRACE CONSUMER] Error closing connection: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n--- [SYSTEM SHUTDOWN] Trace Consumer graceful shutdown ---")
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM ERROR] {e}")
