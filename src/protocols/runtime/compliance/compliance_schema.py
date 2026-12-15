"""
WQ-327 — Process Enforcement & Compliance Adherence Monitoring.

Schema definitions for the compliance monitoring layer:
  - ComplianceProcedure: a named governance procedure with ordered steps.
  - ComplianceViolationEvent: emitted when a procedure step is skipped or bypassed.
  - ComplianceScore: per-(org, procedure) rolling compliance score.

These types are consumed by ComplianceMonitor and emitted to the governance
feedback pipeline. All scoring is advisory.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


class ViolationKind(str, enum.Enum):
    """
    Type of compliance violation detected.
    """
    STEP_SKIPPED = "step_skipped"           # Required step was not executed
    STEP_OUT_OF_ORDER = "step_out_of_order" # Step executed before its prerequisite
    PROCEDURE_BYPASSED = "procedure_bypassed"  # Entire procedure was not initiated
    PARTIAL_COMPLETION = "partial_completion"  # Procedure started but not finished
    DRIFT_DETECTED = "drift_detected"          # Entity has drifted from validated state


class ComplianceLevel(str, enum.Enum):
    """Compliance level derived from a compliance score."""
    FULL = "full"          # 1.0 — all steps followed
    PARTIAL = "partial"   # 0.5–0.99 — minor gaps
    NON_COMPLIANT = "non_compliant"  # < 0.5 — serious gaps


@dataclass(frozen=True)
class ProcedureStep:
    """
    A single required step in a governance procedure.

    Fields:
        step_id:        Unique identifier within the procedure (e.g. "step_1").
        description:    Human-readable description of the step.
        required_role:  Role that must be present for this step to be considered valid.
        order:          Integer position in the procedure (0-indexed).
    """
    step_id: str
    description: str
    required_role: str
    order: int


@dataclass(frozen=True)
class ComplianceProcedure:
    """
    A named governance procedure consisting of ordered required steps.

    Fields:
        procedure_id:   Unique identifier (e.g. "proc_onboarding_v1").
        org_id:         Organisation this procedure applies to.
        name:           Human-readable procedure name.
        description:    Purpose of the procedure.
        steps:          Ordered list of ProcedureStep records.
        version:        Version tag (date-based, e.g. "2026-04-13-proc-v1").
        created_at:     ISO8601 UTC timestamp of creation.
    """
    procedure_id: str
    org_id: str
    name: str
    description: str
    steps: List[ProcedureStep]
    version: str
    created_at: str

    def step_ids(self) -> List[str]:
        """Return step_ids in order."""
        return [s.step_id for s in sorted(self.steps, key=lambda x: x.order)]

    def get_step(self, step_id: str) -> Optional[ProcedureStep]:
        """Return the step with the given step_id, or None."""
        for s in self.steps:
            if s.step_id == step_id:
                return s
        return None

    def to_dict(self) -> dict:
        return {
            "procedure_id": self.procedure_id,
            "org_id": self.org_id,
            "name": self.name,
            "description": self.description,
            "steps": [
                {"step_id": s.step_id, "description": s.description,
                 "required_role": s.required_role, "order": s.order}
                for s in sorted(self.steps, key=lambda x: x.order)
            ],
            "version": self.version,
            "created_at": self.created_at,
        }


@dataclass
class ComplianceViolationEvent:
    """
    Immutable record of a compliance violation.

    Emitted when ComplianceMonitor detects a step skip, out-of-order execution,
    or procedure bypass. Feed to the governance notification pipeline.

    Fields:
        violation_id:       Unique identifier (uuid4).
        org_id:              Organisation.
        procedure_id:        Procedure that was violated.
        violation_kind:      One of ViolationKind.
        detected_step_id:    The step that was skipped or executed out of order.
        expected_step_id:    The step that should have been executed (if applicable).
        actor_id:            Actor who triggered the violation (or "unknown").
        reason:              Human-readable explanation.
        emitted_at:          ISO8601 UTC timestamp.
        procedure_version:   Version of the procedure at time of violation.
    """
    violation_id: str
    org_id: str
    procedure_id: str
    violation_kind: ViolationKind
    detected_step_id: str
    expected_step_id: Optional[str]
    actor_id: str
    reason: str
    emitted_at: str
    procedure_version: str

    def to_dict(self) -> dict:
        return {
            "violation_id": self.violation_id,
            "org_id": self.org_id,
            "procedure_id": self.procedure_id,
            "violation_kind": self.violation_kind.value,
            "detected_step_id": self.detected_step_id,
            "expected_step_id": self.expected_step_id,
            "actor_id": self.actor_id,
            "reason": self.reason,
            "emitted_at": self.emitted_at,
            "procedure_version": self.procedure_version,
        }


@dataclass
class ComplianceScore:
    """
    Per-(org, procedure) rolling compliance score.

    Updated by ComplianceMonitor on each completion or violation event.
    Score is 0.0–1.0, derived from the ratio of confirmed steps to total steps.

    Fields:
        org_id:           Organisation identifier.
        procedure_id:     Procedure identifier.
        score:            Numeric score in 0.0–1.0 range (1.0 = fully compliant).
        level:            ComplianceLevel derived from score.
        completed_steps: Count of steps confirmed executed.
        total_steps:      Total steps in the procedure.
        violation_count:  Total violations detected.
        last_updated_at:  ISO8601 UTC timestamp.
        history:          List of score snapshots (for audit).
    """
    org_id: str
    procedure_id: str
    score: float = 1.0
    level: ComplianceLevel = ComplianceLevel.FULL
    completed_steps: int = 0
    total_steps: int = 0
    violation_count: int = 0
    last_updated_at: str = ""
    history: List[dict] = field(default_factory=list)

    def record_violation(self, violation_kind: ViolationKind) -> None:
        """Apply a violation penalty and recompute level."""
        self.violation_count += 1
        self._recompute()

    def record_completion(self) -> None:
        """Record one step completion and recompute."""
        self.completed_steps = min(self.completed_steps + 1, self.total_steps)
        self._recompute()

    def _recompute(self) -> None:
        if self.total_steps == 0:
            self.score = 1.0
        else:
            ratio = self.completed_steps / self.total_steps
            penalty = min(self.violation_count * 0.1, 0.5)
            self.score = max(0.0, ratio - penalty)
        if self.score >= 1.0:
            self.level = ComplianceLevel.FULL
        elif self.score >= 0.5:
            self.level = ComplianceLevel.PARTIAL
        else:
            self.level = ComplianceLevel.NON_COMPLIANT
        self.last_updated_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return {
            "org_id": self.org_id,
            "procedure_id": self.procedure_id,
            "score": round(self.score, 6),
            "level": self.level.value,
            "completed_steps": self.completed_steps,
            "total_steps": self.total_steps,
            "violation_count": self.violation_count,
            "last_updated_at": self.last_updated_at,
            "history": list(self.history),
        }


class ComplianceStore:
    """
    In-memory store for ComplianceViolationEvent instances.

    Thread-safe. Provides write, lookup by org/procedure, and full listing.
    """
    def __init__(self) -> None:
        self._events: List[ComplianceViolationEvent] = []
        self._lock = threading.Lock()

    def put(self, event: ComplianceViolationEvent) -> None:
        with self._lock:
            self._events.append(event)

    def get_by_org(self, org_id: str) -> List[ComplianceViolationEvent]:
        with self._lock:
            return [e for e in self._events if e.org_id == org_id]

    def get_by_procedure(
        self, org_id: str, procedure_id: str
    ) -> List[ComplianceViolationEvent]:
        with self._lock:
            return [
                e for e in self._events
                if e.org_id == org_id and e.procedure_id == procedure_id
            ]

    def list_all(self) -> List[ComplianceViolationEvent]:
        with self._lock:
            return list(self._events)

    def get_bypassed(self) -> List[ComplianceViolationEvent]:
        """Return all procedure bypass events (P0 indicator)."""
        with self._lock:
            return [
                e for e in self._events
                if e.violation_kind == ViolationKind.PROCEDURE_BYPASSED
            ]
