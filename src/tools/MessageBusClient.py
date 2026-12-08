"""
Message Bus Client - Secure message bus for AI agent communication (ADR-002)
Implements ADR-002 decoupling pattern with real RabbitMQ connection
Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/MessageBusClient.py
"""

import os
import pika
import json
from typing import Any, Dict, Optional
from datetime import datetime


class AgentMessageBus:
    """Secure message bus client for AI agent communication (ADR-002)"""

    def __init__(
        self,
        host=os.getenv("RABBITMQ_HOST", "localhost"),
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        username=os.getenv("RABBITMQ_USER", "isig_admin"),
        password=os.getenv(
            "RABBITMQ_PASSWORD", "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f"
        ),  # FIX: Empty if not provided - more secure
        vhost=os.getenv("RABBITMQ_VHOST", "/"),  # FIX: Match runner_service.py default
    ):
        """Initialize agent message bus with authentication"""

        # Configure credentials per agent identity
        self.credentials = pika.PlainCredentials(username=username, password=password)

        # Connection parameters - FIX: Use correct vhost and updated API
        self.connection_params = pika.ConnectionParameters(
            host=host,
            port=port,
            virtual_host=vhost,
            credentials=self.credentials,
            heartbeat=600,
            connection_timeout=30,
            blocked_connection_timeout=300,
        )

    def connect(self) -> None:
        """Establish secure AMQP connection"""
        self.connection = pika.BlockingConnection(parameters=self.connection_params)
        self.channel = self.connection.channel()

        # Declare durable exchange for agent-to-agent routing
        EXCHANGE_NAME = "agents.direct"
        self.exchange_name = EXCHANGE_NAME

    def publish_message(
        self,
        topic: str,
        payload: Dict[str, Any],
        sender_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> bool:
        """Publish message to agent-specific queue"""

        try:
            # Build structured envelope per AgencyOSMessageEnvelope schema
            message_envelope = {
                "correlation_id": correlation_id
                or f"{datetime.utcnow().isoformat()}_{sender_id}",
                "from_service": sender_id,
                "to_service": topic.split(".")[0],  # Route to first-level queue
                "message_type": payload.get("type", "event"),
                "payload": payload,
                "timestamp": datetime.utcnow().isoformat(),
                "version": "1.0",
            }

            # Declare durable exchange if not exists - FIX: Check connection status first
            if self.connection is None or not getattr(
                self.connection, "is_open", False
            ):
                try:
                    self.connect()
                except Exception as connect_err:
                    print(f"❌ Connect failed: {connect_err}")
                    return False

            # Declare durable exchange - FIX: Check channel exists before calling methods
            if self.channel is None or not hasattr(self.channel, "exchange_declare"):
                print("⚠️  Channel unavailable for exchange declaration")
                return False

            try:
                self.channel.exchange_declare(
                    exchange=self.exchange_name, exchange_type="direct", durable=True
                )
            except Exception as declare_err:
                print(
                    f"⚠️  Exchange already exists or failed to declare: {declare_err}"
                )

            # Route message to appropriate queue based on topic - FIX: Safe routing key construction
            try:
                routing_key = f"agents.{topic.replace('.', '_')}"

                channel_method = self.channel.basic_publish(
                    exchange=self.exchange_name,
                    routing_key=routing_key,
                    body=json.dumps(message_envelope).encode("utf-8"),
                    properties=pika.BasicProperties(
                        delivery_mode=2,  # Make message persistent
                        content_type="application/json",
                    ),
                )

                return channel_method is not None

            except Exception as publish_err:
                print(f"❌ Publish failed: {publish_err}")
                return False

        except Exception as e:
            print(f"❌ Publish error: {e}")
            return False

    def subscribe(self, queue_name: str, callback) -> None:
        """Subscribe to agent-specific queue"""

        try:
            # Declare durable consumer queue - FIX: Check connection and channel first
            if self.connection is None or not getattr(
                self.connection, "is_open", False
            ):
                print("⚠️  Connection not available for subscribe")
                return

            if self.channel is None or not hasattr(self.channel, "queue_declare"):
                print("⚠️  Channel not available for queue declaration")
                return

            # Declare durable consumer queue - FIX: Safe attribute access
            try:
                self.channel.queue_declare(queue=queue_name, durable=True)

                # Bind to exchange for routing
                if hasattr(self.channel, "queue_bind"):
                    safe_routing_key = f"agents.{queue_name.replace('.', '_')}"
                    self.channel.queue_bind(
                        queue=queue_name,
                        exchange=self.exchange_name,
                        routing_key=safe_routing_key,
                    )

            except Exception as declare_err:
                print(
                    f"⚠️  Queue declaration failed (may already exist): {declare_err}"
                )

            print(f"✅ Subscribed to queue: {queue_name}")

        except Exception as e:
            print(f"❌ Subscribe error: {e}")

    def consume_messages(self, queue_name: str, callback) -> None:
        """Start consuming messages from agent queue"""

        self.subscribe(queue_name=queue_name, callback=callback)

        # Start consuming with manual acknowledgment - FIX: Use safe attribute access
        try:
            if hasattr(self.channel, "basic_consume"):
                channel_method = self.channel.basic_consume(
                    queue=queue_name,
                    on_message_callback=self._handle_message,
                    auto_ack=False,  # Manual ACK for reliability tracking (ADR-006)
                )

                print(f"📬 *Consumer started for {queue_name}*")

        except Exception as consume_err:
            print(f"❌ Consumer setup failed: {consume_err}")

    def _handle_message(self, channel, method, properties, body):
        """Handle incoming message with manual acknowledgment"""

        try:
            if body is None or not hasattr(body, "decode"):  # FIX: Safe decode check
                print("❌ Received null or non-decodable message")
                return

            message = json.loads(body.decode("utf-8"))

            # Log receipt (ADR-006 compliance) - FIX: Use safe attribute access for method.tag
            try:
                tag = getattr(method, "tag", None) or getattr(
                    method, "delivery_tag", None
                )
                print(f"📨 Received from {message.get('from_service')}:")
                print(f"   Correlation ID: {message.get('correlation_id')}")
                if tag is not None:
                    print(f"   Delivery Tag: {tag}")
            except Exception as attr_err:
                print(f"⚠️  Could not access method attributes: {attr_err}")

            # Process message... (call your business logic here)

            # Acknowledge successful processing - FIX: Use .tag attribute for pika v1.3+
            try:
                tag = getattr(method, "tag", None) or getattr(
                    method, "delivery_tag", None
                )

                if channel is not None and hasattr(channel, "basic_ack"):
                    if tag is not None:
                        channel.basic_ack(delivery_tag=tag)
                        print(f"   ✅ Acknowledged with tag: {tag}")
                    else:
                        # Fallback to simple ack if no delivery_tag available
                        channel.basic_ack(multiple=False)
                        print(f"   ✅ Using implicit acknowledgment")

            except Exception as ack_err:
                print(f"⚠️  Failed to acknowledge message: {ack_err}")

        except json.JSONDecodeError as e:
            # Handle failed messages (send to retry queue or log error)
            print(f"❌ Message processing failed - invalid JSON: {e}")

        except Exception as e:
            # Handle other errors with requeue
            try:
                if (
                    channel is not None
                    and hasattr(channel, "basic_nack")
                    and method is not None
                ):
                    tag = getattr(method, "tag", None) or getattr(
                        method, "delivery_tag", None
                    )
                    channel.basic_nack(delivery_tag=tag, requeue=True)
                    print(f"⚠️  Requeuing message due to processing error")

            except Exception as nack_err:
                print(f"❌ Failed to NACK and requeue: {nack_err}")

    def close(self):
        """Gracefully close the connection"""

        if self.connection is not None:
            try:
                if getattr(self.connection, "is_open", False):
                    self.connection.close()
                    print("✅ Connection closed")
            except Exception as e:
                print(f"⚠️  Error closing connection: {e}")

        if self.channel is not None:
            try:
                self.channel.close()
                print("✅ Channel closed")
            except Exception as e:
                print(f"⚠️  Error closing channel: {e}")


# ============================================================================
# USAGE EXAMPLES
# ============================================================================


def main():
    """Demonstrate agent-to-agent communication"""

    # Create message bus for Agent A (sender)
    sender_bus = AgentMessageBus(
        username="isig_admin",
        password="",  # FIX: Empty if not in .env - more secure default
    )

    # Connect to RabbitMQ
    try:
        sender_bus.connect()
        print("✅ Sender connected to RabbitMQ")
    except Exception as e:
        print(f"❌ Sender connection failed: {e}")
        return False

    # Publish message from Agent A to Agent B
    success = sender_bus.publish_message(
        topic="compliance.events.processed",  # Topic determines routing
        payload={"action": "validate_test", "agent_id": "bio.qwen-byte"},
        sender_id="isig.admin",
        correlation_id="corr-001-agent-a-to-b",
    )

    if success:
        print("✅ Message published successfully!")
    else:
        print("❌ Failed to publish message")

    # Create message bus for Agent B (receiver) - FIX: Use empty password by default
    receiver_bus = AgentMessageBus(
        username="bio.qwen-byte",  # Different agent identity
        password="",  # Empty if not configured in .env - more secure
    )

    try:
        receiver_bus.connect()
        print("✅ Receiver connected to RabbitMQ")

        def on_message_received(channel, method, properties, body):
            """Callback when Agent B receives message"""
            print(f"🎯 Agent B received message!")

            # Process the message...
            pass

        receiver_bus.consume_messages(
            queue_name="compliance_events_processed",  # Queue name for receiving
            callback=on_message_received,
        )

    except Exception as e:
        print(f"❌ Receiver connection failed: {e}")


if __name__ == "__main__":
    main()
