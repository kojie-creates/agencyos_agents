"""
Integration Examples for Dual-Model Orchestration System
Per ADR-012: Complexity Classification for Intelligent Query Routing

This file contains examples of how to integrate the dual-model orchestrator
with your existing AgencyOS agents infrastructure.
"""

import sys
sys.path.insert(0, 'C:/Users/felix/Desktop/workspace/agencyos_agents_new')

from src.dual_model_orchestration.routing_protocol import TaskRouter
from src.dual_model_orchestration.model_health import ModelHealthMonitor


# ============================================================================
# INTEGRATION PATTERN 1: Direct Import (Recommended for most use cases)
# ============================================================================

def integrate_with_agent_direct(agent_name: str):
    """
    Direct integration pattern - import routing into your agent code.
    
    Best for:
    - Agents that need immediate routing decisions
    - Low-latency requirements
    - Simple deployment scenarios
    """
    
    print(f"\n{'='*60}")
    print(f"AGENT: {agent_name} - Direct Integration")
    print(f"{'='*60}\n")
    
    # Initialize routing system
    router = TaskRouter(
        orchestrator_model="Qwen3.5-9B-Q4_K_M",
        worker_model="LFM2.5-1.2B-Instruct",
        semantic_threshold=0.6  # Adjust based on your needs
    )
    
    health_monitor = ModelHealthMonitor()
    
    def process_query(query: str) -> dict:
        """Process a query with automatic routing."""
        
        # Check health first
        health = health_monitor.check_health()
        if health.has_alerts():
            print(f"  Warning: Health alerts detected!")
            for alert in health.get_alerts():
                print(f"    - {alert}")
        
        # Classify and route
        decision = router.classify_task(query)
        target_model, prompt = router.route_query(query)
        
        print(f"  Query: {query[:50]}...")
        print(f"  → Target Model: {target_model}")
        print(f"  → Confidence: {decision.confidence:.2f}")
        print(f"  → Reason: {decision.reason}")
        
        return {
            "query": query,
            "target_model": target_model,
            "confidence": decision.confidence,
            "reason": decision.reason,
        }
    
    # Example usage
    test_queries = [
        "What is the capital of France?",
        "Analyze the impact of climate change on polar ecosystems",
        "Explain how machine learning works",
    ]
    
    for query in test_queries:
        result = process_query(query)
    
    print(f"\n{'='*60}")
    print("Direct integration example complete!")
    print('='*60)


# ============================================================================
# INTEGRATION PATTERN 2: Message Bus Integration (Event-Driven)
# ============================================================================

def integrate_with_message_bus():
    """
    Message bus integration pattern - use existing RabbitMQ infrastructure.
    
    Best for:
    - Decoupled architecture
    - Multiple consumers of routing decisions
    - Event-driven workflows
    """
    
    print(f"\n{'='*60}")
    print("INTEGRATION PATTERN 2: Message Bus Integration")
    print('='*60)
    
    # The orchestrator service already publishes to message bus
    # Consumers can subscribe to routing decisions
    
    print("\nRouting events are published to:")
    print("  Exchange: agents.direct")
    print("  Queue: agents.dual_model_orchestrator")
    print("\nExisting consumers that can receive routing events:")
    print("  - Atlas Agent (central orchestrator)")
    print("  - Jaavis Agent (team lead)")
    print("  - Athena Agent (strategist)")
    print("  - Custom monitoring services")
    
    # Example: Create a custom consumer for routing analytics
    print("\nTo create a custom consumer for routing analytics:")
    print("  1. Import the topology module")
    print("  2. Declare the routing queue")
    print("  3. Set up message callback")
    print("  4. Process routing decisions (stats, alerts, etc.)")
    
    print(f"\n{'='*60}")
    print("Message bus integration example complete!")
    print('='*60)


# ============================================================================
# INTEGRATION PATTERN 3: HTTP API Gateway (External Integration)
# ============================================================================

def integrate_with_http_gateway():
    """
    HTTP API gateway pattern - expose routing as REST endpoint.
    
    Best for:
    - External clients
    - Web applications
    - Mobile apps
    """
    
    print(f"\n{'='*60}")
    print("INTEGRATION PATTERN 3: HTTP API Gateway")
    print('='*60)
    
    # Example FastAPI endpoint (would need to add dependencies)
    example_endpoint = 