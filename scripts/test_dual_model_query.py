#!/usr/bin/env python
"""
Test script for sending queries to dual-model orchestrator.
Sends test messages through RabbitMQ message bus.
Usage: python test_dual_model_query.py --query "your question here" --mode <dual-model|messagebus>
"""
import argparse
import json
import pika
from scripts.connect_to_dual_model import connect_message_bus, connect_dual_orchestrator

def send_test_query(query, mode="dual-model"):
    """Send a test query to the dual-model orchestrator."""
    
    # Connect to message bus (already running)
    if mode == "messagebus":
        connection = connect_message_bus()
    else:
        connection = connect_dual_orchestrator()
    
    channel = connection.channel()
    channel.queue_declare(queue='agents.dual_model_orchestrator', durable=True)
    
    # Prepare test message based on mode
    if mode == "dual-model":
        message = {
            "agent_id": "test-client",
            "action": "query",
            "payload": {
                "query": query,
                "complexity_hint": "complex"  # Try with complex to test dual-model
            },
            "correlation_id": f"corr-test-{len(query)}",
            "sender_id": "test-client"
        }
    else:  # messagebus mode
        message = {
            "event_type": "query-classification-test",
            "payload": {
                "query": query,
                "complexity_hint": "complex",
                "metadata": {
                    "test_id": f"test-{len(query)}",
                    "source": "manual-test"
                }
            },
            "correlation_id": f"corr-query-classification-{len(query)}"
        }
    
    # Publish message
    channel.basic_publish(
        exchange='agents.direct',
        routing_key='agents.dual_model_orchestrator',
        properties=pika.BasicProperties(
            delivery_mode=2,  # Make message persistent
            content_type='application/json'
        ),
        body=json.dumps(message)
    )
    
    print(f"✅ Test query sent successfully!")
    print(f"   Query: {query[:50]}..." if len(query) > 50 else f"   Query: {query}")
    print(f"   Mode: {mode}")
    print(f"   Correlation ID: {message['correlation_id']}")
    print("   Check your RabbitMQ consumer logs for routing decision...")
    
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Send test query to dual-model orchestrator")
    parser.add_argument("--query", required=True, help="The query string to send")
    parser.add_argument("--mode", choices=["dual-model", "messagebus"], default="dual-model",
                       help="Mode: dual-model (for LLM routing) or messagebus (RabbitMQ events)")
    
    args = parser.parse_args()
    send_test_query(args.query, args.mode)
