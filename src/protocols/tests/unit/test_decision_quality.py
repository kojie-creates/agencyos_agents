"""
WQ-UNI-3542 -- Tests for Human Decision Quality & Reliability Monitoring.
"""

from __future__ import annotations

import concurrent.futures
import importlib.util
import json
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest

# Bypass the broken runtime/compliance/__init__.py (WQ-UNI-3545 drift).
_DQ_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "runtime", "compliance", "decision_quality.py"
)
_DQ_SPEC = importlib.util.spec_from_file_location(
    "runtime.compliance.decision_quality",
    _DQ_PATH,
)
_DQ_MOD = importlib.util.module_from_spec(_DQ_SPEC)
sys.modules["runtime.compliance.decision_quality"] = _DQ_MOD
_DQ_SPEC.loader.exec_module(_DQ_MOD)

ControlPointStats = _DQ_MOD.ControlPointStats
DecisionQualityFlag = _DQ_MOD.DecisionQualityFlag
DecisionQualityMonitor = _DQ_MOD.DecisionQualityMonitor
DecisionQualityReport = _DQ_MOD.DecisionQualityReport
DecisionReliabilitySignal = _DQ_MOD.DecisionReliabilitySignal
OverrideEvent = _DQ_MOD.OverrideEvent
OverrideType = _DQ_MOD.OverrideType
RubberStampPattern = _DQ_MOD.RubberStampPattern
RubberStampType = _DQ_MOD.RubberStampType


# ── Helpers / factories ────────────────────────────────────────────────────


def _make_event(
    event_id: str | None = None,
    control_point: str = "UCL-005",
    session_hash: str | None = None,
    rationale_short_hash: str | None = None,
    override_type: OverrideType = OverrideType.EXCEPTION,
    timestamp: str | None = None,
    offset_seconds: float = 0.0,
) -> OverrideEvent:
    """Build an OverrideEvent with defaults for testing."""
    ts = timestamp or datetime.now(timezone.utc).isoformat()
    if offset_seconds:
        ts = (
            datetime.fromisoformat(ts) if isinstance(ts, str)
            else datetime.now(timezone.utc)
        )
        if isinstance(ts, datetime):
            ts = (ts.timestamp() + offset_seconds)
            ts = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        else:
            ts_dt = datetime.fromisoformat(ts)
            ts_dt = datetime.fromtimestamp(
                ts_dt.timestamp() + offset_seconds, tz=timezone.utc
            )
            ts = ts_dt.isoformat()
    return OverrideEvent(
        event_id=event_id or str(uuid.uuid4()),
        control_point=control_point,
        session_hash=session_hash or "abc123_session",
        rationale_short_hash=rationale_short_hash or "deadbeef12345678",
        override_type=override_type,
        timestamp=ts,
    )


def _counter_factory(counts: dict[str, int]) -> callable:
    """Return a callable that returns counts per control_point."""
    def counter(cp: str, ws: str, we: str) -> int:
        return counts.get(cp, 0)
    return counter


# ── Data types ─────────────────────────────────────────────────────────────


class TestOverrideEvent:
    """OverrideEvent construction and immutability."""

    def test_construction_ok(self):
        e = _make_event()
        assert e.control_point == "UCL-005"
        assert e.override_type == OverrideType.EXCEPTION
        assert e.session_hash == "abc123_session"
        assert e.rationale_short_hash == "deadbeef12345678"

    def test_frozen_immutable(self):
        e = _make_event()
        with pytest.raises(Exception):
            e.control_point = "other"  # type: ignore[misc]

    def test_field_types(self):
        e = _make_event(
            override_type=OverrideType.APPEAL,
            control_point="exception:FR-001",
        )
        assert isinstance(e.event_id, str)
        assert isinstance(e.session_hash, str)
        assert isinstance(e.rationale_short_hash, str)
        assert isinstance(e.timestamp, str)
        assert e.override_type == OverrideType.APPEAL


class TestOverrideType:
    """OverrideType enum exhaustion."""

    def test_all_values(self):
        assert OverrideType.EXCEPTION.value == "exception"
        assert OverrideType.APPEAL.value == "appeal"
        assert OverrideType.HUMAN_REVIEW.value == "human_review"

    def test_string_identity(self):
        assert OverrideType.EXCEPTION == "exception"
        assert isinstance(OverrideType.EXCEPTION, str)


class TestRubberStampType:
    """RubberStampType enum exhaustion."""

    def test_all_values(self):
        assert RubberStampType.RAPID_SEQUENTIAL.value == "rapid_sequential"
        assert RubberStampType.COPY_PASTE_RATIONALE.value == "copy_paste_rationale"

    def test_string_identity(self):
        assert RubberStampType.RAPID_SEQUENTIAL == "rapid_sequential"
        assert isinstance(RubberStampType.RAPID_SEQUENTIAL, str)


