"""
Operational Procedures Schema — WQ-308.

Defines ProcedureType enum, ProcedureRecord (definition), and
ProcedureExecution (runtime log entry).

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - IDs are caller-assigned strings (UUID4 recommended).
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional


class ProcedureType(str, Enum):
    """
    Closed taxonomy of operational procedure kinds.

    incident_response     — Steps to be logged when a governance incident occurs.
    governance_review     — Steps for scheduled or triggered governance review events.
    escalation            — Steps triggered when an escalation threshold is crossed.
    audit_preparation     — Steps triggered in preparation for an external or internal audit.
    policy_change         — Steps to follow when a governance policy is changed.
    """

    incident_response = "incident_response"
    governance_review = "governance_review"
    escalation = "escalation"
    audit_preparation = "audit_preparation"
    policy_change = "policy_change"


@dataclass(frozen=True)
class ProcedureRecord:
    """
    Immutable definition of an operational procedure.

    Fields
    ------
    procedure_id    : Unique identifier string (e.g. "PROC-001").
    name            : Human-readable name.
    procedure_type  : ProcedureType classification.
    description     : Free-text description of the procedure purpose.
    trigger_events  : Tuple of event_type strings that trigger this procedure.
    steps           : Ordered tuple of step descriptions (logging only; no automation).
    owner           : actor_id of the person responsible for this procedure.
    created_at      : ISO8601 UTC timestamp.
    updated_at      : ISO8601 UTC timestamp.
    """

    procedure_id: str
    name: str
    procedure_type: ProcedureType
    description: str
    trigger_events: tuple
    steps: tuple
    owner: str
    created_at: str
    updated_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "procedure_id": self.procedure_id,
            "name": self.name,
            "procedure_type": self.procedure_type.value,
            "description": self.description,
            "trigger_events": list(self.trigger_events),
            "steps": list(self.steps),
            "owner": self.owner,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ProcedureExecution:
    """
    Immutable log entry for a single procedure execution triggered by an event.

    Fields
    ------
    execution_id    : Unique identifier string (UUID4).
    procedure_id    : ID of the ProcedureRecord that was triggered.
    triggered_by    : event_type string that caused this execution.
    event_context   : Arbitrary key-value dict capturing the triggering event payload.
    executed_at     : ISO8601 UTC timestamp of when the trigger fired.
    actor           : actor_id that caused the triggering event (if available).
    notes           : Optional free-text notes recorded at trigger time.
    """

    execution_id: str
    procedure_id: str
    triggered_by: str
    event_context: Dict[str, Any]
    executed_at: str
    actor: Optional[str] = None
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "procedure_id": self.procedure_id,
            "triggered_by": self.triggered_by,
            "event_context": self.event_context,
            "executed_at": self.executed_at,
            "actor": self.actor,
            "notes": self.notes,
        }
