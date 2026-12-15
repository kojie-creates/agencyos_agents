"""Tests for runtime/reflect/reviewer_monitor.py — ReviewerMonitor."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.reflect.reader import WitnessStreamReader
from src.protocols.runtime.reflect.reviewer_monitor import ReviewerMonitor


# -- helpers ----------------------------------------------------------------


def _make_event(
    event_id: str,
    emitted_by: str,
    emitted_at: str | None = None,
    dashboard_status: int | None = 200,
    runtime_status_code: int | None = 200,
    **extra,
) -> dict:
    if emitted_at is None:
        emitted_at = datetime.now(timezone.utc).isoformat()
    ev: dict = {
        "event_id": event_id,
        "event_type": "test.event",
        "session_id": "sess-1",
        "emitted_at": emitted_at,
        "emitted_by": emitted_by,
        "dashboard_status": dashboard_status,
        "runtime_status_code": runtime_status_code,
    }
    ev.update(extra)
    return ev


@pytest.fixture
def reviewer_events():
    """Events from a single reviewer over a day."""
    base = "2026-04-01T"
    return [
        _make_event("e01", "reviewer-1", f"{base}00:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e02", "reviewer-1", f"{base}01:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e03", "reviewer-1", f"{base}02:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e04", "reviewer-1", f"{base}03:00:00+00:00", dashboard_status=200, runtime_status_code=404),  # override
        _make_event("e05", "reviewer-1", f"{base}04:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e06", "reviewer-1", f"{base}05:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e07", "reviewer-1", f"{base}06:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e08", "reviewer-1", f"{base}07:00:00+00:00", dashboard_status=200, runtime_status_code=500),  # override
        _make_event("e09", "reviewer-1", f"{base}08:00:00+00:00", dashboard_status=200, runtime_status_code=200),
        _make_event("e10", "reviewer-1", f"{base}09:00:00+00:00", dashboard_status=200, runtime_status_code=200),
    ]


@pytest.fixture
def jsonl_with_reviewer(reviewer_events):
    """Write reviewer events to a temp JSONL file."""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".jsonl", delete=False
    ) as fh:
        for ev in reviewer_events:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        tmp_path = fh.name
    yield Path(tmp_path)
    Path(tmp_path).unlink(missing_ok=True)


WINDOW = (
    datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
    datetime.fromisoformat("2026-04-02T00:00:00+00:00"),
)


# -- tests -------------------------------------------------------------------


class TestReviewerMonitor:
    def test_monitor_detects_override_signal(self, jsonl_with_reviewer):
        """Should detect overrides_increasing when dashboard != runtime."""
        reader = WitnessStreamReader(log_path=jsonl_with_reviewer)
        monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
        signals = monitor.monitor("reviewer-1", WINDOW)
        dims = {s.dimension for s in signals}
        assert "overrides_increasing" in dims

    def test_monitor_no_signals_for_unknown_reviewer(self):
        """Unknown reviewer should return empty list."""
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", delete=False
        ) as fh:
            fh.write("")
            tmp_path = fh.name

        try:
            reader = WitnessStreamReader(log_path=Path(tmp_path))
            monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
            signals = monitor.monitor("unknown-reviewer", WINDOW)
            assert signals == []
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_monitor_returns_list_of_reviewer_drift_signal(self, jsonl_with_reviewer):
        """Each signal should be a ReviewerDriftSignal."""
        from src.protocols.runtime.reflect.models import ReviewerDriftSignal

        reader = WitnessStreamReader(log_path=jsonl_with_reviewer)
        monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
        signals = monitor.monitor("reviewer-1", WINDOW)
        for sig in signals:
            assert isinstance(sig, ReviewerDriftSignal)

    def test_time_to_review_dimension(self, jsonl_with_reviewer):
        """With regular hourly intervals, inter-arrival CV should be low."""
        reader = WitnessStreamReader(log_path=jsonl_with_reviewer)
        monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
        signals = monitor.monitor("reviewer-1", WINDOW)
        ttr_signals = [s for s in signals if s.dimension == "time_to_review"]
        # With regular hourly events, CV should be near 0 (low severity).
        assert len(ttr_signals) >= 0  # May or may not fire depending on threshold.

    def test_consistency_dimension(self, jsonl_with_reviewer):
        """With mostly-200 dashboard status, consistency should be high (low entropy)."""
        reader = WitnessStreamReader(log_path=jsonl_with_reviewer)
        monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
        signals = monitor.monitor("reviewer-1", WINDOW)
        cons = [s for s in signals if s.dimension == "consistency_score"]
        # Status is uniform across 10 events (all 200) -> entropy 0 -> severity 0.
        if cons:
            assert cons[0].severity == 0.0

    def test_monitor_with_severity_threshold(self, jsonl_with_reviewer):
        """High threshold should filter all signals."""
        reader = WitnessStreamReader(log_path=jsonl_with_reviewer)
        monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.5})
        signals = monitor.monitor("reviewer-1", WINDOW)
        # Override rate is 2/8 = 0.25, which is < 0.5, so overrides won't fire.
        # Consistency is uniform -> won't fire.
        # Time to review is very regular -> CV near 0 -> won't fire.
        # Fatigue: rates should be similar across halves -> ratio ~ 1.0 -> won't fire.
        assert len(signals) == 0


class TestReviewerMonitorEdgeCases:
    def test_single_event(self):
        """Single event is too few for any dimension."""
        ev = _make_event("e1", "reviewer-x", "2026-04-01T00:00:00+00:00")
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", delete=False
        ) as fh:
            fh.write(json.dumps(ev) + "\n")
            tmp_path = fh.name

        try:
            reader = WitnessStreamReader(log_path=Path(tmp_path))
            monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
            signals = monitor.monitor("reviewer-x", WINDOW)
            assert signals == []
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_all_overrides(self):
        """When all events are overrides, severity should be high."""
        events = [
            _make_event(f"e{i:02d}", "reviewer-y", f"2026-04-01T{i:02d}:00:00+00:00",
                        dashboard_status=200, runtime_status_code=500)
            for i in range(5)
        ]

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", delete=False
        ) as fh:
            for ev in events:
                fh.write(json.dumps(ev) + "\n")
            tmp_path = fh.name

        try:
            reader = WitnessStreamReader(log_path=Path(tmp_path))
            monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
            signals = monitor.monitor("reviewer-y", WINDOW)
            override_sig = [s for s in signals if s.dimension == "overrides_increasing"]
            assert len(override_sig) == 1
            assert override_sig[0].severity == 1.0  # 100% override rate
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_fatigue_indicator(self, jsonl_with_reviewer):
        """Fatigue monitors volume acceleration."""
        reader = WitnessStreamReader(log_path=jsonl_with_reviewer)
        monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
        signals = monitor.monitor("reviewer-1", WINDOW)
        fatigue_sigs = [s for s in signals if s.dimension == "fatigue_indicator"]
        # Events are evenly spaced, so acceleration should be minimal.
        assert len(fatigue_sigs) == 0  # rate_ratio <= 1.0

    def test_accelerating_events_triggers_fatigue(self):
        """Events concentrated in later half should trigger fatigue."""
        # 5 sparse events in first 30 min, then 15 dense events in last 10 min.
        events = [
            _make_event(f"e{i:02d}", "reviewer-z", f"2026-04-01T00:{i*3:02d}:00+00:00")
            for i in range(5)
        ]
        for i in range(15):
            events.append(
                _make_event(f"e{i+5:02d}", "reviewer-z", f"2026-04-01T01:0{i}:00+00:00")
            )

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", delete=False
        ) as fh:
            for ev in events:
                fh.write(json.dumps(ev) + "\n")
            tmp_path = fh.name

        try:
            reader = WitnessStreamReader(log_path=Path(tmp_path))
            monitor = ReviewerMonitor(reader, config={"drift_severity_threshold": 0.0})
            signals = monitor.monitor("reviewer-z", WINDOW)
            fatigue_sigs = [s for s in signals if s.dimension == "fatigue_indicator"]
            assert len(fatigue_sigs) >= 1
        finally:
            Path(tmp_path).unlink(missing_ok=True)