class TestDecisionQualityFlag:
    """DecisionQualityFlag enum exhaustion."""

    def test_all_values(self):
        assert DecisionQualityFlag.NORMAL.value == "normal"
        assert DecisionQualityFlag.ELEVATED.value == "elevated"
        assert DecisionQualityFlag.CRITICAL.value == "critical"

    def test_string_identity(self):
        assert DecisionQualityFlag.CRITICAL == "critical"
        assert isinstance(DecisionQualityFlag.CRITICAL, str)


class TestControlPointStats:
    """ControlPointStats frozen contract."""

    def test_construction(self):
        cps = ControlPointStats(
            control_point="UCL-005",
            total_overrides=10,
            unique_sessions=5,
            unique_rationales=8,
            override_rate=0.25,
            window_start="2026-01-01T00:00:00",
            window_end="2026-01-02T00:00:00",
        )
        assert cps.total_overrides == 10
        assert cps.override_rate == 0.25

    def test_frozen_immutable(self):
        cps = ControlPointStats(
            control_point="UCL-005",
            total_overrides=10,
            unique_sessions=5,
            unique_rationales=8,
            override_rate=0.25,
            window_start="2026-01-01T00:00:00",
            window_end="2026-01-02T00:00:00",
        )
        with pytest.raises(Exception):
            cps.total_overrides = 5  # type: ignore[misc]


class TestDecisionReliabilitySignal:
    """DecisionReliabilitySignal score handling."""

    def test_score_clamped_low(self):
        # Score is clamped at construction by compute_reliability;
        # test that values at extremes are correctly stored.
        s = DecisionReliabilitySignal(
            signal_id="sig-1",
            control_point="CP-1",
            score=0.0,
            override_rate=1.0,
            rationale_diversity=0.0,
            rubber_stamp_penalty=0.5,
            flag=DecisionQualityFlag.CRITICAL,
            computed_at="2026-01-01T00:00:00",
        )
        assert s.score == 0.0

    def test_score_clamped_high(self):
        s = DecisionReliabilitySignal(
            signal_id="sig-2",
            control_point="CP-2",
            score=1.0,
            override_rate=0.0,
            rationale_diversity=1.0,
            rubber_stamp_penalty=0.0,
            flag=DecisionQualityFlag.NORMAL,
            computed_at="2026-01-01T00:00:00",
        )
        assert s.score == 1.0


class TestDecisionQualityReport:
    """DecisionQualityReport.to_dict() roundtrip."""

    def test_to_dict_roundtrip(self):
        signal = DecisionReliabilitySignal(
            signal_id="sig-1",
            control_point="CP-1",
            score=0.9,
            override_rate=0.05,
            rationale_diversity=0.95,
            rubber_stamp_penalty=0.0,
            flag=DecisionQualityFlag.NORMAL,
            computed_at="2026-01-01T00:00:00",
        )
        pattern = RubberStampPattern(
            pattern_id="pat-1",
            pattern_type=RubberStampType.RAPID_SEQUENTIAL,
            control_point="CP-1",
            session_count=1,
            event_count=3,
            median_interval_seconds=10.0,
            rationale_collision_rate=0.0,
            detected_at="2026-01-01T00:00:00",
            detail="test pattern",
        )
        report = DecisionQualityReport(
            report_id="rpt-1",
            generated_at="2026-01-01T00:00:00",
            overall_score=0.9,
            signals=(signal,),
            patterns=(pattern,),
            flagged_control_points=(),
        )
        d = report.to_dict()
        assert d["report_id"] == "rpt-1"
        assert d["overall_score"] == 0.9
        assert len(d["signals"]) == 1
        assert d["signals"][0]["flag"] == "normal"
        assert len(d["patterns"]) == 1
        assert d["patterns"][0]["pattern_type"] == "rapid_sequential"
        assert d["flagged_control_points"] == []


# ── DecisionQualityMonitor.record_override ─────────────────────────────────


