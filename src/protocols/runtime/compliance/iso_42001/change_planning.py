"""ISO 42001 Clause 6.3 -- Planning of Changes.

WQ-UNI-3527: Planned changes to the AIMS, including change impact assessment,
approval workflow, and affected-clause tracking per ISO 42001 6.3.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class ChangeType(str, enum.Enum):
    process = "process"
    system = "system"
    policy = "policy"
    scope = "scope"


class ApprovalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


@dataclass(frozen=True)
class PlannedChange:
    change_id: str
    title: str
    description: str
    change_type: ChangeType
    impact_assessment_id: Optional[str]
    affected_clauses: tuple[str, ...]
    risk_level_before: Optional[str]
    risk_level_after: Optional[str]
    approval_status: ApprovalStatus
    planned_by: str
    planned_at: str
    approved_at: Optional[str]
    approved_by: Optional[str]

    def to_dict(self) -> dict:
        return {
            "change_id": self.change_id,
            "title": self.title,
            "description": self.description,
            "change_type": self.change_type.value,
            "impact_assessment_id": self.impact_assessment_id,
            "affected_clauses": list(self.affected_clauses),
            "risk_level_before": self.risk_level_before,
            "risk_level_after": self.risk_level_after,
            "approval_status": self.approval_status.value,
            "planned_by": self.planned_by,
            "planned_at": self.planned_at,
            "approved_at": self.approved_at,
            "approved_by": self.approved_by,
        }


class ChangePlanningStore:
    """In-memory, thread-safe store for planned changes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._changes: dict[str, PlannedChange] = {}

    def add_change(self, change: PlannedChange) -> None:
        with self._lock:
            self._changes[change.change_id] = change

    def get_change(self, change_id: str) -> Optional[PlannedChange]:
        with self._lock:
            return self._changes.get(change_id)

    def list_all(self) -> List[PlannedChange]:
        with self._lock:
            return list(self._changes.values())

    def list_by_status(self, status: ApprovalStatus) -> List[PlannedChange]:
        with self._lock:
            return [c for c in self._changes.values() if c.approval_status == status]


class ChangePlanningEngine:
    """Orchestrates change planning per ISO 42001 Clause 6.3."""

    def __init__(self, store: Optional[ChangePlanningStore] = None) -> None:
        self._store = store or ChangePlanningStore()

    def plan_change(
        self,
        title: str,
        description: str,
        change_type: ChangeType,
        affected_clauses: tuple[str, ...],
        planned_by: str,
        risk_level_before: Optional[str] = None,
        change_id: Optional[str] = None,
    ) -> PlannedChange:
        change_id = change_id or f"CHG-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        change = PlannedChange(
            change_id=change_id,
            title=title,
            description=description,
            change_type=change_type,
            impact_assessment_id=None,
            affected_clauses=affected_clauses,
            risk_level_before=risk_level_before,
            risk_level_after=None,
            approval_status=ApprovalStatus.pending,
            planned_by=planned_by,
            planned_at=now,
            approved_at=None,
            approved_by=None,
        )
        self._store.add_change(change)
        return change

    def link_impact_assessment(self, change_id: str, assessment_id: str) -> Optional[PlannedChange]:
        change = self._store.get_change(change_id)
        if change is None:
            return None
        updated = PlannedChange(
            change_id=change.change_id,
            title=change.title,
            description=change.description,
            change_type=change.change_type,
            impact_assessment_id=assessment_id,
            affected_clauses=change.affected_clauses,
            risk_level_before=change.risk_level_before,
            risk_level_after=change.risk_level_after,
            approval_status=change.approval_status,
            planned_by=change.planned_by,
            planned_at=change.planned_at,
            approved_at=change.approved_at,
            approved_by=change.approved_by,
        )
        self._store.add_change(updated)
        return updated

    def approve_change(
        self, change_id: str, approved_by: str, risk_level_after: Optional[str] = None
    ) -> Optional[PlannedChange]:
        change = self._store.get_change(change_id)
        if change is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        updated = PlannedChange(
            change_id=change.change_id,
            title=change.title,
            description=change.description,
            change_type=change.change_type,
            impact_assessment_id=change.impact_assessment_id,
            affected_clauses=change.affected_clauses,
            risk_level_before=change.risk_level_before,
            risk_level_after=risk_level_after,
            approval_status=ApprovalStatus.approved,
            planned_by=change.planned_by,
            planned_at=change.planned_at,
            approved_at=now,
            approved_by=approved_by,
        )
        self._store.add_change(updated)
        return updated

    def reject_change(self, change_id: str, approved_by: str) -> Optional[PlannedChange]:
        change = self._store.get_change(change_id)
        if change is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        updated = PlannedChange(
            change_id=change.change_id,
            title=change.title,
            description=change.description,
            change_type=change.change_type,
            impact_assessment_id=change.impact_assessment_id,
            affected_clauses=change.affected_clauses,
            risk_level_before=change.risk_level_before,
            risk_level_after=change.risk_level_after,
            approval_status=ApprovalStatus.rejected,
            planned_by=change.planned_by,
            planned_at=change.planned_at,
            approved_at=now,
            approved_by=approved_by,
        )
        self._store.add_change(updated)
        return updated

    def list_pending(self) -> List[PlannedChange]:
        return self._store.list_by_status(ApprovalStatus.pending)

    def list_all(self) -> List[PlannedChange]:
        return self._store.list_all()

    def get_change(self, change_id: str) -> Optional[PlannedChange]:
        return self._store.get_change(change_id)
