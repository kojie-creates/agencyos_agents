"""
Connectivity Tester - Quick verification of RabbitMQ connection
Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/test_utils/connectivity_tester.py
"""

import os
import pika
from pika.exceptions import AMQPConnectionError


def test_rabbitmq_connection():
    """Test RabbitMQ connectivity with proper error handling"""

    # Load environment parameters from .env - FIX: Use correct defaults
    rabbit_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "admin_1796787645"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),  # FIX: Empty if not provided
        "vhost": os.getenv("RABBITMQ_VHOST", "/ISIG_AgentGateway_v3"),
    }

    print("=" * 60)
    print("RabbitMQ Connectivity Test")
    print(f"Host: {rabbit_params['host']}:{rabbit_params['port']}")
    print(f"VHost: {rabbit_params['vhost']}")
    print(f"User: {rabbit_params['user']}")
    print("=" * 60)

    try:
        # Create connection parameters - FIX: Use correct vhost and empty password default
        credentials = pika.PlainCredentials(
            username=rabbit_params["user"],
            password=rabbit_params.get("password", ""),  # FIX: Safe get with default
        )

        params = pika.ConnectionParameters(
            host=rabbit_params["host"],
            port=rabbit_params["port"],
            virtual_host=rabbit_params["vhost"],
            credentials=credentials,
            heartbeat=300,
        )

        connection = pika.BlockingConnection(params)

        channel = connection.channel()

        # Test basic operations - FIX: Safe attribute access
        if hasattr(channel, "exchange_declare"):
            print("✅ Exchange declaration available")

            # Declare test exchange
            try:
                channel.exchange_declare(
                    exchange="test_exchange", exchange_type="direct", durable=True
                )
                print("✅ Test exchange declared successfully")
            except Exception as e:
                print(f"⚠️  Exchange may already exist: {e}")

        # Declare test queue - FIX: Safe attribute access
        if hasattr(channel, "queue_declare"):
            try:
                channel.queue_declare(queue="test_queue", durable=False)
                print("✅ Test queue declared successfully")
            except Exception as e:
                print(f"⚠️  Queue may already exist: {e}")

        # Publish test message - FIX: Safe attribute access for delivery_tag
        try:
            channel.basic_publish(
                exchange="test_exchange",
                routing_key="test_queue",
                body=json.dumps({"message": "Hello from RabbitMQ!"}).encode("utf-8"),
                properties=pika.BasicProperties(delivery_mode=2),
            )
            print("✅ Test message published successfully")
        except Exception as e:
            print(f"❌ Publish failed: {e}")

        # Acknowledge test - FIX: Use .tag attribute for pika v1.3+
        try:
            method, properties, body = channel.basic_get(
                queue="test_queue", auto_ack=False
            )

            if method is not None and body is not None:
                print("✅ Test message received successfully")

                # Acknowledge - FIX: Use .tag attribute safely
                tag = getattr(method, "tag", None) or getattr(
                    method, "delivery_tag", None
                )
                if tag is not None:
                    channel.basic_ack(delivery_tag=tag)
                    print(f"✅ Message acknowledged with tag: {tag}")
                else:
                    # Fallback to simple ack
                    channel.basic_ack(multiple=False)
                    print("✅ Using implicit acknowledgment")

        except Exception as e:
            print(f"⚠️  No message in queue or receive failed (this is OK): {e}")

        connection.close()

    except AMQPConnectionError as e:
        print(f"\n❌ RabbitMQ Connection Error:")
        print(f"   Host: {rabbit_params['host']}")
        print(f"   Port: {rabbit_params['port']}")
        print(f"   VHost: {rabbit_params['vhost']}")
        print(f"   User: {rabbit_params['user']}")
        print(f"\nPossible causes:")
        print("   1. RabbitMQ service not running")
        print("   2. Wrong host/port/vhost configuration")
        print("   3. Authentication failed (check credentials)")

    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")

    print("=" * 60)


if __name__ == "__main__":
    import json

    test_rabbitmq_connection()