class TestRecordOverride:
    """record_override ingestion tests."""

    def test_single_record(self):
        monitor = DecisionQualityMonitor()
        e = _make_event()
        monitor.record_override(e)
        stats = monitor.get_control_point_stats(control_point="UCL-005")
        assert len(stats) == 1
        assert stats[0].total_overrides == 1

    def test_multiple_events_aggregate(self):
        monitor = DecisionQualityMonitor()
        for i in range(5):
            monitor.record_override(_make_event(control_point="CP-A"))
        for i in range(3):
            monitor.record_override(_make_event(control_point="CP-B"))
        stats_a = monitor.get_control_point_stats(control_point="CP-A")
        stats_b = monitor.get_control_point_stats(control_point="CP-B")
        assert stats_a[0].total_overrides == 5
        assert stats_b[0].total_overrides == 3

    def test_max_events_eviction_fifo(self):
        small = 5
        monitor = DecisionQualityMonitor(max_events=small)
        for i in range(small + 1):
            monitor.record_override(_make_event(event_id=f"evt-{i}"))
        with monitor._lock:
            ids = [e.event_id for e in monitor._events]
        # First inserted should be evicted
        assert "evt-0" not in ids
        assert "evt-1" in ids
        assert f"evt-{small}" in ids

    def test_thread_safety_concurrent(self):
        monitor = DecisionQualityMonitor(max_events=1000)
        n_per_thread = 50
        n_threads = 4
        errors: list[Exception] = []

        def insert_range(start: int):
            try:
                for i in range(start, start + n_per_thread):
                    monitor.record_override(_make_event(event_id=f"t-{i}"))
            except Exception as exc:
                errors.append(exc)

        with concurrent.futures.ThreadPoolExecutor(max_workers=n_threads) as ex:
            futures = [
                ex.submit(insert_range, i * n_per_thread)
                for i in range(n_threads)
            ]
            concurrent.futures.wait(futures)

        assert len(errors) == 0
        with monitor._lock:
            total = len(monitor._events)
        assert total == n_per_thread * n_threads

    def test_never_raises(self):
        monitor = DecisionQualityMonitor()
        # Should not raise even with odd inputs
        monitor.record_override(_make_event())
        # corrupt event should still not raise (fail-soft)
        try:
            monitor.record_override(None)  # type: ignore[arg-type]
        except Exception:
            pytest.fail("record_override should never raise")


# ── DecisionQualityMonitor.get_control_point_stats ─────────────────────────


class TestGetControlPointStats:
    """get_control_point_stats tests."""

    def test_single_control_point(self):
        monitor = DecisionQualityMonitor()
        monitor.record_override(_make_event(control_point="CP-1", session_hash="s1"))
        monitor.record_override(_make_event(control_point="CP-1", session_hash="s1"))
        monitor.record_override(_make_event(control_point="CP-2", session_hash="s2"))
        stats = monitor.get_control_point_stats(control_point="CP-1")
        assert stats[0].total_overrides == 2
        assert stats[0].unique_sessions == 1

    def test_all_control_points(self):
        monitor = DecisionQualityMonitor()
        monitor.record_override(_make_event(control_point="CP-A"))
        monitor.record_override(_make_event(control_point="CP-B"))
        stats = monitor.get_control_point_stats(control_point=None)
        cps = {s.control_point for s in stats}
        assert cps == {"CP-A", "CP-B"}

    def test_window_filtering(self):
        monitor = DecisionQualityMonitor()
        base = "2026-05-01T12:00:00+00:00"
        monitor.record_override(_make_event(timestamp=base, offset_seconds=-3600))
        monitor.record_override(_make_event(timestamp=base, offset_seconds=-1800))
        monitor.record_override(_make_event(timestamp=base, offset_seconds=0))

        from datetime import timedelta
        start = datetime.fromisoformat(base)
        ws = (start - timedelta(hours=1)).isoformat()
        we = (start - timedelta(minutes=5)).isoformat()
        stats = monitor.get_control_point_stats(
            control_point="UCL-005", window_start=ws, window_end=we
        )
        assert len(stats) == 1
        # Only events between ws and we should count
        assert stats[0].total_overrides <= 2

    def test_override_rate_with_counter(self):
        monitor = DecisionQualityMonitor(
            non_override_counter=_counter_factory({"CP-1": 8})
        )
        monitor.record_override(_make_event(control_point="CP-1"))
        monitor.record_override(_make_event(control_point="CP-1"))
        stats = monitor.get_control_point_stats(control_point="CP-1")
        # 2 overrides / (2 + 8 non) = 0.2
        assert stats[0].total_overrides == 2
        assert stats[0].override_rate == pytest.approx(0.2)

    def test_no_events_zero_stats(self):
        monitor = DecisionQualityMonitor()
        stats = monitor.get_control_point_stats(control_point="NOEXIST")
        assert len(stats) == 1
        assert stats[0].total_overrides == 0
        assert stats[0].unique_sessions == 0

    def test_all_points_empty_returns_empty(self):
        monitor = DecisionQualityMonitor()
        stats = monitor.get_control_point_stats(control_point=None)
        assert stats == ()

    def test_default_non_override_counter(self):
        monitor = DecisionQualityMonitor()
        monitor.record_override(_make_event(control_point="CP"))
        stats = monitor.get_control_point_stats(control_point="CP")
        # Default counter returns 0, so override_rate = 1/1 = 1.0
        assert stats[0].override_rate == 1.0


