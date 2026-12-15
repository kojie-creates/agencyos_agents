"""Tests for incident-flow state machine (WQ-UNI-3277 design §8)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.incidents.state_machine import (
    IncidentState,
    can_transition,
    transition,
)

VALID = [
    (IncidentState.OPEN, IncidentState.TRIAGED),
    (IncidentState.TRIAGED, IncidentState.ESCALATED),
    (IncidentState.TRIAGED, IncidentState.REMEDIATING),
    (IncidentState.ESCALATED, IncidentState.REMEDIATING),
    (IncidentState.REMEDIATING, IncidentState.CLOSED),
]

# Any transition not in VALID and not src==dst is invalid; pick representatives.
INVALID = [
    (IncidentState.OPEN, IncidentState.ESCALATED),
    (IncidentState.OPEN, IncidentState.REMEDIATING),
    (IncidentState.OPEN, IncidentState.CLOSED),
    (IncidentState.TRIAGED, IncidentState.CLOSED),
    (IncidentState.TRIAGED, IncidentState.OPEN),
    (IncidentState.ESCALATED, IncidentState.OPEN),
    (IncidentState.ESCALATED, IncidentState.TRIAGED),
    (IncidentState.ESCALATED, IncidentState.CLOSED),
    (IncidentState.REMEDIATING, IncidentState.OPEN),
    (IncidentState.REMEDIATING, IncidentState.ESCALATED),
    (IncidentState.CLOSED, IncidentState.OPEN),
    (IncidentState.CLOSED, IncidentState.TRIAGED),
    (IncidentState.CLOSED, IncidentState.ESCALATED),
    (IncidentState.CLOSED, IncidentState.REMEDIATING),
]


@pytest.mark.parametrize("src,dst", VALID)
def test_valid_transitions_allowed(src, dst):
    assert can_transition(src, dst) is True
    assert transition(src, dst) is dst


@pytest.mark.parametrize("src,dst", INVALID)
def test_invalid_transitions_rejected(src, dst):
    assert can_transition(src, dst) is False
    with pytest.raises(ValueError):
        transition(src, dst)


def test_closed_is_terminal():
    for dst in IncidentState:
        assert can_transition(IncidentState.CLOSED, dst) is False
