"""
Message Bus Client Entry Point Script (Async Non-Blocking)
Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/message_bus_client_entry.py
"""

import os
import json
import asyncio
import sys
from typing import Optional, Callable, Dict

# Add src to Python path for imports
sys.path.insert(0, "/src")

try:
    import pika
    from pika.adapters.asyncio_connection import AsyncConnection
    from pika.credentials import PlainCredentials

    class AgentMessageBusClient:
        """Secure message bus client for AI agent communication (ADR-002) - Async Non-Blocking"""

        def __init__(self):
            self.connection: Optional[AsyncConnection] = None
            self.channel = None

    async def connect(
        self,
        host=os.getenv("RABBITMQ_HOST", "localhost"),
        port=int(os.getenv("RABBITMQ_PORT", 5672)),
        username=os.getenv("RABBITMQ_DEFAULT_USER", "isig_admin"),
        password=os.getenv(
            "RABBITMQ_DEFAULT_PASS",
            "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f",
        ),
        vhost=os.getenv("RABBITMQ_VHOST", "/"),
    ):
        """Establish secure AMQP connection (async non-blocking) - Scoped user support (ADR-017)"""

        # Scoped user credentials with fallback (ADR-017 migration pattern)
        username = username or os.getenv("RABBITMQ_USER")
        password = password or os.getenv("RABBITMQ_PASSWORD", "")

        if not username:
            username = "isig_admin"
        elif not password:
            password = os.getenv("RABBITMQ_PASSWORD", "")

        credentials = PlainCredentials(username=username, password=password)

        params = pika.ConnectionParameters(
            host=host,
            port=port,
            virtual_host=vhost,
            credentials=credentials,
            heartbeat=300,
        )

        self.connection = AsyncConnection(params)
        await self.connection.connect()
        self.channel = await self.connection.channel()

        # Declare durable exchange for agent-to-agent routing
        EXCHANGE_NAME = "agents.direct"
        self.exchange_name = EXCHANGE_NAME

        print(
            f"[MESSAGE_BUS] Connected to RabbitMQ at {host}:{port} (vhost: {vhost})"
        )

    async def publish_message(
        self, topic: str, payload: dict, sender_id: Optional[str] = None
    ):
        """Publish message to agent-specific queue (async non-blocking)"""

        if self.connection is None or not getattr(
            self.connection, "is_open", False
        ):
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
                properties=pika.BasicProperties(
                    delivery_mode=2  # Persistent message
                ),
            )

            print(
                f"[MESSAGE_BUS] Published to {topic}: correlation_id={message_envelope['correlation_id']}"
            )
            return True

        except Exception as e:
            print(f"❌ Publish failed: {e}")
            return False

    async def close(self):
        """Gracefully close the connection (async)"""

        if self.connection is not None:
            try:
                await self.connection.close()
            except Exception as e:
                print(f"⚠️  Error closing connection: {e}")

    async def main():
        """Main entry point for message bus client service"""

        # Load environment variables
        rabbit_params = {
            "host": os.getenv("RABBITMQ_HOST", "localhost"),
            "port": int(os.getenv("RABBITMQ_PORT", 5672)),
            "user": os.getenv("RABBITMQ_USER", "isig_admin"),
            "password": os.getenv(
                "RABBITMQ_PASSWORD", "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f"
            ),
            "vhost": os.getenv("RABBITMQ_VHOST", "/"),
        }

        print("=" * 70)
        print("AGENCYOS MESSAGE BUS CLIENT SERVICE - BOOTSTRAP")
        print("Per ADR-002: Agent Runner Service (Decoupling Pattern)")
        print("=" * 70)

        try:
            # Create message bus client
            client = AgentMessageBusClient()

            # Connect to RabbitMQ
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

        # Run service loop (publish messages or wait for commands)
        try:
            while True:
                print("[MESSAGE_BUS] Waiting for publish commands...")
                await asyncio.sleep(30)  # Non-blocking sleep

        except KeyboardInterrupt:
            print("\n[MESSAGE_BUS] Shutting down gracefully...")

        finally:
            await client.close()

    if __name__ == "__main__":
        asyncio.run(main())

except Exception as e:
    print(f"❌ Fatal error in message bus client service: {e}")
    import traceback

    traceback.print_exc()
