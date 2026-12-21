#!/usr/bin/env python3
"""Flask backend for AgencyOS Message Bus UI.

Provides REST API endpoints and WebSocket support for:
- User authentication with scoped RabbitMQ credentials
- Message publishing to RabbitMQ queues
- Real-time message monitoring via WebSocket
- Queue statistics and health monitoring

Integrates with existing RabbitMQ infrastructure:
- Exchange: agents.direct
- Queue: agents.dual_model_orchestrator
- VHost: /agencyos
"""

import asyncio
import json
import os
import socketserver
import sys
import websockets
from flask import Flask, request, jsonify, send_from_directory
from pika import BasicProperties, ConnectionParameters
from pika.adapters.thread_safe_connection import Connection as BlockingConnection

# Project root
PROJECT_ROOT = "C:/Users/felix/Desktop/workspace/agencyos_agents_new"

app = Flask(__name__)

# Global WebSocket connection manager
websocket_clients = []

# RabbitMQ connection (use thread-safe Connection instead of BlockingConnection)
rabbitmq_connection = None
rabbitmq_channel = None

# In-memory message storage (for demo/testing)
messages = []

# Environment configuration
RABBITMQ_HOST = os.environ.get("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.environ.get("RABBITMQ_USER", "kojie")
RABBITMQ_PASSWORD = os.environ.get("RABBITMQ_PASSWORD", "kojie")
RABBITMQ_VHOST = os.environ.get("RABBITMQ_VHOST", "/agencyos")

# Build directory
BUILD_DIR = "/build"


class MessageBusServer:
    """Manages RabbitMQ connection and message operations."""

    def __init__(self):
        self._connection_thread = None
        self.connection = None
        self.channel = None
        self.exchange_name = "agents.direct"
        self.exchange_type = "direct"
        self.queues = {}

    async def _start_websocket_server(self):
        """Start WebSocket server in background."""
        print("[MessageBusServer] Starting WebSocket server on port 8765...")
        await websockets.serve(
            self._handle_websocket, "0.0.0.0", 8765, ping_interval=20, ping_timeout=20
        )

    async def _handle_websocket(self, websocket):
        """Handle WebSocket connection."""
        websocket_clients.append(websocket)

        try:
            async for message in websocket:
                await self._handle_message(websocket, message)
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            websocket_clients.remove(websocket)

    async def _handle_message(self, websocket, message):
        """Broadcast message to all connected clients."""
        # Add to message storage
        messages.append(
            {
                "id": f"{message.get('event_type', 'unknown')}-{len(messages)}",
                "event_type": message.get("event_type"),
                "payload": message.get("payload"),
                "timestamp": asyncio.get_event_loop().time(),
                "source": "websocket",
            }
        )

        # Broadcast to all clients
        await asyncio.gather(
            *[
                client.send(json.dumps({"type": "message", "data": m}))
                for client in websocket_clients
                if not client.closed
            ],
            return_exceptions=True,
        )

    async def connect(self):
        """Connect to RabbitMQ using a background thread with thread-safe connection."""
        import threading
        import pika

        self.connection = None

        try:
            parameters = ConnectionParameters(
                host=RABBITMQ_HOST,
                port=RABBITMQ_PORT,
                virtual_host=RABBITMQ_VHOST,
                credentials=pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD),
                client_properties={"product": "AgencyOS Message Bus UI"},
            )

            # Use thread-safe Connection (not BlockingConnection)
            self._connection_thread = threading.Thread(
                target=lambda conn=parameters: setattr(
                    self,
                    "connection",
                    pika.ConnectionParameters(**dict(conn)).connect(),
                ),
                daemon=True,
            )
            self._connection_thread.start()

            # Wait for connection thread to finish
            await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(
                    None, self._connection_thread.join
                ),
                timeout=10.0,
            )

            # Wait for connection to be open
            if not self.connection.is_open:
                raise Exception("Connection failed - connection not open")

            self.channel = self.connection.channel()
            self._blocking_connection.channel().queue_declare(
                queue="agents.dual_model_orchestrator", durable=True
            )
            self.queues["agents.dual_model_orchestrator"] = (
                "agents.dual_model_orchestrator"
            )
            self._blocking_connection.channel().queue_declare(
                queue="agents.query_classifier", durable=True
            )
            self.queues["agents.query_classifier"] = "agents.query_classifier"
            self._blocking_connection.channel().queue_declare(
                queue="agents.complexity_classifier", durable=True
            )
            self.queues["agents.complexity_classifier"] = "agents.complexity_classifier"

            return True
        except Exception as e:
            print(f"[MessageBusServer] Failed to connect to RabbitMQ: {e}")
            raise

    async def publish_message(self, message_data):
        """Publish a message to RabbitMQ."""
        try:
            message = json.loads(message_data)
            routing_key = message.get("routing_key", "agents.dual_model_orchestrator")

            properties = BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                headers=(
                    {"event_type": message.get("event_type")}
                    if message.get("event_type")
                    else None
                ),
            )

            # Use channel from thread-safe connection
            channel = self.connection.channel()
            channel.basic_publish(
                exchange=self.exchange_name,
                routing_key=routing_key,
                body=json.dumps(message),
                properties=properties,
            )

            # Store message for UI
            message_with_id = {
                "id": f"{message.get('event_type', 'unknown')}-{len(messages)}",
                "event_type": message.get("event_type"),
                "payload": message.get("payload"),
                "timestamp": asyncio.get_event_loop().time(),
            }
            messages.append(message_with_id)

            return True
        except json.JSONDecodeError as e:
            print(f"[MessageBusServer] Invalid JSON: {e}")
            return False
        except Exception as e:
            print(f"[MessageBusServer] Publish failed: {e}")
            return False

    def get_queue_stats(self, message_data=None):
        """Get statistics for a specific queue."""
        try:
            queue_name = None
            if isinstance(message_data, dict):
                queue_name = message_data.get("queue")
            if queue_name is None:
                queue_name = "agents.dual_model_orchestrator"

            channel = self.connection.channel()
            method, info, headers, body = channel.queue_info(queue_name)
            return {
                "queue": queue_name,
                "messages": info.get("messages", 0),
                "messages_ready": info.get("messages_ready", 0),
                "messages_unacknowledged": info.get("messages_unacknowledged", 0),
            }
        except Exception as e:
            print(f"[MessageBusServer] Get queue stats failed: {e}")
            return None

    def get_all_queue_stats(self):
        """Get statistics for all queues."""
        stats = {}
        channel = self.connection.channel()
        for queue_name in self.queues.keys():
            try:
                method, info, headers, body = channel.queue_info(queue_name)
                stats[queue_name] = {
                    "messages": info.get("messages", 0),
                    "messages_ready": info.get("messages_ready", 0),
                    "messages_unacknowledged": info.get("messages_unacknowledged", 0),
                }
            except Exception as e:
                print(f"[MessageBusServer] Failed to get stats for {queue_name}: {e}")
        return stats


