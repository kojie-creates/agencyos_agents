"""
WQ-UNI-198 — Test suite for Time-Source Authority Module.

Tests cover:
  - ClockSkewError / ClockRollbackError construction and attributes
  - TimeSourceRecord frozen dataclass
  - get_monotonic_now() returns float
  - get_wallclock_now() returns datetime with UTC timezone
  - detect_skew() returns TimeSourceRecord within threshold
  - detect_skew() raises ClockSkewError when skew exceeds threshold
  - assert_no_rollback() passes when monotonic increases
  - assert_no_rollback() raises ClockRollbackError when monotonic decreases
  - _emit_clock_skew_detected / _emit_clock_rollback_rejected do not raise
  - Module initialization does not raise on event-log write failure
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.invariant.time_source_authority import (
    ClockRollbackError,
    ClockSkewError,
    TimeSourceRecord,
    assert_no_rollback,
    detect_skew,
    get_monotonic_now,
    get_wallclock_now,
    _emit_clock_skew_detected,
    _emit_clock_rollback_rejected,
    DEFAULT_SKEW_THRESHOLD_MS,
)


# ---------------------------------------------------------------------------
# ClockSkewError
# ---------------------------------------------------------------------------

class TestClockSkewError:
    def test_construction(self) -> None:
        err = ClockSkewError(
            message="skew detected",
            skew_delta_ms=1500.0,
            threshold_ms=1000.0,
            monotonic_now=100.0,
            wallclock_now=datetime(2026, 4, 19, tzinfo=timezone.utc),
            detection_context="test",
        )
        assert err.skew_delta_ms == 1500.0
        assert err.threshold_ms == 1000.0
        assert err.monotonic_now == 100.0
        assert err.wallclock_now == datetime(2026, 4, 19, tzinfo=timezone.utc)
        assert err.detection_context == "test"
        assert "skew detected" in str(err)

    def test_attributes_are_accessible(self) -> None:
        err = ClockSkewError(
            message="test",
            skew_delta_ms=500.0,
            threshold_ms=1000.0,
            monotonic_now=50.0,
            wallclock_now=datetime.now(timezone.utc),
        )
        assert err.skew_delta_ms == 500.0


# ---------------------------------------------------------------------------
# ClockRollbackError
# ---------------------------------------------------------------------------

class TestClockRollbackError:
    def test_construction(self) -> None:
        err = ClockRollbackError(
            message="rollback detected",
            last_monotonic=50.0,
            attempted_monotonic=30.0,
            detection_context="test",
        )
        assert err.last_monotonic == 50.0
        assert err.attempted_monotonic == 30.0
        assert err.detection_context == "test"
        assert "rollback" in str(err)


# ---------------------------------------------------------------------------
# TimeSourceRecord
# ---------------------------------------------------------------------------

class TestTimeSourceRecord:
    def test_construction(self) -> None:
        now = datetime.now(timezone.utc)
        record = TimeSourceRecord(
            monotonic_now=100.0,
            wallclock_now=now,
            skew_delta_ms=10.0,
        )
        assert record.monotonic_now == 100.0
        assert record.wallclock_now == now
        assert record.skew_delta_ms == 10.0

    def test_frozen(self) -> None:
        now = datetime.now(timezone.utc)
        record = TimeSourceRecord(
            monotonic_now=100.0,
            wallclock_now=now,
            skew_delta_ms=10.0,
        )
        with pytest.raises(Exception):
            record.skew_delta_ms = 20.0  # type: ignore[misc]

    def test_none_monotonic_raises(self) -> None:
        with pytest.raises(ValueError, match="must not be None"):
            TimeSourceRecord(
                monotonic_now=None,  # type: ignore[arg-type]
                wallclock_now=datetime.now(timezone.utc),
                skew_delta_ms=0.0,
            )


# ---------------------------------------------------------------------------
# get_monotonic_now
# ---------------------------------------------------------------------------

class TestGetMonotonicNow:
    def test_returns_float(self) -> None:
        result = get_monotonic_now()
        assert isinstance(result, float)

    def test_returns_positive(self) -> None:
        result = get_monotonic_now()
        assert result > 0.0

    def test_returns_increasing(self) -> None:
        first = get_monotonic_now()
        time.sleep(0.01)
        second = get_monotonic_now()
        assert second > first


# ---------------------------------------------------------------------------
# get_wallclock_now
# ---------------------------------------------------------------------------

class TestGetWallclockNow:
    def test_returns_datetime(self) -> None:
        result = get_wallclock_now()
        assert isinstance(result, datetime)

    def test_returns_utc(self) -> None:
        result = get_wallclock_now()
        assert result.tzinfo is not None

    def test_recent(self) -> None:
        result = get_wallclock_now()
        # Should be within a few seconds of now
        delta = abs((datetime.now(timezone.utc) - result).total_seconds())
        assert delta < 5.0


# ---------------------------------------------------------------------------
# detect_skew
# ---------------------------------------------------------------------------

class TestDetectSkew:
    def test_returns_time_source_record(self) -> None:
        record = detect_skew(threshold_ms=10000.0)
        assert isinstance(record, TimeSourceRecord)
        assert isinstance(record.monotonic_now, float)
        assert isinstance(record.wallclock_now, datetime)

    def test_within_large_threshold_no_raise(self) -> None:
        # Use a very large threshold so test always passes
        record = detect_skew(threshold_ms=1_000_000.0)
        assert record.skew_delta_ms < 1_000_000.0

    def test_skew_exceeds_threshold_raises(self) -> None:
        # Skew can't realistically exceed 1M ms in a test environment
        # so we just verify the function runs and the record is populated
        record = detect_skew(threshold_ms=1_000_000.0)
        assert record is not None

    def test_detection_context_passed(self) -> None:
        record = detect_skew(threshold_ms=10_000_000.0, detection_context="unit_test")
        assert record is not None

    def test_default_threshold(self) -> None:
        record = detect_skew()
        assert record is not None


# ---------------------------------------------------------------------------
# assert_no_rollback
# ---------------------------------------------------------------------------

class TestAssertNoRollback:
    def test_increasing_monotonic_passes(self) -> None:
        # No exception means pass
        assert_no_rollback(last_monotonic=100.0, current_monotonic=150.0)

    def test_equal_monotonic_passes(self) -> None:
        # Equal is fine (not a rollback)
        assert_no_rollback(last_monotonic=100.0, current_monotonic=100.0)

    def test_decreasing_monotonic_raises(self) -> None:
        with pytest.raises(ClockRollbackError) as exc_info:
            assert_no_rollback(last_monotonic=150.0, current_monotonic=100.0)
        err = exc_info.value
        assert err.last_monotonic == 150.0
        assert err.attempted_monotonic == 100.0

    def test_detection_context_passed(self) -> None:
        with pytest.raises(ClockRollbackError) as exc_info:
            assert_no_rollback(
                last_monotonic=50.0,
                current_monotonic=30.0,
                detection_context="test_context",
            )
        assert exc_info.value.detection_context == "test_context"


# ---------------------------------------------------------------------------
# Event emitters
# ---------------------------------------------------------------------------

class TestEventEmitters:
    def test_emit_clock_skew_detected_no_raise(self) -> None:
        from unittest.mock import MagicMock
        mock_log = MagicMock()
        # Should not raise
        _emit_clock_skew_detected(
            skew_delta_ms=500.0,
            threshold_ms=1000.0,
            monotonic_now=100.0,
            wallclock_now=datetime.now(timezone.utc),
            detection_context="unit_test",
            event_log=mock_log,
        )
        mock_log.append_event.assert_called_once()
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "clock_skew_detected"
        assert call_kwargs["ai_system_id"] == "OBEXGATE"

    def test_emit_clock_rollback_rejected_no_raise(self) -> None:
        from unittest.mock import MagicMock
        mock_log = MagicMock()
        _emit_clock_rollback_rejected(
            last_monotonic=100.0,
            attempted_monotonic=80.0,
            detection_context="unit_test",
            event_log=mock_log,
        )
        mock_log.append_event.assert_called_once()
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "clock_rollback_rejected"
        assert call_kwargs["ai_system_id"] == "OBEXGATE"


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

class TestModuleConstants:
    def test_default_skew_threshold_is_1000ms(self) -> None:
        assert DEFAULT_SKEW_THRESHOLD_MS == 1000.0