# ── DecisionQualityMonitor.detect_rubber_stamping ──────────────────────────


class TestDetectRubberStamping:
    """detect_rubber_stamping tests."""

    def test_rapid_sequential_detected(self):
        monitor = DecisionQualityMonitor(rapid_threshold_seconds=30.0)
        base = datetime.now(timezone.utc).isoformat()
        monitor.record_override(_make_event(
            session_hash="s1", timestamp=base, offset_seconds=0
        ))
        monitor.record_override(_make_event(
            session_hash="s1", timestamp=base, offset_seconds=5
        ))
        monitor.record_override(_make_event(
            session_hash="s1", timestamp=base, offset_seconds=12
        ))
        patterns = monitor.detect_rubber_stamping()
        rapid = [p for p in patterns if p.pattern_type == RubberStampType.RAPID_SEQUENTIAL]
        assert len(rapid) >= 1
        assert rapid[0].control_point == "UCL-005"

    def test_rapid_sequential_not_detected_slow(self):
        monitor = DecisionQualityMonitor(rapid_threshold_seconds=30.0)
        base = datetime.now(timezone.utc).isoformat()
        monitor.record_override(_make_event(
            session_hash="s1", timestamp=base, offset_seconds=0
        ))
        monitor.record_override(_make_event(
            session_hash="s1", timestamp=base, offset_seconds=60
        ))
        monitor.record_override(_make_event(
            session_hash="s1", timestamp=base, offset_seconds=120
        ))
        patterns = monitor.detect_rubber_stamping()
        rapid = [p for p in patterns if p.pattern_type == RubberStampType.RAPID_SEQUENTIAL]
        assert len(rapid) == 0

    def test_copy_paste_rationale_detected(self):
        monitor = DecisionQualityMonitor(rationale_collision_threshold=3)
        base = datetime.now(timezone.utc).isoformat()
        for i in range(4):
            monitor.record_override(_make_event(
                rationale_short_hash="same_hash_abc12",
                timestamp=base,
                offset_seconds=i * 10,
            ))
        patterns = monitor.detect_rubber_stamping()
        cp = [p for p in patterns if p.pattern_type == RubberStampType.COPY_PASTE_RATIONALE]
        assert len(cp) >= 1
        assert cp[0].event_count == 4

    def test_copy_paste_rationale_not_detected_below_threshold(self):
        monitor = DecisionQualityMonitor(rationale_collision_threshold=3)
        base = datetime.now(timezone.utc).isoformat()
        monitor.record_override(_make_event(
            rationale_short_hash="hash_a", timestamp=base, offset_seconds=0
        ))
        monitor.record_override(_make_event(
            rationale_short_hash="hash_a", timestamp=base, offset_seconds=5
        ))
        patterns = monitor.detect_rubber_stamping()
        cp = [p for p in patterns if p.pattern_type == RubberStampType.COPY_PASTE_RATIONALE]
        assert len(cp) == 0

    def test_mixed_patterns_isolated_by_control_point(self):
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            rationale_collision_threshold=3,
        )
        base = datetime.now(timezone.utc).isoformat()
        # CP-A: rapid sequential (unique rationales to avoid copy-paste trigger)
        for i in range(3):
            monitor.record_override(_make_event(
                control_point="CP-A", session_hash="sa",
                rationale_short_hash=f"unique_rh_{i}",
                timestamp=base, offset_seconds=i * 5,
            ))
        # CP-B: copy-paste
        for i in range(4):
            monitor.record_override(_make_event(
                control_point="CP-B", session_hash=f"sb-{i}",
                rationale_short_hash="dup_hash_xyz",
                timestamp=base, offset_seconds=i * 100,
            ))
        patterns = monitor.detect_rubber_stamping()
        rapid = [p for p in patterns if p.pattern_type == RubberStampType.RAPID_SEQUENTIAL]
        cpr = [p for p in patterns if p.pattern_type == RubberStampType.COPY_PASTE_RATIONALE]
        assert len(rapid) >= 1
        assert all(p.control_point == "CP-A" for p in rapid)
        assert len(cpr) >= 1
        assert all(p.control_point == "CP-B" for p in cpr)

    def test_empty_store_returns_empty(self):
        monitor = DecisionQualityMonitor()
        patterns = monitor.detect_rubber_stamping()
        assert patterns == ()

    def test_window_minutes_filters(self):
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=5.0,
            rationale_collision_threshold=2,
        )
        base = datetime.now(timezone.utc).isoformat()
        # Event 70 minutes ago -- should be filtered out by 60-min window
        old_ts = (
            datetime.fromisoformat(base).timestamp() - 4200
        )
        old_ts_str = datetime.fromtimestamp(old_ts, tz=timezone.utc).isoformat()
        monitor.record_override(_make_event(
            timestamp=old_ts_str,
            rationale_short_hash="old_hash",
        ))
        monitor.record_override(_make_event(
            timestamp=old_ts_str,
            rationale_short_hash="old_hash",
            offset_seconds=2,
        ))
        # window_minutes=60 should exclude old events
        patterns = monitor.detect_rubber_stamping(window_minutes=60)
        cp = [p for p in patterns if p.pattern_type == RubberStampType.COPY_PASTE_RATIONALE]
        assert len(cp) == 0

    def test_control_point_filter(self):
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            rationale_collision_threshold=3,
        )
        base = datetime.now(timezone.utc).isoformat()
        for i in range(4):
            monitor.record_override(_make_event(
                control_point="CP-X",
                rationale_short_hash="dup_x",
                timestamp=base,
                offset_seconds=i * 5,
            ))
        for i in range(4):
            monitor.record_override(_make_event(
                control_point="CP-Y",
                rationale_short_hash="dup_y",
                timestamp=base,
                offset_seconds=i * 5,
            ))
        patterns = monitor.detect_rubber_stamping(control_point="CP-X")
        assert all(p.control_point == "CP-X" for p in patterns)


