"""
GDPR Art 22 Human Review Records — WQ-UNI-367.

Defines:
  - HumanReviewRequired: event emitted when BLOCKED verdict is issued
  - HumanReviewSubmission: record of human review completion

Human review is a first-class gate transition under Art 22(3):
  When a decision is BLOCKED, the data subject has the right to obtain
  human intervention, to express their point of view, and to contest
  the decision. The gate cannot transition to CONDITIONAL_APPROVED
  without a valid HumanReviewSubmission.

Regulatory basis: GDPR Art 22(3) — right to obtain human intervention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Optional


# ---------------------------------------------------------------------------
# HumanReviewRequired event
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HumanReviewRequired:
    """
    Event emitted when Art 22 gate issues a BLOCKED verdict.

    Contains the information needed to:
      - Route the review to a qualified human reviewer
      - Inform the data subject of their right to contest
      - Track SLA compliance

    Fields:
        decision_id:          Identifier of the blocked decision.
        reason:               Why the decision was blocked.
        review_points:        Specific points requiring human assessment.
        sla_deadline:         ISO8601 — deadline for human review completion.
        event_type:           Always "HumanReviewRequired".
    """
    decision_id: str
    reason: str
    review_points: tuple
    sla_deadline: str
    event_type: str = "HumanReviewRequired"

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "decision_id": self.decision_id,
            "reason": self.reason,
            "review_points": list(self.review_points),
            "sla_deadline": self.sla_deadline,
        }


def human_review_required_event(
    decision_id: str,
    reason: str,
    review_points: list,
    sla_days: int = 5,
) -> HumanReviewRequired:
    """
    Factory: create a HumanReviewRequired event with SLA deadline.

    Parameters
    ----------
    decision_id:  The blocked decision's identifier.
    reason:       Why the decision was blocked.
    review_points: Specific points the human reviewer must assess.
    sla_days:     Business days within which review must be completed.
                  Defaults to 5 per GDPR Art 22(3) guidance.

    Returns
    -------
    HumanReviewRequired
    """
    # SLA deadline: 5 business days from now
    deadline = datetime.now(timezone.utc) + timedelta(days=sla_days)
    return HumanReviewRequired(
        decision_id=decision_id,
        reason=reason,
        review_points=tuple(review_points),
        sla_deadline=deadline.isoformat(),
    )


# ---------------------------------------------------------------------------
# HumanReviewSubmission
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HumanReviewSubmission:
    """
    Record of human review completion for an Art 22 BLOCKED decision.

    The gate transitions from BLOCKED to CONDITIONAL_APPROVED when a
    valid HumanReviewSubmission is provided at re-evaluation time.

    Fields:
        submission_id:   Unique identifier for this submission.
        decision_id:     The decision being reviewed.
        reviewer_id:     Identity of the human reviewer (actor_id).
        opinion:         Reviewer's opinion: "approve" | "deny".
        notes:          Reviewer's notes and reasoning.
        sla_deadline:   ISO8601 — original SLA deadline.
        reviewed_at:    ISO8601 — when the review was completed.
    """
    submission_id: str
    decision_id: str
    reviewer_id: str
    opinion: str  # "approve" | "deny"
    notes: str = ""
    sla_deadline: str = ""
    reviewed_at: str = ""

    def __post_init__(self) -> None:
        valid_opinions = frozenset({"approve", "deny"})
        if self.opinion not in valid_opinions:
            raise ValueError(
                f"opinion must be one of {valid_opinions}, got '{self.opinion}'"
            )

    @property
    def is_approval(self) -> bool:
        """True if the reviewer approved the automated decision."""
        return self.opinion == "approve"

    @property
    def is_denial(self) -> bool:
        """True if the reviewer denied/prohibited the automated decision."""
        return self.opinion == "deny"

    def to_dict(self) -> dict:
        return {
            "submission_id": self.submission_id,
            "decision_id": self.decision_id,
            "reviewer_id": self.reviewer_id,
            "opinion": self.opinion,
            "notes": self.notes,
            "sla_deadline": self.sla_deadline,
            "reviewed_at": self.reviewed_at,
        }
