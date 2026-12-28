"""
Dual Model Orchestrator Service Entry Point (Message Bus Integration)
Per ADR-012: Complexity Classification for Intelligent Query Routing
Integrates with existing message bus infrastructure (RabbitMQ)

This service publishes routing decisions to the message bus for consumption by other services.
"""

import os
import sys
import json
import asyncio
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Dict, Any
import pika
from pika import ConnectionParameters, PlainCredentials

# Add project root to path
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)


from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
from src.services.agent_messaging.topology import EXCHANGE_DIRECT
from src.services.health.health_check_service import HealthCheckService

# from src.services.dual_model.task_router import TaskRouter


class DualModelOrchestratorService:
    """
    Service that publishes routing decisions to the message bus.

    This service listens for incoming queries and publishes routing decisions
    to the message bus for consumption by downstream services.
    """

    def __init__(self):
        self.connection = None
        self.channel = None
        self.exchange_name = EXCHANGE_DIRECT
        self.routing_queue = "agents.dual_model_orchestrator"
        self.query_queue = "agents.dual_model_orchestrator.queries"
        self.get_health_service = HealthCheckService.readiness_check

        # print(f"get health service : {_health_service_instance} ")

        self.health_monitor = "`${_health_service_instance}`"

        print(f" self.health_monitor : {self.health_monitor}")

        # Initialize router and health monitor (model names + threshold from env)
        # self.router = TaskRouter(
        #     orchestrator_model=os.getenv("ORCHESTRATOR_MODEL", "Qwen3.5-9B-Q4_K_M"),
        #     worker_model=os.getenv("WORKER_MODEL", "LFM2.5-1.2B-Instruct"),
        #     semantic_threshold=float(os.getenv("SEMANTIC_THRESHOLD", "0.6")),
        # )

        self.health_monitor = HealthCheckService.mro()
        print(f"self.mro : {self.health_monitor} ")

    """Establish connection to RabbitMQ."""

    def connect(self):

        try:
            credentials = PlainCredentials(
                username=os.environ["RABBITMQ_DEFAULT_USER"],
                password=os.environ["RABBITMQ_DEFAULT_PASS"],
            )

            params = ConnectionParameters(
                host=os.getenv("RABBITMQ_HOST", "rabbitmq"),
                port=int(os.getenv("RABBITMQ_PORT", "5672")),
                virtual_host=os.getenv("RABBITMQ_VHOST", "agencyos"),
                credentials=credentials,
                heartbeat=300,
            )

            self.connection = pika.BlockingConnection(params)
            self.channel = self.connection.channel()

            # Declare exchange and queue
            self.channel.exchange_declare(
                exchange=self.exchange_name, exchange_type="direct", durable=True
            )

            self.channel.queue_declare(queue=self.routing_queue, durable=True)
            self.channel.queue_declare(queue=self.query_queue, durable=True)
            self.channel.queue_bind(
                queue=self.query_queue,
                exchange=self.exchange_name,
                routing_key=self.query_queue,
            )

            print(
                f"[DUAL-MODEL-ORCHESTRATOR] Connected to RabbitMQ at {os.getenv('RABBITMQ_HOST', 'rabbitmq')}"
            )
            return True

        except Exception as e:
            print(f"[DUAL-MODEL-ORCHESTRATOR] Connection failed: {e}")
            return False

    async def classify_and_route(self, query: str) -> Dict[str, Any]:
        """
        Classify query complexity and route to appropriate model.

        Args:
            query: The input query string

        Returns:
            Dictionary with routing decision and evidence packet
        """

        try:
            # Check health before processing
            alerts = self.health_monitor.check_health_alerts()

            if alerts:
                print("[DUAL-MODEL-ORCHESTRATOR] Health alerts detected!")
                for alert in alerts:
                    print(f"  Warning {alert}")

            # Classify the query
            decision = self.router.classify_task(query)

            # Route to appropriate model
            target_model, _ = self.router.route_query(query)

            # Get response from target model
            response, latency_ms = await self._call_model(target_model, query)

            # Create evidence packet (canonical AgencyOSMessageEnvelope v1.0)
            packet_id = f"DUAL-{uuid.uuid4()}"
            packet = AgencyOSMessageEnvelope(
                envelope_version="1.0.0",
                message_id=packet_id,
                correlation_id=packet_id,
                from_service="dual-model-orchestrator",
                to_service="dual-model-consumer",
                created_at=datetime.now(timezone.utc).isoformat(),
                message_content={
                    "query": query[:500],
                    "response": response[:2000],
                    "routing_decision": {
                        "target_model": target_model,
                        "complexity": decision.complexity,
                        "confidence": decision.confidence,
                        "reason": decision.reason,
                    },
                    "latency_ms": latency_ms,
                },
            )

            # Store evidence packet (canonical envelope has no to_file method)
            os.makedirs("evidence/dual-model/packets", exist_ok=True)
            with open(
                f"evidence/dual-model/packets/{packet.message_id}.json", "w"
            ) as f:
                json.dump(asdict(packet), f, indent=2)

            # Prepare routing event for message bus
            routing_event = {
                "type": "routing_decision",
                "correlation_id": packet.message_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "query_hash": hash(query) % 1000000,  # Simple hash for grouping
                "routing_decision": {
                    "target_model": target_model,
                    "complexity_score": decision.confidence,
                    "is_complex": decision.complexity,
                    "reason": decision.reason,
                },
                "metrics": {
                    "latency_ms": latency_ms,
                    "health_status": "healthy" if not alerts else "degraded",
                },
            }

            return {
                "success": True,
                "decision": decision,
                "response": response,
                "packet_id": packet.message_id,
                "routing_event": routing_event,
            }

        except Exception as e:
            print(f"[DUAL-MODEL-ORCHESTRATOR] Classification failed: {e}")
            return {
                "success": False,
                "error": str(e),
            }

    async def _call_model(self, model_name: str, prompt: str):
        """Call the appropriate model (placeholder for actual inference)."""
        # This would integrate with your Unsloth Studio API
        # For now, return a placeholder response

        print(f"[DUAL-MODEL-ORCHESTRATOR] Calling {model_name}...")

        # Simulate inference time
        await asyncio.sleep(0.1)  # Placeholder for actual inference

        if "LFM" in model_name:
            latency = 0.150  # ~150ms for worker model
        else:
            latency = 0.850  # ~850ms for orchestrator model

        return (
            f"Response from {model_name}: This is a placeholder response for the query.",
            latency,
        )

    async def publish_routing_event(self, routing_event: Dict[str, Any]):
        """Publish routing decision to message bus."""
        try:
            channel = self.channel
            if self.connection and self.connection.is_open and channel is not None:
                body = json.dumps(routing_event).encode("utf-8")

                channel.basic_publish(
                    exchange=self.exchange_name,
                    routing_key=self.routing_queue,
                    body=body,
                    properties=pika.BasicProperties(
                        delivery_mode=2,  # Persistent
                        content_type="application/json",
                    ),
                )

                print(
                    f"[DUAL-MODEL-ORCHESTRATOR] Published routing event: {routing_event['correlation_id']}"
                )
                return True
            else:
                print("[DUAL-MODEL-ORCHESTRATOR] Connection or channel not available")
                return False

        except Exception as e:
            print(f"[DUAL-MODEL-ORCHESTRATOR] Publish failed: {e}")
            return False

    def get_routing_stats(self, recent_queries: list[str] | None = None):
        """Get routing statistics."""
        try:
            if recent_queries is None:
                recent_queries = [
                    "What is the capital of France?",
                    "Analyze the impact of climate change on polar ecosystems",
                    "Explain how machine learning works",
                    "Write a Python function to sort a list",
                    "First, define the problem. Then, propose a solution.",
                ]

            stats = self.router.get_routing_stats(recent_queries)

            return {
                "total": stats["total"],
                "simple": stats["simple"],
                "complex": stats["complex"],
                "worker_utilization": f"{stats['simple'] / stats['total'] * 100:.1f}%",
                "orchestrator_utilization": f"{stats['complex'] / stats['total'] * 100:.1f}%",
            }
        except Exception as e:
            print(f"[DUAL-MODEL-ORCHESTRATOR] Stats calculation failed: {e}")
            return None


