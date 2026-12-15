"""
Tests for predictive_alerts.py — WQ-260.

Run with: python -m pytest runtime/diagnostics/test_predictive_alerts.py -v
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.diagnostics.predictive_alerts import (
    generate_predictive_alerts,
    _bucket_by_day,
    _rolling_average,
    _linear_slope,
    _parse_timestamps,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_events(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def _make_events(
    event_type: str,
    timestamps: list[str],
    trace_id: str = "trace_001",
) -> list[dict]:
    return [{"event": event_type, "timestamp": ts, "trace_id": trace_id} for ts in timestamps]


# ---------------------------------------------------------------------------
# Unit tests: _rolling_average
# ---------------------------------------------------------------------------

class TestRollingAverage:
    def test_uniform_counts(self) -> None:
        counts = {0: 4, 1: 4, 2: 4}
        assert _rolling_average(counts) == pytest.approx(4.0)

    def test_empty_returns_zero(self) -> None:
        assert _rolling_average({}) == 0.0

    def test_mixed_counts(self) -> None:
        counts = {0: 0, 1: 2, 2: 4}
        assert _rolling_average(counts) == pytest.approx(2.0)


# ---------------------------------------------------------------------------
# Unit tests: _linear_slope
# ---------------------------------------------------------------------------

class TestLinearSlope:
    def test_flat_series_returns_zero(self) -> None:
        counts = {0: 3, 1: 3, 2: 3, 3: 3}
        assert _linear_slope(counts) == pytest.approx(0.0, abs=1e-6)

    def test_strictly_increasing_returns_positive_slope(self) -> None:
        # Oldest to newest: 1, 2, 3, 4
        # day-offset 3 = oldest (1), day-offset 0 = newest (4)
        counts = {3: 1, 2: 2, 1: 3, 0: 4}
        slope = _linear_slope(counts)
        assert slope > 0.0

    def test_strictly_decreasing_returns_negative_slope(self) -> None:
        counts = {3: 4, 2: 3, 1: 2, 0: 1}
        slope = _linear_slope(counts)
        assert slope < 0.0

    def test_single_element_returns_zero(self) -> None:
        assert _linear_slope({0: 5}) == 0.0


# ---------------------------------------------------------------------------
# Unit tests: _bucket_by_day
# ---------------------------------------------------------------------------

class TestBucketByDay:
    def test_events_bucketed_into_correct_day_offsets(self) -> None:
        reference_dt = datetime(2026, 4, 9, 12, 0, 0, tzinfo=timezone.utc)
        events = [
            {"event": "router.authority_violation", "_parsed_dt": reference_dt},                         # offset 0
            {"event": "router.authority_violation", "_parsed_dt": reference_dt - timedelta(days=1)},     # offset 1
            {"event": "router.authority_violation", "_parsed_dt": reference_dt - timedelta(days=2)},     # offset 2
        ]
        counts = _bucket_by_day(events, reference_dt, window_days=7, event_type="router.authority_violation")
        assert counts[0] == 1
        assert counts[1] == 1
        assert counts[2] == 1
        assert counts[3] == 0

    def test_events_outside_window_excluded(self) -> None:
        reference_dt = datetime(2026, 4, 9, 12, 0, 0, tzinfo=timezone.utc)
        events = [
            {"event": "router.authority_violation", "_parsed_dt": reference_dt - timedelta(days=10)},
        ]
        counts = _bucket_by_day(events, reference_dt, window_days=7, event_type="router.authority_violation")
        assert sum(counts.values()) == 0

    def test_non_violation_events_excluded(self) -> None:
        reference_dt = datetime(2026, 4, 9, 12, 0, 0, tzinfo=timezone.utc)
        events = [
            {"event": "ingress_event", "_parsed_dt": reference_dt},
        ]
        counts = _bucket_by_day(events, reference_dt, window_days=3, event_type=None)
        assert sum(counts.values()) == 0


# ---------------------------------------------------------------------------
# Integration tests: generate_predictive_alerts
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_log(tmp_path: Path) -> Path:
    return tmp_path / "events.jsonl"


class TestGeneratePredictiveAlerts:

    def test_file_not_found_raises(self) -> None:
        with pytest.raises(FileNotFoundError):
            generate_predictive_alerts("/does/not/exist.jsonl")

    def test_empty_log_returns_no_alerts(self, tmp_log: Path) -> None:
        tmp_log.write_text("", encoding="utf-8")
        result = generate_predictive_alerts(str(tmp_log))
        assert result["alerts"] == []

    def test_result_schema(self, tmp_log: Path) -> None:
        """Return value must contain generated_at, window_days, alerts."""
        _write_events(tmp_log, _make_events(
            "router.authority_violation",
            [f"2026-04-{9-i:02d}T10:00:00+00:00" for i in range(3)],
        ))
        result = generate_predictive_alerts(str(tmp_log))
        assert "generated_at" in result
        assert "window_days" in result
        assert "alerts" in result

    def test_alert_schema(self, tmp_log: Path) -> None:
        """Every alert must carry all required fields."""
        # Create a spike: 8 violations today, average of 1/day over 7 days → ratio 8x > 2x threshold
        base_dt = datetime(2026, 4, 9, 10, 0, 0, tzinfo=timezone.utc)
        events = []
        # One per day for days 1–6
        for offset in range(1, 7):
            ts = (base_dt - timedelta(days=offset)).isoformat()
            events.append({"event": "router.authority_violation", "timestamp": ts, "trace_id": "t_old"})
        # Eight today
        for i in range(8):
            events.append({
                "event": "router.authority_violation",
                "timestamp": base_dt.replace(hour=10 + i).isoformat(),
                "trace_id": f"t_today_{i}",
            })
        _write_events(tmp_log, events)

        result = generate_predictive_alerts(str(tmp_log))
        assert len(result["alerts"]) > 0

        for alert in result["alerts"]:
            assert "workflow_id" in alert
            assert "signal" in alert
            assert alert["signal"] in ("upward_trend", "spike", "near_threshold")
            assert "severity" in alert
            assert alert["severity"] in ("low", "medium", "high")
            assert "event_type" in alert
            assert "message" in alert
            assert "detected_at" in alert
            assert "context" in alert

    def test_spike_alert_fires_when_today_exceeds_average_times_factor(self, tmp_log: Path) -> None:
        """
        Spike heuristic: today_count >= rolling_avg * spike_factor should produce
        a 'spike' alert for the relevant event type.
        """
        base_dt = datetime(2026, 4, 9, 10, 0, 0, tzinfo=timezone.utc)
        events = []
        # 1 violation/day for 6 prior days → avg ≈ 1
        for offset in range(1, 7):
            ts = (base_dt - timedelta(days=offset)).isoformat()
            events.append({"event": "force_dispatch", "timestamp": ts, "trace_id": f"t_{offset}"})
        # 6 violations today → ratio 6× > default spike_factor of 2×
        for i in range(6):
            events.append({
                "event": "force_dispatch",
                "timestamp": base_dt.replace(minute=i).isoformat(),
                "trace_id": f"t_spike_{i}",
            })
        _write_events(tmp_log, events)

        result = generate_predictive_alerts(str(tmp_log), spike_factor=2.0)
        spike_alerts = [a for a in result["alerts"] if a["signal"] == "spike" and a["event_type"] == "force_dispatch"]
        assert len(spike_alerts) == 1
        assert spike_alerts[0]["context"]["today_count"] == 6

    def test_upward_trend_alert_fires_for_increasing_daily_counts(self, tmp_log: Path) -> None:
        """
        Upward-trend heuristic: linear slope >= min_trend_slope should produce
        an 'upward_trend' alert.
        """
        base_dt = datetime(2026, 4, 9, 10, 0, 0, tzinfo=timezone.utc)
        events = []
        # Violations increasing: 1 on day 6 ago, 2 on day 5 ago, ..., 7 today
        for offset in range(6, -1, -1):
            count = 7 - offset  # 1, 2, 3, 4, 5, 6, 7
            ts = (base_dt - timedelta(days=offset)).isoformat()
            for _ in range(count):
                events.append({
                    "event": "router.pipeline_bypass",
                    "timestamp": ts,
                    "trace_id": f"t_{offset}",
                })
        _write_events(tmp_log, events)

        result = generate_predictive_alerts(str(tmp_log), min_trend_slope=0.5)
        trend_alerts = [
            a for a in result["alerts"]
            if a["signal"] == "upward_trend" and a["event_type"] == "router.pipeline_bypass"
        ]
        assert len(trend_alerts) == 1
        assert trend_alerts[0]["context"]["slope_per_day"] > 0.5

    def test_near_threshold_alert_fires_when_avg_within_proximity(self, tmp_log: Path) -> None:
        """
        Near-threshold heuristic: avg >= hard_ceiling * (proximity_pct/100)
        should produce a 'near_threshold' alert.
        """
        base_dt = datetime(2026, 4, 9, 10, 0, 0, tzinfo=timezone.utc)
        events = []
        # 9 violations per day for 7 days → avg = 9; hard_ceiling=10 → 90% → alert at 80%
        for offset in range(7):
            for i in range(9):
                ts = (base_dt - timedelta(days=offset)).replace(hour=i).isoformat()
                events.append({
                    "event": "router.admissibility_blocked",
                    "timestamp": ts,
                    "trace_id": f"t_{offset}_{i}",
                })
        _write_events(tmp_log, events)

        result = generate_predictive_alerts(
            str(tmp_log),
            hard_ceiling=10.0,
            proximity_pct=80.0,
        )
        thresh_alerts = [
            a for a in result["alerts"]
            if a["signal"] == "near_threshold" and a["event_type"] == "router.admissibility_blocked"
        ]
        assert len(thresh_alerts) == 1
        ctx = thresh_alerts[0]["context"]
        assert ctx["proximity_pct"] >= 80.0

    def test_no_spike_when_avg_is_zero(self, tmp_log: Path) -> None:
        """Spike alert must NOT fire when rolling average is zero (prevents /0 and spurious alerts)."""
        # Only events today, no prior history
        _write_events(tmp_log, [
            {"event": "router.authority_violation", "timestamp": "2026-04-09T10:00:00+00:00", "trace_id": "t1"},
        ])
        result = generate_predictive_alerts(str(tmp_log))
        spike_alerts = [a for a in result["alerts"] if a["signal"] == "spike"]
        assert spike_alerts == []

    def test_alerts_sorted_high_before_medium_before_low(self, tmp_log: Path) -> None:
        """Alerts must be returned with high severity first."""
        base_dt = datetime(2026, 4, 9, 10, 0, 0, tzinfo=timezone.utc)
        events = []
        # Produce a high-severity spike (ratio >> 2× spike_factor)
        for offset in range(1, 7):
            ts = (base_dt - timedelta(days=offset)).isoformat()
            events.append({"event": "router.authority_violation", "timestamp": ts, "trace_id": f"t_{offset}"})
        for i in range(20):  # 20× avg → high
            events.append({
                "event": "router.authority_violation",
                "timestamp": base_dt.replace(minute=i).isoformat(),
                "trace_id": f"t_spike_{i}",
            })
        _write_events(tmp_log, events)

        result = generate_predictive_alerts(str(tmp_log))
        sevs = [a["severity"] for a in result["alerts"]]
        _order = {"high": 0, "medium": 1, "low": 2}
        ordered = [_order[s] for s in sevs]
        assert ordered == sorted(ordered), "Alerts must be sorted high → medium → low"

    def test_unknown_events_ignored(self, tmp_log: Path) -> None:
        """Non-violation event types must not appear in alerts."""
        _write_events(tmp_log, [
            {"event": "ingress_event", "timestamp": "2026-04-09T10:00:00+00:00", "trace_id": "t1"},
            {"event": "routing_decision", "timestamp": "2026-04-09T11:00:00+00:00", "trace_id": "t2"},
        ])
        result = generate_predictive_alerts(str(tmp_log))
        for alert in result["alerts"]:
            assert alert["event_type"] not in ("ingress_event", "routing_decision")
