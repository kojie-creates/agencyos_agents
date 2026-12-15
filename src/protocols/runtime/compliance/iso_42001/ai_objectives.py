"""ISO 42001 Clause 6.2 -- AI Objectives and Planning to Achieve Them.

WQ-UNI-3527: Defines measurable AI objectives with assigned responsibilities,
resources, timelines, and evaluation methods per ISO 42001 6.2.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class ObjectiveStatus(str, enum.Enum):
    draft = "draft"
    approved = "approved"
    in_progress = "in_progress"
    achieved = "achieved"
    revised = "revised"


@dataclass(frozen=True)
class AIObjective:
    objective_id: str
    title: str
    description: str
    measurable_target: str
    responsible_role: str
    resources_required: str
    timeline: str
    evaluation_method: str
    status: ObjectiveStatus
    linked_risk_ids: tuple[str, ...]
    linked_opportunity_ids: tuple[str, ...]
    created_at: str
    updated_at: str

    def to_dict(self) -> dict:
        return {
            "objective_id": self.objective_id,
            "title": self.title,
            "description": self.description,
            "measurable_target": self.measurable_target,
            "responsible_role": self.responsible_role,
            "resources_required": self.resources_required,
            "timeline": self.timeline,
            "evaluation_method": self.evaluation_method,
            "status": self.status.value,
            "linked_risk_ids": list(self.linked_risk_ids),
            "linked_opportunity_ids": list(self.linked_opportunity_ids),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class AIObjectivesStore:
    """In-memory, thread-safe store for AI objectives."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._objectives: dict[str, AIObjective] = {}

    def add_objective(self, obj: AIObjective) -> None:
        with self._lock:
            self._objectives[obj.objective_id] = obj

    def get_objective(self, objective_id: str) -> Optional[AIObjective]:
        with self._lock:
            return self._objectives.get(objective_id)

    def list_all(self) -> List[AIObjective]:
        with self._lock:
            return list(self._objectives.values())

    def list_by_status(self, status: ObjectiveStatus) -> List[AIObjective]:
        with self._lock:
            return [o for o in self._objectives.values() if o.status == status]


class AIObjectivesEngine:
    """Orchestrates AI objectives per ISO 42001 Clause 6.2."""

    def __init__(self, store: Optional[AIObjectivesStore] = None) -> None:
        self._store = store or AIObjectivesStore()

    def define_objective(
        self,
        title: str,
        description: str,
        measurable_target: str,
        responsible_role: str,
        resources_required: str,
        timeline: str,
        evaluation_method: str,
        objective_id: Optional[str] = None,
    ) -> AIObjective:
        objective_id = objective_id or f"OBJ-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        obj = AIObjective(
            objective_id=objective_id,
            title=title,
            description=description,
            measurable_target=measurable_target,
            responsible_role=responsible_role,
            resources_required=resources_required,
            timeline=timeline,
            evaluation_method=evaluation_method,
            status=ObjectiveStatus.draft,
            linked_risk_ids=(),
            linked_opportunity_ids=(),
            created_at=now,
            updated_at=now,
        )
        self._store.add_objective(obj)
        return obj

    def link_to_risk(self, objective_id: str, risk_id: str) -> Optional[AIObjective]:
        obj = self._store.get_objective(objective_id)
        if obj is None:
            return None
        updated = AIObjective(
            objective_id=obj.objective_id,
            title=obj.title,
            description=obj.description,
            measurable_target=obj.measurable_target,
            responsible_role=obj.responsible_role,
            resources_required=obj.resources_required,
            timeline=obj.timeline,
            evaluation_method=obj.evaluation_method,
            status=obj.status,
            linked_risk_ids=tuple(list(obj.linked_risk_ids) + [risk_id]),
            linked_opportunity_ids=obj.linked_opportunity_ids,
            created_at=obj.created_at,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_objective(updated)
        return updated

    def link_to_opportunity(self, objective_id: str, opportunity_id: str) -> Optional[AIObjective]:
        obj = self._store.get_objective(objective_id)
        if obj is None:
            return None
        updated = AIObjective(
            objective_id=obj.objective_id,
            title=obj.title,
            description=obj.description,
            measurable_target=obj.measurable_target,
            responsible_role=obj.responsible_role,
            resources_required=obj.resources_required,
            timeline=obj.timeline,
            evaluation_method=obj.evaluation_method,
            status=obj.status,
            linked_risk_ids=obj.linked_risk_ids,
            linked_opportunity_ids=tuple(list(obj.linked_opportunity_ids) + [opportunity_id]),
            created_at=obj.created_at,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_objective(updated)
        return updated

    def update_status(self, objective_id: str, status: ObjectiveStatus) -> Optional[AIObjective]:
        obj = self._store.get_objective(objective_id)
        if obj is None:
            return None
        updated = AIObjective(
            objective_id=obj.objective_id,
            title=obj.title,
            description=obj.description,
            measurable_target=obj.measurable_target,
            responsible_role=obj.responsible_role,
            resources_required=obj.resources_required,
            timeline=obj.timeline,
            evaluation_method=obj.evaluation_method,
            status=status,
            linked_risk_ids=obj.linked_risk_ids,
            linked_opportunity_ids=obj.linked_opportunity_ids,
            created_at=obj.created_at,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_objective(updated)
        return updated

    def list_by_status(self, status: ObjectiveStatus) -> List[AIObjective]:
        return self._store.list_by_status(status)

    def list_all(self) -> List[AIObjective]:
        return self._store.list_all()

    def get_objective(self, objective_id: str) -> Optional[AIObjective]:
        return self._store.get_objective(objective_id)
