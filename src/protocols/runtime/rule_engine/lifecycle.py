"""
Lifecycle state enum and transition validation for rule versioning.

Legal transitions:
  DRAFT -> APPROVED
  APPROVED -> ACTIVE
  ACTIVE -> DEPRECATED
"""
from __future__ import annotations

from enum import Enum


class RuleLifecycleState(str, Enum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    ACTIVE = "ACTIVE"
    DEPRECATED = "DEPRECATED"


_LEGAL_TRANSITIONS: dict[RuleLifecycleState, set[RuleLifecycleState]] = {
    RuleLifecycleState.DRAFT: {RuleLifecycleState.APPROVED},
    RuleLifecycleState.APPROVED: {RuleLifecycleState.ACTIVE},
    RuleLifecycleState.ACTIVE: {RuleLifecycleState.DEPRECATED},
    RuleLifecycleState.DEPRECATED: set(),
}


class LifecycleTransitionError(Exception):
    """Raised when a lifecycle transition is not permitted."""


def validate_transition(
    from_state: RuleLifecycleState, to_state: RuleLifecycleState
) -> None:
    """Raise LifecycleTransitionError if the transition from_state -> to_state is illegal."""
    allowed = _LEGAL_TRANSITIONS.get(from_state, set())
    if to_state not in allowed:
        raise LifecycleTransitionError(
            f"Illegal lifecycle transition: {from_state.value} -> {to_state.value}. "
            f"Allowed from {from_state.value}: "
            f"{[s.value for s in allowed] if allowed else 'none'}"
        )
