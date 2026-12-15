"""
WQ-UNI-041 — Runtime Behavioral Drift Detection: Test Suite

Tests for drift_detection.py, drift_baseline.py, and drift_events.py.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from src.protocols.runtime.diagnostics.drift_events import DriftCondition, DriftEvent, DriftReport
from src.protocols.runtime.diagnostics.drift_baseline import (
    BaselineRecord,
    create_baseline,
    get_active_baseline,
    get_baseline_history,
    detect_stale_baselines,
)
from src.protocols.runtime.diagnostics.drift_detection import (
    sha256_value,
    numeric_drift_magnitude,
    compare_against_baseline,
    establish_baseline,
    run_drift_scan,
    get_stale_baseline_events,
)


# ---------------------------------------------------------------------------
# sha256_value tests
# ---------------------------------------------------------------------------

class TestSha256Value:
    def test_string_hash(self):
        result = sha256_value("hello")
        assert isinstance(result, str)
        assert len(result) == 64  # hex sha256

    def test_dict_hash(self):
        result = sha256_value({"key": "value"})
        assert isinstance(result, str)
        assert len(result) == 64

    def test_deterministic(self):
        result1 = sha256_value("test")
        result2 = sha256_value("test")
        assert result1 == result2

    def test_order_matters(self):
        result1 = sha256_value({"a": 1, "b": 2})
        result2 = sha256_value({"b": 2, "a": 1})
        # JSON dumps with sort_keys=True, so these should be equal
        assert result1 == result2


# ---------------------------------------------------------------------------
# numeric_drift_magnitude tests
# ---------------------------------------------------------------------------

class TestNumericDriftMagnitude:
    def test_zero_drift(self):
        assert numeric_drift_magnitude(100.0, 100.0) == 0.0

    def test_positive_drift(self):
        # 10% increase
        assert numeric_drift_magnitude(100.0, 110.0) == 0.1

    def test_negative_drift(self):
        # 10% decrease (absolute value)
        assert numeric_drift_magnitude(100.0, 90.0) == 0.1

    def test_zero_expected(self):
        # When expected is 0, return absolute value
        assert numeric_drift_magnitude(0.0, 5.0) == 5.0


# ---------------------------------------------------------------------------
# DriftEvent tests
# ---------------------------------------------------------------------------

class TestDriftEvent:
    def test_drift_condition_hash_mismatch(self):
        event = DriftEvent(
            event_id="test_1",
            trace_id="trace_1",
            baseline_id="baseline_1",
            metric_type="outcome_hash",
            condition=DriftCondition.DRIFT_CONDITION,
            expected_value="abc123",
            actual_value="def456",
            drift_magnitude=None,
            detected_at="2026-04-14T00:00:00Z",
            actor="test",
        )
        assert event.condition == DriftCondition.DRIFT_CONDITION
        assert event.drift_magnitude is None

    def test_drift_condition_threshold(self):
        event = DriftEvent(
            event_id="test_2",
            trace_id="trace_2",
            baseline_id="baseline_2",
            metric_type="latency_ms",
            condition=DriftCondition.DRIFT_THRESHOLD,
            expected_value="100",
            actual_value="150",
            drift_magnitude=0.5,
            detected_at="2026-04-14T00:00:00Z",
            actor="test",
        )
        assert event.condition == DriftCondition.DRIFT_THRESHOLD
        assert event.drift_magnitude == 0.5


# ---------------------------------------------------------------------------
# DriftReport tests
# ---------------------------------------------------------------------------

class TestDriftReport:
    def test_drift_detected_true(self):
        event = DriftEvent(
            event_id="e1",
            trace_id="t1",
            baseline_id="b1",
            metric_type="test",
            condition=DriftCondition.DRIFT_CONDITION,
            expected_value="exp",
            actual_value="act",
            drift_magnitude=None,
            detected_at="2026-04-14T00:00:00Z",
            actor="test",
        )
        report = DriftReport(
            report_id="r1",
            trace_id="t1",
            baseline_id="b1",
            drift_detected=False,  # intentionally wrong
            drift_events=[event],
            comparison_timestamp="2026-04-14T00:00:00Z",
        )
        # __post_init__ should fix this
        assert report.drift_detected is True

    def test_drift_detected_false(self):
        report = DriftReport(
            report_id="r1",
            trace_id="t1",
            baseline_id="b1",
            drift_detected=False,
            drift_events=[],
            comparison_timestamp="2026-04-14T00:00:00Z",
        )
        assert report.drift_detected is False


# ---------------------------------------------------------------------------
# BaselineRecord tests
# ---------------------------------------------------------------------------

class TestBaselineRecord:
    def test_to_dict(self):
        record = BaselineRecord(
            baseline_id="b1",
            trace_id="t1",
            metric_type="outcome_hash",
            expected_value="abc123",
            threshold=0.05,
            ttl_days=30,
            created_at="2026-04-14T00:00:00Z",
            created_by="test",
        )
        d = record.to_dict()
        assert d["baseline_id"] == "b1"
        assert d["metric_type"] == "outcome_hash"
        assert d["expected_value"] == "abc123"
        assert d["threshold"] == 0.05

    def test_from_dict(self):
        d = {
            "baseline_id": "b2",
            "trace_id": "t2",
            "metric_type": "latency_ms",
            "expected_value": "100",
            "threshold": 0.1,
            "ttl_days": 60,
            "created_at": "2026-04-14T00:00:00Z",
            "created_by": "test",
            "runpack_id": "v1_claude_runpack",
        }
        record = BaselineRecord.from_dict(d)
        assert record.baseline_id == "b2"
        assert record.runpack_id == "v1_claude_runpack"


# ---------------------------------------------------------------------------
# establish_baseline tests
# ---------------------------------------------------------------------------

class TestEstablishBaseline:
    def test_create_baseline_string_value(self):
        record = establish_baseline(
            trace_id="test_trace",
            metric_type="outcome_hash",
            expected_value="hello world",
            threshold=0.05,
            ttl_days=30,
            created_by="test_user",
        )
        assert record.trace_id == "test_trace"
        assert record.metric_type == "outcome_hash"
        assert record.created_by == "test_user"
        assert record.threshold == 0.05

    def test_create_baseline_numeric_value(self):
        record = establish_baseline(
            trace_id="test_trace",
            metric_type="latency_ms",
            expected_value=100,
            threshold=0.1,
            ttl_days=60,
            created_by="test_user",
        )
        assert record.expected_value == "100"


# ---------------------------------------------------------------------------
# compare_against_baseline tests
# ---------------------------------------------------------------------------

class TestCompareAgainstBaseline:
    def test_no_baseline_creates_gap_event(self):
        report = compare_against_baseline(
            trace_id="test",
            metric_type="outcome_hash",
            actual_value="test value",
            baseline=None,
        )
        assert report.drift_detected is True
        assert len(report.drift_events) == 1
        assert report.drift_events[0].condition == DriftCondition.BASELINE_GAP

    def test_hash_match_no_drift(self):
        baseline = BaselineRecord(
            baseline_id="b1",
            trace_id="t1",
            metric_type="outcome_hash",
            expected_value=sha256_value("hello"),
            threshold=0.05,
            ttl_days=30,
            created_at="2026-04-14T00:00:00Z",
            created_by="test",
        )
        report = compare_against_baseline(
            trace_id="t1",
            metric_type="outcome_hash",
            actual_value="hello",
            baseline=baseline,
        )
        assert report.drift_detected is False
        assert len(report.drift_events) == 0

    def test_hash_mismatch_drift_detected(self):
        baseline = BaselineRecord(
            baseline_id="b1",
            trace_id="t1",
            metric_type="outcome_hash",
            expected_value=sha256_value("hello"),
            threshold=0.05,
            ttl_days=30,
            created_at="2026-04-14T00:00:00Z",
            created_by="test",
        )
        report = compare_against_baseline(
            trace_id="t1",
            metric_type="outcome_hash",
            actual_value="goodbye",
            baseline=baseline,
        )
        assert report.drift_detected is True
        assert len(report.drift_events) == 1
        assert report.drift_events[0].condition == DriftCondition.DRIFT_CONDITION

    def test_numeric_within_threshold(self):
        baseline = BaselineRecord(
            baseline_id="b1",
            trace_id="t1",
            metric_type="latency_ms",
            expected_value="100",
            threshold=0.1,  # 10%
            ttl_days=30,
            created_at="2026-04-14T00:00:00Z",
            created_by="test",
        )
        report = compare_against_baseline(
            trace_id="t1",
            metric_type="latency_ms",
            actual_value=105,  # 5% increase
            baseline=baseline,
        )
        assert report.drift_detected is False

    def test_numeric_exceeds_threshold(self):
        baseline = BaselineRecord(
            baseline_id="b1",
            trace_id="t1",
            metric_type="latency_ms",
            expected_value="100",
            threshold=0.1,  # 10%
            ttl_days=30,
            created_at="2026-04-14T00:00:00Z",
            created_by="test",
        )
        report = compare_against_baseline(
            trace_id="t1",
            metric_type="latency_ms",
            actual_value=120,  # 20% increase
            baseline=baseline,
        )
        assert report.drift_detected is True
        assert report.drift_events[0].condition == DriftCondition.DRIFT_THRESHOLD
        assert report.drift_events[0].drift_magnitude == 0.2


# ---------------------------------------------------------------------------
# run_drift_scan tests
# ---------------------------------------------------------------------------

class TestRunDriftScan:
    def test_scan_with_no_baseline(self):
        report = run_drift_scan(
            trace_id="new_trace",
            metric_type="outcome_hash",
            actual_value="test",
        )
        assert report.drift_detected is True
        assert report.drift_events[0].condition == DriftCondition.BASELINE_GAP


# ---------------------------------------------------------------------------
# detect_stale_baselines tests
# ---------------------------------------------------------------------------

class TestDetectStaleBaselines:
    def test_stale_baseline_detected(self):
        # Create a baseline that's already expired (created 60 days ago, 30 day TTL)
        created_ago = datetime.now(timezone.utc) - timedelta(days=60)

        record = create_baseline(
            trace_id="stale_test",
            metric_type="test",
            expected_value="value",
            ttl_days=30,
            created_by="test",
        )
        # Manually backdate the record for testing
        # (In real usage, time naturally passes)
        events = detect_stale_baselines(now=datetime.now(timezone.utc) + timedelta(days=60))

        # Should detect the stale baseline
        stale_events = [e for e in events if e.baseline_id == record.baseline_id]
        assert len(stale_events) == 1
        assert stale_events[0].condition == DriftCondition.STALE_BASELINE
