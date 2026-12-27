# src/services/compliance_engine/blocking_connection.py
"""
Blocking RabbitMQ connection for compliance engine.

Provides synchronous RabbitMQ communication without async/await machinery,
suitable for services running in blocking contexts.
"""

import pika


class BlockingConnection:
    """
    Synchronous RabbitMQ connection wrapper.
    
    This class wraps pika.ConnectionPool or pika.BlockingConnection to provide
    a synchronous interface for services that cannot use async/await.
    """
    
    def __init__(self, host='localhost', port=5672, virtual_host='/'):
        """
        Initialize blocking RabbitMQ connection.
        
        Args:
            host: RabbitMQ server hostname
            port: RabbitMQ server port
            virtual_host: RabbitMQ virtual host
        """
        self._connection = None
        self._channel = None
        self._connected = False
        self._queues = {}
        
        connection_params = pika.ConnectionParameters(
            host=host,
            port=port,
            virtual_host=virtual_host,
            heartbeat=60,
            connection_attempts=5,
            retry_delay=2
        )
        
        self._connection = pika.BlockingConnection(connection_params)
        self._channel = self._connection.channel()
        self._channel.queue_declare(queue='compliance_events', durable=True)
        self._connected = True
    
    def close(self):
        """Gracefully close the connection."""
        if self._channel:
            self._channel.close(timeout=10)
            self._connected = False
        if self._connection:
            self._connection.close()
    
    @property
    def is_connected(self) -> bool:
        return self._connected
    
    def get_connection(self):
        """Get the underlying pika connection."""
        return self._connection


# Re-export for submodule compatibility
# Fixed: removed circular import - pika.BlockingConnection is used directly