"""ISO 42001 Clause 9.3 -- Management review.

WQ-UNI-3530: Management review process at planned intervals covering
suitability, adequacy, and effectiveness of the AIMS, with documented
inputs, outputs, and decisions per ISO 42001 9.3.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class ReviewStatus(str, enum.Enum):
    scheduled = "scheduled"
    in_progress = "in_progress"
    completed = "completed"


class DecisionType(str, enum.Enum):
    improvement_opportunity = "improvement_opportunity"
    aims_change = "aims_change"
    resource_allocation = "resource_allocation"
    policy_update = "policy_update"
    objective_revision = "objective_revision"


class DecisionStatus(str, enum.Enum):
    proposed = "proposed"
    approved = "approved"
    implemented = "implemented"
    verified = "verified"


@dataclass(frozen=True)
class ReviewInput:
    """Structured inputs collected for a management review session."""

    review_id: str
    previous_action_status: str
    external_internal_changes: str
    aims_performance_info: str
    audit_results_summary: str
    stakeholder_feedback: str
    risk_opportunity_status: str
    nonconformity_corrective_actions: str
    resource_adequacy: str
    improvement_recommendations: str


@dataclass(frozen=True)
class ReviewDecision:
    decision_id: str
    review_id: str
    decision_type: DecisionType
    description: str
    responsible: str
    target_date: str
    status: DecisionStatus
    evidence_ref: Optional[str]

    def to_dict(self) -> dict:
        return {
            "decision_id": self.decision_id,
            "review_id": self.review_id,
            "decision_type": self.decision_type.value,
            "description": self.description,
            "responsible": self.responsible,
            "target_date": self.target_date,
            "status": self.status.value,
            "evidence_ref": self.evidence_ref,
        }


@dataclass(frozen=True)
class ManagementReview:
    review_id: str
    interval_days: int
    scheduled_date: str
    completed_date: Optional[str]
    status: ReviewStatus
    participants: List[str]
    chaired_by: str
    summary: Optional[str]
    suitability_assessment: Optional[str]
    adequacy_assessment: Optional[str]
    effectiveness_assessment: Optional[str]
    decision_ids: List[str]

    def to_dict(self) -> dict:
        return {
            "review_id": self.review_id,
            "interval_days": self.interval_days,
            "scheduled_date": self.scheduled_date,
            "completed_date": self.completed_date,
            "status": self.status.value,
            "participants": self.participants,
            "chaired_by": self.chaired_by,
            "summary": self.summary,
            "suitability_assessment": self.suitability_assessment,
            "adequacy_assessment": self.adequacy_assessment,
            "effectiveness_assessment": self.effectiveness_assessment,
            "decision_ids": self.decision_ids,
        }


class ManagementReviewStore:
    """In-memory, thread-safe store for management reviews and decisions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reviews: dict[str, ManagementReview] = {}
        self._inputs: dict[str, ReviewInput] = {}
        self._decisions: dict[str, ReviewDecision] = {}

    def add_review(self, review: ManagementReview) -> None:
        with self._lock:
            self._reviews[review.review_id] = review

    def get_review(self, review_id: str) -> Optional[ManagementReview]:
        with self._lock:
            return self._reviews.get(review_id)

    def list_reviews(self) -> List[ManagementReview]:
        with self._lock:
            return list(self._reviews.values())

    def add_input(self, review_input: ReviewInput) -> None:
        with self._lock:
            self._inputs[review_input.review_id] = review_input

    def get_input(self, review_id: str) -> Optional[ReviewInput]:
        with self._lock:
            return self._inputs.get(review_id)

    def add_decision(self, decision: ReviewDecision) -> None:
        with self._lock:
            self._decisions[decision.decision_id] = decision

    def get_decision(self, decision_id: str) -> Optional[ReviewDecision]:
        with self._lock:
            return self._decisions.get(decision_id)

    def list_decisions(self) -> List[ReviewDecision]:
        with self._lock:
            return list(self._decisions.values())


