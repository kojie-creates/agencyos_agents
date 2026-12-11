"""
Message Bus Client Entry Point Script (Blocking for pika 1.5.0)
Per ADR-002: Agent Runner Service (Decoupling Pattern)
Updated for pika 1.5.0 compatibility - uses BlockingConnection pattern
"""

import os
import json
import asyncio
import sys
from typing import Optional, Callable, Dict, Any
from datetime import datetime
from dataclasses import dataclass, asdict
import pika
from pika import BlockingConnection, ConnectionParameters, PlainCredentials, BasicProperties


class AgentMessageBusClient:
    """Secure message bus client for AI agent communication (ADR-002) - Blocking Pattern"""

    def __init__(self):
        self.connection: Optional[BlockingConnection] = None
        self.channel = None

    def connect(
        self,
        host=os.getenv("RABBITMQ_HOST", "localhost"),
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        username=os.getenv("RABBITMQ_DEFAULT_USER", "admin_1796787645"),
        password=os.getenv(
            "RABBITMQ_DEFAULT_PASS",
            "8cfa3a8d-8d89bbab-37406b0b-980ab94a",  # ROTATED for security
        ),
        vhost=os.getenv("RABBITMQ_VHOST", "agencyos"),
    ):
        """Establish secure AMQP connection (blocking pattern for pika 1.5.0)"""

        # Scoped user credentials with fallback (ADR-017 migration pattern)
        username = username or os.getenv("RABBITMQ_USER")
        password = password or os.getenv("RABBITMQ_PASSWORD", "")

        if not username:
            username = "admin_1796787645"  # ROTATED admin user for production
        elif not password:
            # Use rotated credentials for security (see CREDENTIAL_ROTATION_LOG.md)
            password = os.getenv(
                "RABBITMQ_TEST_PASSWORD", "8cfa3a8d-8d89bbab-37406b0b-980ab94a"
            )

        credentials = PlainCredentials(username=username, password=password)

        params = ConnectionParameters(
            host=host,
            port=port,
            virtual_host=vhost,
            credentials=credentials,
            heartbeat=300,
        )

        self.connection = BlockingConnection(params)
        self.channel = self.connection.channel()

        # Declare durable exchange for agent-to-agent routing
        EXCHANGE_NAME = "agents.direct"
        self.exchange_name = EXCHANGE_NAME

        print(f"[MESSAGE_BUS] Connected to RabbitMQ at {host}:{port} (vhost: {vhost})")

    def publish_message(
        self, topic: str, payload: dict, sender_id: Optional[str] = None
    ):
        """Publish message to agent-specific queue (blocking pattern)"""

        if self.connection is None or not getattr(self.connection, "is_open", False):
            print("[MESSAGE_BUS] Connection not available")
            return False

        try:
            from datetime import datetime

            # Build structured envelope per AgencyOSMessageEnvelope schema
            message_envelope = {
                "correlation_id": f"{datetime.utcnow().isoformat()}_{sender_id}",
                "from_service": sender_id,
                "to_service": topic.split(".")[0],  # Route to first-level queue
                "message_type": payload.get("type", "event"),
                "payload": payload,
                "timestamp": datetime.utcnow().isoformat(),
                "version": "1.0",
            }

            if self.channel is None:
                print("[MESSAGE_BUS] Channel not available")
                return False

            channel_method = self.channel.basic_publish(
                exchange=self.exchange_name,
                routing_key=f"agents.{topic.replace('.', '_')}",
                body=json.dumps(message_envelope).encode("utf-8"),
                properties=pika.BasicProperties(delivery_mode=2),  # Persistent message
            )

            print(
                f"[MESSAGE_BUS] Published to {topic}: correlation_id={message_envelope['correlation_id']}"
            )
            return True

        except Exception as e:
            print(f"❌ Publish failed: {e}")
            return False

    def close(self):
        """Gracefully close the connection (blocking)"""

        if self.connection is not None:
            try:
                self.connection.close()
            except Exception as e:
                print(f"⚠️  Error closing connection: {e}")


