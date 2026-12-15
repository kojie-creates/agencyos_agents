"""
WQ-UNI-186 — Re-evaluation Engine: TierReevaluationRecommendation Workflow.

Produces TierReevaluationRecommendation when a cluster is detected.
Manages the human decision workflow. All tier changes require human authority.

Governed artifact — do not modify without architectural review.

WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md §4-§5
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import ViolationTier
from src.protocols.runtime.compliance.invariant.escalation_contract.clustering_detector import (
    ClusteringDetectionResult,
)


# ---------------------------------------------------------------------------
# Decision type enumeration
# ---------------------------------------------------------------------------

class ReevaluationDecisionType(str):
    """Re-evaluation decision types per WQ-UNI-186 §4.1."""
    UPGRADE_TIER = "UPGRADE_TIER"
    CONFIRM_TIER = "CONFIRM_TIER"
    LOWER_TIER = "LOWER_TIER"


# ---------------------------------------------------------------------------
# Recommendation type — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TierReevaluationRecommendation:
    """
    Advisory recommendation produced by clustering analysis.

    Fields:
        recommendation_id:      Unique identifier for this recommendation.
        control_id:              The control being recommended for re-tiering.
        subscriber_id:           The subscriber for whom the cluster was detected.
        current_tier:            The control's current ViolationTier.
        recommended_tier:        The recommended tier (may equal current_tier).
        decision_type:          UPGRADE_TIER | CONFIRM_TIER | LOWER_TIER.
        justification:           Human-readable justification for the recommendation.
        clustering_evidence:     ClusteringDetectionResult that triggered this.
        authority_required:      The role(s) that must approve this change.
        created_at:              ISO8601 UTC timestamp.
        decided_at:              ISO8601 UTC — filled when human decision is recorded.
        decision:                "pending" | "approved" | "rejected" — human decision.
        decided_by:              Role that made the human decision (filled when decided).
    """
    recommendation_id: str
    control_id: str
    subscriber_id: str
    current_tier: ViolationTier
    recommended_tier: ViolationTier
    decision_type: str
    justification: str
    clustering_evidence: ClusteringDetectionResult
    authority_required: tuple[str, ...]
    created_at: str
    decided_at: Optional[str]
    decision: str  # "pending" | "approved" | "rejected"
    decided_by: Optional[str]

    def __post_init__(self) -> None:
        """Validate invariants at construction time."""
        errors = []

        # Recommendation_id must be non-empty
        if not self.recommendation_id:
            errors.append("recommendation_id is required")

        # Control_id must be non-empty
        if not self.control_id:
            errors.append("control_id is required")

        # Subscriber_id must be non-empty
        if not self.subscriber_id:
            errors.append("subscriber_id is required")

        # Justification must be non-empty
        if not self.justification:
            errors.append("justification is required")

        # Tier-1 downgrade is not permitted
        if self.current_tier == ViolationTier.T1 and self.decision_type == ReevaluationDecisionType.LOWER_TIER:
            errors.append("Tier-1 controls may not be down-tiered")

        if errors:
            raise ValueError(
                f"TierReevaluationRecommendation construction failure: {'; '.join(errors)}"
            )


# ---------------------------------------------------------------------------
# Re-evaluation engine
# ---------------------------------------------------------------------------

class TierReevaluationEngine:
    """
    Produces TierReevaluationRecommendation when a cluster is detected.

    Consumes ClusteringDetectionResult from ClusteringDetector.
    Produces TierReevaluationRecommendation records.
    Manages the human decision workflow.

    WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md §4-§5

    Human-gating: All tier changes require human authority per WQ-UNI-186 §4.2.
    The engine does NOT automatically change tiers — it only produces recommendations.
    """

    def __init__(self) -> None:
        pass

    def evaluate_and_recommend(
        self,
        cluster_result: ClusteringDetectionResult,
    ) -> TierReevaluationRecommendation:
        """
        Given a clustering detection result, produce the appropriate recommendation.

        Decision logic per WQ-UNI-186 §4.1:
          - T2 cluster detected (count >= T2 threshold) -> UPGRADE_TIER
          - T3 cluster detected (count >= T3 threshold) -> evaluate if LOWER_TIER is warranted
          - Default -> CONFIRM_TIER

        Args:
            cluster_result: The ClusteringDetectionResult from the clustering detector.

        Returns:
            TierReevaluationRecommendation with decision_type and authority_required.

        Raises:
            ValueError: If the cluster_result indicates a prohibited tier change.
        """
        recommendation_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        control_id = cluster_result.control_id
        subscriber_id = cluster_result.subscriber_id
        current_tier = cluster_result.tier
        exception_count = cluster_result.exception_count
        threshold = cluster_result.threshold

        # Determine decision type based on tier and cluster characteristics
        if current_tier == ViolationTier.T1:
            # Tier-1 is never downgraded
            decision_type = ReevaluationDecisionType.CONFIRM_TIER
            recommended_tier = ViolationTier.T1
            authority_required = ("Architect",)
            justification = (
                f"Control {control_id} is Tier-1 and may not be down-tiered. "
                f"Clustered with {exception_count} exceptions (threshold={threshold}) "
                f"within {cluster_result.window_start} to {cluster_result.window_end}. "
                f"Recommending CONFIRM_TIER."
            )
        elif current_tier == ViolationTier.T2:
            if cluster_result.clustered:
                # T2 cluster detected — recommend upgrade
                decision_type = ReevaluationDecisionType.UPGRADE_TIER
                recommended_tier = ViolationTier.T1
                authority_required = ("Architect", "Product Steward")
                justification = (
                    f"Control {control_id} (currently T2) triggered clustering threshold "
                    f"with {exception_count} exceptions (T2 threshold={threshold}) "
                    f"within {cluster_result.window_start} to {cluster_result.window_end}. "
                    f"Recommending UPGRADE_TIER to T1 due to sustained exception pattern."
                )
            else:
                decision_type = ReevaluationDecisionType.CONFIRM_TIER
                recommended_tier = ViolationTier.T2
                authority_required = ("Architect",)
                justification = (
                    f"Control {control_id} (T2) has {exception_count} exceptions "
                    f"below T2 threshold of {threshold}. "
                    f"Recommending CONFIRM_TIER."
                )
        else:  # T3
            if cluster_result.clustered:
                # T3 cluster with high count — consider downgrade
                if exception_count >= threshold * 1.5:
                    # Very high count suggests the control is too restrictive
                    decision_type = ReevaluationDecisionType.LOWER_TIER
                    recommended_tier = ViolationTier.T3  # stays at T3 (no lower tier exists)
                    authority_required = ("Architect", "Product Steward")
                    justification = (
                        f"Control {control_id} (T3) triggered clustering with "
                        f"{exception_count} exceptions (1.5x T3 threshold={threshold}) "
                        f"within {cluster_result.window_start} to {cluster_result.window_end}. "
                        f"Recommending LOWER_TIER review — control may be over-restrictive."
                    )
                else:
                    decision_type = ReevaluationDecisionType.CONFIRM_TIER
                    recommended_tier = ViolationTier.T3
                    authority_required = ("Architect",)
                    justification = (
                        f"Control {control_id} (T3) triggered clustering threshold "
                        f"with {exception_count} exceptions (threshold={threshold}) "
                        f"within {cluster_result.window_start} to {cluster_result.window_end}. "
                        f"Recommending CONFIRM_TIER."
                    )
            else:
                decision_type = ReevaluationDecisionType.CONFIRM_TIER
                recommended_tier = ViolationTier.T3
                authority_required = ("Architect",)
                justification = (
                    f"Control {control_id} (T3) has {exception_count} exceptions "
                    f"below T3 threshold of {threshold}. "
                    f"Recommending CONFIRM_TIER."
                )

        return TierReevaluationRecommendation(
            recommendation_id=recommendation_id,
            control_id=control_id,
            subscriber_id=subscriber_id,
            current_tier=current_tier,
            recommended_tier=recommended_tier,
            decision_type=decision_type,
            justification=justification,
            clustering_evidence=cluster_result,
            authority_required=authority_required,
            created_at=created_at,
            decided_at=None,
            decision="pending",
            decided_by=None,
        )

    def record_decision(
        self,
        recommendation: TierReevaluationRecommendation,
        decision: str,  # "approved" | "rejected"
        decided_by: str,
    ) -> TierReevaluationRecommendation:
        """
        Record a human decision on a recommendation.

        Args:
            recommendation: The recommendation to update.
            decision:       "approved" or "rejected".
            decided_by:     Role that made the human decision.

        Returns:
            A new TierReevaluationRecommendation with decision and decided_at filled.

        Raises:
            ValueError: If decision is not "approved" or "rejected".
            ValueError: If trying to approve a Tier-1 downgrade.
        """
        if decision not in ("approved", "rejected"):
            raise ValueError(
                f"Decision must be 'approved' or 'rejected'; got {decision!r}"
            )

        # Tier-1 downgrade is not permitted
        if (
            recommendation.current_tier == ViolationTier.T1
            and recommendation.decision_type == ReevaluationDecisionType.LOWER_TIER
            and decision == "approved"
        ):
            raise ValueError(
                "Tier-1 controls may not be down-tiered. "
                "This is a prohibited tier change per WQ-UNI-186 §4.2."
            )

        decided_at = datetime.now(timezone.utc).isoformat()

        # Return a new recommendation with the decision filled in
        return TierReevaluationRecommendation(
            recommendation_id=recommendation.recommendation_id,
            control_id=recommendation.control_id,
            subscriber_id=recommendation.subscriber_id,
            current_tier=recommendation.current_tier,
            recommended_tier=recommendation.recommended_tier,
            decision_type=recommendation.decision_type,
            justification=recommendation.justification,
            clustering_evidence=recommendation.clustering_evidence,
            authority_required=recommendation.authority_required,
            created_at=recommendation.created_at,
            decided_at=decided_at,
            decision=decision,
            decided_by=decided_by,
        )