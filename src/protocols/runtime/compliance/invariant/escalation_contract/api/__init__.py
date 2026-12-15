"""
WQ-UNI-186 — Escalation Contract API Types.

Request/response types for the escalation API per WQ-UNI-186 §8.1.

Governed artifact — do not modify without architectural review.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.invariant.escalation_contract.reevaluation_engine import (
    TierReevaluationRecommendation,
    ReevaluationDecisionType,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.clustering_detector import (
    ClusteringDetectionResult,
)


@dataclass(frozen=True)
class TriggerEscalationRequest:
    """
    Request to trigger a criticality review for a clustered control.

    Fields:
        control_id:     The control that triggered clustering.
        subscriber_id:  The subscriber for whom clustering was detected.
    """
    control_id: str
    subscriber_id: str


@dataclass(frozen=True)
class TriggerEscalationResponse:
    """
    Response from triggering a criticality review.

    Fields:
        recommendation:    The TierReevaluationRecommendation produced.
        event_emitted:     True if the criticality_review_triggered event was emitted.
    """
    recommendation: TierReevaluationRecommendation
    event_emitted: bool


@dataclass(frozen=True)
class RecordDecisionRequest:
    """
    Request to record a human decision on a recommendation.

    Fields:
        recommendation_id:  The recommendation_id from the recommendation.
        decision:           "approved" or "rejected".
        decided_by:         Role that made the decision.
    """
    recommendation_id: str
    decision: str
    decided_by: str


@dataclass(frozen=True)
class RecordDecisionResponse:
    """
    Response from recording a human decision.

    Fields:
        recommendation:  The updated TierReevaluationRecommendation.
        event_emitted:   True if the event was emitted to ImmutableEventLog.
    """
    recommendation: TierReevaluationRecommendation
    event_emitted: bool


@dataclass(frozen=True)
class ClusterStatusResponse:
    """
    Response for a cluster status query.

    Fields:
        control_id:       The control being queried.
        subscriber_id:    The subscriber being queried.
        is_clustered:     True if the control is currently in a cluster.
        exception_count: Number of exceptions in the window.
        threshold:        The threshold for the control's tier.
        window_start:    Start of the clustering window.
        window_end:      End of the clustering window.
    """
    control_id: str
    subscriber_id: str
    is_clustered: bool
    exception_count: int
    threshold: int
    window_start: str
    window_end: str