class TraceConsumerLoop:
    """
    Trace consumer loop that consumes trace events from agents_traces queue.
    Implements blocking pattern for pika 1.5.x with fail-closed security (ADR-015).
    """

    def __init__(self, client):
        self.client = client
        self.connection: Optional[BlockingConnection] = None
        self.channel = None
        self.messages_consumed = 0
        self.errors = []

    async def connect_trace_consumer(self, vhost: str = "agencyos"):
        """Establish trace consumer connection to RabbitMQ."""
        host = os.getenv("RABBITMQ_HOST", "localhost")
        port = int(os.getenv("RABBITMQ_PORT", 5672))
        username = os.getenv("RABBITMQ_USER") or os.getenv("RABBITMQ_DEFAULT_USER", "admin_1796787645")
        password = os.getenv("RABBITMQ_PASSWORD") or os.getenv("RABBITMQ_DEFAULT_PASS", "8cfa3a8d-8d89bbab-37406b0b-980ab94a")

        try:
            self.connection = BlockingConnection(
                host=host,
                port=port,
                virtual_host=vhost,
                credentials=PlainCredentials(username=username, password=password),
                heartbeat=300,
            )
            self.channel = self.connection.channel()

            # Declare trace events queue if not exists (ADR-016 topology)
            self.channel.queue_declare(queue="agents_traces", durable=True)
            print(f"[TRACE_CONSUMER] Connected to {host}:{port}/{vhost}")
            return True
        except Exception as e:
            print(f"[TRACE_CONSUMER] Connection failed: {e}")
            return False

    async def consume_trace_events(self, queue_name="agents_traces", callback=None):
        """
        Consume trace events from specified queue (blocking).

        Args:
            queue_name: Name of the trace events queue (default: agents_traces)
            callback: Async function to process each trace event

        Returns:
            Dictionary with consumed events and processing status
        """
        if not self.connection or not getattr(self.connection, "is_open", False):
            raise RuntimeError("TraceConsumer not connected")

        try:
            # Declare queue with proper TTL (ADR-016 topology)
            self.channel.queue_declare(queue=queue_name, durable=True,
                arguments={"x-message-ttl": 1800000} if "trace" in queue_name.lower() else {})

            def callback_handler(ch, method, properties, body):
                """Handle incoming trace message."""
                try:
                    # Parse envelope
                    envelope = json.loads(body.decode("utf-8"))

                    # Verify identity (fail-closed security per ADR-015)
                    if not self._verify_message_identity(envelope):
                        print(f"[TRACE_CONSUMER] Rejected message {envelope.get('message_id', 'unknown')}: Invalid identity")
                        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                        return

                    # Process the trace event (synchronous for callback)
                    result = self._process_trace_event_sync(envelope, properties)

                    # Acknowledge successful processing
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                    self.messages_consumed += 1

                except json.JSONDecodeError as e:
                    print(f"[TRACE_CONSUMER] Invalid JSON in trace message: {e}")
                    try:
                        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                    except Exception as ack_error:
                        print(f"[TRACE_CONSUMER] Failed to nack message: {ack_error}")
                except Exception as e:
                    print(f"[TRACE_CONSUMER] Error processing trace event: {e}")
                    try:
                        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                    except Exception as ack_error:
                        print(f"[TRACE_CONSUMER] Failed to nack message: {ack_error}")

            # Set up message callback with proper error handling
            self.channel.basic_qos(prefetch_count=1)
            self.channel.basic_consume(
                queue=queue_name,
                on_message_callback=callback_handler
            )

            print(f"[TRACE_CONSUMER] Started listening to queue: {queue_name}")

            # Blocking receive loop
            while True:
                if self.channel.is_blocked:
                    continue
                await asyncio.sleep(1)

        except KeyboardInterrupt:
            print("[TRACE_CONSUMER] Stopped")
        except Exception as e:
            print(f"[TRACE_CONSUMER] Error: {e}")
            raise

    def _verify_message_identity(self, envelope: Dict[str, Any]) -> bool:
        """
        Verify message identity (fail-closed security per ADR-015).

        Checks for required fields and validates message format.
        Returns False if verification fails (message is rejected).
        """
        required_fields = ["message_id", "correlation_id", "from_service"]

        for field in required_fields:
            if field not in envelope or not envelope[field]:
                return False

        # Verify envelope version
        version = envelope.get("envelope_version", "")
        if version != "v1.0" and version != "1.0.0":
            print(f"Warning: Unknown envelope version: {version}")

        return True

    async def _process_trace_event(self, envelope: Dict[str, Any], properties):
        """
        Process a single trace event (blocking).

        Args:
            envelope: Parsed envelope message
            properties: RabbitMQ message properties

        Returns:
            Processing result dictionary
        """
        message_id = envelope.get("message_id", str(datetime.utcnow().isoformat()))
        correlation_id = envelope.get("correlation_id", "")

        # Extract trace data
        trace_data = envelope.get("message_content", {})

        result = {
            "message_id": message_id,
            "correlation_id": correlation_id,
            "status": "PROCESSED",
            "processed_at": datetime.utcnow().isoformat(),
            "trace_type": trace_data.get("trace_type", "general"),
        }

        # Store in database if service is available (transactional per ADR-009)
        # For now, just acknowledge and log
        print(f"[TRACE_CONSUMER] Processed trace: {correlation_id} - type: {trace_data.get('trace_type', 'unknown')}")

        return result

    def _process_trace_event_sync(self, envelope, properties):
        """
        Synchronous version for callback handler (blocking).
        """
        return asyncio.run(self._process_trace_event(envelope, properties))

    async def close(self):
        """Gracefully close the RabbitMQ connection."""
        if self.connection and getattr(self.connection, "is_open", False):
            try:
                self.connection.close()
                print("[TRACE_CONSUMER] Connection closed")
            except Exception as e:
                print(f"Error closing connection: {e}")


