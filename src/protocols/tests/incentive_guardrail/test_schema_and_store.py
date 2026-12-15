"""WQ-UNI-3371 — schema round-trip + store tests."""

from __future__ import annotations

from src.protocols.runtime.governance.incentive_guardrail.schema import (
    GuardrailMetric,
    IncentiveDriftAlert,
    MetricId,
    Severity,
)
from src.protocols.runtime.governance.incentive_guardrail.store import GuardrailMetricStore


def _metric(
    metric_id: MetricId = MetricId.BLOCK_RATE,
    tenant: str = "t1",
    window_end: str = "2026-05-17T01:00:00+00:00",
    value: float = 0.3,
) -> GuardrailMetric:
    return GuardrailMetric(
        metric_id=metric_id,
        tenant_id=tenant,
        window_start="2026-05-17T00:00:00+00:00",
        window_end=window_end,
        value=value,
        sample_size=10,
        computed_at="2026-05-17T01:05:00+00:00",
    )


def test_guardrail_metric_round_trip() -> None:
    m = _metric()
    d = m.to_dict()
    assert d["metric_id"] == "block_rate"
    m2 = GuardrailMetric.from_dict(d)
    assert m2 == m


def test_incentive_drift_alert_round_trip() -> None:
    m = _metric()
    alert = IncentiveDriftAlert(
        alert_id="a1",
        tenant_id="t1",
        pattern_id="p",
        contributing_metrics=(m,),
        severity=Severity.WARN,
        opened_at="2026-05-17T02:00:00+00:00",
        explanation="why",
    )
    d = alert.to_dict()
    assert d["severity"] == "warn"
    assert d["contributing_metrics"][0]["metric_id"] == "block_rate"
    alert2 = IncentiveDriftAlert.from_dict(d)
    assert alert2 == alert


def test_store_append_and_window() -> None:
    store = GuardrailMetricStore()
    m1 = _metric(window_end="2026-05-17T01:00:00+00:00", value=0.5)
    m2 = _metric(window_end="2026-05-17T02:00:00+00:00", value=0.4)
    m3 = _metric(window_end="2026-05-17T03:00:00+00:00", value=0.3)
    # Insert out of order; store sorts.
    store.append(m3)
    store.append(m1)
    store.append(m2)
    win = store.window(
        "t1",
        MetricId.BLOCK_RATE,
        "2026-05-17T01:30:00+00:00",
        "2026-05-17T02:30:00+00:00",
    )
    assert win == [m2]


def test_store_latest_and_empty_and_zero_limit() -> None:
    store = GuardrailMetricStore()
    assert store.latest("t1", MetricId.BLOCK_RATE, 5) == []
    assert store.latest("t1", MetricId.BLOCK_RATE, 0) == []
    m1 = _metric(window_end="2026-05-17T01:00:00+00:00", value=0.5)
    m2 = _metric(window_end="2026-05-17T02:00:00+00:00", value=0.4)
    store.append(m1)
    store.append(m2)
    assert store.latest("t1", MetricId.BLOCK_RATE, 1) == [m2]


def test_store_all_for_tenant() -> None:
    store = GuardrailMetricStore()
    a = _metric(tenant="t1", value=0.1)
    b = _metric(tenant="t2", value=0.2)
    c = _metric(metric_id=MetricId.GREEN_CHECK_RATIO, tenant="t1", value=0.9)
    store.append(a)
    store.append(b)
    store.append(c)
    out = store.all_for_tenant("t1")
    assert set(out) == {a, c}
    assert store.all_for_tenant("nope") == []


def test_store_window_empty_series_returns_empty() -> None:
    store = GuardrailMetricStore()
    assert store.window("missing", MetricId.BLOCK_RATE, "a", "z") == []
