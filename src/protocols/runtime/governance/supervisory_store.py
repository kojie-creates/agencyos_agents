"""
WQ-UNI-062 — Supervisory System Layer: Store

Append-only stores for supervisory assignments and intervention records.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All assignments and interventions must be recorded
  - Queryable: Support lookup by system_id, supervisor_id, role
  - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .supervisory_schema import (
    SupervisorAssignment,
    InterventionRecord,
    SupervisoryEvent,
    SupervisorRole,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ASSIGNMENTS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "supervisor_assignments.jsonl"
_INTERVENTIONS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "supervisor_interventions.jsonl"
_EVENTS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "supervisory_events.jsonl"


# ---------------------------------------------------------------------------
# Supervisor Assignment Store
# ---------------------------------------------------------------------------

class SupervisorAssignmentStore:
    """
    Append-only store for supervisor assignments.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _ASSIGNMENTS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._assignments: List[SupervisorAssignment] = []
        self._index_by_system: Dict[str, int] = {}
        self._index_by_supervisor: Dict[str, List[int]] = {}
        self._index_by_role: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing assignments from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    assignment = SupervisorAssignment(
                        assignment_id=raw["assignment_id"],
                        system_id=raw["system_id"],
                        supervisor_id=raw["supervisor_id"],
                        role=SupervisorRole(raw["role"]),
                        scope=raw["scope"],
                        assigned_at=raw["assigned_at"],
                        assigned_by=raw["assigned_by"],
                        valid_from=raw["valid_from"],
                        valid_until=raw.get("valid_until"),
                        intervention_count=raw.get("intervention_count", 0),
                        last_intervention_at=raw.get("last_intervention_at"),
                    )
                    self._assignments.append(assignment)
                    self._index_assignment(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_assignment(self, idx: int) -> None:
        """Index an assignment by system_id, supervisor_id, and role."""
        assignment = self._assignments[idx]

        # Index by system (unique - one assignment per system)
        self._index_by_system[assignment.system_id] = idx

        # Index by supervisor
        sup_key = assignment.supervisor_id
        if sup_key not in self._index_by_supervisor:
            self._index_by_supervisor[sup_key] = []
        self._index_by_supervisor[sup_key].append(idx)

        # Index by role
        role_key = assignment.role.value
        if role_key not in self._index_by_role:
            self._index_by_role[role_key] = []
        self._index_by_role[role_key].append(idx)

    def append(self, assignment: SupervisorAssignment) -> None:
        """
        Append an assignment to the store (append-only).

        Args:
            assignment: SupervisorAssignment to append

        Raises:
            ValueError: If assignment is None
        """
        if assignment is None:
            raise ValueError("SupervisorAssignmentStore.append: assignment cannot be None")

        with self._lock:
            idx = len(self._assignments)
            self._assignments.append(assignment)
            self._index_assignment(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(assignment.to_dict()) + "\n")

    def get_by_system(self, system_id: str) -> Optional[SupervisorAssignment]:
        """Return assignment for a specific system, or None if not found."""
        idx = self._index_by_system.get(system_id)
        if idx is None:
            return None
        return self._assignments[idx]

    def get_by_supervisor(self, supervisor_id: str) -> List[SupervisorAssignment]:
        """Return all assignments for a specific supervisor."""
        indices = self._index_by_supervisor.get(supervisor_id, [])
        return [self._assignments[i] for i in indices]

    def get_by_role(self, role: SupervisorRole) -> List[SupervisorAssignment]:
        """Return all assignments with a specific role."""
        indices = self._index_by_role.get(role.value, [])
        return [self._assignments[i] for i in indices]

    def get_all(self) -> List[SupervisorAssignment]:
        """Return all assignments in chronological order."""
        return list(self._assignments)

    def get_assignment_summary(self) -> Dict[str, Any]:
        """Return summary statistics for assignments."""
        total = len(self._assignments)
        role_counts: Dict[str, int] = {}
        for assignment in self._assignments:
            role_key = assignment.role.value
            role_counts[role_key] = role_counts.get(role_key, 0) + 1

        return {
            "total_assignments": total,
            "role_distribution": role_counts,
        }


# ---------------------------------------------------------------------------
# Intervention Record Store
# ---------------------------------------------------------------------------

class InterventionRecordStore:
    """
    Append-only store for intervention records.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _INTERVENTIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._interventions: List[InterventionRecord] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_supervisor: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_assignment: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing interventions from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    intervention = InterventionRecord(
                        intervention_id=raw["intervention_id"],
                        assignment_id=raw["assignment_id"],
                        system_id=raw["system_id"],
                        supervisor_id=raw["supervisor_id"],
                        intervention_type=raw["intervention_type"],
                        reason=raw["reason"],
                        timestamp=raw["timestamp"],
                        prior_state_hash=raw["prior_state_hash"],
                        post_state_hash=raw.get("post_state_hash"),
                        outcome=raw["outcome"],
                    )
                    self._interventions.append(intervention)
                    self._index_intervention(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_intervention(self, idx: int) -> None:
        """Index an intervention by system_id, supervisor_id, type, and assignment_id."""
        intervention = self._interventions[idx]

        # Index by system
        sys_key = intervention.system_id
        if sys_key not in self._index_by_system:
            self._index_by_system[sys_key] = []
        self._index_by_system[sys_key].append(idx)

        # Index by supervisor
        sup_key = intervention.supervisor_id
        if sup_key not in self._index_by_supervisor:
            self._index_by_supervisor[sup_key] = []
        self._index_by_supervisor[sup_key].append(idx)

        # Index by type
        type_key = intervention.intervention_type
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by assignment
        assign_key = intervention.assignment_id
        if assign_key not in self._index_by_assignment:
            self._index_by_assignment[assign_key] = []
        self._index_by_assignment[assign_key].append(idx)

    def append(self, intervention: InterventionRecord) -> None:
        """Append an intervention to the store (append-only)."""
        if intervention is None:
            raise ValueError("InterventionRecordStore.append: intervention cannot be None")

        with self._lock:
            idx = len(self._interventions)
            self._interventions.append(intervention)
            self._index_intervention(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(intervention.to_dict()) + "\n")

    def get_by_system(self, system_id: str) -> List[InterventionRecord]:
        """Return all interventions for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._interventions[i] for i in indices]

    def get_by_supervisor(self, supervisor_id: str) -> List[InterventionRecord]:
        """Return all interventions by a specific supervisor."""
        indices = self._index_by_supervisor.get(supervisor_id, [])
        return [self._interventions[i] for i in indices]

    def get_by_type(self, intervention_type: str) -> List[InterventionRecord]:
        """Return all interventions of a specific type."""
        indices = self._index_by_type.get(intervention_type, [])
        return [self._interventions[i] for i in indices]

    def get_by_assignment(self, assignment_id: str) -> List[InterventionRecord]:
        """Return all interventions for a specific assignment."""
        indices = self._index_by_assignment.get(assignment_id, [])
        return [self._interventions[i] for i in indices]

    def get_all(self) -> List[InterventionRecord]:
        """Return all interventions in chronological order."""
        return list(self._interventions)

    def get_intervention_summary(self) -> Dict[str, Any]:
        """Return summary statistics for interventions."""
        total = len(self._interventions)
        type_counts: Dict[str, int] = {}
        outcome_counts: Dict[str, int] = {}

        for intervention in self._interventions:
            type_key = intervention.intervention_type
            type_counts[type_key] = type_counts.get(type_key, 0) + 1
            outcome_key = intervention.outcome
            outcome_counts[outcome_key] = outcome_counts.get(outcome_key, 0) + 1

        return {
            "total_interventions": total,
            "type_distribution": type_counts,
            "outcome_distribution": outcome_counts,
        }


