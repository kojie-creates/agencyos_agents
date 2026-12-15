"""Tests for WQ-UNI-161 — Dispatch Enforcement Bridge."""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_decision(
    decision_id=None,
    enforcement_state=EnforcementState.ALLOWED,
    violation_id=None,
    control_id="UCL-003",
    tier=ViolationTier.T2,
    resolution_type=ResolutionType.EXISTENCE,
    unblocking_conditions=None,
    exception_eligible=True,
    authority_required=None,
):
    return EnforcementDecision(
        decision_id=decision_id or str(uuid.uuid4()),
        enforcement_state=enforcement_state,
        violation_id=violation_id or str(uuid.uuid4()),
        control_id=control_id,
        tier=tier,
        resolution_type=resolution_type,
        unblocking_conditions=tuple(unblocking_conditions or []),
        exception_eligible=exception_eligible,
        authority_required=authority_required,
        temporal_context=_ts(),
    )


def make_context(
    region="EU",
    jurisdiction="EU",
    trace_id=None,
    turn_number=1,
    sequence=0,
):
    return ConditionContext(
        region=region,
        jurisdiction=jurisdiction,
        trace_id=trace_id or f"test-trace-{uuid.uuid4().hex[:8]}",
        turn_number=turn_number,
        sequence=sequence,
    )


# ---------------------------------------------------------------------------
# Module-level lazy import check
# ---------------------------------------------------------------------------

def test_dispatch_event_types_exist_in_event_type_enum():
    """Verify the three dispatch event types are registered in EventType enum."""
    # These are added by WQ-UNI-161 — verify they exist
    assert hasattr(EventType, "dispatch_admission_check")
    assert hasattr(EventType, "dispatch_blocked")
    assert hasattr(EventType, "dispatch_exception_held")


# ---------------------------------------------------------------------------
# DispatchEnforcementBridge initialization
# ---------------------------------------------------------------------------

def test_bridge_initializes_gate():
    """Bridge initializes with its own EnforcementGate."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge
    bridge = DispatchEnforcementBridge()
    assert hasattr(bridge, "_gate")
    assert bridge._gate is not None


def test_bridge_event_log_settable():
    """Bridge accepts ImmutableEventLog injection via set_event_log."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge
    bridge = DispatchEnforcementBridge()
    mock_log = MagicMock(spec=ImmutableEventLog)
    bridge.set_event_log(mock_log)
    assert bridge._event_log is mock_log


# ---------------------------------------------------------------------------
# dispatch_admission_check event emission
# ---------------------------------------------------------------------------

def test_bridge_emits_dispatch_admission_check_on_allowed(tmp_path):
    """ALLOWED decision emits dispatch_admission_check event."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(enforcement_state=EnforcementState.ALLOWED)
    context = make_context()

    # Patch the gate to return our decision
    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    assert result.enforcement_state == EnforcementState.ALLOWED
    # Events use dispatch-{violation_id} as trace_id
    dispatch_trace_id = f"dispatch-{decision.violation_id}"
    events = event_log.get_events(trace_id=dispatch_trace_id)
    event_types = [e.event_type for e in events]
    assert EventType.dispatch_admission_check.value in event_types


# ---------------------------------------------------------------------------
# dispatch_blocked event emission
# ---------------------------------------------------------------------------

def test_bridge_emits_dispatch_blocked_on_blocked_hard(tmp_path):
    """BLOCKED_HARD decision emits dispatch_blocked event."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(enforcement_state=EnforcementState.BLOCKED_HARD)
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    assert result.enforcement_state == EnforcementState.BLOCKED_HARD
    dispatch_trace_id = f"dispatch-{decision.violation_id}"
    events = event_log.get_events(trace_id=dispatch_trace_id)
    event_types = [e.event_type for e in events]
    assert EventType.dispatch_blocked.value in event_types


def test_bridge_blocked_hard_payload_contains_required_fields(tmp_path):
    """dispatch_blocked event payload contains decision_id, violation_id, control_id, tier."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(enforcement_state=EnforcementState.BLOCKED_HARD)
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    dispatch_trace_id = f"dispatch-{decision.violation_id}"
    events = event_log.get_events(trace_id=dispatch_trace_id)
    blocked_events = [
        e for e in events if e.event_type == EventType.dispatch_blocked.value
    ]
    assert len(blocked_events) == 1
    payload = blocked_events[0].payload
    assert "decision_id" in payload
    assert "violation_id" in payload
    assert "control_id" in payload
    assert "tier" in payload


# ---------------------------------------------------------------------------
# dispatch_exception_held event emission
# ---------------------------------------------------------------------------

def test_bridge_emits_dispatch_exception_held_on_blocked_exception(tmp_path):
    """BLOCKED_EXCEPTION decision emits dispatch_exception_held event."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(
        enforcement_state=EnforcementState.BLOCKED_EXCEPTION,
        authority_required="governance-authority",
    )
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    assert result.enforcement_state == EnforcementState.BLOCKED_EXCEPTION
    dispatch_trace_id = f"dispatch-{decision.violation_id}"
    events = event_log.get_events(trace_id=dispatch_trace_id)
    event_types = [e.event_type for e in events]
    assert EventType.dispatch_exception_held.value in event_types