# ── DecisionQualityMonitor.compute_reliability ─────────────────────────────


class TestComputeReliability:
    """compute_reliability tests."""

    def test_perfect_quality_near_one(self):
        monitor = DecisionQualityMonitor(non_override_counter=_counter_factory({"CP": 95}))
        base = datetime.now(timezone.utc).isoformat()
        for i in range(5):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash=f"unique-sess-{i}",
                rationale_short_hash=f"unique-rationale-{i}",
                timestamp=base,
                offset_seconds=i * 100,
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        # override_rate = 5/(5+95)=0.05, penalty = 0.05*0.3=0.015
        # no rubber stamp, diversity=5/5=1.0, diversity_penalty=0
        # score = 1.0 - 0.015 = 0.985
        assert result.score == pytest.approx(0.985)
        assert result.flag == DecisionQualityFlag.NORMAL

    def test_worst_quality_near_zero(self):
        # High override rate + rubber stamp + zero diversity
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            non_override_counter=_counter_factory({"CP": 0}),
        )
        base = datetime.now(timezone.utc).isoformat()
        for i in range(10):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash="same-sess",
                rationale_short_hash="same_hash",
                timestamp=base,
                offset_seconds=i * 2,  # rapid sequential
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        # override_rate=1.0, override_penalty=0.3
        # rapid sequential detected -> rubber_stamp_penalty=0.5
        # diversity=1/10=0.1, diversity_penalty=(1-0.1)*0.2=0.18
        # score = 1.0 - 0.3 - 0.5 - 0.18 = 0.02
        assert result.score == pytest.approx(0.02)
        assert result.flag == DecisionQualityFlag.CRITICAL

    def test_score_not_below_zero(self):
        # Ensure score never goes below 0.0
        monitor = DecisionQualityMonitor(non_override_counter=_counter_factory({"CP": 0}))
        base = datetime.now(timezone.utc).isoformat()
        for i in range(100):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash="same",
                rationale_short_hash="same_hash",
                timestamp=base,
                offset_seconds=i * 1,
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        assert result.score >= 0.0

    def test_score_not_above_one(self):
        monitor = DecisionQualityMonitor(non_override_counter=_counter_factory({"CP": 1000}))
        base = datetime.now(timezone.utc).isoformat()
        for i in range(1):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash=f"uniq-{i}",
                rationale_short_hash=f"uniq-{i}",
                timestamp=base,
                offset_seconds=i * 500,
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        assert result.score <= 1.0

    def test_per_control_point_isolation(self):
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            non_override_counter=_counter_factory({"CP-GOOD": 95, "CP-BAD": 0}),
        )
        base = datetime.now(timezone.utc).isoformat()
        # Good CP: diverse, slow
        for i in range(5):
            monitor.record_override(_make_event(
                control_point="CP-GOOD",
                session_hash=f"gs-{i}",
                rationale_short_hash=f"gr-{i}",
                timestamp=base,
                offset_seconds=i * 500,
            ))
        # Bad CP: rapid, same rationale, same session
        for i in range(10):
            monitor.record_override(_make_event(
                control_point="CP-BAD",
                session_hash="same",
                rationale_short_hash="same_hash",
                timestamp=base,
                offset_seconds=i * 2,
            ))
        good = monitor.compute_reliability(control_point="CP-GOOD")
        bad = monitor.compute_reliability(control_point="CP-BAD")
        assert isinstance(good, DecisionReliabilitySignal)
        assert isinstance(bad, DecisionReliabilitySignal)
        assert good.score > bad.score
        assert good.flag != DecisionQualityFlag.CRITICAL

    def test_no_events_returns_normal(self):
        monitor = DecisionQualityMonitor()
        result = monitor.compute_reliability(control_point="EMPTY")
        assert isinstance(result, DecisionReliabilitySignal)
        assert result.score == 1.0
        assert result.flag == DecisionQualityFlag.NORMAL

    def test_override_rate_at_30_percent(self):
        # override_rate = 30/(30+70) = 0.3 -> penalty = 0.3 * 0.3 = 0.09
        monitor = DecisionQualityMonitor(non_override_counter=_counter_factory({"CP": 70}))
        base = datetime.now(timezone.utc).isoformat()
        for i in range(30):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash=f"s-{i}",
                rationale_short_hash=f"r-{i}",
                timestamp=base,
                offset_seconds=i * 100,
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        # override_rate=0.3, override_penalty=0.09
        # diversity=30/30=1.0, diversity_penalty=0
        # no rubber stamp
        # score = 1.0 - 0.09 = 0.91
        assert result.score == pytest.approx(0.91)
        assert result.override_rate == pytest.approx(0.3)

    def test_override_rate_at_100_percent_saturated(self):
        # override_rate=1.0 but penalty saturates at 0.3
        monitor = DecisionQualityMonitor(non_override_counter=_counter_factory({"CP": 0}))
        base = datetime.now(timezone.utc).isoformat()
        for i in range(10):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash=f"s-{i}",
                rationale_short_hash=f"r-{i}",
                timestamp=base,
                offset_seconds=i * 500,
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        # override_rate=1.0, override_penalty=min(1.0*0.3, 0.3)=0.3
        # diversity=10/10=1.0, diversity_penalty=0
        # no rapid (all 500s apart), but copy_paste? no, unique rationales
        # So no rubber stamp penalty
        # score = 1.0 - 0.3 = 0.7
        assert result.score == pytest.approx(0.7)

    def test_all_control_points(self):
        monitor = DecisionQualityMonitor()
        monitor.record_override(_make_event(control_point="CP-A"))
        monitor.record_override(_make_event(control_point="CP-B"))
        results = monitor.compute_reliability(control_point=None)
        assert isinstance(results, tuple)
        cps = {r.control_point for r in results}
        assert cps == {"CP-A", "CP-B"}

    def test_elevated_flag_threshold(self):
        # Score between 0.4 and 0.7 should be ELEVATED
        # override_rate=0.5, penalty=0.15
        # no rubber stamp, diversity=1.0, diversity_penalty=0
        # score = 1.0 - 0.15 = 0.85 -> too high, need more penalty
        # Let's use override_rate=0.4 with some penalty:
        # With override_rate=0.4 (4/(4+6)), override_penalty=0.12
        # Add rubber stamp via rapid to get to ELEVATED range
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            non_override_counter=_counter_factory({"CP": 6}),
        )
        base = datetime.now(timezone.utc).isoformat()
        for i in range(4):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash="same",
                rationale_short_hash=f"r-{i}",
                timestamp=base,
                offset_seconds=i * 5,  # rapid
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        # override_rate=4/(4+6)=0.4, override_penalty=0.12
        # rubber_stamp_penalty=0.5
        # diversity=4/4=1.0, diversity_penalty=0
        # score = 1.0 - 0.12 - 0.5 = 0.38 -> CRITICAL
        # Need score between 0.4 and 0.7
        # Let's remove rubber stamp but lower diversity
        # override_penalty=0.12, diversity low -> (1-0.25)*0.2=0.15
        # score = 1.0 - 0.12 - 0.15 = 0.73 -> NORMAL. Close.
        # Let's try override_rate=0.5 (10/(10+10)), override_penalty=0.15
        # diversity=2/10=0.2, diversity_penalty=(1-0.2)*0.2=0.16
        # score = 1.0 - 0.15 - 0.16 = 0.69 -> ELEVATED
        monitor2 = DecisionQualityMonitor(
            rationale_collision_threshold=10,
            non_override_counter=_counter_factory({"CP": 10}),
        )
        base2 = datetime.now(timezone.utc).isoformat()
        for i in range(10):
            monitor2.record_override(_make_event(
                control_point="CP",
                session_hash=f"s-{i % 2}",
                rationale_short_hash=f"r-{i % 2}",
                timestamp=base2,
                offset_seconds=i * 500,
            ))
        result2 = monitor2.compute_reliability(control_point="CP")
        assert isinstance(result2, DecisionReliabilitySignal)
        assert result2.flag == DecisionQualityFlag.ELEVATED


