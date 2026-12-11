# coding: utf-8
# WQ-UNI-3125
"""DriftSignal -> ChangeDescriptor mapping + change_id stability tests."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification import (
    Art25SubstantialModificationEngine,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    ChangeDescriptor,
    Classification,
)
from src.protocols.runtime.reflect.art25_bridge import Art25Bridge, signal_change_id
from src.protocols.runtime.reflect.models import DriftSignal


def _fixed_now():
    return datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)


def _make_engine(system_id="sys-001"):
    return Art25SubstantialModificationEngine(
        event_log=MagicMock(),
        provider_name="P",
        system_id=system_id,
        now_fn=_fixed_now,
    )


def _signal(
    agent_id="agent-1",
    dimension="action",
    severity=0.85,
    divergence=0.5,
    baseline=None,
    observed=None,
    detected_at=None,
    evidence_refs=None,
):
    return DriftSignal(
        agent_id=agent_id,
        dimension=dimension,
        severity=severity,
        divergence=divergence,
        baseline=baseline if baseline is not None else {"a": 1},
        observed=observed if observed is not None else {"a": 2},
        evidence_refs=evidence_refs if evidence_refs is not None else ["e1"],
        detected_at=detected_at or _fixed_now(),
    )


def test_signal_hash_stable_across_ticks():
    a = signal_change_id("a", "action", 0.85, 0.5, {"x": 1}, {"y": 2})
    b = signal_change_id("a", "action", 0.85, 0.5, {"x": 1}, {"y": 2})
    assert a == b


def test_signal_hash_discriminates_severity():
    a = signal_change_id("a", "action", 0.85, 0.5, {}, {})
    b = signal_change_id("a", "action", 0.86, 0.5, {}, {})
    assert a != b


def test_signal_hash_round_3_decimals():
    a = signal_change_id("a", "action", 0.8501, 0.5, {}, {})
    b = signal_change_id("a", "action", 0.8504, 0.5, {}, {})
    assert a == b


def test_consume_passes_through_fields():
    engine = _make_engine()
    captured = {}
    real_classify = engine.classify_change

    def spy(change, **kw):
        captured["change"] = change
        return real_classify(change, **kw)

    engine.classify_change = spy  # type: ignore[assignment]
    bridge = Art25Bridge(engine, prior_cert_resolver=lambda _s: "cert-001")
    sig = _signal()
    decision = bridge.consume(sig, system_id="sys-001", agent_id="agent-1")
    assert decision is not None
    cd: ChangeDescriptor = captured["change"]
    assert cd.dimension == "action"
    assert cd.severity == 0.85
    assert cd.divergence == 0.5
    assert cd.baseline == {"a": 1}
    assert cd.observed == {"a": 2}
    assert cd.evidence_refs == ("e1",)
    assert isinstance(cd.evidence_refs, tuple)
    assert cd.detected_at == _fixed_now().isoformat()
    assert cd.prior_cert_id == "cert-001"
    assert cd.change_id  # derived, non-empty


def test_consume_unknown_dimension_returns_none():
    engine = _make_engine()
    bridge = Art25Bridge(engine)
    sig = _signal(dimension="not_a_real_dim")
    assert bridge.consume(sig, system_id="sys-001", agent_id="a") is None


def test_consume_default_prior_cert_resolver_returns_empty():
    engine = _make_engine()
    bridge = Art25Bridge(engine)  # default resolver -> None -> ""
    sig = _signal(severity=0.1)
    decision = bridge.consume(sig, system_id="sys-001", agent_id="a")
    assert decision is not None
    assert decision.prior_cert_id == ""


def test_consume_classification_low_no_gate_response():
    engine = _make_engine()
    engine.record_gate_response = MagicMock(  # type: ignore[assignment]
        wraps=engine.record_gate_response
    )
    bridge = Art25Bridge(engine)
    sig = _signal(severity=0.1)
    decision = bridge.consume(sig, system_id="sys-001", agent_id="a")
    assert decision.classification == Classification.NOT_SUBSTANTIAL
    engine.record_gate_response.assert_not_called()


def test_consume_substantial_calls_record_gate_response():
    engine = _make_engine()
    engine.record_gate_response = MagicMock(  # type: ignore[assignment]
        wraps=engine.record_gate_response
    )
    bridge = Art25Bridge(engine, prior_cert_resolver=lambda _s: "cert-1")
    sig = _signal(severity=0.9)
    decision = bridge.consume(sig, system_id="sys-001", agent_id="a")
    assert decision.classification == Classification.SUBSTANTIAL
    assert engine.record_gate_response.call_count == 1


def test_consume_detected_at_string_passthrough():
    engine = _make_engine()
    bridge = Art25Bridge(engine)
    iso = _fixed_now().isoformat()
    sig = _signal(detected_at=iso)
    decision = bridge.consume(sig, system_id="sys-001", agent_id="a")
    assert decision is not None


def test_invalid_lru_capacity_raises():
    engine = _make_engine()
    with pytest.raises(ValueError):
        Art25Bridge(engine, lru_capacity=0)


def test_consume_empty_baseline_observed():
    engine = _make_engine()
    bridge = Art25Bridge(engine)
    sig = _signal(baseline={}, observed={}, evidence_refs=[])
    decision = bridge.consume(sig, system_id="sys-001", agent_id="a")
    assert decision is not None
