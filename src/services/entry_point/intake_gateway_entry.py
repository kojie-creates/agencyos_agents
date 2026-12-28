#!/usr/bin/env python3
"""
Intake Gateway Entry Point Service (ADR-016 + ADR-002)
Docker-compatible entry point for the centralized message intake gateway.

Per ADR-016: All external messages enter here first.
Per ADR-002: Blocking pattern for pika 1.5.x compatibility.
"""

import os
import logging
import sys
from src.services.intake_gateway.IntakeGatewayService import IntakeGatewayService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)-8s [%(name)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point for Intake Gateway Service."""
    gateway = None

    # Load environment parameters from .env (or defaults)
    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "admin_1796787645"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
        "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),
    }

    # Validate connection parameters
    if not rabbit_params["password"]:
        logger.warning(
            "[INTAKE-GATEWAY] RABBITMQ_PASSWORD is empty. "
            "Please set it in .env or use scoped user credentials."
        )

    try:
        # Create and initialize intake gateway service (ADR-016)
        gateway = IntakeGatewayService(
            rabbitmq_params=rabbit_params,
            exchange_name=os.getenv("RABBITMQ_EXCHANGE", "agents.direct"),
        )

        logger.info("[INTAKE-GATEWAY] Service initialized. Waiting for requests...")

        # Simple signal handler for shutdown
        import signal

        def shutdown(signum, frame):
            logger.info("[INTAKE-GATEWAY] Shutdown signal received.")
            gateway._disconnect()
            raise SystemExit(0)

        signal.signal(signal.SIGINT, shutdown)
        signal.signal(signal.SIGTERM, shutdown)

        # Main loop: listen on stdin for JSON messages (ADR-016 intake pattern)
        import json

        while True:
            try:
                # Read incoming message from stdin
                raw_line = sys.stdin.readline()

                if not raw_line.strip():
                    # No input available, check for new connections periodically
                    logger.info("[INTAKE-GATEWAY] Idle - checking connection health...")
                    try:
                        if not (gateway._connection and gateway._connection.is_open):
                            gateway._connect()  # reconnect only when the connection is down
                    except Exception as e:
                        logger.error(f"[INTAKE-GATEWAY] Reconnection failed: {e}")

                    import time

                    time.sleep(1.0)  # Health check interval
                    continue

                raw_line = raw_line.strip()

                try:
                    request_data = json.loads(raw_line)

                    logger.info(
                        f"[INTAKE-GATEWAY] Processing message for {request_data.get('raw_input', 'unknown')[:50]}..."
                    )

                    # Process the intake request (ADR-016 flow)
                    response = gateway.process_request(request_data)

                    # Echo response back to stdout
                    response_json = json.dumps(response, indent=2)
                    print(response_json)

                except json.JSONDecodeError as e:
                    logger.error(f"[INTAKE-GATEWAY] Invalid JSON received: {e}")
                    error_response = {
                        "status": "REJECTED",
                        "error_code": "PARSE_ERROR",
                        "details": f"Invalid JSON format: {str(e)}",
                    }
                    print(json.dumps(error_response, indent=2))

                except Exception as e:
                    logger.error(f"[INTAKE-GATEWAY] Unexpected error: {e}")
                    error_response = {
                        "status": "REJECTED",
                        "error_code": "INTERNAL_ERROR",
                        "details": str(e),
                    }
                    print(json.dumps(error_response, indent=2))

            except KeyboardInterrupt:
                logger.info("[INTAKE-GATEWAY] Interrupted by user")
                break

    finally:
        if gateway is not None:
            gateway._disconnect()
        logger.info("[INTAKE-GATEWAY] Service shutdown complete.")


if __name__ == "__main__":
    main()
