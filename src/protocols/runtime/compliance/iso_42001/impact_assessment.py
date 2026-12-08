"""ISO 42001 Clause 8.4 -- AI System Impact Assessment.

WQ-UNI-3527: Documents the methodology and records for assessing potential
consequences of AI systems on individuals, groups, and society before
deployment and after significant changes per ISO 42001 8.4.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class ImpactLevel(str, enum.Enum):
    negligible = "negligible"
    minor = "minor"
    moderate = "moderate"
    significant = "significant"
    severe = "severe"


@dataclass(frozen=True)
class ImpactAssessment:
    assessment_id: str
    subject_description: str
    scope: str
    individual_impact: ImpactLevel
    group_impact: ImpactLevel
    societal_impact: ImpactLevel
    mitigating_factors: tuple[str, ...]
    assessed_by: str
    assessed_at: str
    review_date: str
    linked_change_ids: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "assessment_id": self.assessment_id,
            "subject_description": self.subject_description,
            "scope": self.scope,
            "individual_impact": self.individual_impact.value,
            "group_impact": self.group_impact.value,
            "societal_impact": self.societal_impact.value,
            "mitigating_factors": list(self.mitigating_factors),
            "assessed_by": self.assessed_by,
            "assessed_at": self.assessed_at,
            "review_date": self.review_date,
            "linked_change_ids": list(self.linked_change_ids),
        }

    @property
    def max_impact(self) -> ImpactLevel:
        levels = [ImpactLevel]
        vals = {
            ImpactLevel.negligible: 0,
            ImpactLevel.minor: 1,
            ImpactLevel.moderate: 2,
            ImpactLevel.significant: 3,
            ImpactLevel.severe: 4,
        }
        max_val = max(
            vals[self.individual_impact],
            vals[self.group_impact],
            vals[self.societal_impact],
        )
        for k, v in vals.items():
            if v == max_val:
                return k
        return ImpactLevel.negligible


class ImpactAssessmentStore:
    """In-memory, thread-safe store for AI system impact assessments."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._assessments: dict[str, ImpactAssessment] = {}

    def add_assessment(self, assessment: ImpactAssessment) -> None:
        with self._lock:
            self._assessments[assessment.assessment_id] = assessment

    def get_assessment(self, assessment_id: str) -> Optional[ImpactAssessment]:
        with self._lock:
            return self._assessments.get(assessment_id)

    def list_all(self) -> List[ImpactAssessment]:
        with self._lock:
            return list(self._assessments.values())

    def list_by_scope(self, scope: str) -> List[ImpactAssessment]:
        with self._lock:
            return [a for a in self._assessments.values() if a.scope == scope]


class ImpactAssessmentEngine:
    """Orchestrates AI system impact assessments per ISO 42001 Clause 8.4."""

    def __init__(self, store: Optional[ImpactAssessmentStore] = None) -> None:
        self._store = store or ImpactAssessmentStore()

    def conduct_assessment(
        self,
        subject_description: str,
        scope: str,
        individual_impact: ImpactLevel,
        group_impact: ImpactLevel,
        societal_impact: ImpactLevel,
        mitigating_factors: tuple[str, ...],
        assessed_by: str,
        review_date: Optional[str] = None,
        assessment_id: Optional[str] = None,
    ) -> ImpactAssessment:
        assessment_id = assessment_id or f"IA-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        if review_date is None:
            from datetime import timedelta
            review_date = (datetime.now(timezone.utc) + timedelta(days=365)).date().isoformat()
        assessment = ImpactAssessment(
            assessment_id=assessment_id,
            subject_description=subject_description,
            scope=scope,
            individual_impact=individual_impact,
            group_impact=group_impact,
            societal_impact=societal_impact,
            mitigating_factors=mitigating_factors,
            assessed_by=assessed_by,
            assessed_at=now,
            review_date=review_date,
            linked_change_ids=(),
        )
        self._store.add_assessment(assessment)
        return assessment

    def link_to_change(self, assessment_id: str, change_id: str) -> Optional[ImpactAssessment]:
        assessment = self._store.get_assessment(assessment_id)
        if assessment is None:
            return None
        updated = ImpactAssessment(
            assessment_id=assessment.assessment_id,
            subject_description=assessment.subject_description,
            scope=assessment.scope,
            individual_impact=assessment.individual_impact,
            group_impact=assessment.group_impact,
            societal_impact=assessment.societal_impact,
            mitigating_factors=assessment.mitigating_factors,
            assessed_by=assessment.assessed_by,
            assessed_at=assessment.assessed_at,
            review_date=assessment.review_date,
            linked_change_ids=tuple(list(assessment.linked_change_ids) + [change_id]),
        )
        self._store.add_assessment(updated)
        return updated

    def requires_review(self, assessment_id: str) -> bool:
        assessment = self._store.get_assessment(assessment_id)
        if assessment is None:
            return False
        today = datetime.now(timezone.utc).date().isoformat()
        return today >= assessment.review_date

    def list_by_scope(self, scope: str) -> List[ImpactAssessment]:
        return self._store.list_by_scope(scope)

    def list_all(self) -> List[ImpactAssessment]:
        return self._store.list_all()

    def get_assessment(self, assessment_id: str) -> Optional[ImpactAssessment]:
        return self._store.get_assessment(assessment_id)
