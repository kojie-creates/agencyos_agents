"""
WQ-UNI-186 — Escalation Contract: Exception Clustering and Criticality Re-Evaluation.

Provides the OBEXGATE escalation contract for clustering-based tier re-evaluation.

Modules:
  - clustering_detector:  ClusteringDetectionResult and clustering detection logic.
  - reevaluation_engine:  TierReevaluationRecommendation and recommendation workflow.
  - escalation_config:    CLUSTER_WINDOW_DAYS, T2/T3 thresholds (configurable).
  - api/types:            Request/response types for the escalation API.

Governed artifact — do not modify without architectural review.

WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md
"""

from __future__ import annotations

from src.protocols.runtime.compliance.invariant.escalation_contract.clustering_detector import (
    ClusteringDetectionResult,
    ClusteringDetector,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.reevaluation_engine import (
    TierReevaluationEngine,
    TierReevaluationRecommendation,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.escalation_config import (
    CLUSTER_WINDOW_DAYS,
    T2_CLUSTER_THRESHOLD,
    T3_CLUSTER_THRESHOLD,
    EscalationConfig,
)

__all__ = [
    "ClusteringDetectionResult",
    "ClusteringDetector",
    "TierReevaluationEngine",
    "TierReevaluationRecommendation",
    "CLUSTER_WINDOW_DAYS",
    "T2_CLUSTER_THRESHOLD",
    "T3_CLUSTER_THRESHOLD",
    "EscalationConfig",
]