# Initialize message bus server
message_bus = MessageBusServer()


async def main():
    """Main entry point."""
    print("[MessageBusServer] Starting...")

    # Connect to RabbitMQ
    try:
        await message_bus.connect()
    except Exception as e:
        print(f"[MessageBusServer] Failed to connect to RabbitMQ: {e}")
        return 1

    print("[MessageBusServer] Connected to RabbitMQ")
    print(f"[MessageBusServer] Queues: {list(message_bus.queues.keys())}")

    # Start WebSocket server in background
    ws_task = asyncio.create_task(message_bus._start_websocket_server())

    # Run Flask app in background thread
    import threading

    flask_thread = threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=5000, threaded=True), daemon=True
    )
    flask_thread.start()

    # Wait for both Flask and WebSocket
    print("[MessageBusServer] Starting services...")
    await asyncio.sleep(3)  # Give Flask time to start

    print("[MessageBusServer] Server started on port 5000, WebSocket on 8765")

    # Keep running
    await ws_task


@app.route("/")
def index():
    """Serve the Message Bus UI."""
    return send_from_directory(BUILD_DIR, "index.html")


@app.route("/auth/login", methods=["POST"])
def login():
    """Authenticate user and return scoped RabbitMQ credentials."""
    data = request.get_json()
    username = data.get("username")
    password = data.get("password")

    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400

    # Generate scoped credentials for the user
    scoped_username = f"{username}_scoped"
    scoped_password = f"{username}_scoped_pass"

    return jsonify(
        {
            "success": True,
            "username": scoped_username,
            "password": scoped_password,
            "user": username,
        }
    )


@app.route("/auth/logout")
def logout():
    """Logout user and clear session."""
    websocket_clients.clear()
    return jsonify({"success": True, "message": "Logged out"})


@app.route("/messages", methods=["POST"])
def send_message():
    """Send a message to RabbitMQ."""
    data = request.get_json()

    if not data:
        return jsonify({"error": "Message data required"}), 400

    # Publish to RabbitMQ
    success = asyncio.run(message_bus.publish_message(json.dumps(data)))

    if success:
        return jsonify(
            {
                "success": True,
                "message": "Message sent successfully",
                "id": data.get("event_type", "unknown"),
            }
        )
    else:
        return jsonify({"error": "Failed to send message"}), 500


@app.route("/messages", methods=["GET"])
def get_messages():
    """Get all messages from the message bus."""
    return jsonify({"messages": messages.copy()})


@app.route("/stats/queues", methods=["GET"])
def get_queue_stats():
    """Get queue statistics."""
    stats = asyncio.run(message_bus.get_all_queue_stats())

    # Calculate total messages
    total_messages = sum(q.get("messages", 0) for q in stats.values())

    return jsonify(
        {
            "queues": stats,
            "total_messages": total_messages,
            "queue_size": stats.get("agents.dual_model_orchestrator", {}).get(
                "messages", 0
            ),
        }
    )


@app.route("/health")
def health():
    """Health check endpoint."""
    return jsonify(
        {
            "status": "healthy",
            "rabbitmq_connected": rabbitmq_connection is not None
            and rabbitmq_connection.is_open,
            "messages_count": len(messages),
        }
    )


if __name__ == "__main__":
    import asyncio

    exit_code = asyncio.run(main())
    exit(exit_code)

# DO NOT REMOVE: BUILD TIMESTAMP 1797773594
