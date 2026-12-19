# ==================================================
# routing_protocol.py
# Task classification and routing logic for dual-model system
# Uses AgencyOSMessageEnvelope for all communication
# ==================================================

import json
from datetime import datetime
from typing import Optional, Dict, Any, Literal
from dataclasses import dataclass, field
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope


@dataclass(frozen=True)
class RoutingDecision:
    """Result of task classification - which model to use and why."""

    target_model: Literal["Qwen3.5-9B-Q4_K_M", "LFM2.5-1.2B-Instruct"]
    reasoning: str
    confidence_score: float  # 0.0 - 1.0
    estimated_tokens: int
    complexity_factors: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "target_model": self.target_model,
            "reasoning": self.reasoning,
            "confidence_score": self.confidence_score,
            "estimated_tokens": self.estimated_tokens,
            **{k: v for k, v in self.complexity_factors.items() if v is not None},
        }


class TaskRouter:
    """
    Routes tasks between 9B Orchestrator and 1.2B Worker based on complexity.
    """

    def __init__(
        self,
        orchestrator_model: Literal["Qwen3.5-9B-Q4_K_M"] = "Qwen3.5-9B-Q4_K_M",
        worker_model: Literal["LFM2.5-1.2B-Instruct"] = "LFM2.5-1.2B-Instruct",
    ):
        self.orchestrator_model: Literal["Qwen3.5-9B-Q4_K_M"] = orchestrator_model
        self.worker_model: Literal["LFM2.5-1.2B-Instruct"] = worker_model
        self.routing_log: list = []

    def classify_task(self, user_query: str) -> RoutingDecision:
        """
        Classifies task complexity and routes to appropriate model.
        """
        complexity_factors = self._analyze_complexity(user_query)
        complexity_score = self._calculate_complexity_score(complexity_factors)

        target_model: Literal["Qwen3.5-9B-Q4_K_M", "LFM2.5-1.2B-Instruct"]
        if complexity_score < 0.4:
            target_model = self.worker_model
            reasoning = "Simple factual query or straightforward task"
            confidence = 0.92
        elif complexity_score < 0.65:
            target_model = self.worker_model
            reasoning = "Moderate complexity but within 1.2B capabilities"
            confidence = 0.78
        else:
            target_model = self.orchestrator_model
            reasoning = (
                "Complex reasoning, multi-step analysis, or domain expertise needed"
            )
            confidence = 0.95

        estimated_tokens = int(len(user_query) * 1.3) + 50
        evidence_path = self._create_evidence_path(complexity_score, target_model)

        decision = RoutingDecision(
            target_model=target_model,
            reasoning=reasoning,
            confidence_score=confidence,
            estimated_tokens=estimated_tokens,
            complexity_factors=complexity_factors,
        )

        self.routing_log.append(decision)
        return decision

    def _analyze_complexity(self, query: str) -> Dict[str, Any]:
        """Analyzes various complexity factors in the query."""
        query_lower = query.lower()

        semantic_depth = 0.3
        reasoning_keywords = [
            "analyze",
            "evaluate",
            "compare",
            "contrast",
            "explain",
            "why",
            "how",
        ]
        for keyword in reasoning_keywords:
            if keyword in query_lower:
                semantic_depth += 0.15

        word_count = len(query.split())
        context_length = min(word_count / 50, 1.0)

        step_indicators = [
            "then",
            "after that",
            "finally",
            "first",
            "second",
            "therefore",
        ]
        steps_found = sum(
            1 for indicator in step_indicators if indicator in query_lower
        )
        reasoning_steps = min(steps_found / 3, 1.0)

        domain_keywords = [
            "medical",
            "legal",
            "financial",
            "programming",
            "quantum",
            "thermodynamic",
        ]
        domain_expertise = sum(
            1 for keyword in domain_keywords if keyword in query_lower
        ) / len(domain_keywords)

        return {
            "semantic_depth": semantic_depth,
            "context_length_needed": context_length,
            "reasoning_steps_required": reasoning_steps,
            "domain_expertise_needed": domain_expertise,
        }

    def _calculate_complexity_score(self, factors: Dict[str, Any]) -> float:
        """Calculates overall complexity score from individual factors."""
        weights = {
            "semantic_depth": 0.35,
            "context_length_needed": 0.25,
            "reasoning_steps_required": 0.25,
            "domain_expertise_needed": 0.15,
        }

        score = sum(factors[key] * weight for key, weight in weights.items())
        return min(max(score, 0.0), 1.0)

    def _create_evidence_path(self, complexity: float, model: str) -> str:
        """Creates path for storing routing decision evidence."""
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        complexity_bucket = f"{int(complexity * 100)}-complexity"
        model_short = model.split("-")[0] if "-" in model else model[:5]

        return f"routing/decisions/{model_short}/{timestamp}_{complexity_bucket}.json"

    def get_routing_log(self) -> list:
        """Returns all routing decisions as dictionaries."""
        return [decision.to_dict() for decision in self.routing_log]
