"""
WQ-379 — On-Call System & SLA Enforcement: schema definitions.

Frozen dataclasses for:
  - OnCallShift         — defines a single on-call shift window
  - SLATarget           — SLA target with response and acknowledgement deadlines
  - ResponseTimeRecord  — per-incident response timing record
  - IncidentSLA         — ties an incident to its governing SLA target

Design constraints:
  - All dataclasses are frozen (immutable after construction).
  - All types have to_dict() returning a plain dict safe for JSON serialisation.
  - No I/O in this module.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# On-Call Shift
# ---------------------------------------------------------------------------


class OnCallRole(str, Enum):
    """On-call role types."""

    PRIMARY = "primary"
    SECONDARY = "secondary"
    ESCALATION = "escalation"


@dataclass(frozen=True)
class OnCallShift:
    """
    Defines a single on-call shift window.

    Fields
    ------
    shift_id     : Unique identifier (UUID4 string).
    assignee     : Actor ID currently on call.
    role         : OnCallRole — primary, secondary, or escalation.
    started_at    : UTC datetime when the shift starts.
    ended_at     : UTC datetime when the shift ends (None if ongoing).
    rotation_index: Integer position in the rotation schedule.
    """

    shift_id: str
    assignee: str
    role: OnCallRole
    started_at: datetime
    ended_at: Optional[datetime]
    rotation_index: int

    def to_dict(self) -> dict:
        return {
            "shift_id": self.shift_id,
            "assignee": self.assignee,
            "role": self.role.value,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "rotation_index": self.rotation_index,
        }


# ---------------------------------------------------------------------------
# SLA Target
# ---------------------------------------------------------------------------


class SLAPriority(str, Enum):
    """SLA priority tiers."""

    CRITICAL = "critical"  # e.g. P0 incidents
    HIGH = "high"          # e.g. P1 incidents
    MEDIUM = "medium"     # e.g. P2 incidents
    LOW = "low"           # e.g. P3 incidents


@dataclass(frozen=True)
class SLATarget:
    """
    Defines SLA targets for a given priority tier.

    Fields
    ------
    sla_id                : Unique identifier (UUID4 string).
    priority              : SLAPriority tier this target applies to.
    response_deadline_secs : Max seconds from incident creation to first responder acknowledgement.
    resolution_deadline_secs: Max seconds from incident creation to resolution.
    escalation_interval_secs: Seconds after deadline before escalation is triggered.
    escalation_notify      : List of actor IDs to notify on escalation.
    created_at            : ISO8601 UTC timestamp.
    """

    sla_id: str
    priority: SLAPriority
    response_deadline_secs: int
    resolution_deadline_secs: int
    escalation_interval_secs: int
    escalation_notify: list[str]
    created_at: str

    def to_dict(self) -> dict:
        return {
            "sla_id": self.sla_id,
            "priority": self.priority.value,
            "response_deadline_secs": self.response_deadline_secs,
            "resolution_deadline_secs": self.resolution_deadline_secs,
            "escalation_interval_secs": self.escalation_interval_secs,
            "escalation_notify": self.escalation_notify,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Response Time Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResponseTimeRecord:
    """
    Records response timing for a single incident.

    Fields
    ------
    record_id       : Unique identifier (UUID4 string).
    incident_id     : Identifier of the incident this record is for.
    sla_id          : SLA target that was applied to this incident.
    created_at      : UTC datetime when incident was created.
    acknowledged_at : UTC datetime when first responder acknowledged; None if not yet acknowledged.
    resolved_at     : UTC datetime when incident was resolved; None if unresolved.
    response_met    : True if acknowledgement happened within response_deadline_secs; None if pending.
    resolution_met  : True if resolution happened within resolution_deadline_secs; None if pending.
    violated        : True if any SLA deadline was missed; None if pending.
    violation_detail: Human-readable description of the violation if any.
    """

    record_id: str
    incident_id: str
    sla_id: str
    created_at: datetime
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    response_met: Optional[bool] = None
    resolution_met: Optional[bool] = None
    violated: Optional[bool] = None
    violation_detail: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "incident_id": self.incident_id,
            "sla_id": self.sla_id,
            "created_at": self.created_at.isoformat(),
            "acknowledged_at": self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "response_met": self.response_met,
            "resolution_met": self.resolution_met,
            "violated": self.violated,
            "violation_detail": self.violation_detail,
        }


# ---------------------------------------------------------------------------
# Incident-to-SLA Binding
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IncidentSLA:
    """
    Binds an incident to its governing SLA target.

    Fields
    ------
    incident_id : Incident identifier.
    sla_id      : SLA target identifier.
    bound_at    : ISO8601 UTC when this binding was created.
    """

    incident_id: str
    sla_id: str
    bound_at: str

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "sla_id": self.sla_id,
            "bound_at": self.bound_at,
        }


# ---------------------------------------------------------------------------
# SLA Target Store (in-memory registry)
# ---------------------------------------------------------------------------


class SLATargetStore:
    """
    In-memory registry of SLATarget instances, keyed by sla_id.

    Thread-safe. Designed to be backed by persistence in a follow-on task.
    """

    def __init__(self) -> None:
        self._targets: dict[str, SLATarget] = {}

    def add_target(self, target: SLATarget) -> None:
        self._targets[target.sla_id] = target

    def get_target(self, sla_id: str) -> Optional[SLATarget]:
        return self._targets.get(sla_id)

    def get_target_by_priority(self, priority: SLAPriority) -> Optional[SLATarget]:
        for target in self._targets.values():
            if target.priority == priority:
                return target
        return None

    def list_targets(self) -> list[SLATarget]:
        return list(self._targets.values())
