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
    print(f"  -> Confidence: {decision.confidence_score:.2f}")
    print(f"  -> Reasoning: {decision.reasoning}")
    
    # Test complex query
    print("\n[Complex Query] 'Analyze the impact of climate change on polar ecosystems'")
    decision = router.classify_task("Analyze the impact of climate change on polar ecosystems")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence_score:.2f}")
    print(f"  -> Reasoning: {decision.reasoning}")
    
    # Test moderate query
    print("\n[Moderate Query] 'Explain how machine learning models work'")
    decision = router.classify_task("Explain how machine learning models work")
    print(f"  -> Target Model: {decision.target_model}")
    print(f"  -> Confidence: {decision.confidence_score:.2f}")
    print(f"  -> Reasoning: {decision.reasoning}")
    
    # Get routing statistics
    print("\n[Routing Statistics]")
    log = router.get_routing_log()
    for i, decision in enumerate(log, 1):
        print(f"  Task {i}: {decision['target_model']} (confidence: {decision['confidence_score']:.2f})")


def test_health_monitoring():
    """Test the health monitoring."""
    print("\n" + "=" * 60)
    print("MODEL HEALTH MONITORING TEST")
    print("=" * 60)
    
    monitor = ModelHealthMonitor()
    
    # Simulate metrics collection
    test_metrics = {
        'vram_used_gb': 9.08,
        'vram_total_gb': 11.99,
        'gpu_utilization_pct': 8.0,
        'temperature_c': 59.0
    }
    
    monitor.record_metrics(test_metrics)
    print(f"\n[Hardware Status]")
    print(f"  VRAM Used: {test_metrics['vram_used_gb']} GB / {test_metrics['vram_total_gb']} GB")
    print(f"  GPU Utilization: {test_metrics['gpu_utilization_pct']}%")
    print(f"  Temperature: {test_metrics['temperature_c']}C")
    
    # Check for alerts
    alerts = monitor.check_health_alerts()
    if not alerts:
        print("\n[Health Status] No health alerts - system is healthy!")
    else:
        print(f"\n[Alerts] Alerts detected: {len(alerts)}")
        for alert in alerts:
            print(f"  [{alert['severity']}] {alert['message']}")


if __name__ == "__main__":
    test_routing()
    test_health_monitoring()
    
    print("\n" + "=" * 60)
    print("Sample usage completed successfully!")
    print("=" * 60)
