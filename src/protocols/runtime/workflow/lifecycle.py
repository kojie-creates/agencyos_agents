"""
Workflow lifecycle state enum and transition validation.

Legal transitions:
  ACTIVE -> INACTIVE, ARCHIVED
  INACTIVE -> ACTIVE, ARCHIVED
  ARCHIVED -> DELETED
  DELETED -> (terminal, no outbound transitions)
"""
from __future__ import annotations

from enum import Enum


class WorkflowState(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"
    DELETED = "DELETED"


_LEGAL_TRANSITIONS: dict[WorkflowState, set[WorkflowState]] = {
    WorkflowState.ACTIVE: {WorkflowState.INACTIVE, WorkflowState.ARCHIVED},
    WorkflowState.INACTIVE: {WorkflowState.ACTIVE, WorkflowState.ARCHIVED},
    WorkflowState.ARCHIVED: {WorkflowState.DELETED},
    WorkflowState.DELETED: set(),
}


class WorkflowLifecycleTransitionError(Exception):
    """Raised when a lifecycle transition is not permitted."""


def validate_transition(
    from_state: WorkflowState, to_state: WorkflowState
) -> None:
    """Raise WorkflowLifecycleTransitionError if the transition from_state -> to_state is illegal."""
    allowed = _LEGAL_TRANSITIONS.get(from_state, set())
    if to_state not in allowed:
        raise WorkflowLifecycleTransitionError(
            f"Illegal lifecycle transition: {from_state.value} -> {to_state.value}. "
            f"Allowed from {from_state.value}: "
            f"{[s.value for s in allowed] if allowed else 'none'}"
        )
