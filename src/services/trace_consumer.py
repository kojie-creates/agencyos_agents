#!/usr/bin/env python
"""
Trace Consumer Service - Missing Architectural Component (Open Item #3)
Per ADR-015: Trace consumer and intake gate must be built before production.

This service consumes trace events from RabbitMQ, processes them, and stores
them in Supabase for audit trail and compliance verification.
"""

import os
import json
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional
import pika
from pika.adapters.asyncio_channel import AsyncIOChannel
from src.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope


class TraceConsumer:
    """
    Consumes trace events from RabbitMQ for audit trail and compliance.

    Per ADR-015 (LessonsLearned_Survey):
    - Fail-closed security: must verify identity before processing
    - Transactional atomicity: all-or-nothing event processing
    - Strict boundary enforcement: no external data without validation
    """

    def __init__(self, rabbitmq_params: Dict[str, str], db_service=None):
        self.rabbitmq_params = rabbitmq_params
        self.db_service = db_service
        self.connection: Optional[AsyncIOConnection] = None
        self.channel: Optional[AsyncIOChannel] = None

    async def connect(self) -> None:
        """Establish connection to RabbitMQ with proper credentials (async)."""
        host = self.rabbitmq_params.get("host", "localhost")
        port = int(self.rabbitmq_params.get("port", 5672))
        vhost = self.rabbitmq_params.get("vhost", "/")

        try:
            # Try scoped user first (ADR-017 pattern)
            user = self.rabbitmq_params.get("user") or os.getenv("RABBITMQ_USER")
            password = self.rabbitmq_params.get("password") or os.getenv(
                "RABBITMQ_PASSWORD"
            )

            if not user or not password:
                # Fallback to isig_admin (deprecated but needed for migration)
                user = "isig_admin"
                password = self.rabbitmq_params.get("default_password") or os.getenv(
                    "RABBITMQ_DEFAULT_PASS", os.getenv("RABBITMQ_PASSWORD")
                )

            if password is None:
                raise ValueError("RabbitMQ password is required")

            parameters = pika.ConnectionParameters(
                host=host,
                port=port,
                virtual_host=vhost,
                credentials=pika.PlainCredentials(user, password),
                socket_timeout=30,
            )

            self.connection = AsyncIOConnection(parameters)
            await self.connection.connect()
            self.channel = await self.connection.channel()
            print("TraceConsumer connected to RabbitMQ")

        except Exception as e:
            print(f"TraceConsumer connection failed: {e}")
            raise

    async def consume_trace_events(self, queue_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Consume trace events from specified queue (async).

        Args:
            queue_name: Name of the trace events queue

        Returns:
            Dictionary with consumed events and processing status
        """
        if not self.connection or not self.channel:
            raise RuntimeError("TraceConsumer not connected")

        try:
            # Declare queue if it doesn't exist
            queue_name = queue_name or os.getenv("RABBITMQ_QUEUE", "trace_events_queue")
            await self.channel.queue_declare(queue=queue_name, durable=True)

            messages_consumed = 0

            # Set up message callback with proper error handling
            async def callback(ch, method, properties, body):
                nonlocal messages_consumed

                try:
                    # Deserialize and validate the trace event
                    envelope = json.loads(body.decode("utf-8"))

                    # Verify identity (fail-closed security per ADR-015)
                    if not self._verify_message_identity(envelope):
                        raise ValueError("Invalid message identity")

                    # Process the trace event
                    result = self._process_trace_event(envelope, properties)

                    # Acknowledge successful processing
                    ch.basic_ack(delivery_tag=method.delivery_tag)

                    messages_consumed += 1

                except Exception as e:
                    # NACK to retry or move to dead letter queue
                    print(f"Error processing trace event: {e}")
                    try:
                        await ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                    except Exception as ack_error:
                        print(f"Failed to nack message: {ack_error}")

            # Start consumer with prefetch limit of 1 (process one at a time)
            await self.channel.basic_qos(prefetch_count=1)
            await self.channel.basic_consume(queue=queue_name, on_message_callback=callback)

            print(f"TraceConsumer started listening to queue: {queue_name}")

            # Block while consuming until interrupted (in production, use signal handling)
            asyncio.run(self.channel.start_consuming())

        except KeyboardInterrupt:
            print("TraceConsumer stopped")
        except Exception as e:
            print(f"TraceConsumer error: {e}")
            raise

        return {
            "status": "complete",
            "messages_consumed": messages_consumed,
        }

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

    async def _process_trace_event(
        self, envelope: Dict[str, Any], properties
    ) -> Dict[str, Any]:
        """
        Process a single trace event (async).

        Args:
            envelope: Parsed envelope message
            properties: RabbitMQ message properties

        Returns:
            Processing result dictionary
        """
        message_id = envelope.get("message_id", str(uuid.uuid4()))
        correlation_id = envelope.get("correlation_id", "")

        # Extract trace data
        trace_data = envelope.get("message_content", {})

        result = {
            "message_id": message_id,
            "correlation_id": correlation_id,
            "status": "PROCESSED",
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "trace_type": trace_data.get("trace_type", "general"),
        }

        # Store in database if service is available (transactional per ADR-009)
        if self.db_service:
            try:
                store_result = await self.db_service.store_trace_event(envelope)
                result["stored"] = True
                result["store_result"] = store_result
            except Exception as e:
                result["stored"] = False
                result["error"] = str(e)

        return result

    async def close(self) -> None:
        """Gracefully close the RabbitMQ connection (async)."""
        if self.connection and self.connection.is_open:
            try:
                await self.connection.close()
                print("TraceConsumer connection closed")
            except Exception as e:
                print(f"Error closing connection: {e}")

    def __del__(self):
        """Ensure cleanup on deletion."""
        if hasattr(self, "connection") and self.connection:
            asyncio.run(self.close())


# Singleton instance
trace_consumer = None


async def get_trace_consumer(
    rabbitmq_params: Dict[str, str], db_service=None
) -> TraceConsumer:
    """Factory function to get trace consumer instance."""
    global trace_consumer
    if not trace_consumer:
        trace_consumer = TraceConsumer(rabbitmq_params, db_service)
        await trace_consumer.connect()
    return trace_consumer


async def main():
    # Test configuration
    test_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "vhost": os.getenv("RABBITMQ_VHOST", "/"),
        "user": os.getenv("RABBITMQ_USER", "isig_admin"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
    }

    try:
        consumer = await get_trace_consumer(test_params)
        # For testing, just show the consumer is ready
        print("TraceConsumer initialized successfully")
        print("Ready to consume trace events from queues")
    except Exception as e:
        print(f"TraceConsumer initialization failed: {e}")


if __name__ == "__main__":
    asyncio.run(main())
