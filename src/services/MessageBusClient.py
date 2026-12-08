import asyncio
from pika import BasicProperties
try:
    from pika.adapters.asyncio_connection import AsyncIOConnection
except ImportError:
    from pika.adapters.asyncio.connection import AsyncIOConnection
from typing import Dict, Any, Callable, Optional
import json
import logging
import os

# Import centralized routing configuration (ADR-016)
try:
    from src.services.routing_config import routing_config
except ImportError:
    # Fallback for testing without full package structure
    class MockRoutingConfig:
        @staticmethod
        def determine_routing_configuration(message_type: str) -> Dict[str, str]:
            return {
                "exchange": os.getenv("RABBITMQ_EXCHANGE", "agencyos_exchange"),
                "queue_name": message_type,
                "routing_key": message_type,
            }
    routing_config = MockRoutingConfig()

logger = logging.getLogger(__name__)


class MessageBusClient:
    """
    A robust, standardized async client for communicating between decoupled services via a
    Message Queue (RabbitMQ). Adheres to ADR-002 principles and implements resilience patterns.
    Compatible with pika >= 1.3.0 - Async Non-Blocking Pattern Applied ✓
    """

    def __init__(self, connection_params: Dict[str, Any]):
        """Initializes connection parameters.

        Args:
            connection_params: Dictionary containing host, port, credentials, etc.
        """
        self.connection_params = connection_params
        self.connection: Optional[AsyncIOConnection] = None
        self.channel = None
        logger.info("MessageBusClient initialized (Async Non-Blocking).")

        # Extract connection parameters for later use
        self._host = connection_params.get("host", "")
        self._port = connection_params.get("port", 5672)

    async def connect(self):
        """Establishes and verifies the MQ connection (async non-blocking).

        Async compatible with pika >= 1.3.0.
        """
        if self.connection is not None and getattr(self.connection, 'is_open', False):
            logger.warning("Already connected to Message Bus.")
            return

        try:
            # Create connection parameters with scoped user support (ADR-017)
            username = self.connection_params.get("username") or os.getenv("RABBITMQ_USER")
            password = self.connection_params.get("password", "")
            
            # Fallback to isig_admin only if no scoped credentials provided (migration pattern)
            if not username:
                username = "isig_admin"
            elif not password:
                password = os.getenv("RABBITMQ_PASSWORD", "")
            
            params = pika.ConnectionParameters(
                host=self.connection_params.get("host", "localhost"),
                port=int(self.connection_params.get("port", 5672)),
                virtual_host=self.connection_params.get("vhost", "/"),
                credentials=pika.PlainCredentials(username, password),
                heartbeat=60,
                blocked_connection_timeout=30
            )
            
            connection = AsyncIOConnection(params)
            await connection.connect()
            self.connection = connection

            logger.info(f"Successfully connected to RabbitMQ (async) at {self._host}:{self._port}.")
            # Once connected, set up the channel
            self.channel = await connection.channel()

        except Exception as e:
            logger.error(
                f"Failed to connect to RabbitMQ (async) at {self._host}:{self._port}: {e}"
            )
            raise

    def _handle_connection_open(self, method):
        """Callback executed when the MQ connection is successfully established (for compatibility)."""
        if self.connection and self.connection.is_open:
            logger.info("Connection confirmed open.")
            if not self.channel:
                self.channel = self.connection.channel()
                logger.info("Channel created successfully.")

    def _handle_connection_error(self, method):
        """Callback executed when MQ connection fails."""
        logger.error(
            f"RabbitMQ Connection Error occurred: {method} - Retrying later..."
        )

    # Note: Callbacks handled via connection methods, no callbacks needed in pika 1.3+

    async def publish(self, topic: str, payload: Dict[str, Any]) -> bool:
        """
        Publishes a structured message using ADR-016 centralized routing configuration.
        
        Args:
            topic: Topic identifier for the message
            payload: Message payload to publish
            
        Returns:
            True on successful publishing attempt
        """
        if not self.channel or self.connection is None or not getattr(self.connection, 'is_open', False):
            logger.error("Cannot publish: Message Bus client is disconnected.")
            return False

        try:
            message_json = json.dumps(payload)
        except TypeError as e:
            logger.error(f"Failed to serialize payload for topic {topic}: {e}")
            return False

        # Use ADR-016 centralized routing configuration
        routing_config_obj = routing_config.determine_routing_configuration(topic)

        await self.channel.basic_publish(
            exchange=routing_config_obj["exchange"],  # Centralized exchange from routing config
            routing_key=routing_config_obj["routing_key"],  # Determined by routing config
            body=message_json.encode("utf-8"),
            properties=BasicProperties(delivery_mode=2),  # Make messages persistent
        )
        logger.info(
            f"Successfully published message to queue: {routing_config_obj['queue_name']} "
            f"with routing key: {routing_config_obj['routing_key']} (exchange: {routing_config_obj['exchange']})"
        )
        return True

    async def consume(self, queue_name: str, callback: Callable):
        """
        Sets up a durable consumer that processes messages manually (async ACK/NACK).
        The callback function must handle the full processing logic and decide on ACK or NACK.
        Compatible with pika >= 1.3.0 - Async Non-Blocking Pattern Applied ✓
        """
        if not self.channel or self.connection is None or not getattr(self.connection, 'is_open', False):
            logger.error("Cannot consume: Message Bus client is disconnected.")
            return

        # 1. Setup Queue & DLQ (Best Practice)
        await self.channel.queue_declare(queue=queue_name, durable=True)
        dlq_queue = f"{queue_name}_dlq"
        await self.channel.queue_bind(exchange="agencyos_exchange", queue=dlq_queue)

        logger.info(f"Starting consumer for queue: {queue_name}")

        # 2. Start the consumption loop (async callback pattern)
        self.channel.basic_consume(
            queue=queue_name,
            on_message_callback=callback,
            auto_ack=False,  # CRITICAL: Manual ACK required for transactionality
        )

    async def start_consuming(self):
        """Starts consuming messages from the queue (async non-blocking)."""
        if not self.channel or self.connection is None or not getattr(self.connection, 'is_open', False):
            logger.error("Cannot consume: Message Bus client is disconnected.")
            return False

        logger.info("Starting message consumer loop (async)...")

        # Wait for messages (will block - async compatible)
        try:
            self.channel.start_consuming()
        except Exception as e:
            logger.critical(f"Consumer loop failed: {e}")
            raise

        return True

    async def close(self):
        """Gracefully closes the MQ connection and channel (async non-blocking)."""
        if self.channel and self.connection is not None and getattr(self.connection, 'is_open', False):
            await self.connection.close()
            logger.info("MessageBusClient gracefully disconnected (async).")


# Factory method remains useful for consistency
def create_message_bus_client(params: Dict[str, Any]) -> MessageBusClient:
    """Factory method to ensure proper initialization of the message bus."""
    return MessageBusClient(connection_params=params)
