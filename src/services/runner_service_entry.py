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

logger = logging.getLogger(__name__)


def _generate_timestamp() -> str:
    """Generates ISO 8601 timestamp per user specification."""
    from datetime import datetime, timezone
    
    iso_date = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return iso_date


def main():
    """Main entry point for runner service."""
    
    # Load environment parameters
    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "admin_1796787645"),
        "password": os.getenv("RABBITMQ_PASSWORD", "8cfa3a8d-8d89bbab-37406b0b-980ab94a"),
        "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),
    }
    
    logger.info("[RUNNER] Initializing Runner Service...")
    logger.info(f"[RUNNER] RabbitMQ Host: {rabbit_params['host']}:{rabbit_params['port']}")
    logger.info(f"[RUNNER] VHost: {rabbit_params['vhost']}")
    logger.info(f"[RUNNER] User: {rabbit_params['user']}")
    
    # Import and create runner service
    try:
        from src.services.compliance_engine.runner_service import RunnerService
        
        runner_service = RunnerService(rabbit_params=rabbit_params)
        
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