class ManagementReviewEngine:
    """Orchestrates AIMS management reviews per ISO 42001 Clause 9.3."""

    def __init__(self, store: Optional[ManagementReviewStore] = None) -> None:
        self._store = store or ManagementReviewStore()

    def schedule_review(
        self,
        interval_days: int,
        participants: List[str],
        chaired_by: str,
        review_id: Optional[str] = None,
    ) -> ManagementReview:
        review_id = review_id or f"MGR-{uuid.uuid4().hex[:8].upper()}"
        from datetime import timedelta
        scheduled = (datetime.now(timezone.utc) + timedelta(days=interval_days)).date().isoformat()
        review = ManagementReview(
            review_id=review_id,
            interval_days=interval_days,
            scheduled_date=scheduled,
            completed_date=None,
            status=ReviewStatus.scheduled,
            participants=participants,
            chaired_by=chaired_by,
            summary=None,
            suitability_assessment=None,
            adequacy_assessment=None,
            effectiveness_assessment=None,
            decision_ids=[],
        )
        self._store.add_review(review)
        return review

    def collect_review_inputs(
        self,
        review_id: str,
        previous_action_status: str,
        external_internal_changes: str,
        aims_performance_info: str,
        audit_results_summary: str,
        stakeholder_feedback: str,
        risk_opportunity_status: str,
        nonconformity_corrective_actions: str,
        resource_adequacy: str,
        improvement_recommendations: str,
    ) -> Optional[ReviewInput]:
        review = self._store.get_review(review_id)
        if review is None:
            return None
        ri = ReviewInput(
            review_id=review_id,
            previous_action_status=previous_action_status,
            external_internal_changes=external_internal_changes,
            aims_performance_info=aims_performance_info,
            audit_results_summary=audit_results_summary,
            stakeholder_feedback=stakeholder_feedback,
            risk_opportunity_status=risk_opportunity_status,
            nonconformity_corrective_actions=nonconformity_corrective_actions,
            resource_adequacy=resource_adequacy,
            improvement_recommendations=improvement_recommendations,
        )
        self._store.add_input(ri)
        updated = ManagementReview(
            review_id=review.review_id,
            interval_days=review.interval_days,
            scheduled_date=review.scheduled_date,
            completed_date=review.completed_date,
            status=ReviewStatus.in_progress,
            participants=review.participants,
            chaired_by=review.chaired_by,
            summary=review.summary,
            suitability_assessment=review.suitability_assessment,
            adequacy_assessment=review.adequacy_assessment,
            effectiveness_assessment=review.effectiveness_assessment,
            decision_ids=review.decision_ids,
        )
        self._store.add_review(updated)
        return ri

    def record_decision(
        self,
        review_id: str,
        decision_type: DecisionType,
        description: str,
        responsible: str,
        target_date: str,
        decision_id: Optional[str] = None,
    ) -> Optional[ReviewDecision]:
        review = self._store.get_review(review_id)
        if review is None:
            return None
        decision_id = decision_id or f"DEC-{uuid.uuid4().hex[:8].upper()}"
        decision = ReviewDecision(
            decision_id=decision_id,
            review_id=review_id,
            decision_type=decision_type,
            description=description,
            responsible=responsible,
            target_date=target_date,
            status=DecisionStatus.proposed,
            evidence_ref=None,
        )
        self._store.add_decision(decision)
        updated = ManagementReview(
            review_id=review.review_id,
            interval_days=review.interval_days,
            scheduled_date=review.scheduled_date,
            completed_date=review.completed_date,
            status=review.status,
            participants=review.participants,
            chaired_by=review.chaired_by,
            summary=review.summary,
            suitability_assessment=review.suitability_assessment,
            adequacy_assessment=review.adequacy_assessment,
            effectiveness_assessment=review.effectiveness_assessment,
            decision_ids=review.decision_ids + [decision_id],
        )
        self._store.add_review(updated)
        return decision

    def complete_review(
        self,
        review_id: str,
        summary: str,
        suitability: str,
        adequacy: str,
        effectiveness: str,
    ) -> Optional[ManagementReview]:
        review = self._store.get_review(review_id)
        if review is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        completed = ManagementReview(
            review_id=review.review_id,
            interval_days=review.interval_days,
            scheduled_date=review.scheduled_date,
            completed_date=now,
            status=ReviewStatus.completed,
            participants=review.participants,
            chaired_by=review.chaired_by,
            summary=summary,
            suitability_assessment=suitability,
            adequacy_assessment=adequacy,
            effectiveness_assessment=effectiveness,
            decision_ids=review.decision_ids,
        )
        self._store.add_review(completed)
        return completed

    def list_reviews(self) -> List[ManagementReview]:
        return self._store.list_reviews()

    def list_decisions(self) -> List[ReviewDecision]:
        return self._store.list_decisions()

    def list_decisions_by_review(self, review_id: str) -> List[ReviewDecision]:
        return [d for d in self._store.list_decisions() if d.review_id == review_id]

    def get_review(self, review_id: str) -> Optional[ManagementReview]:
        return self._store.get_review(review_id)

    def get_decision(self, decision_id: str) -> Optional[ReviewDecision]:
        return self._store.get_decision(decision_id)

    def get_review_inputs(self, review_id: str) -> Optional[ReviewInput]:
        return self._store.get_input(review_id)
