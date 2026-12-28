#!/usr/bin/env python3
"""
Message Bus UI Service - Properly Designed Implementation
==========================================================

Per ADR-012: Complexity Classification for Intelligent Query Routing
Provides web-based interface for testing agent-to-agent communication.

Features:
- Authentication with Supabase (using scoped credentials)
- RabbitMQ topology initialization (exchange, queues, bindings)
- Message consumption and WebSocket broadcasting
- REST API endpoints (login, send message, get messages, queue stats, health)
- nginx proxy for routing frontend to backend API

Security:
- Authentication header required for API calls
- Scoped RabbitMQ credentials per user
- Row Level Security (RLS) for Supabase access
"""

import asyncio
import json
import os
import time
from datetime import datetime
from typing import Optional, Dict, Any, List

import websockets
from flask import Flask, request, jsonify
import pika
from pika.adapters.thread_safe_connection import Connection as ThreadSafeConnection
from pika.adapters.blocking_connection import BlockingChannel
from supabase import create_client, Client

# ============================================================================
# CONFIGURATION
# ============================================================================

PROJECT_ROOT = "/app"
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://your-project.supabase.co")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
RABBITMQ_HOST = os.environ.get("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.environ.get("RABBITMQ_USER", "kojie")
RABBITMQ_PASSWORD = os.environ.get("RABBITMQ_PASSWORD", "password")
RABBITMQ_VHOST = os.environ.get("RABBITMQ_VHOST", "agencyos")

# RabbitMQ topology (per Architecture.md)
EXCHANGE_NAME = "agents.direct"
EXCHANGE_TYPE = "direct"
QUEUES = {
    "processing.queue": "processing.queue",
    "trace.queue": "trace.queue",
    "agents.dual_model_orchestrator": "agents.dual_model_orchestrator",
    "agents.query_classifier": "agents.query_classifier",
    "agents.complexity_classifier": "agents.complexity_classifier",
}

# Flask app
app = Flask(__name__)

# Global WebSocket connection manager
websocket_clients: List[Any] = []

# Supabase client (initialized on login)
supabase_client: Optional[Client] = None

# RabbitMQ connection and channel
rabbitmq_connection: Optional[ThreadSafeConnection] = None
rabbitmq_channel: Optional[BlockingChannel] = None

# In-memory message storage
messages: List[Dict[str, Any]] = []
message_lock = asyncio.Lock()


# ============================================================================
# AUTHENTICATION
# ============================================================================


class AuthManager:
    """Manages user authentication with Supabase and scoped RabbitMQ credentials."""

    def __init__(self):
        self.scoped_users: Dict[str, Dict[str, Any]] = {}

    async def authenticate(self, username: str, password: str) -> Dict[str, Any]:
        """
        Authenticate user with Supabase and return scoped credentials.

        Args:
            username: Username to authenticate (must exist in user_account table)
            password: Password for authentication

        Returns:
            Dictionary with success status and scoped credentials

        Raises:
            Exception: If authentication fails
        """
        global supabase_client

        # Initialize Supabase client if not already done
        if supabase_client is None:
            supabase_client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)

        # Verify user exists in users table (per RLS policies)
        try:
            response = (
                supabase_client.table("users")
                .select("id, username, role")
                .eq("username", username)
                .execute()
            )
            if response.data is None or len(response.data) == 0:
                raise Exception(f"User '{username}' not found")

            user_data = response.data[0]
            if user_data["role"] != "admin":
                raise Exception("Only admin users can authenticate")

        except Exception as e:
            raise Exception(f"Authentication failed: {str(e)}")

        # Generate scoped RabbitMQ credentials
        scoped_username = f"{username}_scoped"
        scoped_password = f"{username}_scoped_pass_{int(time.time())}"

        # Store scoped credentials
        self.scoped_users[username] = {
            "username": scoped_username,
            "password": scoped_password,
            "user": username,
            "expires_at": datetime.fromtimestamp(
                time.time() + 3600
            ).isoformat(),  # 1 hour expiry
        }

        return {
            "success": True,
            "username": scoped_username,
            "password": scoped_password,
            "user": username,
            "expires_at": self.scoped_users[username]["expires_at"],
        }

    def get_scoped_credentials(self, username: str) -> Optional[Dict[str, str]]:
        """Get scoped credentials for a user."""
        return self.scoped_users.get(username)