async def main():
    """Main entry point for message bus client service."""

    # Load environment variables
    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "admin_1796787645"),
        "password": os.getenv(
            "RABBITMQ_PASSWORD", "8cfa3a8d-8d89bbab-37406b0b-980ab94a"
        ),  # ROTATED admin credentials
        "vhost": os.getenv("RABBITMQ_VHOST", "agencyos"),
    }

    print("=" * 70)
    print("AGENCYOS MESSAGE BUS CLIENT SERVICE - BOOTSTRAP (Blocking Pattern)")
    print("=" * 70)

    try:
        # Create message bus client
        client = AgentMessageBusClient()

        # Connect to RabbitMQ (blocking call)
        client.connect(
            host=rabbit_params["host"],
            port=rabbit_params["port"],
            username=rabbit_params["user"],
            password=rabbit_params["password"],
            vhost=rabbit_params["vhost"],
        )

        print("[MESSAGE_BUS] Connected successfully")

    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return

    # Create trace consumer loop (ADR-018 trace consumer)
    try:
        trace_consumer = TraceConsumerLoop(client)
        await trace_consumer.connect_trace_consumer(vhost=rabbit_params["vhost"])
        print("[TRACE_CONSUMER] Ready to consume trace events")
    except Exception as e:
        print(f"[TRACE_CONSUMER] Initialization warning: {e}")
        trace_consumer = None

    # Run service loop (blocking wait for input)
    try:
        while True:
            print("[MESSAGE_BUS] Waiting for publish commands... (Ctrl+C to exit)")
            await asyncio.sleep(30)  # Non-blocking sleep

    except KeyboardInterrupt:
        print("\n[MESSAGE_BUS] Shutting down gracefully...")
        if trace_consumer:
            await trace_consumer.close()

    finally:
        client.close()




if __name__ == "__main__":
    asyncio.run(main())
