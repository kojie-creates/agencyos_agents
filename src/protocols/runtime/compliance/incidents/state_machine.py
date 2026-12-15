"""Incident-flow state machine for ExecutedAgainstPolicyIncident.

Implements design §8: open -> triaged -> escalated -> remediating -> closed,
with the allowed shortcut triaged -> remediating for non-escalated paths.
"""
from __future__ import annotations

from enum import Enum


class IncidentState(str, Enum):
    OPEN = "open"
    TRIAGED = "triaged"
    ESCALATED = "escalated"
    REMEDIATING = "remediating"
    CLOSED = "closed"


# Per design §8.
_ALLOWED: dict[IncidentState, frozenset[IncidentState]] = {
    IncidentState.OPEN: frozenset({IncidentState.TRIAGED}),
    IncidentState.TRIAGED: frozenset(
        {IncidentState.ESCALATED, IncidentState.REMEDIATING}
    ),
    IncidentState.ESCALATED: frozenset({IncidentState.REMEDIATING}),
    IncidentState.REMEDIATING: frozenset({IncidentState.CLOSED}),
    IncidentState.CLOSED: frozenset(),
}


def can_transition(src: IncidentState, dst: IncidentState) -> bool:
    return dst in _ALLOWED[src]


def transition(src: IncidentState, dst: IncidentState) -> IncidentState:
    """Return ``dst`` if the transition is allowed; otherwise raise
    ``ValueError``. ``closed`` is terminal (design §8)."""
    if not can_transition(src, dst):
        raise ValueError(
            f"invalid incident state transition: {src.value} -> {dst.value}"
        )
    return dst
