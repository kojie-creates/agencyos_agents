"""
WQ-UNI-062 — Supervisory System Layer: Schema

Defines the schema for human oversight and intervention mechanisms.

Design constraints:
  - Closed taxonomy: Supervisor roles cannot be extended without WQ item
  - Explicit assignment: No implicit or inferred supervisory relationships
  - Deterministic: All outputs are reproducible under identical conditions
  - Failure on missing: Missing supervisor assignment results in failure state for critical operations
  - Audit trail: All interventions are immutably logged with temporal validity
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SupervisorRole(str, Enum):
    """
    Closed taxonomy of supervisor authority levels.

    Cannot be extended without a new WQ item.
    """
    ADVISORY = "advisory"              # Post-execution review only
    OVERSIGHT = "oversight"            # Pre-execution approval required
    CONTROL = "control"                # Can halt/override execution
    EMERGENCY = "emergency"            # Full kill-switch authority


SUPERVISOR_ROLES = frozenset({
    SupervisorRole.ADVISORY,
    SupervisorRole.OVERSIGHT,
    SupervisorRole.CONTROL,
    SupervisorRole.EMERGENCY,
})


@dataclass(frozen=True)
class SupervisorAssignment:
    """
    Explicit assignment of a human supervisor to an AI system or operation.

    Fields:
        assignment_id: Unique identifier for this assignment
        system_id: Identifier of the AI system being supervised
        supervisor_id: Human supervisor identifier
        role: Authority level (SupervisorRole)
        scope: "global", "system:{id}", or "operation:{type}"
        assigned_at: ISO8601 timestamp of assignment
        assigned_by: Actor that made the assignment
        valid_from: ISO8601 timestamp when assignment becomes effective
        valid_until: ISO8601 timestamp when assignment expires (None = indefinite)
        intervention_count: Number of interventions performed
        last_intervention_at: ISO8601 timestamp of last intervention (None = never)
    """
    assignment_id: str
    system_id: str
    supervisor_id: str
    role: SupervisorRole
    scope: str
    assigned_at: str
    assigned_by: str
    valid_from: str
    valid_until: Optional[str]
    intervention_count: int = 0
    last_intervention_at: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "assignment_id": self.assignment_id,
            "system_id": self.system_id,
            "supervisor_id": self.supervisor_id,
            "role": self.role.value,
            "scope": self.scope,
            "assigned_at": self.assigned_at,
            "assigned_by": self.assigned_by,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "intervention_count": self.intervention_count,
            "last_intervention_at": self.last_intervention_at,
        }


@dataclass(frozen=True)
class InterventionRecord:
    """
    Immutable record of a supervisory intervention.

    Fields:
        intervention_id: Unique identifier for this intervention
        assignment_id: References the SupervisorAssignment
        system_id: Identifier of the AI system
        supervisor_id: Human supervisor who intervened
        intervention_type: "override", "halt", "modification", or "advisory"
        reason: Human-readable explanation for intervention
        timestamp: ISO8601 timestamp of intervention
        prior_state_hash: SHA256 of system state before intervention
        post_state_hash: SHA256 of system state after (None if no modification)
        outcome: "executed", "blocked", or "modified"
    """
    intervention_id: str
    assignment_id: str
    system_id: str
    supervisor_id: str
    intervention_type: str
    reason: str
    timestamp: str
    prior_state_hash: str
    post_state_hash: Optional[str]
    outcome: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "intervention_id": self.intervention_id,
            "assignment_id": self.assignment_id,
            "system_id": self.system_id,
            "supervisor_id": self.supervisor_id,
            "intervention_type": self.intervention_type,
            "reason": self.reason,
            "timestamp": self.timestamp,
            "prior_state_hash": self.prior_state_hash,
            "post_state_hash": self.post_state_hash,
            "outcome": self.outcome,
        }


@dataclass(frozen=True)
class SupervisoryHandoffPacket:
    """
    Handoff packet for human-in-the-loop supervisory transitions.

    Fields:
        packet_id: Unique identifier for this packet
        system_id: Identifier of the AI system
        current_state: Current system state snapshot
        pending_operation: Operation awaiting supervisory approval
        supervisor_id: Human supervisor assigned to review
        intervention_deadline: ISO8601 deadline for supervisor response
        auto_action_on_timeout: "proceed", "halt", or "escalate"
        created_at: ISO8601 timestamp of packet creation
        created_by: Actor that created the packet
    """
    packet_id: str
    system_id: str
    current_state: Dict[str, Any]
    pending_operation: str
    supervisor_id: str
    intervention_deadline: str
    auto_action_on_timeout: str
    created_at: str
    created_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "packet_id": self.packet_id,
            "system_id": self.system_id,
            "current_state": self.current_state,
            "pending_operation": self.pending_operation,
            "supervisor_id": self.supervisor_id,
            "intervention_deadline": self.intervention_deadline,
            "auto_action_on_timeout": self.auto_action_on_timeout,
            "created_at": self.created_at,
            "created_by": self.created_by,
        }


@dataclass(frozen=True)
class SupervisoryEvent:
    """
    Event record for the supervisory event log.

    Fields:
        event_id: Unique identifier for this event
        event_type: Type of supervisory event
        system_id: Identifier of the AI system
        supervisor_id: Human supervisor involved (if applicable)
        timestamp: ISO8601 timestamp of event
        context: Additional event-specific context
    """
    event_id: str
    event_type: str
    system_id: str
    supervisor_id: Optional[str]
    timestamp: str
    context: Dict[str, Any]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "system_id": self.system_id,
            "supervisor_id": self.supervisor_id,
            "timestamp": self.timestamp,
            "context": self.context,
        }


@dataclass(frozen=True)
class SupervisoryReport:
    """
    Snapshot report of supervisory state and activity.

    Fields:
        report_id: Unique identifier for this report
        generated_at: ISO8601 timestamp of report generation
        total_assignments: Number of active supervisor assignments
        active_interventions: Number of ongoing interventions
        interventions_by_type: Count of interventions by type
        emergency_halts: Number of emergency halts in reporting period
        assignment_details: List of SupervisorAssignment for reference
    """
    report_id: str
    generated_at: str
    total_assignments: int
    active_interventions: int
    interventions_by_type: Dict[str, int]
    emergency_halts: int
    assignment_details: List[SupervisorAssignment]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_assignments": self.total_assignments,
            "active_interventions": self.active_interventions,
            "interventions_by_type": self.interventions_by_type,
            "emergency_halts": self.emergency_halts,
            "assignment_details": [a.to_dict() for a in self.assignment_details],
        }
