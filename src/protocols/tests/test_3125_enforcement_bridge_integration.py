# coding: utf-8
# WQ-UNI-3125
"""DispatchEnforcementBridge x Art25Bridge integration."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    EngineState,
    GateResponse,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge


def _allowed_decision():
    return EnforcementDecision(
        decision_id="d-1",
        enforcement_state=EnforcementState.ALLOWED,
        violation_id="v-1",
        control_id="UCL-001",
        tier=ViolationTier.T3,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=(),
        exception_eligible=True,
        authority_required=None,
        temporal_context="2026-05-01T12:00:00+00:00",
    )


class _FakeBridge:
    def __init__(self, state, latest):
        self._state = state
        self._latest = latest

    def get_active_response(self, system_id):  # noqa: ARG002
        return (self._state, self._latest)


def _make_dispatch():
    eb = DispatchEnforcementBridge()
    eb.set_event_log(MagicMock())
    eb._gate = MagicMock()  # type: ignore[assignment]
    eb._gate.evaluate.return_value = _allowed_decision()
    return eb


def test_no_bridge_default_unchanged():
    eb = _make_dispatch()
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
    )
    assert decision.enforcement_state == EnforcementState.ALLOWED
    # admission_check payload has no art25_state key
    call = eb._event_log.append_event.call_args_list[0]
    assert "art25_state" not in call.kwargs["payload"]


def test_voided_state_downgrades_allowed_to_blocked_hard():
    eb = _make_dispatch()
    eb.set_art25_bridge(_FakeBridge(EngineState.VOIDED, GateResponse.BLOCK))
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    payloads = [
        c.kwargs["payload"] for c in eb._event_log.append_event.call_args_list
    ]
    assert any(p.get("art25_state") == "VOIDED" for p in payloads)


def test_re_assess_pending_proceeds_with_annotation():
    eb = _make_dispatch()
    eb.set_art25_bridge(
        _FakeBridge(EngineState.RE_ASSESS_PENDING, GateResponse.RE_ASSESS)
    )
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    assert decision.enforcement_state == EnforcementState.ALLOWED
    payload = eb._event_log.append_event.call_args_list[0].kwargs["payload"]
    assert payload.get("art25_state") == "RE_ASSESS_PENDING"


def test_stable_state_no_annotation_no_downgrade():
    eb = _make_dispatch()
    eb.set_art25_bridge(_FakeBridge(EngineState.STABLE, None))
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    assert decision.enforcement_state == EnforcementState.ALLOWED
    payload = eb._event_log.append_event.call_args_list[0].kwargs["payload"]
    assert "art25_state" not in payload


def test_block_response_downgrades_even_if_state_not_voided():
    eb = _make_dispatch()
    eb.set_art25_bridge(_FakeBridge(EngineState.STABLE, GateResponse.BLOCK))
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD


def test_notified_state_annotated_no_downgrade():
    eb = _make_dispatch()
    eb.set_art25_bridge(
        _FakeBridge(EngineState.NOTIFIED, GateResponse.NOTIFY_ONLY)
    )
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    assert decision.enforcement_state == EnforcementState.ALLOWED
    payload = eb._event_log.append_event.call_args_list[0].kwargs["payload"]
    assert payload.get("art25_state") == "NOTIFIED"


def test_no_system_id_skips_bridge_check():
    eb = _make_dispatch()
    bridge = _FakeBridge(EngineState.VOIDED, GateResponse.BLOCK)
    eb.set_art25_bridge(bridge)
    # No system_id -> bridge not consulted, behavior identical to no-bridge
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-1",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
    )
    assert decision.enforcement_state == EnforcementState.ALLOWED


def test_blocked_hard_decision_annotated():
    eb = _make_dispatch()
    eb._gate.evaluate.return_value = EnforcementDecision(
        decision_id="d-2",
        enforcement_state=EnforcementState.BLOCKED_HARD,
        violation_id="v-2",
        control_id="UCL-001",
        tier=ViolationTier.T1,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=(),
        exception_eligible=False,
        authority_required=None,
        temporal_context="2026-05-01T12:00:00+00:00",
    )
    eb.set_art25_bridge(_FakeBridge(EngineState.VOIDED, GateResponse.BLOCK))
    decision = eb.evaluate_dispatch_admission(
        violation_id="v-2",
        control_id="UCL-001",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    payloads = [
        c.kwargs["payload"] for c in eb._event_log.append_event.call_args_list
    ]
    # Both the admission_check and dispatch_blocked carry art25_state
    assert all(p.get("art25_state") == "VOIDED" for p in payloads)


def test_blocked_exception_decision_annotated():
    eb = _make_dispatch()
    eb._gate.evaluate.return_value = EnforcementDecision(
        decision_id="d-3",
        enforcement_state=EnforcementState.BLOCKED_EXCEPTION,
        violation_id="v-3",
        control_id="UCL-001",
        tier=ViolationTier.T2,
        resolution_type=ResolutionType.AUTHORITY,
        unblocking_conditions=(),
        exception_eligible=True,
        authority_required="governance-authority",
        temporal_context="2026-05-01T12:00:00+00:00",
    )
    eb.set_art25_bridge(_FakeBridge(EngineState.VOIDED, GateResponse.BLOCK))
    eb.evaluate_dispatch_admission(
        violation_id="v-3",
        control_id="UCL-001",
        resolution_type=ResolutionType.AUTHORITY,
        unblocking_conditions=[],
        system_id="sys-001",
    )
    admission_payload = eb._event_log.append_event.call_args_list[0].kwargs["payload"]
    assert admission_payload.get("art25_state") == "VOIDED"
