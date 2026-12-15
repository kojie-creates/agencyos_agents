# coding: utf-8
# WQ-UNI-3125
"""End-to-end consume() through engine: state machine + get_active_response."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification import (
    Art25SubstantialModificationEngine,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    EngineState,
    GateResponse,
)
from src.protocols.runtime.reflect.art25_bridge import Art25Bridge
from src.protocols.runtime.reflect.models import DriftSignal


def _fixed_now():
    return datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)


def _engine(sid="sys-001"):
    return Art25SubstantialModificationEngine(
        event_log=MagicMock(),
        provider_name="P",
        system_id=sid,
        now_fn=_fixed_now,
    )


def _sig(severity=0.9, dim="action", baseline=None):
    return DriftSignal(
        agent_id="a",
        dimension=dim,
        severity=severity,
        divergence=0.5,
        baseline=baseline or {"k": 1},
        observed={"k": 2},
        evidence_refs=[],
        detected_at=_fixed_now(),
    )


def test_consume_substantial_with_prior_cert_voids():
    eng = _engine()
    bridge = Art25Bridge(eng, prior_cert_resolver=lambda _s: "cert-X")
    bridge.consume(_sig(severity=0.95), system_id="sys-001", agent_id="a")
    state, latest = bridge.get_active_response("sys-001")
    assert state == EngineState.VOIDED
    assert latest == GateResponse.BLOCK


def test_consume_substantial_no_prior_cert_notifies():
    eng = _engine()
    bridge = Art25Bridge(eng)  # default resolver -> None
    bridge.consume(_sig(severity=0.95), system_id="sys-001", agent_id="a")
    state, latest = bridge.get_active_response("sys-001")
    assert state == EngineState.NOTIFIED
    assert latest == GateResponse.NOTIFY_ONLY


def test_consume_low_severity_no_state_change():
    eng = _engine()
    bridge = Art25Bridge(eng, prior_cert_resolver=lambda _s: "cert-X")
    bridge.consume(_sig(severity=0.1), system_id="sys-001", agent_id="a")
    state, latest = bridge.get_active_response("sys-001")
    assert state == EngineState.STABLE
    assert latest is None


def test_get_active_response_unknown_system():
    eng = _engine("sys-001")
    bridge = Art25Bridge(eng, prior_cert_resolver=lambda _s: "cert-X")
    bridge.consume(_sig(severity=0.95), system_id="sys-001", agent_id="a")
    state, latest = bridge.get_active_response("sys-999")
    # Engine returns its current state regardless of mismatch, latest=None.
    assert latest is None