# ── DecisionQualityMonitor.generate_report ─────────────────────────────────


class TestGenerateReport:
    """generate_report tests."""

    def test_report_aggregates_multiple_control_points(self):
        monitor = DecisionQualityMonitor()
        monitor.record_override(_make_event(control_point="CP-1"))
        monitor.record_override(_make_event(control_point="CP-2"))
        report = monitor.generate_report()
        assert isinstance(report, DecisionQualityReport)
        assert len(report.signals) >= 2

    def test_overall_score_is_mean(self):
        monitor = DecisionQualityMonitor()
        monitor.record_override(_make_event(control_point="CP-A"))
        monitor.record_override(_make_event(control_point="CP-B"))
        report = monitor.generate_report()
        scores = [s.score for s in report.signals]
        assert report.overall_score == pytest.approx(sum(scores) / len(scores))

    def test_flagged_control_points_only_critical(self):
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            non_override_counter=_counter_factory({"CP-GOOD": 95, "CP-BAD": 0}),
        )
        base = datetime.now(timezone.utc).isoformat()
        for i in range(5):
            monitor.record_override(_make_event(
                control_point="CP-GOOD",
                session_hash=f"g-{i}",
                rationale_short_hash=f"gr-{i}",
                timestamp=base,
                offset_seconds=i * 500,
            ))
        for i in range(10):
            monitor.record_override(_make_event(
                control_point="CP-BAD",
                session_hash="same",
                rationale_short_hash="same_hash",
                timestamp=base,
                offset_seconds=i * 2,
            ))
        report = monitor.generate_report()
        assert "CP-BAD" in report.flagged_control_points
        assert "CP-GOOD" not in report.flagged_control_points

    def test_empty_report(self):
        monitor = DecisionQualityMonitor()
        report = monitor.generate_report()
        assert isinstance(report, DecisionQualityReport)
        assert report.overall_score == 1.0
        assert report.signals == ()
        assert report.patterns == ()
        assert report.flagged_control_points == ()


