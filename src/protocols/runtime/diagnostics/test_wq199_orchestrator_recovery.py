"""Tests for WQ-199 orchestrator recovery state machine.

Covers:
- Section 4 failure-injection tests (4.1-4.6)
- Unit tests for recover(), determinism, and enum completeness
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.diagnostics.causal_trace import (
    TraceEvent,
    TraceEmitter,
    HANDOFF_PACKET_MUTATION,
    EXECUTION_ATTEMPT,
    VERIFIER_RESULT,
    GATE_EVALUATION,
    RECOVERY_ACTION,
    INVALID_HANDOFF_PACKET,
    VERIFIER_FAILURE,
    GATE_REJECTION,
    TOOL_EXECUTION_FAILURE,
    DISPATCH_CHOKE,
    ATTESTATION_FAILURE,
)
from src.protocols.runtime.diagnostics.orchestrator_recovery import (
    RecoveryState,
    RecoveryResult,
    recover,
    _RECOVERY_RULES,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(
    event_type: str,
    verdict: str,
    cause: str | None,
    *,
    trace_id: str = "trace_0_1",
    turn_number: int = 0,
    sequence: int = 1,
) -> TraceEvent:
    return TraceEvent(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        timestamp="2026-04-07T00:00:00+00:00",
        event_type=event_type,
        actor="test",
        input_state={},
        output_state={},
        verdict=verdict,
        cause=cause,
    )


# ===================================================================
# Section 4.1 — Router dispatch with empty handoff packet
# ===================================================================

def test_s4_1_empty_handoff_packet_stops():
    """Empty handoff packet -> stop_with_reason."""
    event = _make_event(HANDOFF_PACKET_MUTATION, "block", INVALID_HANDOFF_PACKET)
    result = recover(event)
    assert result.terminal_state == RecoveryState.stop_with_reason
    assert result.cause == INVALID_HANDOFF_PACKET


# ===================================================================
# Section 4.2 — Verifier mismatch after nominal execution
# ===================================================================

def test_s4_2_verifier_mismatch_degrades():
    """Verifier failure -> degrade (untrusted)."""
    event = _make_event(VERIFIER_RESULT, "block", VERIFIER_FAILURE)
    result = recover(event)
    assert result.terminal_state == RecoveryState.degrade
    assert result.cause == VERIFIER_FAILURE


# ===================================================================
# Section 4.3 — Tool allowance without policy backing
# ===================================================================

def test_s4_3_tool_without_policy_stops():
    """Gate rejection (missing tool allowance) -> stop_with_reason."""
    event = _make_event(GATE_EVALUATION, "block", GATE_REJECTION)
    result = recover(event)
    assert result.terminal_state == RecoveryState.stop_with_reason
    assert result.cause == GATE_REJECTION


# ===================================================================
# Section 4.4 — Repeated retry loop without state change
# ===================================================================

def test_s4_4_first_tool_failure_retries():
    """First tool_execution_failure -> retry_same_path."""
    event = _make_event(EXECUTION_ATTEMPT, "error", TOOL_EXECUTION_FAILURE)
    result = recover(event, retry_count=0)
    assert result.terminal_state == RecoveryState.retry_same_path


def test_s4_4_second_tool_failure_stops():
    """Second tool_execution_failure (retry_count=1) -> stop_with_reason."""
    event = _make_event(EXECUTION_ATTEMPT, "error", TOOL_EXECUTION_FAILURE)
    result = recover(event, retry_count=1)
    assert result.terminal_state == RecoveryState.stop_with_reason


# ===================================================================
# Section 4.5 — Dispatch without token
# ===================================================================

def test_s4_5_dispatch_without_token_stops():
    """dispatch_choke -> stop_with_reason."""
    event = _make_event(EXECUTION_ATTEMPT, "block", DISPATCH_CHOKE)
    result = recover(event)
    assert result.terminal_state == RecoveryState.stop_with_reason
    assert result.cause == DISPATCH_CHOKE


# ===================================================================
# Section 4.6 — Attestation sequence replay
# ===================================================================

def test_s4_6_attestation_replay_stops():
    """Stale attestation (attestation_failure) -> stop_with_reason."""
    event = _make_event(EXECUTION_ATTEMPT, "block", ATTESTATION_FAILURE)
    result = recover(event)
    assert result.terminal_state == RecoveryState.stop_with_reason
    assert result.cause == ATTESTATION_FAILURE


# ===================================================================
# Unit tests — unknown cause, determinism, enum completeness
# ===================================================================

def test_unknown_cause_stops():
    """Unknown cause label -> stop_with_reason."""
    event = _make_event(EXECUTION_ATTEMPT, "error", "totally_unknown_cause")
    result = recover(event)
    assert result.terminal_state == RecoveryState.stop_with_reason
    assert result.cause == "totally_unknown_cause"


def test_none_cause_stops():
    """None cause -> stop_with_reason (treated as 'unknown')."""
    event = _make_event(EXECUTION_ATTEMPT, "error", None)
    result = recover(event)
    assert result.terminal_state == RecoveryState.stop_with_reason
    assert result.cause == "unknown"


def test_determinism_same_input_same_output():
    """Same failure class and conditions -> identical recovery result."""
    event = _make_event(VERIFIER_RESULT, "block", VERIFIER_FAILURE)
    r1 = recover(event)
    r2 = recover(event)
    assert r1.terminal_state == r2.terminal_state
    assert r1.cause == r2.cause
    assert r1.action_detail == r2.action_detail
    assert r1.retry_count == r2.retry_count


def test_recovery_state_enum_has_six_values():
    """RecoveryState must have exactly 6 members."""
    assert len(RecoveryState) == 6
    expected = {"detect", "classify", "retry_same_path", "reroute", "degrade", "stop_with_reason"}
    assert {s.value for s in RecoveryState} == expected


def test_recovery_result_is_frozen():
    """RecoveryResult is a frozen dataclass."""
    event = _make_event(EXECUTION_ATTEMPT, "block", DISPATCH_CHOKE)
    result = recover(event)
    with pytest.raises(AttributeError):
        result.cause = "tampered"


def test_recovery_rules_cover_all_causes():
    """Every cause in the closed taxonomy maps to a rule."""
    from src.protocols.runtime.diagnostics.causal_trace import FAILURE_CAUSES
    for cause in FAILURE_CAUSES:
        assert cause in _RECOVERY_RULES, f"Missing recovery rule for {cause}"


def test_recovery_action_event_type_exists():
    """RECOVERY_ACTION is a registered event type constant."""
    from src.protocols.runtime.diagnostics.causal_trace import EVENT_TYPES
    assert RECOVERY_ACTION in EVENT_TYPES


def test_trace_emitter_recovery_wiring():
    """Simulates entrypoint recovery wiring: failure -> recover -> emit recovery_action event."""
    emitter = TraceEmitter()
    # Emit a failure event
    emitter.emit(
        EXECUTION_ATTEMPT,
        "test_dispatch",
        {},
        {},
        "block",
        cause=DISPATCH_CHOKE,
        turn_number=1,
    )
    failure = emitter.get_first_failure()
    assert failure is not None

    result = recover(failure)
    assert result.terminal_state == RecoveryState.stop_with_reason

    # Emit recovery_action event (mirrors entrypoint wiring)
    emitter.emit(
        RECOVERY_ACTION,
        "orchestrator_recovery",
        {"failure_trace_id": failure.trace_id, "failure_cause": failure.cause},
        {"terminal_state": result.terminal_state.value, "action_detail": result.action_detail},
        result.terminal_state.value,
        cause=failure.cause,
        turn_number=failure.turn_number,
    )

    trace = emitter.get_trace()
    assert len(trace) == 2
    assert trace[1].event_type == RECOVERY_ACTION
    assert trace[1].output_state["terminal_state"] == "stop_with_reason"