def test_bridge_exception_held_payload_contains_authority_required(tmp_path):
    """dispatch_exception_held event payload contains authority_required."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(
        enforcement_state=EnforcementState.BLOCKED_EXCEPTION,
        authority_required="governance-authority",
    )
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    dispatch_trace_id = f"dispatch-{decision.violation_id}"
    events = event_log.get_events(trace_id=dispatch_trace_id)
    exception_events = [
        e for e in events if e.event_type == EventType.dispatch_exception_held.value
    ]
    assert len(exception_events) == 1
    payload = exception_events[0].payload
    assert "authority_required" in payload
    assert payload["authority_required"] == "governance-authority"


# ---------------------------------------------------------------------------
# ImmutableEventLog integration
# ---------------------------------------------------------------------------

def test_bridge_passes_event_log_to_gate_evaluate(tmp_path):
    """Bridge passes its event_log to EnforcementGate.evaluate()."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(enforcement_state=EnforcementState.ALLOWED)
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

        # Verify event_log was passed to gate.evaluate
        mock_gate.evaluate.assert_called_once()
        call_kwargs = mock_gate.evaluate.call_args.kwargs
        assert call_kwargs.get("event_log") is event_log


def test_bridge_without_event_log_still_returns_decision(tmp_path):
    """Bridge operates normally when no event_log is configured."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    bridge = DispatchEnforcementBridge()
    # No event log set

    decision = make_decision(enforcement_state=EnforcementState.ALLOWED)
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    assert result.enforcement_state == EnforcementState.ALLOWED


def test_bridge_returns_gate_decision(tmp_path):
    """evaluate_dispatch_admission returns the EnforcementDecision from the gate."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(enforcement_state=EnforcementState.BLOCKED_WITH_PATH)
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    assert result is decision
    assert result.enforcement_state == EnforcementState.BLOCKED_WITH_PATH


# ---------------------------------------------------------------------------
# now_fn injection for replay determinism
# ---------------------------------------------------------------------------

def test_bridge_passes_now_fn_to_gate(tmp_path):
    """Bridge passes injectable now_fn through to gate evaluation."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge
    from datetime import datetime, timezone

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(enforcement_state=EnforcementState.ALLOWED)
    context = make_context()
    fixed_now = datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc)

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
            now_fn=lambda: fixed_now,
        )

        call_kwargs = mock_gate.evaluate.call_args.kwargs
        assert call_kwargs.get("now_fn") is not None
        result_ts = call_kwargs.get("now_fn")()
        assert result_ts == fixed_now


# ---------------------------------------------------------------------------
# Exception raising — UnknownControlError propagation
# ---------------------------------------------------------------------------

def test_bridge_propagates_unknown_control_error(tmp_path):
    """UnknownControlError from gate is propagated to caller."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge
    from src.protocols.runtime.compliance.invariant.enforcement_gate import UnknownControlError

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.side_effect = UnknownControlError(
            "Control 'UCL-999' is not registered"
        )
        with pytest.raises(UnknownControlError):
            bridge.evaluate_dispatch_admission(
                violation_id="vid",
                control_id="UCL-999",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[],
                condition_context=context,
            )


# ---------------------------------------------------------------------------
# WQ-ARCH-03 — per-decision PRISM explanation is reachable from the bridge
# ---------------------------------------------------------------------------

def test_bridge_explanation_retrievable_after_evaluate(tmp_path):
    """REQ-ARCH03-003: after evaluate(), the per-decision PRISM explanation is
    retrievable from the decision/receipt surface (the bridge), not dropped."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(
        enforcement_state=EnforcementState.BLOCKED_WITH_PATH,
        control_id="UCL-321",
        resolution_type=ResolutionType.EXISTENCE,
    )
    context = make_context()
    trace_id = "trace-arch03"

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
            explain_trace_id=trace_id,
        )

    assert result is decision
    explanation = bridge.get_decision_explanation(trace_id)
    # CONFIRMED: explanation exists and carries the real control_id + state
    assert explanation is not None
    assert "UCL-321" in explanation.rationale
    assert EnforcementState.BLOCKED_WITH_PATH.value in explanation.rationale
    assert explanation.decision_id == decision.decision_id


def test_bridge_explanation_default_trace_when_unspecified(tmp_path):
    """When no explain_trace_id is given, the explanation binds to the
    decision-scoped dispatch trace and is still retrievable."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    log_path = tmp_path / "eventlog.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    bridge = DispatchEnforcementBridge()
    bridge.set_event_log(event_log)

    decision = make_decision(
        enforcement_state=EnforcementState.ALLOWED,
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    )
    context = make_context()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
            condition_context=context,
        )

    explanation = bridge.get_decision_explanation(
        f"dispatch-{decision.violation_id}"
    )
    assert explanation is not None
    assert "UCL-003" in explanation.rationale
