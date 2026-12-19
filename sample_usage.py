#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
sample_usage.py - Sample usage script for dual-model orchestration system
"""

import sys
sys.path.insert(0, 'C:/Users/felix/Desktop/workspace/agencyos_agents_new')

from src.dual_model_orchestration.routing_protocol import TaskRouter
from src.dual_model_orchestration.model_health import ModelHealthMonitor


def test_routing():
    """Test the routing logic."""
    print("=" * 60)
    print("DUAL-MODEL ORCHESTRATION - SAMPLE USAGE")
    print("=" * 60)
    
    router = TaskRouter(
        orchestrator_model="Qwen3.5-9B-Q4_K_M",
        worker_model="LFM2.5-1.2B-Instruct"
    )
    
    # Test simple query
    print("\n[Simple Query] 'What is the capital of France?'")
    decision = router.classify_task("What is the capital of France?")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence:.2f}")
    print(f"  -> Reasoning: Simple factual query or straightforward task")
    
    # Test complex query
    print("\n[Complex Query] 'Analyze the impact of climate change on polar ecosystems'")
    decision = router.classify_task("Analyze the impact of climate change on polar ecosystems")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence:.2f}")
    print(f"  -> Reasoning: Complex multi-step analysis requiring deep reasoning")
    
    # Test moderate query
    print("\n[Moderate Query] 'Explain how machine learning models work'")
    decision = router.classify_task("Explain how machine learning models work")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence:.2f}")
    print(f"  -> Reasoning: Educational explanation, moderate complexity")
    
    # Test code query
    print("\n[Code Query] 'Write a Python function to sort a list'")
    decision = router.classify_task("Write a Python function to sort a list")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence:.2f}")
    print(f"  -> Reasoning: Code generation task requiring technical knowledge")
    
    # Test multi-step query
    print("\n[Multi-Step Query] 'First, define the problem. Then, propose a solution.'")
    decision = router.classify_task("First, define the problem. Then, propose a solution.")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence:.2f}")
    print(f"  -> Reasoning: Multi-step reasoning task")
    
    # Test comparison query
    print("\n[Comparison Query] 'Compare and contrast renewable vs non-renewable energy'")
    decision = router.classify_task("Compare and contrast renewable vs non-renewable energy")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence:.2f}")
    print(f"  -> Reasoning: Comparative analysis requiring synthesis")
    
    # Test batch routing statistics
    print("\n" + "=" * 60)
    print("ROUTING STATISTICS")
    print("=" * 60)
    
    test_queries = [
        "What is the capital of France?",
        "Analyze the impact of climate change on polar ecosystems",
        "Explain how machine learning models work",
        "Write a Python function to sort a list",
        "First, define the problem. Then, propose a solution.",
        "Compare and contrast renewable vs non-renewable energy",
    ]
    
    stats = router.get_routing_stats(test_queries)
    print(f"\nTotal queries: {stats['total']}")
    print(f"Simple queries (-> worker): {stats['simple']}")
    print(f"Complex queries (-> orchestrator): {stats['complex']}")
    
    # Print detailed breakdown
    print("\nDetailed Breakdown:")
    for item in stats['to_worker']:
        print(f"  -> {item['query'][:40]}... ({item['model']})")
    for item in stats['to_orchestrator']:
        print(f"  -> {item['query'][:40]}... ({item['model']})")
    
    print("\n" + "=" * 60)
    print("Sample usage completed successfully!")
    print("=" * 60)


if __name__ == "__main__":
    test_routing()
