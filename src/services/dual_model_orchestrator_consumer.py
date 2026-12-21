"""
Dual Model Orchestrator Consumer (Message Bus Listener)
Per ADR-012: Complexity Classification for Intelligent Query Routing

This consumer listens for routing decisions published by the orchestrator service
and can forward them to downstream consumers or store for analysis.
"""

import os
import sys
import json
import asyncio
from datetime import datetime, timezone
from typing import Optional, Dict, Any
import pika
from pika import ConnectionParameters, PlainCredentials

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.services.agent_messaging.topology import EXCHANGE_DIRECT


class DualModelOrchestratorConsumer:
    """
    Consumer that listens for routing decisions from the message bus.
    
    This consumer can be used by other services to:
    - Monitor routing patterns
    - Aggregate routing statistics
    - Alert on routing anomalies
    - Forward routing decisions to audit systems
    """

    def __init__(self):
        self.connection = None
        self.channel = None
        self.exchange_name = EXCHANGE_DIRECT
        self.routing_queue = "agents.dual_model_orchestrator"
        
        # Statistics tracking
        self.stats = {
            "total_routing_decisions": 0,
            "worker_routed": 0,
            "orchestrator_routed": 0,
            "last_seen": None,
        }

    def connect(self):
        """Establish connection to RabbitMQ."""
        try:
            credentials = PlainCredentials(
                username=os.environ["RABBITMQ_DEFAULT_USER"],
                password=os.environ["RABBITMQ_DEFAULT_PASS"]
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
                exchange=self.exchange_name,
                exchange_type='direct',
                durable=True
            )
            
            self.channel.queue_declare(
                queue=self.routing_queue,
                durable=True
            )
            
            self.channel.queue_bind(
                queue=self.routing_queue,
                exchange=self.exchange_name,
                routing_key=self.routing_queue
            )

            # Set up message consumer
            self.channel.basic_consume(
                queue=self.routing_queue,
                on_message_callback=self.on_routing_decision,
                auto_ack=False
            )
            
            print(f"[DUAL-MODEL-CONSUMER] Connected to RabbitMQ and listening on {self.routing_queue}")
            return True
            
        except Exception as e:
            print(f"[DUAL-MODEL-CONSUMER] Connection failed: {e}")
            return False

    def on_routing_decision(self, channel, method, properties, body):
        """Callback for routing decision messages."""
        try:
            # Acknowledge the message
            channel.basic_ack(delivery_tag=method.delivery_tag)
            
            # Parse the message
            routing_event = json.loads(body.decode('utf-8'))
            
            print(f"[DUAL-MODEL-CONSUMER] Received routing decision: {routing_event['correlation_id']}")
            print(f"  Target Model: {routing_event['routing_decision']['target_model']}")
            print(f"  Complexity Score: {routing_event['routing_decision']['complexity_score']:.2f}")
            
            # Update statistics
            self.stats["total_routing_decisions"] += 1
            self.stats["last_seen"] = routing_event['timestamp']
            
            if routing_event['routing_decision']['target_model'] == "LFM2.5-1.2B-Instruct":
                self.stats["worker_routed"] += 1
            else:
                self.stats["orchestrator_routed"] += 1
            
            # Store for analysis (optional)
            self._store_routing_event(routing_event)
            
        except Exception as e:
            print(f"[DUAL-MODEL-CONSUMER] Error processing message: {e}")
            # Negative acknowledgment to redeliver
            try:
                channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            except:
                pass

    def _store_routing_event(self, routing_event: Dict[str, Any]):
        """Store routing event for analysis."""
        try:
            # Create storage directory if it doesn't exist
            os.makedirs("evidence/dual-model/routing/decisions", exist_ok=True)
            
            # Determine subdirectory based on model
            target_model = routing_event['routing_decision']['target_model']
            complexity_score = routing_event['routing_decision']['complexity_score']
            is_complex = routing_event['routing_decision']['is_complex']
            
            if is_complex:
                subdir = "Qwen/65-complexity"  # Orchestrator (9B)
            else:
                subdir = "LFM/35-complexity"  # Worker (1.2B)
            
            now = datetime.now()
            filepath = f"evidence/dual-model/routing/decisions/{subdir}/routing_event_{now.strftime('%Y%m%d_%H%M%S')}_{now.microsecond // 1000:03d}.json"
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            
            with open(filepath, 'w') as f:
                json.dump(routing_event, f, indent=2)
            
        except Exception as e:
            print(f"[DUAL-MODEL-CONSUMER] Storage failed: {e}")

    def get_stats(self):
        """Get current routing statistics."""
        return self.stats.copy()


async def main():
    """Main entry point for the dual-model orchestrator consumer."""
    print("=" * 60)
    print("DUAL-MODEL ORCHESTRATOR CONSUMER")
    print("=" * 60)
    
    # Create and connect consumer
    consumer = DualModelOrchestratorConsumer()
    if not consumer.connect():
        print("[DUAL-MODEL-CONSUMER] Failed to connect to RabbitMQ")
        return
    
    print("\n[DUAL-MODEL-CONSUMER] Consumer ready! Waiting for routing decisions...")
    
    # Keep running to consume messages
    try:
        consumer.channel.start_consuming()
    except KeyboardInterrupt:
        print("\n[DUAL-MODEL-CONSUMER] Shutting down...")
    
    # Print final statistics
    stats = consumer.get_stats()
    print(f"\n[STATISTICS] Final Routing Statistics:")
    print(f"  Total routing decisions: {stats['total_routing_decisions']}")
    print(f"  Worker routed: {stats['worker_routed']}")
    print(f"  Orchestrator routed: {stats['orchestrator_routed']}")


if __name__ == "__main__":
    asyncio.run(main())
