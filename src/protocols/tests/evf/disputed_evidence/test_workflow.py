"""
Dispute workflow state-machine matrix — WQ-UNI-3356 REQ-3356-2.

Covers every legal AND illegal (current, requested) pair.
"""

from __future__ import annotations

import itertools

import pytest

from src.protocols.runtime.evf.disputed_evidence.schema import DisputeState
from src.protocols.runtime.evf.disputed_evidence.workflow import (
    IllegalDisputeTransitionError,
    LEGAL_TRANSITIONS,
    assert_legal_transition,
)


ALL_STATES = list(DisputeState)


@pytest.mark.parametrize(
    "current,requested",
    [
        (current, requested)
        for current, requested in itertools.product(ALL_STATES, ALL_STATES)
        if requested in LEGAL_TRANSITIONS[current]
    ],
)
def test_legal_transitions_do_not_raise(
    current: DisputeState, requested: DisputeState
) -> None:
    assert_legal_transition(current, requested)


@pytest.mark.parametrize(
    "current,requested",
    [
        (current, requested)
        for current, requested in itertools.product(ALL_STATES, ALL_STATES)
        if requested not in LEGAL_TRANSITIONS[current]
    ],
)
def test_illegal_transitions_raise(
    current: DisputeState, requested: DisputeState
) -> None:
    with pytest.raises(IllegalDisputeTransitionError) as exc:
        assert_legal_transition(current, requested)
    assert exc.value.current is current
    assert exc.value.requested is requested


def test_transitions_from_terminal_always_raise() -> None:
    for terminal in (
        DisputeState.RESOLVED_ACCEPTED,
        DisputeState.RESOLVED_REJECTED,
        DisputeState.WITHDRAWN,
    ):
        for target in ALL_STATES:
            with pytest.raises(IllegalDisputeTransitionError):
                assert_legal_transition(terminal, target)
