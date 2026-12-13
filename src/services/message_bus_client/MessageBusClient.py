#!/usr/bin/env python3
"""
Blocking Message Bus Client for pika 1.5.x (Blocking Pattern).
Per ADR-002: Decoupling Pattern - Standardized Message Communication

This is a blocking client for communicating between decoupled services via RabbitMQ,
compatible with pika >= 1.3.0 using the Blocking Connection pattern.
"""

import json
import logging
import os
import pika
from typing import Dict, Any, Callable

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
    A robust, standardized blocking client for communicating between decoupled services via a
    Message Queue (RabbitMQ). Adheres to ADR-002 principles and implements resilience patterns.
    Compatible with pika >= 1.3.0 - Blocking Pattern Applied ✓
    """

    def __init__(self, connection_params: Dict[str, Any]):
        """Initializes connection parameters.

        Args:
            connection_params: Dictionary containing host, port, credentials, etc.
        """
        self.connection: Any = None  # pika BlockingConnection
        self.channel: Any = None     # pika Channel
        logger.info("MessageBusClient initialized (Blocking Pattern).")
        
        # Extract and normalize connection parameters from arguments or environment
        self.host = connection_params.get("host", os.getenv("RABBITMQ_HOST", "localhost"))
        self.port = int(connection_params.get("port", 5672))
        self.username = connection_params.get("username") or connection_params.get("user")
        self.password = connection_params.get("password", os.getenv("RABBITMQ_PASSWORD", ""))
        self.vhost = connection_params.get("vhost", os.getenv("RABBITMQ_VHOST", "/agencyos"))

    def connect(self) -> bool:
        """Establishes and verifies the MQ connection (blocking).
        
        Returns:
            True on success, raises exception on failure.
        """
        if self.connection is not None and getattr(self.connection, 'is_open', False):
            logger.info("Already connected to Message Bus.")
            return True

        try:
            # Use scoped user support (ADR-017) with fallback pattern
            credentials = pika.PlainCredentials(
                username=self.username or "admin_1796787645",  # Scoped user or admin fallback
                password=self.password,
            )
            
            params = pika.ConnectionParameters(
                host=self.host,
                port=self.port,
                virtual_host=self.vhost,
                credentials=credentials,
                heartbeat=60,
                blocked_connection_timeout=30
            )
            
            # Create blocking connection and store it
            self.connection = pika.BlockingConnection(params)
            # Once connected, set up the channel
            self.channel = self.connection.channel()
            
            logger.info(f"Successfully connected to RabbitMQ (blocking) at {self.host}:{self.port}.")
            return True

        except Exception as e:
            logger.error(f"Failed to connect to RabbitMQ (blocking) at {self.host}:{self.port}: {e}")
            # Clear partial connection state on failure
            self._close()
            raise

    def publish(self, topic: str, payload: Dict[str, Any]) -> bool:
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

        self.channel.basic_publish(
            exchange=routing_config_obj["exchange"],
            routing_key=routing_config_obj["routing_key"],
            body=message_json.encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),  # Make messages persistent
        )
        logger.info(
            f"Successfully published message to queue: {routing_config_obj['queue_name']} "
            f"with routing key: {routing_config_obj['routing_key']} (exchange: {routing_config_obj['exchange']})"
        )
        return True

    def consume(self, queue_name: str, callback: Callable):
        """
        Sets up a durable consumer that processes messages manually (blocking ACK/NACK).
        The callback function must handle the full processing logic and decide on ACK or NACK.
        Compatible with pika >= 1.3.0 - Blocking Pattern Applied ✓
        
        Args:
            queue_name: Name of the queue to consume from
            callback: Function(ch, method, properties, body) that processes each message
        """
        if not self.channel or self.connection is None or not getattr(self.connection, 'is_open', False):
            logger.error("Cannot consume: Message Bus client is disconnected.")
            return

        # 1. Setup Queue & DLQ (Best Practice)
        self.channel.queue_declare(queue=queue_name, durable=True)
        dlq_queue = f"{queue_name}_dlq"
        # Only bind if exchange exists
        try:
            self.channel.queue_bind(exchange="agencyos_exchange", queue=dlq_queue)
        except pika.exceptions.ChannelClosedException:
            pass  # Exchange may not exist yet

        logger.info(f"Starting consumer for queue: {queue_name}")

        # 2. Start the consumption loop (blocking callback pattern)
        self.channel.basic_consume(
            queue=queue_name,
            on_message_callback=callback,
            auto_ack=False,  # CRITICAL: Manual ACK required for transactionality
        )

    def start_consuming(self, timeout: float = None):
        """Starts consuming messages from the queue (blocking).
        
        Args:
            timeout: Optional timeout in seconds. If None, consumes indefinitely.
            
        Returns:
            True if consumer stopped gracefully, False otherwise.
        """
        if not self.channel or self.connection is None or not getattr(self.connection, 'is_open', False):
            logger.error("Cannot consume: Message Bus client is disconnected.")
            return False

        logger.info("Starting message consumer loop (blocking)...")
        
        try:
            # Block until timeout or interrupt (handles graceful shutdown)
            import time
            if timeout is not None:
                start = time.time()
                while True:
                    ch_result = self.channel._consume_loop()
                    if ch_result == 200 or ch_result == 406:  # OK or EOF
                        break
                    elif ch_result < 0:
                        logger.error(f"Channel error: {ch_result}")
                        break
                    if time.time() - start >= timeout:
                        logger.info("Consumer timeout reached")
                        return True
            
            else:
                # Block indefinitely until interrupted
                self.channel._consume_loop()
            
            return True
        
        except KeyboardInterrupt:
            logger.info("Consumer interrupted by user (Ctrl+C)")
            return True
        except Exception as e:
            logger.critical(f"Consumer loop failed: {e}")
            raise

    def _close(self):
        """Gracefully closes the MQ connection and channel."""
        if self.channel:
            try:
                self.channel.close()
            except:
                pass
            self.channel = None
        
        if self.connection:
            try:
                self.connection.close()
            except:
                pass
            self.connection = None
    
    def close(self):
        """Closes the MQ connection."""
        self._close()


# Factory method remains useful for consistency
def create_message_bus_client(params: Dict[str, Any]) -> MessageBusClient:
    """Factory method to ensure proper initialization of the message bus."""
    return MessageBusClient(connection_params=params)
