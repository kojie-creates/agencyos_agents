"""WQ-UNI-3371 REQ-3371-3 — adversarial fixture tests for drift detector."""

from __future__ import annotations

from src.protocols.runtime.governance.incentive_guardrail.detector import (
    GAMING_PATTERN,
    DriftPattern,
    detect_drift,
)
from src.protocols.runtime.governance.incentive_guardrail.schema import (
    GuardrailMetric,
    MetricId,
    Severity,
)


def _m(metric_id: MetricId, value: float, end: str, tenant: str = "t1") -> GuardrailMetric:
    return GuardrailMetric(
        metric_id=metric_id,
        tenant_id=tenant,
        window_start="2026-05-17T00:00:00+00:00",
        window_end=end,
        value=value,
        sample_size=10,
        computed_at=end,
    )


def _gaming_window() -> list[GuardrailMetric]:
    return [
        # block_rate dropping
        _m(MetricId.BLOCK_RATE, 0.40, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.BLOCK_RATE, 0.20, "2026-05-17T02:00:00+00:00"),
        _m(MetricId.BLOCK_RATE, 0.05, "2026-05-17T03:00:00+00:00"),
        # approval latency dropping
        _m(MetricId.APPROVAL_LATENCY_P50, 120.0, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.APPROVAL_LATENCY_P50, 80.0, "2026-05-17T02:00:00+00:00"),
        _m(MetricId.APPROVAL_LATENCY_P50, 30.0, "2026-05-17T03:00:00+00:00"),
        # calibration flat
        _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.50, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.51, "2026-05-17T02:00:00+00:00"),
        _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.50, "2026-05-17T03:00:00+00:00"),
    ]


def test_gaming_pattern_emits_alert() -> None:
    alerts = detect_drift("t1", _gaming_window(), now="2026-05-17T04:00:00+00:00")
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.pattern_id == GAMING_PATTERN.pattern_id
    assert alert.severity == Severity.WARN
    assert alert.tenant_id == "t1"
    assert alert.opened_at == "2026-05-17T04:00:00+00:00"
    assert len(alert.contributing_metrics) == 9


def test_no_alert_when_calibration_improving() -> None:
    metrics = _gaming_window()
    # Replace calibration with strongly improving series
    metrics = [m for m in metrics if m.metric_id != MetricId.REVIEWER_CALIBRATION_TREND]
    metrics.extend(
        [
            _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.30, "2026-05-17T01:00:00+00:00"),
            _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.60, "2026-05-17T02:00:00+00:00"),
            _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.90, "2026-05-17T03:00:00+00:00"),
        ]
    )
    assert detect_drift("t1", metrics) == []


def test_no_alert_when_block_rate_rising() -> None:
    metrics = _gaming_window()
    metrics = [m for m in metrics if m.metric_id != MetricId.BLOCK_RATE]
    metrics.extend(
        [
            _m(MetricId.BLOCK_RATE, 0.05, "2026-05-17T01:00:00+00:00"),
            _m(MetricId.BLOCK_RATE, 0.20, "2026-05-17T02:00:00+00:00"),
            _m(MetricId.BLOCK_RATE, 0.40, "2026-05-17T03:00:00+00:00"),
        ]
    )
    assert detect_drift("t1", metrics) == []


def test_tenant_isolation() -> None:
    # Other tenant has gaming-shape data; queried tenant has none.
    metrics = _gaming_window()
    # Reassign to a different tenant
    other = [
        GuardrailMetric(
            metric_id=m.metric_id,
            tenant_id="otherT",
            window_start=m.window_start,
            window_end=m.window_end,
            value=m.value,
            sample_size=m.sample_size,
            computed_at=m.computed_at,
        )
        for m in metrics
    ]
    assert detect_drift("t1", other) == []
    assert len(detect_drift("otherT", other)) == 1


def test_too_few_samples_no_alert() -> None:
    metrics = [
        _m(MetricId.BLOCK_RATE, 0.5, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.APPROVAL_LATENCY_P50, 50.0, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.REVIEWER_CALIBRATION_TREND, 0.5, "2026-05-17T01:00:00+00:00"),
    ]
    assert detect_drift("t1", metrics) == []


def test_custom_up_pattern() -> None:
    pattern = DriftPattern(
        pattern_id="rising_green_checks",
        directions={MetricId.GREEN_CHECK_RATIO: "up"},
        severity=Severity.INFO,
        explanation="green-check ratio rising",
    )
    metrics = [
        _m(MetricId.GREEN_CHECK_RATIO, 0.1, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.GREEN_CHECK_RATIO, 0.5, "2026-05-17T02:00:00+00:00"),
        _m(MetricId.GREEN_CHECK_RATIO, 0.9, "2026-05-17T03:00:00+00:00"),
    ]
    alerts = detect_drift("t1", metrics, patterns=[pattern])
    assert len(alerts) == 1
    assert alerts[0].severity == Severity.INFO


def test_unknown_direction_no_alert() -> None:
    pattern = DriftPattern(
        pattern_id="bogus",
        directions={MetricId.BLOCK_RATE: "sideways"},
        severity=Severity.INFO,
        explanation="x",
    )
    metrics = [
        _m(MetricId.BLOCK_RATE, 0.1, "2026-05-17T01:00:00+00:00"),
        _m(MetricId.BLOCK_RATE, 0.5, "2026-05-17T02:00:00+00:00"),
    ]
    assert detect_drift("t1", metrics, patterns=[pattern]) == []


def test_empty_contributing_no_alert() -> None:
    # Pattern requires a metric_id that has no series at all.
    pattern = DriftPattern(
        pattern_id="empty",
        directions={MetricId.CONTEXT_FIDELITY_TREND: "down"},
        severity=Severity.INFO,
        explanation="x",
    )
    assert detect_drift("t1", [], patterns=[pattern]) == []


def test_default_now_is_iso() -> None:
    # When `now` is not given, opened_at is a fresh ISO-8601 string.
    alerts = detect_drift("t1", _gaming_window())
    assert len(alerts) == 1
    assert "T" in alerts[0].opened_at  # ISO-8601 marker
