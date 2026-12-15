"""
Tests for WQ-UNI-156 / UCL-019: Causal Trace Event Type Registration

Verifies that TraceEmitter.emit() enforces EVENT_TYPES as a closed registry
gate, rejecting unknown event_type values fail-closed via
UnregisteredEventTypeError.
"""

import pytest

from src.protocols.runtime.diagnostics.causal_trace import (
    EVENT_TYPES,
    TraceEmitter,
    UnregisteredEventTypeError,
)


# ---------------------------------------------------------------------------
# Error class contract
# ---------------------------------------------------------------------------


def test_unregistered_event_type_error_is_value_error_subclass():
    assert issubclass(UnregisteredEventTypeError, ValueError)


# ---------------------------------------------------------------------------
# Registered types — must pass without raising
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("event_type", sorted(EVENT_TYPES))
def test_registered_event_types_are_accepted(event_type):
    emitter = TraceEmitter()
    event = emitter.emit(
        event_type=event_type,
        actor="test_actor",
        input_state={},
        output_state={},
        verdict="pass",
    )
    assert event.event_type == event_type


# ---------------------------------------------------------------------------
# Unregistered types — must raise UnregisteredEventTypeError
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_type",
    [
        "unregistered_event",
        "bad_type",
        "",
        "INGRESS_EVENT",  # wrong case — not the same as the constant
        "routing_decision_extended",
        "unknown",
    ],
)
def test_unregistered_event_types_are_rejected(bad_type):
    emitter = TraceEmitter()
    with pytest.raises(UnregisteredEventTypeError):
        emitter.emit(
            event_type=bad_type,
            actor="test_actor",
            input_state={},
            output_state={},
            verdict="pass",
        )


def test_unregistered_event_type_error_message_includes_type():
    emitter = TraceEmitter()
    with pytest.raises(UnregisteredEventTypeError, match="bad_type"):
        emitter.emit(
            event_type="bad_type",
            actor="test_actor",
            input_state={},
            output_state={},
            verdict="pass",
        )


# ---------------------------------------------------------------------------
# Sequence integrity — rejected events must not consume a sequence number
# ---------------------------------------------------------------------------


def test_sequence_not_incremented_on_rejected_event():
    emitter = TraceEmitter()
    # Emit one valid event first.
    from src.protocols.runtime.diagnostics.causal_trace import INGRESS_EVENT
    emitter.emit(
        event_type=INGRESS_EVENT,
        actor="test_actor",
        input_state={},
        output_state={},
        verdict="pass",
    )
    seq_before = emitter._sequence

    with pytest.raises(UnregisteredEventTypeError):
        emitter.emit(
            event_type="not_real",
            actor="test_actor",
            input_state={},
            output_state={},
            verdict="pass",
        )

    assert emitter._sequence == seq_before, (
        "Sequence counter must not advance when event_type is rejected"
    )


# ---------------------------------------------------------------------------
# Frozenset is the exact gate
# ---------------------------------------------------------------------------


def test_frozenset_membership_is_the_gate(monkeypatch):
    """Adding a string to EVENT_TYPES must make emit() accept it."""
    import runtime.diagnostics.causal_trace as ct

    new_type = "test_only_synthetic_event"
    assert new_type not in ct.EVENT_TYPES

    extended = ct.EVENT_TYPES | frozenset({new_type})
    monkeypatch.setattr(ct, "EVENT_TYPES", extended)

    emitter = TraceEmitter()
    # Must not raise after the frozenset is extended.
    event = emitter.emit(
        event_type=new_type,
        actor="test_actor",
        input_state={},
        output_state={},
        verdict="pass",
    )
    assert event.event_type == new_type