# ---------------------------------------------------------------------------
# Supervisory Event Store
# ---------------------------------------------------------------------------

class SupervisoryEventStore:
    """
    Append-only store for supervisory events (audit log).

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _EVENTS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._events: List[SupervisoryEvent] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing events from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    event = SupervisoryEvent(
                        event_id=raw["event_id"],
                        event_type=raw["event_type"],
                        system_id=raw["system_id"],
                        supervisor_id=raw.get("supervisor_id"),
                        timestamp=raw["timestamp"],
                        context=raw.get("context", {}),
                    )
                    self._events.append(event)
                    self._index_event(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_event(self, idx: int) -> None:
        """Index an event by system_id and event_type."""
        event = self._events[idx]

        # Index by system
        sys_key = event.system_id
        if sys_key not in self._index_by_system:
            self._index_by_system[sys_key] = []
        self._index_by_system[sys_key].append(idx)

        # Index by type
        type_key = event.event_type
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

    def append(self, event: SupervisoryEvent) -> None:
        """Append an event to the store (append-only)."""
        if event is None:
            raise ValueError("SupervisoryEventStore.append: event cannot be None")

        with self._lock:
            idx = len(self._events)
            self._events.append(event)
            self._index_event(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event.to_dict()) + "\n")

    def get_by_system(self, system_id: str) -> List[SupervisoryEvent]:
        """Return all events for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._events[i] for i in indices]

    def get_by_type(self, event_type: str) -> List[SupervisoryEvent]:
        """Return all events of a specific type."""
        indices = self._index_by_type.get(event_type, [])
        return [self._events[i] for i in indices]

    def get_all(self) -> List[SupervisoryEvent]:
        """Return all events in chronological order."""
        return list(self._events)

    def get_event_summary(self) -> Dict[str, Any]:
        """Return summary statistics for events."""
        total = len(self._events)
        type_counts: Dict[str, int] = {}

        for event in self._events:
            type_key = event.event_type
            type_counts[type_key] = type_counts.get(type_key, 0) + 1

        return {
            "total_events": total,
            "type_distribution": type_counts,
        }


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_SUPERVISOR_ASSIGNMENT_STORE = SupervisorAssignmentStore()
_INTERVENTION_RECORD_STORE = InterventionRecordStore()
_SUPERVISORY_EVENT_STORE = SupervisoryEventStore()


def get_supervisor_assignment_store() -> SupervisorAssignmentStore:
    """Get the supervisor assignment store singleton."""
    return _SUPERVISOR_ASSIGNMENT_STORE


def get_intervention_record_store() -> InterventionRecordStore:
    """Get the intervention record store singleton."""
    return _INTERVENTION_RECORD_STORE


def get_supervisory_event_store() -> SupervisoryEventStore:
    """Get the supervisory event store singleton."""
    return _SUPERVISORY_EVENT_STORE