def main():
    """Main entry point: listen for incoming queries and publish routing decisions."""

    print("=" * 60)
    print("DUAL-MODEL ORCHESTRATOR SERVICE")
    print("=" * 60)

    service = DualModelOrchestratorService()
    if not service.connect():
        print("[DUAL-MODEL-ORCHESTRATOR] Failed to connect to RabbitMQ")
        return

    channel = service.channel
    if channel is None:
        print("[DUAL-MODEL-ORCHESTRATOR] RabbitMQ channel is unavailable")
        return

    def on_message(ch, method, properties, body):
        query = body.decode("utf-8")
        print(f"\n[PROCESSING] Query: {query[:50]}...")
        try:
            result = asyncio.run(service.classify_and_route(query))
            if result["success"]:
                decision = result["decision"]
                print(f"  Target Model: {decision.target_model}")
                print(f"  Confidence: {decision.confidence:.2f}")
                print(f"  Packet ID: {result['packet_id']}")
                asyncio.run(service.publish_routing_event(result["routing_event"]))
            else:
                print(f"  Error: {result.get('error', 'Unknown error')}")
        except Exception as e:
            print(f"[DUAL-MODEL-ORCHESTRATOR] Processing failed: {e}")
        finally:
            ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(
        queue=service.query_queue,
        on_message_callback=on_message,
        auto_ack=False,
    )

    print(
        f"[DUAL-MODEL-ORCHESTRATOR] Listening for queries on '{service.query_queue}'..."
    )
    channel.start_consuming()


if __name__ == "__main__":
    main()
