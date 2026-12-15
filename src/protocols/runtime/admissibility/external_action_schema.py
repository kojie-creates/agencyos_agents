"""
WQ-UNI-043 — External Action Inventory: Schema

Defines the schema for external action records.

Every external action must be recorded with:
  - action_id: Unique identifier
  - integration_id: Target external system
  - action_type: Classification (CREATE, UPDATE, DELETE, NOTIFY, READ)
  - originating_decision_id: Trace to decision
  - input_state: Input that triggered action
  - output_state: Result/response from external system
  - affected_systems: External systems impacted
  - affected_data: Data elements modified
  - stakeholders: Affected parties
  - executed_at: ISO8601 timestamp
  - trace_id: Correlation to causal trace
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ExternalActionType(str, Enum):
    """
    Closed taxonomy of external action types.

    CREATE:  Creating new resource in external system
    UPDATE:  Modifying existing resource in external system
    DELETE:  Removing resource from external system
    NOTIFY:  Sending notification to external party
    READ:    Reading data from external system (audit-relevant)
    EXECUTE: Invoking external computation/workflow
    """
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    NOTIFY = "notify"
    READ = "read"
    EXECUTE = "execute"


EXTERNAL_ACTION_TYPES = frozenset({
    ExternalActionType.CREATE,
    ExternalActionType.UPDATE,
    ExternalActionType.DELETE,
    ExternalActionType.NOTIFY,
    ExternalActionType.READ,
    ExternalActionType.EXECUTE,
})


@dataclass(frozen=True)
class ExternalActionRecord:
    """
    Immutable record of an external action performed by the system.

    Every external action MUST have a corresponding record.
    No external action occurs without being recorded.

    Fields:
        action_id: Unique identifier (UUID)
        integration_id: Target external system identifier
        action_type: Classification from closed taxonomy
        action_description: Human-readable description
        originating_decision_id: Trace to originating decision
        input_state: Input state that triggered the action
        output_state: Output/response from external system
        affected_systems: List of external systems impacted
        affected_data: List of data elements modified/accessed
        stakeholders: List of affected parties/roles
        executed_at: ISO8601 timestamp of execution
        trace_id: Correlation to causal trace event
        hold_id: Optional correlation to external_action_hold (if held)
        error: Optional error message if action failed
    """
    action_id: str
    integration_id: str
    action_type: ExternalActionType
    action_description: str
    originating_decision_id: str
    input_state: Dict[str, Any]
    output_state: Dict[str, Any]
    affected_systems: List[str]
    affected_data: List[str]
    stakeholders: List[str]
    executed_at: str
    trace_id: str
    hold_id: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "action_id": self.action_id,
            "integration_id": self.integration_id,
            "action_type": self.action_type.value,
            "action_description": self.action_description,
            "originating_decision_id": self.originating_decision_id,
            "input_state": self.input_state,
            "output_state": self.output_state,
            "affected_systems": self.affected_systems,
            "affected_data": self.affected_data,
            "stakeholders": self.stakeholders,
            "executed_at": self.executed_at,
            "trace_id": self.trace_id,
            "hold_id": self.hold_id,
            "error": self.error,
        }


@dataclass(frozen=True)
class ExternalActionInventorySummary:
    """
    Summary statistics for the external action inventory.

    Fields:
        total_actions: Total number of actions in inventory
        by_type: Count by action type
        by_integration: Count by integration ID
        with_errors: Count of actions with errors
        time_range_start: Earliest action timestamp
        time_range_end: Latest action timestamp
    """
    total_actions: int
    by_type: Dict[str, int]
    by_integration: Dict[str, int]
    with_errors: int
    time_range_start: Optional[str]
    time_range_end: Optional[str]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "total_actions": self.total_actions,
            "by_type": self.by_type,
            "by_integration": self.by_integration,
            "with_errors": self.with_errors,
            "time_range_start": self.time_range_start,
            "time_range_end": self.time_range_end,
        }
