"""
Connect to Dual-Model Orchestration Services via Message Bus
Integrates with existing AgencyOS messaging infrastructure (RabbitMQ)

Usage:
    python connect_to_dual_model.py --mode <direct|messagebus>
"""

import sys
sys.path.insert(0, '/c/Users/felix/Desktop/workspace/agencyos_agents_new')

import argparse
from src.dual_model_orchestration.routing_protocol import TaskRouter
from src.dual_model_orchestration.model_health import ModelHealthMonitor

def connect_direct():
    """Direct integration - simplest approach."""
    
    print("\n" + "="*60)
    print("MODE 1: DIRECT IMPORT INTEGRATION")
    print("="*60)
    
    router = TaskRouter(
        orchestrator_model="Qwen3.5-9B-Q4_K_M",
        worker_model="LFM2.5-1.2B-Instruct",
        semantic_threshold=0.6
    )
    
    health_monitor = ModelHealthMonitor()
    
    def process_query(query: str):
        health = health_monitor.check_health()
        decision = router.classify_task(query)
        target_model, prompt = router.route_query(query)
        
        print(f"  Query: {query[:60]}...")
        print(f"  → Target Model: {target_model}")
        print(f"  → Confidence: {decision.confidence:.2f}")
        
    test_queries = [
        "What is the capital of France?",
        "Analyze climate change impact on ecosystems",
        "Explain machine learning basics",
    ]
    
    for query in test_queries:
        process_query(query)
    
    print("\nDirect integration complete!")

def connect_message_bus():
    """Message bus integration - event-driven approach."""
    
    print("\n" + "="*60)
    print("MODE 2: MESSAGE BUS INTEGRATION (Event-Driven)")
    print("="*60)
    
    try:
        import pika
        
        connection = pika.BlockingConnection(
            pika.ConnectionParameters(
                host='localhost',
                virtual_host='/agencyos'
            )
        )
        channel = connection.channel()
        
        channel.queue_declare(queue='agents.dual_model_orchestrator', durable=True)
        
        print("\n✅ Connected to RabbitMQ message bus!")
        print(f"   Exchange: agents.direct")
        print(f"   Queue: agents.dual_model_orchestrator")
        
        def callback(ch, method, properties, body):
            try:
                import json
                decision = json.loads(body.decode())
                print(f"\n📬 Received routing decision:")
                print(f"   Target Model: {decision.get('target_model', 'N/A')}")
                
                if decision.get('target_model') == 'Qwen3.5-9B-Q4_K_M':
                    print(f"   → Orchestrator (9B) handling complex query")
                else:
                    print(f"   → Worker (1.2B) handling simple query")
                    
            except Exception as e:
                print(f"Error processing message: {e}")
        
        channel.basic_consume(
            queue='agents.dual_model_orchestrator',
            on_message_callback=callback
        )
        
        print("\n👂 Listening for routing decisions...")
        print("⏳ Press Ctrl+C to stop...")
        channel.start_consuming()
        
    except ImportError:
        print("\n⚠️  pika not installed. Install with:")
        print("   pip install pika")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Connect to Dual-Model Orchestration Services")
    parser.add_argument(
        "--mode",
        choices=["direct", "messagebus"],
        default="messagebus",
        help="Integration mode (default: messagebus)"
    )
    
    args = parser.parse_args()
    
    if args.mode == "direct":
        connect_direct()
    elif args.mode == "messagebus":
        connect_message_bus()

print("\n" + "="*60)
print("DUAL-MODEL ORCHESTRATION - CONNECTION GUIDE")
print("="*60)

print("\n📦 Your Running Services:")
print("   • dual_model_orchestrator_service (routing publisher)")
print("   • dual_model_orchestrator_consumer (routing consumer)")
print("   • RabbitMQ message bus (already running)")

print("\n🎯 Your Models:")
print("   • Worker: LFM2.5-1.2B-Instruct (~150ms for simple queries)")
print("   • Orchestrator: Qwen3.5-9B-Q4_K_M (~850ms for complex queries)")

print("\n🐰 Integration Options:")
print("   1. Direct Import: python connect_to_dual_model.py --mode direct")
print("   2. Message Bus:   python connect_to_dual_model.py --mode messagebus (RECOMMENDED)")

print("\n📬 Message Bus Details:")
print("   Exchange: agents.direct")
print("   Queue: agents.dual_model_orchestrator")

print("\n" + "="*60)
print("Ready to connect!")
print("="*60)