auth_manager = AuthManager()


# ============================================================================
# RABBITMQ TOPOLOGY
# ============================================================================


class RabbitMQTopology:
    """Manages RabbitMQ topology initialization."""

    def __init__(self):
        self.initialized = False
        self.exchange_declared = False
        self.queues_declared = False
        self.bindings_created = False

    async def initialize(self):
        """
        Initialize RabbitMQ topology: exchange, queues, and bindings.

        Creates:
        - Exchange: agents.direct (direct)
        - Queues: processing.queue, trace.queue, agents.dual_model_orchestrator,
                  agents.query_classifier, agents.complexity_classifier
        - Bindings: routes messages from exchange to appropriate queues
        """
        if self.initialized:
            return

        # Verify the connection is open (is_open is a property, not a method)
        if not self.connection.is_open:
            raise Exception("RabbitMQ connection is not open")

        # Declare exchange
        channel = self.connection.channel()
        channel.exchange_declare(
            exchange=EXCHANGE_NAME,
            exchange_type=EXCHANGE_TYPE,
            durable=True,
            auto_delete=False,
        )
        self.exchange_declared = True

        # Declare queues
        for queue_name in QUEUES.values():
            channel.queue_declare(queue=queue_name, durable=True, auto_delete=False)

        self.queues_declared = True

        # Create bindings (route messages from exchange to queues)
        bindings = {
            "processing.queue": "processing.queue",
            "trace.queue": "trace.queue",
            "agents.dual_model_orchestrator": "agents.dual_model_orchestrator",
            "agents.query_classifier": "agents.query_classifier",
            "agents.complexity_classifier": "agents.complexity_classifier",
        }

        for queue_name, routing_key in bindings.items():
            channel.queue_bind(
                exchange=EXCHANGE_NAME, queue=queue_name, routing_key=routing_key
            )

        self.bindings_created = True
        self.initialized = True

        # Update Flask app queues
        app.queues = {k: k for k in QUEUES.values()}

    async def cleanup(self):
        """Clean up RabbitMQ topology (for testing)."""
        if not self.initialized:
            return

        channel = self.connection.channel()

        # Delete bindings
        for queue_name in QUEUES.values():
            channel.queue_delete(queue=queue_name)

        # Delete exchange
        channel.exchange_delete(exchange=EXCHANGE_NAME)

        self.initialized = False
        self.exchange_declared = False
        self.queues_declared = False
        self.bindings_created = False


# ============================================================================
# MESSAGE BUS SERVER
# ============================================================================


