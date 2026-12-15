"""WQ-PILOT-05 — scale-test harness tests (Methodology §9)."""
import itertools

from src.protocols.runtime.pilot.scale import (
    SCALE_TIERS,
    TierMetrics,
    run_all_tiers,
    run_tier,
    synth_rows,
)


def _fake_clock(step=0.001):
    """Deterministic monotonically-increasing clock (each call +step seconds)."""
    counter = itertools.count()
    return lambda: next(counter) * step


def test_scale_tiers_are_spec_values():
    assert SCALE_TIERS == (10_000, 100_000, 500_000, 1_000_000)


def test_synth_rows_deterministic():
    a = list(synth_rows(50, seed=7))
    b = list(synth_rows(50, seed=7))
    assert a == b


def test_synth_rows_seed_varies():
    a = list(synth_rows(50, seed=1))
    b = list(synth_rows(50, seed=2))
    assert a != b


def test_synth_rows_count():
    assert len(list(synth_rows(123))) == 123


def test_synth_rows_span_multiple_states():
    # over 200 rows the decider should produce more than one enforcement state
    m = run_tier(200, clock=_fake_clock())
    assert len(m.state_counts) >= 2


def test_run_tier_evidence_rate_is_100pct():
    m = run_tier(100, clock=_fake_clock())
    assert m.evidence_generation_rate == 1.0


def test_run_tier_consistency_is_100pct():
    m = run_tier(100, clock=_fake_clock())
    assert m.enforcement_consistency == 1.0


def test_run_tier_metrics_shape():
    m = run_tier(100, clock=_fake_clock())
    assert isinstance(m, TierMetrics)
    assert m.tier == 100 and m.count == 100
    assert m.throughput_per_s > 0
    assert m.latency_ms_median > 0
    assert m.latency_ms_p95 >= m.latency_ms_median
    assert sum(m.state_counts.values()) == 100


def test_run_tier_zero_rows():
    m = run_tier(0, clock=_fake_clock())
    assert m.count == 0
    assert m.evidence_generation_rate == 1.0
    assert m.enforcement_consistency == 1.0
    assert m.throughput_per_s == float("inf")
    assert m.latency_ms_median == 0.0
    assert m.latency_ms_p95 == 0.0


def test_run_all_tiers_small():
    metrics = run_all_tiers(tiers=(10, 20, 30), clock=_fake_clock())
    assert [m.tier for m in metrics] == [10, 20, 30]
    assert all(m.evidence_generation_rate == 1.0 for m in metrics)


def test_run_tier_real_clock_runs():
    # exercise the default (real) clock path at tiny n
    m = run_tier(10)
    assert m.count == 10
    assert m.evidence_generation_rate == 1.0
