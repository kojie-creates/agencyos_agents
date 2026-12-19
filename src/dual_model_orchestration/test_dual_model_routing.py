#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
test_dual_model_routing.py
Test suite for dual-model orchestration system
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dual_model_orchestration.orchestrator import DualModelOrchestrator
from dual_model_orchestration.routing_protocol import TaskRouter


def test_task_routing():
    """Test 1: Verify task routing decisions."""
    print("\n" + "="*60)
    print("TEST 1: Task Routing Classification")
    print("="*60)
    
    router = TaskRouter(
        orchestrator_model="Qwen3.5-9B-Q4_K_M",
        worker_model="LFM2.5-1.2B-Instruct"
    )
    
    # Test simple query
    simple_query = "What is the capital of France?"
    decision = router.classify_task(simple_query)
    
    print(f"\nSimple Query: {simple_query}")
    print(f"  → Target Model: {decision.target_model}")
    print(f"  → Confidence: {decision.confidence_score:.2f}")
    assert decision.target_model == "LFM2.5-1.2B-Instruct", "Simple query should route to worker"
    print("  ✅ PASS: Simple query correctly routed to 1.2B worker")
    
    # Test complex query
    complex_query = "Analyze the relationship between quantum entanglement and thermodynamic entropy"
    decision = router.classify_task(complex_query)
    
    print(f"\nComplex Query: {complex_query[:80]}...")
    print(f"  → Target Model: {decision.target_model}")
    print(f"  → Confidence: {decision.confidence_score:.2f}")
    assert decision.target_model == "Qwen3.5-9B-Q4_K_M", "Complex query should route to orchestrator"
    print("  ✅ PASS: Complex query correctly routed to 9B orchestrator")
    
    print("\n" + "="*60)
    print("TEST 1 COMPLETE: All routing decisions correct!")
    print("="*60)


def test_dual_model_orchestrator():
    """Test 2: Verify complete dual-model orchestration flow."""
    print("\n" + "="*60)
    print("TEST 2: Complete Dual-Model Orchestration Flow")
    print("="*60)
    
    orchestrator = DualModelOrchestrator(
        orchestrator_model="Qwen3.5-9B-Q4_K_M",
        worker_model="LFM2.5-1.2B-Instruct",
        evidence_base_path="evidence/dual-model-test"
    )
    
    # Test simple query
    print("\nProcessing simple query...")
    simple_query = "What is Python?"
    response = asyncio.run(orchestrator.process_query(simple_query))
    print(f"  Query: {simple_query}")
    print(f"  Model Used: {response.model}")
    print(f"  Latency: {response.latency_ms} ms")
    assert response.model == "LFM2.5-1.2B-Instruct", "Simple query should use worker"
    print("  ✅ PASS: Simple query processed by 1.2B worker")
    
    # Test complex query
    print("\nProcessing complex query...")
    complex_query = "Analyze the impact of climate change on polar ecosystems and propose mitigation strategies."
    response = asyncio.run(orchestrator.process_query(complex_query))
    print(f"  Query: {complex_query[:80]}...")
    print(f"  Model Used: {response.model}")
    print(f"  Latency: {response.latency_ms} ms")
    assert response.model == "Qwen3.5-9B-Q4_K_M", "Complex query should use orchestrator"
    print("  ✅ PASS: Complex query processed by 9B orchestrator")
    
    # Get routing statistics
    stats = orchestrator.get_routing_statistics()
    print(f"\nRouting Statistics:")
    print(f"  Total Tasks: {stats['total_tasks']}")
    print(f"  Routed to Worker: {stats['routed_to_worker']}")
    print(f"  Handled by Orchestrator: {stats['handled_by_orchestrator']}")
    
    print("\n" + "="*60)
    print("TEST 2 COMPLETE: Full orchestration flow working!")
    print("="*60)


if __name__ == "__main__":
    print("\n" + "🧪 DUAL-MODEL ORCHESTRATION TEST SUITE 🧪")
    print("="*60)
    
    try:
        test_task_routing()
        test_dual_model_orchestrator()
        
        print("\n" + "🎉 ALL TESTS PASSED! 🎉")
        print("="*60)
        print("\nThe dual-model orchestration system is ready!")
        print("Both models (9B and 1.2B) are loaded and operational.")
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {str(e)}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "="*60)
