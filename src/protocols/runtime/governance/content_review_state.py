"""
WQ-UNI-3345 Public Content Review Workflow — State Machine.

Eight states: draft, needs_evidence, truth_reviewed, claim_blocked,
publishable, published, corrected, withdrawn.

Valid transitions enforced via directed graph. Guard conditions
checked before transition.
"""

from __future__ import annotations

from enum import Enum
from typing import Callable


class ReviewState(str, Enum):
    draft = "draft"
    needs_evidence = "needs_evidence"
    truth_reviewed = "truth_reviewed"
    claim_blocked = "claim_blocked"
    publishable = "publishable"
    published = "published"
    corrected = "corrected"
    withdrawn = "withdrawn"

    def is_terminal(self) -> bool:
        return self == ReviewState.withdrawn


# State: list of (target_state, guard_description)
_TRANSITIONS: dict[ReviewState, list[tuple[ReviewState, str]]] = {
    ReviewState.draft: [
        (ReviewState.truth_reviewed, "linter zero-blocking + high-risk claims have support_status != unsupported"),
        (ReviewState.needs_evidence, "linter has blocking findings OR high-risk claim missing evidence"),
        (ReviewState.claim_blocked, "PS or TK determines evidence impossible to obtain"),
    ],
    ReviewState.needs_evidence: [
        (ReviewState.draft, "author re-opens for editing"),
        (ReviewState.truth_reviewed, "evidence added, linter pass, high-risk origins resolved"),
        (ReviewState.claim_blocked, "PS determines evidence impossible"),
    ],
    ReviewState.truth_reviewed: [
        (ReviewState.publishable, "TK signs off: origins not high-risk-insufficient + support_status ok + linter pass"),
        (ReviewState.claim_blocked, "TK discovers unsupported high-risk claims"),
        (ReviewState.needs_evidence, "TK discovers evidence gaps or linter findings"),
    ],
    ReviewState.claim_blocked: [
        (ReviewState.needs_evidence, "new evidence obtained, annotation updated"),
    ],
    ReviewState.publishable: [
        (ReviewState.published, "publication action"),
    ],
    ReviewState.published: [
        (ReviewState.corrected, "correction triggered"),
        (ReviewState.withdrawn, "withdrawal triggered"),
    ],
    ReviewState.corrected: [
        (ReviewState.truth_reviewed, "substantive correction — full re-review"),
        (ReviewState.published, "minor correction — PS sign-off, no evidence impact"),
    ],
    ReviewState.withdrawn: [],  # terminal
}


def is_valid_transition(from_state: ReviewState, to_state: ReviewState) -> bool:
    """Check if transition is allowed by the state graph."""
    return any(to_state == target for target, _ in _TRANSITIONS.get(from_state, []))


def get_valid_transitions(state: ReviewState) -> list[tuple[ReviewState, str]]:
    """Return list of (target_state, guard_description) for given state."""
    return list(_TRANSITIONS.get(state, []))


def can_transition(
    from_state: ReviewState,
    to_state: ReviewState,
    guards_passed: bool = True,
) -> tuple[bool, str]:
    """Check transition validity with optional guard check.

    Returns (can_transition, reason).
    """
    if not is_valid_transition(from_state, to_state):
        return False, f"Transition {from_state.value} -> {to_state.value} is not in the state graph"

    for target, guard_desc in _TRANSITIONS.get(from_state, []):
        if target == to_state:
            if not guards_passed:
                return False, f"Guard not satisfied: {guard_desc}"
            return True, f"Transition allowed: {guard_desc}"

    return False, "Unknown transition"
