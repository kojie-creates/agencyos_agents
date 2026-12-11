"""WQ-SEC-008 -- Unit tests for arbiter cross-check sampling-rate engine.

REQ-SEC-008-002: sample_rate=1.0 always returns check_now=True
REQ-SEC-008-003: sample_rate=0.0 always returns check_now=False
REQ-SEC-008-004: Intermediate rates produce probabilistic decisions via random draw.
REQ-SEC-008-005: system_id parameter accepted (no-op in smoke skeleton).
REQ-SEC-008-006: 100% line coverage on sampling_engine.py

WQ-SEC-012 -- Per-system rate override tests.
REQ-SEC-012-001 through REQ-SEC-012-013.
"""

from __future__ import annotations

import random

import pytest

from src.protocols.runtime.compliance.admissibility.sampling_engine import (
    RateDecision,
    SamplingEngine,
)


def test_rate_decision_dataclass() -> None:
    """RateDecision fields are correctly stored."""
    rd = RateDecision(check_now=True, sample_rate=1.0)
    assert rd.check_now is True
    assert rd.sample_rate == 1.0

    rd2 = RateDecision(check_now=False, sample_rate=0.5)
    assert rd2.check_now is False
    assert rd2.sample_rate == 0.5


def test_sample_rate_1_0_always_check_now() -> None:
    """REQ-SEC-008-002 / REQ-SEC-008-003: rate=1.0 always returns check_now=True."""
    engine = SamplingEngine(sample_rate=1.0)
    for _ in range(100):
        decision = engine.decide("system-arbitrary")
        assert decision.check_now is True
        assert decision.sample_rate == 1.0


def test_sample_rate_0_0_always_cache() -> None:
    """REQ-SEC-008-004: rate=0.0 always returns check_now=False."""
    engine = SamplingEngine(sample_rate=0.0)
    for _ in range(100):
        decision = engine.decide("system-any")
        assert decision.check_now is False
        assert decision.sample_rate == 0.0


def test_sample_rate_intermediate_deterministic_with_seed() -> None:
    """REQ-SEC-008-004: intermediate rate with fixed seed produces both outcomes."""
    random.seed(42)
    engine = SamplingEngine(sample_rate=0.5)
    decisions = [engine.decide("sys").check_now for _ in range(20)]

    # Both outcomes must appear.
    assert any(decisions)
    assert not all(decisions)

    # Replay the seed to confirm deterministic behaviour.
    random.seed(42)
    expected = [random.random() < 0.5 for _ in range(20)]
    assert decisions == expected


def test_system_id_accepted_noop() -> None:
    """REQ-SEC-008-005: system_id accepted; empty / arbitrary IDs pass through."""
    engine = SamplingEngine(sample_rate=1.0)
    assert engine.decide("any-calling-system").check_now is True
    assert engine.decide("").check_now is True
    assert engine.decide("dev-test-system-42").check_now is True


def test_invalid_sample_rate_raises() -> None:
    """ValueError for rates outside 0.0-1.0."""
    with pytest.raises(ValueError, match="sample_rate must be 0.0-1.0"):
        SamplingEngine(sample_rate=1.5)
    with pytest.raises(ValueError, match="sample_rate must be 0.0-1.0"):
        SamplingEngine(sample_rate=-0.1)


def test_default_sample_rate_is_1_0() -> None:
    """Constructor default is SAMPLING_RATE_DEFAULT (1.0) -> always check_now=True."""
    engine = SamplingEngine()
    decision = engine.decide("default-test")
    assert decision.check_now is True
    assert decision.sample_rate == 1.0


# ---------------------------------------------------------------------------
# WQ-SEC-012 -- Per-system rate override tests
# ---------------------------------------------------------------------------


def test_add_override_forces_check_now() -> None:
    """REQ-SEC-012-003/007/008: add_override at 1.0 forces check_now=True with override reason."""
    engine = SamplingEngine(sample_rate=0.0)
    engine.add_override("sys1", 1.0)
    decision = engine.decide("sys1")
    assert decision.check_now is True
    assert decision.sample_rate == 1.0
    assert decision.reason == "override:sys1"


def test_add_override_forces_cache() -> None:
    """REQ-SEC-012-003/007/008: add_override at 0.0 forces check_now=False with override reason."""
    engine = SamplingEngine(sample_rate=1.0)
    engine.add_override("sys1", 0.0)
    decision = engine.decide("sys1")
    assert decision.check_now is False
    assert decision.sample_rate == 0.0
    assert decision.reason == "override:sys1"


def test_add_override_invalid_rate_raises() -> None:
    """REQ-SEC-012-004: add_override with rate > 1.0 raises ValueError."""
    engine = SamplingEngine()
    with pytest.raises(ValueError, match="sample_rate must be 0.0-1.0"):
        engine.add_override("sys1", 1.5)
    with pytest.raises(ValueError, match="sample_rate must be 0.0-1.0"):
        engine.add_override("sys1", -0.1)


def test_remove_override_reverts_to_base() -> None:
    """REQ-SEC-012-006/007/010: remove_override reverts to base rate with reason='base_rate'."""
    engine = SamplingEngine(sample_rate=0.5)
    engine.add_override("sys1", 1.0)
    engine.remove_override("sys1")
    decision = engine.decide("sys1")
    assert decision.sample_rate == 0.5
    assert decision.reason == "base_rate"


def test_remove_override_nonexistent_noop() -> None:
    """REQ-SEC-012-006: remove_override on nonexistent system_id does not raise."""
    engine = SamplingEngine()
    engine.remove_override("nonexistent")  # must not raise


def test_decide_without_overrides_has_base_rate_reason() -> None:
    """REQ-SEC-012-009/010: decide() without overrides sets reason='base_rate'."""
    engine = SamplingEngine(sample_rate=1.0)
    decision = engine.decide("any")
    assert decision.reason == "base_rate"
    assert decision.check_now is True


def test_override_overwrites_existing() -> None:
    """REQ-SEC-012-005: add_override overwrites existing override for same system_id."""
    engine = SamplingEngine(sample_rate=1.0)
    engine.add_override("sys1", 0.5)
    engine.add_override("sys1", 0.0)
    decision = engine.decide("sys1")
    assert decision.sample_rate == 0.0
    assert decision.check_now is False


def test_rate_decision_backward_compat() -> None:
    """REQ-SEC-012-001: RateDecision without reason defaults to None (backward compat)."""
    rd = RateDecision(check_now=True, sample_rate=0.5)
    assert rd.check_now is True
    assert rd.sample_rate == 0.5
    assert rd.reason is None


def test_override_takes_precedence_over_base() -> None:
    """REQ-SEC-012-007: override wins unconditionally — base=0.0, override=1.0 still samples."""
    engine = SamplingEngine(sample_rate=0.0)
    engine.add_override("sys1", 1.0)
    decision = engine.decide("sys1")
    assert decision.check_now is True
    assert decision.sample_rate == 1.0
    assert decision.reason == "override:sys1"
