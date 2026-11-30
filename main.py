# innerlight_agencyos/main.py
"""
Entry point for the Compliance Engine Service.
This module initializes connections and starts the asynchronous consumption loop.
"""

import os
from src.services.compliance_engine.message_consumer import MessageConsumer


def setup_environment():
    """Loads necessary credentials from environment variables."""
    print("--- [SYSTEM BOOTSTRAP] ---")
    # In a real deployment, these would be loaded from a secure vault (e.g., AWS Secrets Manager)
    if not os.getenv("RABBITMQ_HOST"):
        print("WARNING: RABBITMQ_HOST environment variable is not set.")


def main():
    """The primary function to run the entire Compliance Engine Service."""
    setup_environment()

    # Initialize and start the consumer (This blocks execution until interrupted)
    consumer = MessageConsumer()
    try:
        consumer.connect()  # Connects, declares queue, etc.
        consumer.start_consuming()

    except KeyboardInterrupt:
        print("\n[System Shutdown] Interruption received. Cleaning up...")
    finally:
        if consumer and hasattr(consumer, "connection") and consumer.connection:
            consumer.connection.close()
        print("[SYSTEM SHUTDOWN COMPLETE]")


if __name__ == "__main__":
    # To run this: export RABBITMQ_HOST=localhost && python main.py
    try:
        main()
    except Exception as e:
        print(f"\n[CRITICAL SYSTEM SHUTDOWN] Service terminated unexpectedly: {e}")