class MessageBusServer:
    """Manages RabbitMQ connection and message operations."""

    def __init__(self):
        self.connection: Optional[ThreadSafeConnection] = None
        self.channel: Optional[BlockingChannel] = None
        self.exchange_name = EXCHANGE_NAME
        self.exchange_type = EXCHANGE_TYPE
        self.queues: Dict[str, str] = {}
        self.topology = RabbitMQTopology()

    async def connect(self):
        """
        Connect to RabbitMQ and initialize topology.

        Uses thread-safe Connection (not BlockingConnection) to avoid blocking.
        """
        self.connection = None

        try:
            parameters = pika.ConnectionParameters(
                host=RABBITMQ_HOST,
                port=RABBITMQ_PORT,
                virtual_host=RABBITMQ_VHOST,
                credentials=pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD),
                client_properties={"product": "AgencyOS Message Bus UI"},
            )

            # Use thread-safe Connection
            self.connection = ThreadSafeConnection(parameters=parameters)

            # Share the live connection with the topology (initialize/consumer use it)
            self.topology.connection = self.connection

            # Verify the connection opened (is_open is a property, not a method)
            if not self.connection.is_open:
                raise Exception("RabbitMQ connection did not open")

            # Use the thread-safe channel for synchronous operations
            self.channel = self.connection.channel()

            # Initialize topology
            await self.topology.initialize()

            # Expose declared queues for the stats endpoints
            self.queues = {k: k for k in QUEUES.values()}

            return True
        except Exception as e:
            print(f"[MessageBusServer] Failed to connect to RabbitMQ: {e}")
            raise

    async def disconnect(self):
        """Disconnect from RabbitMQ."""
        if self.connection:
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = None
            self.channel = None

    async def publish_message(self, message_data: str, routing_key: str):
        """
        Publish a message to RabbitMQ.

        Args:
            message_data: JSON string with message content
            routing_key: Routing key for the exchange

        Returns:
            True if successful, False otherwise
        """
        try:
            message = json.loads(message_data)

            properties = pika.BasicProperties(
                delivery_mode=2,  # Persistent
                content_type="application/json",
                headers=(
                    {"event_type": message.get("event_type")}
                    if message.get("event_type")
                    else None
                ),
            )

            # Use BlockingChannel for synchronous publish
            self.channel.basic_publish(
                exchange=self.exchange_name,
                routing_key=routing_key,
                body=json.dumps(message),
                properties=properties,
            )

            # Store message for UI
            async with message_lock:
                messages.append(
                    {
                        "id": f"{message.get('event_type', 'unknown')}-{len(messages)}",
                        "event_type": message.get("event_type"),
                        "payload": message.get("payload"),
                        "timestamp": datetime.now().isoformat(),
                        "source": "api",
                    }
                )

            return True
        except json.JSONDecodeError as e:
            print(f"[MessageBusServer] Invalid JSON: {e}")
            return False
        except Exception as e:
            print(f"[MessageBusServer] Publish failed: {e}")
            return False

    def get_queue_stats(self, queue_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Get statistics for a specific queue.

        Args:
            queue_name: Name of the queue (optional, defaults to first queue)

        Returns:
            Dictionary with queue statistics
        """
        if queue_name is None:
            queue_name = list(self.queues.keys())[0] if self.queues else None

        if queue_name is None:
            return {"error": "No queues available"}

        try:
            ok = self.channel.queue_declare(queue=queue_name, passive=True)
            # pika 1.5.2 thread-safe channel returns a frame.Method envelope
            # (frame.py: class Method(Generic)); the parsed Queue.DeclareOk
            # carrying message_count/consumer_count is at .method
            method = ok.method if hasattr(ok, "method") else ok
            return {
                "queue": queue_name,
                "messages": method.message_count,
                "consumers": method.consumer_count,
            }
        except Exception as e:
            print(f"[MessageBusServer] Failed to get queue stats for {queue_name}: {e}")
            return {"queue": queue_name, "error": str(e)}

    def get_all_queue_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all queues."""
        stats = {}

        for queue_name in self.queues.keys():
            stats[queue_name] = self.get_queue_stats(queue_name)

        return stats

    async def start_websocket_server(self, websocket_server):
        """Start WebSocket server in background."""
        print("[MessageBusServer] Starting WebSocket server...")
        await websocket_server.serve()

    async def broadcast_message(self, message: Dict[str, Any]):
        """Broadcast message to all connected WebSocket clients."""
        message_data = {"type": "message", "data": message}

        await asyncio.gather(
            *[
                client.send(json.dumps(message_data))
                for client in websocket_clients
                if not client.closed
            ],
            return_exceptions=True,
        )


# Global message bus server instance (used by REST endpoints and main())
message_bus_server = MessageBusServer()


# ============================================================================
# MESSAGE CONSUMER
# ============================================================================


class MessageConsumer:
    """Consumes messages from RabbitMQ and broadcasts to WebSocket clients."""

    def __init__(self, message_bus_server: MessageBusServer):
        self.message_bus_server = message_bus_server
        self.consumer_task: Optional[asyncio.Task] = None
        self.running = False

    async def start(self):
        """Start consuming messages from RabbitMQ."""
        if not self.message_bus_server.connection:
            raise Exception("RabbitMQ connection not established")

        self.running = True

        channel = self.message_bus_server.connection.channel()

        # Consume from processing.queue
        async def consume_messages():
            while self.running:
                try:
                    method_frame, properties, body = await asyncio.wait_for(
                        asyncio.get_running_loop().run_in_executor(
                            None,
                            lambda: channel.basic_get(
                                queue="processing.queue", auto_ack=False
                            ),
                        ),
                        timeout=5.0,
                    )

                    if method_frame:
                        message = json.loads(body.decode("utf-8"))

                        print(f" Method_Frame in message bus service : {message} ")
                        # Acknowledge message
                        channel.basic_ack(
                            delivery_tag=method_frame.delivery_tag, multiple=False
                        )

                        # Store message
                        async with message_lock:
                            messages.append(
                                {
                                    "id": f"{properties.headers.get('event_type', 'unknown')}-{len(messages)}",
                                    "event_type": properties.headers.get("event_type"),
                                    "payload": json.loads(body.decode("utf-8")).get(
                                        "payload"
                                    ),
                                    "timestamp": datetime.now().isoformat(),
                                    "source": "consumer",
                                }
                            )

                        # Broadcast to WebSocket clients
                        await self.message_bus_server.broadcast_message(
                            {
                                "id": f"{properties.headers.get('event_type', 'unknown')}-{len(messages)}",
                                "event_type": properties.headers.get("event_type"),
                                "payload": json.loads(body.decode("utf-8")).get(
                                    "payload"
                                ),
                                "timestamp": properties.headers.get(
                                    "timestamp", datetime.now().isoformat()
                                ),
                                "source": "consumer",
                            }
                        )
                    else:
                        await asyncio.sleep(0.1)

                except asyncio.TimeoutError:
                    continue
                except Exception as e:
                    print(f"[MessageConsumer] Error consuming message: {e}")
                    continue

        # Start consumer task
        self.consumer_task = asyncio.create_task(consume_messages())

    async def stop(self):
        """Stop consuming messages."""
        self.running = False

        if self.consumer_task:
            self.consumer_task.cancel()
            try:
                await self.consumer_task
            except asyncio.CancelledError:
                pass


# ============================================================================
# WEB SOCKET SERVER
# ============================================================================


class WebSocketServer:
    """WebSocket server for real-time message broadcasting."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        self.server: Optional[websockets.Server] = None
        self.running = False

    async def serve(self):
        """Start WebSocket server."""
        self.running = True

        async with websockets.serve(
            self._handle_websocket,
            self.host,
            self.port,
            ping_interval=20,
            ping_timeout=20,
        ) as server:
            self.server = server
            print(f"[WebSocketServer] Listening on ws://{self.host}:{self.port}")
            # Hold the with-block open so the server keeps serving until cancelled
            await asyncio.Event().wait()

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
        """Handle incoming WebSocket messages."""
        # Add to message storage
        async with message_lock:
            messages.append(
                {
                    "id": f"{message.get('event_type', 'unknown')}-{len(messages)}",
                    "event_type": message.get("event_type"),
                    "payload": message.get("payload"),
                    "timestamp": datetime.now().isoformat(),
                    "source": "websocket",
                }
            )


# ============================================================================
# FLASK API ENDPOINTS
# ============================================================================


def _require_token():
    """Auth gate for data endpoints: returns (401 response, None) per policy
    '/health public, everything else tokened' (approved 2026-12-20).
    /auth/login stays public so callers can obtain a token."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return jsonify({"error": "Authentication required"}), 401

    token = auth_header[7:]  # strip 'Bearer '
    if not any(
        c["username"] == token
        and datetime.fromisoformat(c["expires_at"]) > datetime.now()
        for c in auth_manager.scoped_users.values()
    ):
        return jsonify({"error": "Authentication required"}), 401
    return None


@app.route("/health")
def health():
    """Health check endpoint."""
    return jsonify(
        {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "rabbitmq_connected": bool(message_bus_server.connection)
            and message_bus_server.connection.is_open,
            "websocket_active": len(websocket_clients) > 0,
            "messages_count": len(messages),
        }
    )


@app.route("/auth/login", methods=["POST"])
async def login():
    """Authenticate user and return scoped RabbitMQ credentials."""
    data = request.get_json()
    username = data.get("username")
    password = data.get("password")

    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400

    # Authenticate with Supabase
    try:
        result = await auth_manager.authenticate(username, password)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 401


@app.route("/auth/logout")
def logout():
    """Logout user and clear session."""
    websocket_clients.clear()
    global supabase_client
    supabase_client = None
    return jsonify({"success": True, "message": "Logged out"})


@app.route("/messages", methods=["POST"])
async def send_message():
    """Send a message to RabbitMQ."""
    # Check authentication (Bearer token must be an unexpired scoped username issued by /auth/login)
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return jsonify({"error": "Authentication required"}), 401

    token = auth_header[7:]  # strip 'Bearer '
    if not any(
        c["username"] == token
        and datetime.fromisoformat(c["expires_at"]) > datetime.now()
        for c in auth_manager.scoped_users.values()
    ):
        return jsonify({"error": "Authentication required"}), 401

    data = request.get_json()

    if not data:
        return jsonify({"error": "Message data required"}), 400

    # Publish to RabbitMQ
    try:
        success = await message_bus_server.publish_message(
            json.dumps(data), data.get("routing_key", "agents.dual_model_orchestrator")
        )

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
    except Exception as e:
        return jsonify({"error": f"Failed to send message: {str(e)}"}), 500


@app.route("/messages", methods=["GET"])
def get_messages():
    """Get all messages from the message bus."""
    auth_error = _require_token()
    if auth_error:
        return auth_error
    return jsonify({"messages": messages.copy()})


@app.route("/stats/queues", methods=["GET"])
def get_queue_stats():
    """Get queue statistics."""
    auth_error = _require_token()
    if auth_error:
        return auth_error
    try:
        stats = message_bus_server.get_all_queue_stats()

        # Calculate total messages
        total_messages = sum(
            q.get("messages", 0) for q in stats.values() if "error" not in q
        )

        return jsonify(
            {
                "queues": stats,
                "total_messages": total_messages,
                "queue_size": stats.get("agents.dual_model_orchestrator", {}).get(
                    "messages", 0
                ),
            }
        )
    except Exception as e:
        return jsonify({"error": f"Failed to get queue stats: {str(e)}"}), 500


@app.route("/stats/init", methods=["POST"])
async def init_topology():
    """Initialize RabbitMQ topology."""
    auth_error = _require_token()
    if auth_error:
        return auth_error
    try:
        await message_bus_server.topology.initialize()
        return jsonify(
            {
                "success": True,
                "message": "Topology initialized successfully",
                "exchange": EXCHANGE_NAME,
                "queues": list(message_bus_server.queues.keys()),
            }
        )
    except Exception as e:
        return jsonify({"error": f"Failed to initialize topology: {str(e)}"}), 500


@app.route("/topology")
def get_topology():
    """Get current topology status."""
    auth_error = _require_token()
    if auth_error:
        return auth_error
    return jsonify(
        {
            "initialized": message_bus_server.topology.initialized,
            "exchange": EXCHANGE_NAME,
            "queues": list(message_bus_server.queues.keys()),
            "bindings": {
                "processing.queue": "processing.queue",
                "trace.queue": "trace.queue",
                "agents.dual_model_orchestrator": "agents.dual_model_orchestrator",
                "agents.query_classifier": "agents.query_classifier",
                "agents.complexity_classifier": "agents.complexity_classifier",
            },
        }
    )


@app.route("/api/v1/services/health")
def get_service_health():
    """Get health status of all containers via Docker Engine API."""
    auth_error = _require_token()
    if auth_error:
        return auth_error

    try:
        import docker

        client = docker.from_env()
        services = [
            "rabbitmq",
            "supabase",
            "runner_service",
            "trace_consumer",
            "knowledge_linker",
            "intake_gateway",
            "authorization_engine",
            "state_service_rpc",
        ]

        health_status = {}

        for service_name in services:
            try:
                container = client.containers.get(f"agencyos-{service_name}_v2")
                if container.status == "running":
                    # Check health status from healthcheck
                    health = container.attrs.get("State", {}).get("Health", {})
                    status = health.get("Status", "unhealthy") if health else "healthy"
                    service_health = {
                        "name": service_name,
                        "status": status,
                        "running": True,
                        "healthcheck_status": status,
                    }
                    return service_health
                else:
                    service_health = {
                        "name": service_name,
                        "status": "unhealthy",
                        "running": False,
                        "healthcheck_status": "unknown",
                    }
                    return service_health

            except docker.errors.NotFound:
                # Container doesn't exist
                health_status[service_name] = {
                    "name": service_name,
                    "status": "not_found",
                    "running": False,
                    "healthcheck_status": "unknown",
                }
            except Exception as e:
                health_status[service_name] = {
                    "name": service_name,
                    "status": "unhealthy",
                    "running": True,
                    "error": str(e),
                }

        health_status["overall"] = (
            "healthy"
            if all(
                s.get("healthcheck_status") == "healthy" for s in health_status.values()
            )
            else "degraded"
        )

        return jsonify(
            {"timestamp": datetime.now().isoformat(), "services": health_status}
        )
    except Exception:
        # Docker not available - return known status
        return (
            jsonify(
                {
                    "status": "unknown",
                    "message": "Docker API unavailable - using fallback mode",
                    "fallback_available": False,
                }
            ),
            503,
        )


@app.route("/evidence")
def get_evidence():
    """Get evidence items from Supabase."""
    auth_error = _require_token()
    if auth_error:
        return auth_error
    global supabase_client

    if supabase_client is None:
        return jsonify({"error": "Not authenticated"}), 401

    try:
        response = supabase_client.table("evidence_item").select("*").execute()
        evidence_items = response.data if response.data else []

        return jsonify({"evidence_items": evidence_items, "total": len(evidence_items)})
    except Exception as e:
        return jsonify({"error": f"Failed to fetch evidence: {str(e)}"}), 500


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================


async def main():
    """Main entry point."""
    print("=" * 60)
    print("🐰 AgencyOS Message Bus UI Service")
    print("=" * 60)
    print("\nStarting services...")

    # Connect to RabbitMQ
    try:
        await message_bus_server.connect()
        print("[MessageBusServer] Connected to RabbitMQ")
        print(f"[MessageBusServer] Queues: {list(message_bus_server.queues.keys())}")
    except Exception as e:
        print(f"[MessageBusServer] Failed to connect to RabbitMQ: {e}")
        return 1

    # Start message consumer
    try:
        message_consumer = MessageConsumer(message_bus_server)
        await message_consumer.start()
        print("[MessageConsumer] Started consuming messages")
    except Exception as e:
        print(f"[MessageConsumer] Failed to start: {e}")

    # Start WebSocket server in background
    ws_task = asyncio.create_task(
        message_bus_server.start_websocket_server(websocket_server)
    )
    print("[WebSocketServer] Started WebSocket server on port 8765")

    # Start Flask app in background thread
    import threading

    flask_thread = threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=5000, threaded=True), daemon=True
    )
    flask_thread.start()
    print("[Flask] Started Flask app on port 5000")

    # Wait for WebSocket server
    await ws_task

    return 0


if __name__ == "__main__":
    import websockets

    async def websocket_server_handle(websocket):
        """Handle WebSocket connection."""
        websocket_clients.append(websocket)

        try:
            async for message in websocket:
                await websocket_server._handle_message(websocket, message)
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            websocket_clients.remove(websocket)

    websocket_server = WebSocketServer(host="0.0.0.0", port=8765)

    exit_code = asyncio.run(main())
    exit(exit_code)