# ── emit_decision_quality_event (witness emitter) ──────────────────────────


class TestEmitDecisionQualityEvent:
    """Tests for emit_decision_quality_event in runtime/witness/emitter.py."""

    def _import_emitter_fn(self):
        from src.protocols.runtime.witness.emitter import emit_decision_quality_event
        return emit_decision_quality_event

    def test_event_written_to_jsonl(self, tmp_path):
        emit_decision_quality_event = self._import_emitter_fn()
        event_id = emit_decision_quality_event(
            event_type="decision_quality.rubber_stamp",
            pattern_id="pat-1",
            signal_id=None,
            control_point="UCL-005",
            score=None,
            flag=None,
            pattern_type="rapid_sequential",
            detail="Test rapid stamp pattern",
            project_root=tmp_path,
        )
        assert event_id
        jsonl_path = tmp_path / "runtime_state" / "witness_events.jsonl"
        assert jsonl_path.exists()
        lines = jsonl_path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 1
        data = json.loads(lines[0])
        assert data["event_type"] == "decision_quality.rubber_stamp"
        assert data["event_id"] == event_id

    def test_event_structure_rubber_stamp(self, tmp_path):
        emit_decision_quality_event = self._import_emitter_fn()
        event_id = emit_decision_quality_event(
            event_type="decision_quality.rubber_stamp",
            pattern_id="pat-abc",
            signal_id=None,
            control_point="CP-TEST",
            score=None,
            flag=None,
            pattern_type="copy_paste_rationale",
            detail="Test copy-paste pattern",
            project_root=tmp_path,
        )
        jsonl_path = tmp_path / "runtime_state" / "witness_events.jsonl"
        data = json.loads(jsonl_path.read_text(encoding="utf-8").strip().split("\n")[0])
        assert data["event_type"] == "decision_quality.rubber_stamp"
        assert data["pattern_id"] == "pat-abc"
        assert data["control_point"] == "CP-TEST"
        assert data["pattern_type"] == "copy_paste_rationale"
        assert "detail" in data

    def test_event_structure_reliability_signal(self, tmp_path):
        emit_decision_quality_event = self._import_emitter_fn()
        event_id = emit_decision_quality_event(
            event_type="decision_quality.reliability_signal",
            pattern_id=None,
            signal_id="sig-xyz",
            control_point="CP-RELIABLE",
            score=0.35,
            flag="critical",
            pattern_type=None,
            detail="Low reliability detected",
            project_root=tmp_path,
        )
        jsonl_path = tmp_path / "runtime_state" / "witness_events.jsonl"
        data = json.loads(jsonl_path.read_text(encoding="utf-8").strip().split("\n")[0])
        assert data["event_type"] == "decision_quality.reliability_signal"
        assert data["signal_id"] == "sig-xyz"
        assert data["score"] == 0.35
        assert data["flag"] == "critical"

    def test_fail_soft_on_write_error(self, tmp_path, monkeypatch):
        emit_decision_quality_event = self._import_emitter_fn()

        # Make the parent directory read-only so mkdir fails
        witness_dir = tmp_path / "runtime_state"
        witness_dir.mkdir(parents=True, exist_ok=True)

        # Create a file where the directory should be to cause an error
        broken = tmp_path / "broken"
        broken.mkdir()
        # Make it read-only to cause permission error on subdir creation
        broken.chmod(0o444)

        # This should not raise
        event_id = emit_decision_quality_event(
            event_type="decision_quality.rubber_stamp",
            pattern_id="p",
            signal_id=None,
            control_point="CP",
            score=None,
            flag=None,
            pattern_type="rapid_sequential",
            detail="test",
            project_root=broken,
        )
        assert event_id  # Still returns an event_id even on failure
        broken.chmod(0o755)  # Cleanup

    def test_both_event_types(self, tmp_path):
        emit_decision_quality_event = self._import_emitter_fn()
        e1 = emit_decision_quality_event(
            event_type="decision_quality.rubber_stamp",
            pattern_id="p1", signal_id=None, control_point="CP",
            score=None, flag=None, pattern_type="rapid_sequential",
            detail="d1", project_root=tmp_path,
        )
        e2 = emit_decision_quality_event(
            event_type="decision_quality.reliability_signal",
            pattern_id=None, signal_id="s1", control_point="CP",
            score=0.3, flag="critical", pattern_type=None,
            detail="d2", project_root=tmp_path,
        )
        jsonl_path = tmp_path / "runtime_state" / "witness_events.jsonl"
        lines = jsonl_path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 2
        types = {json.loads(line)["event_type"] for line in lines}
        assert types == {"decision_quality.rubber_stamp", "decision_quality.reliability_signal"}


