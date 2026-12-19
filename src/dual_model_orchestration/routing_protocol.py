#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
routing_protocol.py - Intelligent task routing for dual-model orchestration

This module implements the core routing logic that determines which model
should handle each query based on complexity classification.

Routing Strategy:
- Simple queries → 1.2B worker model (fast, ~150ms)
- Complex queries → 9B orchestrator model (powerful, ~850ms)

Author: Dual-Model Orchestration System
"""

import sys
sys.path.insert(0, 'C:/Users/felix/Desktop/workspace/agencyos_agents_new')

from dataclasses import dataclass
from typing import Literal, Optional
from src.dual_model_orchestration.complexity_classifier import ComplexityClassifier, TaskComplexity


@dataclass
class RoutingDecision:
    """Represents a routing decision for a query."""
    target_model: str  # "LFM2.5-1.2B-Instruct" or "Qwen3.5-9B-Q4_K_M"
    complexity: bool  # True = complex, False = simple
    confidence: float  # 0.0 to 1.0
    reason: str
    signals: Optional[list] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for evidence storage."""
        return {
            "target_model": self.target_model,
            "complexity": self.complexity,
            "confidence": self.confidence,
            "reason": self.reason,
            "signals": [
                {"name": s.name, "score": s.score, "description": s.description}
                for s in self.signals
            ] if self.signals else [],
        }


class TaskRouter:
    """
    Intelligent task router that classifies queries and routes to appropriate models.
    
    Routing Logic:
    1. Analyze query complexity using multiple signals
    2. Simple queries → 1.2B worker (fast, efficient)
    3. Complex queries → 9B orchestrator (powerful reasoning)
    """
    
    def __init__(
        self,
        orchestrator_model: str = "Qwen3.5-9B-Q4_K_M",
        worker_model: str = "LFM2.5-1.2B-Instruct",
        semantic_threshold: float = 0.6
    ):
        """
        Initialize the task router.
        
        Args:
            orchestrator_model: Model for complex queries (default: Qwen3.5-9B-Q4_K_M)
            worker_model: Model for simple queries (default: LFM2.5-1.2B-Instruct)
            semantic_threshold: Complexity threshold for routing decision (0.0-1.0)
        """
        self.orchestrator_model = orchestrator_model
        self.worker_model = worker_model
        self.classifier = ComplexityClassifier(semantic_threshold=semantic_threshold)
    
    def classify_task(self, query: str) -> RoutingDecision:
        """
        Classify task complexity and determine routing decision.
        
        Args:
            query: The input query string
            
        Returns:
            RoutingDecision with target model and reasoning
        """
        # Use classifier to analyze query
        complexity_result = self.classifier.classify(query)
        
        # Create routing decision
        if complexity_result.is_complex:
            target_model = self.orchestrator_model
            recommendation = "orchestrator"
        else:
            target_model = self.worker_model
            recommendation = "worker"
        
        return RoutingDecision(
            target_model=target_model,
            complexity=complexity_result.is_complex,
            confidence=complexity_result.confidence,
            reason=complexity_result.reason,
            signals=complexity_result.signals
        )
    
    def route_query(self, query: str) -> tuple[str, RoutingDecision]:
        """
        Route a query to the appropriate model.
        
        Args:
            query: The input query string
            
        Returns:
            Tuple of (target_model, routing_decision)
        """
        decision = self.classify_task(query)
        return decision.target_model, decision
    
    def get_model_for_query(self, query: str) -> str:
        """
        Get the model name for a query.
        
        Args:
            query: The input query string
            
        Returns:
            Model name (orchestrator or worker)
        """
        _, decision = self.route_query(query)
        return decision.target_model
    
    def get_routing_stats(self, queries: list[str]) -> dict:
        """
        Get routing statistics for a batch of queries.
        
        Args:
            queries: List of query strings
            
        Returns:
            Dictionary with routing statistics
        """
        stats = {
            "total": len(queries),
            "simple": 0,
            "complex": 0,
            "to_worker": [],
            "to_orchestrator": [],
        }
        
        for query in queries:
            decision = self.classify_task(query)
            if decision.complexity:
                stats["complex"] += 1
                stats["to_orchestrator"].append({
                    "query": query[:50],
                    "model": decision.target_model,
                    "confidence": decision.confidence
                })
            else:
                stats["simple"] += 1
                stats["to_worker"].append({
                    "query": query[:50],
                    "model": decision.target_model,
                    "confidence": decision.confidence
                })
        
        return stats


# Example usage and tests
if __name__ == "__main__":
    router = TaskRouter(
        orchestrator_model="Qwen3.5-9B-Q4_K_M",
        worker_model="LFM2.5-1.2B-Instruct"
    )
    
    # Test queries
    test_queries = [
        "What is the capital of France?",
        "Analyze the impact of climate change on polar ecosystems",
        "Explain how machine learning works",
        "Write a Python function to sort a list",
    ]
    
    print("=" * 60)
    print("TASK ROUTER - TEST RESULTS")
    print("=" * 60)
    
    for query in test_queries:
        model, decision = router.route_query(query)
        
        print(f"\nQuery: {query}")
        print(f"  → Model: {model}")
        print(f"  → Complexity: {'Complex' if decision.complexity else 'Simple'}")
        print(f"  → Confidence: {decision.confidence:.2f}")
        print(f"  → Reason: {decision.reason}")
    
    # Batch statistics
    print("\n" + "=" * 60)
    print("BATCH STATISTICS")
    print("=" * 60)
    
    stats = router.get_routing_stats(test_queries)
    print(f"\nTotal queries: {stats['total']}")
    print(f"Simple queries (→ worker): {stats['simple']}")
    print(f"Complex queries (→ orchestrator): {stats['complex']}")
