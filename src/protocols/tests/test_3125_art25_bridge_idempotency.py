# coding: utf-8
# WQ-UNI-3125
"""Two-layer idempotency latch tests for Art25Bridge."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification import (
    Art25SubstantialModificationEngine,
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


def _sig(severity=0.85, baseline=None, observed=None, dim="action"):
    return DriftSignal(
        agent_id="a-1",
        dimension=dim,
        severity=severity,
        divergence=0.5,
        baseline=baseline or {"x": 1},
        observed=observed or {"y": 2},
        evidence_refs=[],
        detected_at=_fixed_now(),
    )


def test_repeat_signal_suppressed_by_latch():
    eng = _engine()
    eng.classify_change = MagicMock(  # type: ignore[assignment]
        wraps=eng.classify_change
    )
    eng.record_gate_response = MagicMock(  # type: ignore[assignment]
        wraps=eng.record_gate_response
    )
    bridge = Art25Bridge(eng, prior_cert_resolver=lambda _s: "c1")
    s = _sig()
    bridge.consume(s, system_id="sys-001", agent_id="a-1")
    bridge.consume(s, system_id="sys-001", agent_id="a-1")
    bridge.consume(s, system_id="sys-001", agent_id="a-1")
    assert eng.classify_change.call_count == 1
    assert eng.record_gate_response.call_count == 1


def test_per_system_isolation():
    eng_a = _engine("sys-A")
    eng_a.classify_change = MagicMock(wraps=eng_a.classify_change)  # type: ignore[assignment]
    bridge_a = Art25Bridge(eng_a)
    eng_b = _engine("sys-B")
    eng_b.classify_change = MagicMock(wraps=eng_b.classify_change)  # type: ignore[assignment]
    bridge_b = Art25Bridge(eng_b)
    s = _sig(severity=0.1)
    bridge_a.consume(s, system_id="sys-A", agent_id="a-1")
    bridge_b.consume(s, system_id="sys-B", agent_id="a-1")
    assert eng_a.classify_change.call_count == 1
    assert eng_b.classify_change.call_count == 1


def test_per_system_isolation_within_one_bridge():
    eng = _engine("sys-X")
    eng.classify_change = MagicMock(wraps=eng.classify_change)  # type: ignore[assignment]
    bridge = Art25Bridge(eng)
    s = _sig(severity=0.1)
    bridge.consume(s, system_id="sys-A", agent_id="a-1")
    bridge.consume(s, system_id="sys-A", agent_id="a-1")
    bridge.consume(s, system_id="sys-B", agent_id="a-1")
    # Layer 2 latch is per-system; same change_id under sys-B is a fresh entry.
    assert eng.classify_change.call_count == 2


def test_lru_eviction():
    eng = _engine()
    eng.classify_change = MagicMock(wraps=eng.classify_change)  # type: ignore[assignment]
    bridge = Art25Bridge(eng, lru_capacity=2)
    s1 = _sig(severity=0.1, baseline={"k": 1})
    s2 = _sig(severity=0.1, baseline={"k": 2})
    s3 = _sig(severity=0.1, baseline={"k": 3})
    bridge.consume(s1, system_id="sys-001", agent_id="a")
    bridge.consume(s2, system_id="sys-001", agent_id="a")
    bridge.consume(s3, system_id="sys-001", agent_id="a")  # evicts s1
    bridge.consume(s1, system_id="sys-001", agent_id="a")  # re-fires
    assert eng.classify_change.call_count == 4


def test_reset_latch_specific_system():
    eng = _engine()
    eng.classify_change = MagicMock(wraps=eng.classify_change)  # type: ignore[assignment]
    bridge = Art25Bridge(eng)
    s = _sig(severity=0.1)
    bridge.consume(s, system_id="sys-A", agent_id="a")
    bridge.consume(s, system_id="sys-B", agent_id="a")
    bridge.reset_latch(system_id="sys-A")
    bridge.consume(s, system_id="sys-A", agent_id="a")  # re-fires
    bridge.consume(s, system_id="sys-B", agent_id="a")  # still latched
    assert eng.classify_change.call_count == 3


def test_reset_latch_all():
    eng = _engine()
    eng.classify_change = MagicMock(wraps=eng.classify_change)  # type: ignore[assignment]
    bridge = Art25Bridge(eng)
    s = _sig(severity=0.1)
    bridge.consume(s, system_id="sys-A", agent_id="a")
    bridge.reset_latch()
    bridge.consume(s, system_id="sys-A", agent_id="a")
    assert eng.classify_change.call_count == 2


def test_mark_conformity_voided_idempotent_via_engine():
    eng = _engine()
    bridge = Art25Bridge(eng, prior_cert_resolver=lambda _s: "cert-1")
    s = _sig(severity=0.9)
    decision = bridge.consume(s, system_id="sys-001", agent_id="a")
    # Second mark on same decision_id should supersede prior void-ack.
    eng.mark_conformity_voided(decision.decision_id, "cert-1")
    eng.mark_conformity_voided(decision.decision_id, "cert-1")
    # records list contains both new + prior superseded.
    voids = [r for r in eng._records if r.response.value == "NONE"]
    assert len(voids) >= 2
    superseded = [r for r in voids if r.superseded_by is not None]
    assert len(superseded) >= 1