# ── Integration ────────────────────────────────────────────────────────────


class TestIntegration:
    """End-to-end pipeline tests."""

    def test_full_pipeline(self):
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            rationale_collision_threshold=3,
            non_override_counter=_counter_factory({"CP-A": 20, "CP-B": 5}),
        )
        base = datetime.now(timezone.utc).isoformat()
        # CP-A: diverse, slow -- good quality
        for i in range(5):
            monitor.record_override(_make_event(
                control_point="CP-A",
                session_hash=f"sa-{i}",
                rationale_short_hash=f"ra-{i}",
                timestamp=base,
                offset_seconds=i * 500,
            ))
        # CP-B: rapid, copy-paste -- bad quality
        for i in range(6):
            monitor.record_override(_make_event(
                control_point="CP-B",
                session_hash="same-sess",
                rationale_short_hash="same_hash",
                timestamp=base,
                offset_seconds=i * 3,
            ))

        patterns = monitor.detect_rubber_stamping()
        # CP-B should have patterns; CP-A should not
        cp_b_patterns = [p for p in patterns if p.control_point == "CP-B"]
        cp_a_patterns = [p for p in patterns if p.control_point == "CP-A"]
        assert len(cp_b_patterns) > 0
        assert len(cp_a_patterns) == 0

        sig_a = monitor.compute_reliability(control_point="CP-A")
        sig_b = monitor.compute_reliability(control_point="CP-B")
        assert isinstance(sig_a, DecisionReliabilitySignal)
        assert isinstance(sig_b, DecisionReliabilitySignal)
        assert sig_a.score > sig_b.score
        assert sig_b.flag == DecisionQualityFlag.CRITICAL

        report = monitor.generate_report()
        assert report.flagged_control_points == ("CP-B",)
        assert report.overall_score < 0.8

    def test_reliability_signal_emission_only_elevated_critical(self):
        """Verify that the design contract is testable:
        compute_reliability produces signals; flag determines emission.
        This test verifies flag classification, not the emit call itself
        (that's in TestEmitDecisionQualityEvent)."""
        monitor = DecisionQualityMonitor(
            rapid_threshold_seconds=30.0,
            non_override_counter=_counter_factory({"CP": 95}),
        )
        base = datetime.now(timezone.utc).isoformat()
        for i in range(5):
            monitor.record_override(_make_event(
                control_point="CP",
                session_hash=f"s-{i}",
                rationale_short_hash=f"r-{i}",
                timestamp=base,
                offset_seconds=i * 500,
            ))
        result = monitor.compute_reliability(control_point="CP")
        assert isinstance(result, DecisionReliabilitySignal)
        # This has good quality -> should be NORMAL
        assert result.flag == DecisionQualityFlag.NORMAL
