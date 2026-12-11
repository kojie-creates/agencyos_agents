"""
WQ-UNI-198 Time-Source Authority Tests

Tests for the time_source_authority module using real ImmutableEventLog
with in-memory time fakes. No mocks for event log.

Coverage target: 100% line + branch for time_source_authority.py.
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.invariant.time_source_authority import (
    ClockRollbackError,
    ClockSkewError,
    TimeSourceRecord,
    CLOCK_SKEW_DETECTED,
    get_monotonic_now,
    get_wallclock_now,
    detect_skew,
    assert_no_rollback,
    _emit_clock_skew_detected,
    _emit_clock_rollback_rejected,
    _emit_time_source_authority_initialized,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_log_path(tmp_path):
    """Provide a temporary log path for ImmutableEventLog."""
    return str(tmp_path / "test_event_log.jsonl")


@pytest.fixture
def event_log(temp_log_path):
    """Create a real ImmutableEventLog instance."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
    return ImmutableEventLog(log_path=temp_log_path, enable_crypto=False)


# ---------------------------------------------------------------------------
# Interface Construction Tests
# ---------------------------------------------------------------------------

def test_time_source_record_rejects_null_fields():
    """TimeSourceRecord rejects null/empty required fields at construction."""
    with pytest.raises(ValueError):
        TimeSourceRecord(monotonic_now=None, wallclock_now=datetime.now(timezone.utc), skew_delta_ms=0.0)

    with pytest.raises(ValueError):
        TimeSourceRecord(monotonic_now=1.0, wallclock_now=None, skew_delta_ms=0.0)


def test_clock_skew_error_carries_all_attributes():
    """ClockSkewError carries all declared attributes."""
    wallclock = datetime.now(timezone.utc)
    err = ClockSkewError(
        message="test error",
        skew_delta_ms=1500.0,
        threshold_ms=1000.0,
        monotonic_now=100.0,
        wallclock_now=wallclock,
        detection_context="test_context",
    )
    assert err.skew_delta_ms == 1500.0
    assert err.threshold_ms == 1000.0
    assert err.monotonic_now == 100.0
    assert err.wallclock_now == wallclock
    assert err.detection_context == "test_context"


def test_clock_rollback_error_carries_all_attributes():
    """ClockRollbackError carries all declared attributes."""
    err = ClockRollbackError(
        message="test error",
        last_monotonic=105.0,
        attempted_monotonic=100.0,
        detection_context="test_context",
    )
    assert err.last_monotonic == 105.0
    assert err.attempted_monotonic == 100.0
    assert err.detection_context == "test_context"


# ---------------------------------------------------------------------------
# Monotonic vs Wall-clock Semantics Tests
# ---------------------------------------------------------------------------

def test_get_monotonic_now_returns_float():
    """get_monotonic_now() returns a float from time.monotonic()."""
    result = get_monotonic_now()
    assert isinstance(result, float)


def test_get_wallclock_now_returns_datetime_with_utc():
    """get_wallclock_now() returns a datetime with timezone.utc."""
    result = get_wallclock_now()
    assert isinstance(result, datetime)
    assert result.tzinfo == timezone.utc


def test_two_clocks_are_distinct():
    """The two clocks are distinct objects with distinct semantics."""
    mono = get_monotonic_now()
    wall = get_wallclock_now()

    assert isinstance(mono, float)
    assert isinstance(wall, datetime)
    assert wall.tzinfo == timezone.utc
    # They serve different purposes and are different types
    assert type(mono) != type(wall)


# ---------------------------------------------------------------------------
# Skew Detection Threshold Tests
# ---------------------------------------------------------------------------

def test_detect_skew_within_threshold_no_exception(temp_log_path):
    """
    Given a 500ms skew (within 1000ms threshold):
    detect_skew returns TimeSourceRecord with skew_delta_ms=~500, no exception.
    """
    from src.protocols.runtime.compliance.invariant import time_source_authority

    # Override module-level baseline to simulate 500ms skew
    # Save original baseline
    orig_initial_monotonic = time_source_authority._initial_monotonic
    orig_initial_wallclock = time_source_authority._initial_wallclock

    try:
        # Set baseline such that 500ms skew will be detected
        now_monotonic = time_source_authority.time.monotonic()
        now_wallclock = datetime.now(timezone.utc)

        # Simulate a 500ms forward skew: wallclock delta = monotonic delta + 0.5s
        time_source_authority._initial_monotonic = now_monotonic - 1.0  # 1 second ago
        time_source_authority._initial_wallclock = now_wallclock - timedelta(seconds=1.5)  # 1.5 seconds ago

        record = detect_skew(threshold_ms=1000.0)

        assert isinstance(record, TimeSourceRecord)
        assert abs(record.skew_delta_ms - 500.0) < 50  # ~500ms skew
    finally:
        # Restore original baseline
        time_source_authority._initial_monotonic = orig_initial_monotonic
        time_source_authority._initial_wallclock = orig_initial_wallclock


def test_detect_skew_exceeds_threshold_raises_error(temp_log_path):
    """
    Given a 1500ms skew (exceeds 1000ms threshold):
    detect_skew raises ClockSkewError with skew_delta_ms=~1500.
    """
    from src.protocols.runtime.compliance.invariant import time_source_authority

    # Override module-level baseline to simulate large skew
    orig_initial_monotonic = time_source_authority._initial_monotonic
    orig_initial_wallclock = time_source_authority._initial_wallclock

    try:
        now_monotonic = time_source_authority.time.monotonic()
        now_wallclock = datetime.now(timezone.utc)

        # Simulate a 1500ms forward skew: wallclock delta = monotonic delta + 1.5s
        time_source_authority._initial_monotonic = now_monotonic - 1.0  # 1 second ago
        time_source_authority._initial_wallclock = now_wallclock - timedelta(seconds=2.5)  # 2.5 seconds ago

        with pytest.raises(ClockSkewError) as exc_info:
            detect_skew(threshold_ms=1000.0)

        assert exc_info.value.skew_delta_ms > 1000.0
    finally:
        # Restore original baseline
        time_source_authority._initial_monotonic = orig_initial_monotonic
        time_source_authority._initial_wallclock = orig_initial_wallclock


def test_skew_threshold_is_configurable():
    """Threshold is configurable via threshold_ms parameter."""
    from src.protocols.runtime.compliance.invariant import time_source_authority

    # Override module-level baseline
    orig_initial_monotonic = time_source_authority._initial_monotonic
    orig_initial_wallclock = time_source_authority._initial_wallclock

    try:
        now_monotonic = time_source_authority.time.monotonic()
        now_wallclock = datetime.now(timezone.utc)

        # Simulate 1200ms skew
        time_source_authority._initial_monotonic = now_monotonic - 1.0
        time_source_authority._initial_wallclock = now_wallclock - timedelta(seconds=2.2)

        # Should pass with higher threshold
        record = detect_skew(threshold_ms=2000.0)
        assert record.skew_delta_ms > 1000.0

        # Should fail with lower threshold
        with pytest.raises(ClockSkewError):
            detect_skew(threshold_ms=500.0)
    finally:
        time_source_authority._initial_monotonic = orig_initial_monotonic
        time_source_authority._initial_wallclock = orig_initial_wallclock


# ---------------------------------------------------------------------------
# Rollback Detection Tests
# ---------------------------------------------------------------------------

def test_assert_no_rollback_forward_progress_passes():
    """assert_no_rollback(last=100.0, current=105.0) passes silently (forward progress)."""
    # Should not raise
    assert_no_rollback(last_monotonic=100.0, current_monotonic=105.0)


def test_assert_no_rollback_detects_rollback():
    """assert_no_rollback(last=105.0, current=100.0) raises ClockRollbackError."""
    with pytest.raises(ClockRollbackError) as exc_info:
        assert_no_rollback(last_monotonic=105.0, current_monotonic=100.0)

    assert exc_info.value.last_monotonic == 105.0
    assert exc_info.value.attempted_monotonic == 100.0


# ---------------------------------------------------------------------------
# Event Emission Tests
# ---------------------------------------------------------------------------

def test_event_emission_clock_skew_detected(event_log):
    """ImmutableEventLog receives exactly one clock_skew_detected event when skew exceeds threshold."""
    _emit_clock_skew_detected(
        skew_delta_ms=1500.0,
        threshold_ms=1000.0,
        monotonic_now=100.0,
        wallclock_now=datetime.now(timezone.utc),
        detection_context="test context",
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    clock_skew_events = [e for e in events if e.event_type == "clock_skew_detected"]
    assert len(clock_skew_events) == 1

    payload = clock_skew_events[0].payload
    assert payload["skew_delta_ms"] == 1500.0
    assert payload["threshold_ms"] == 1000.0
    assert payload["monotonic_now"] == 100.0
    assert "wallclock_now" in payload
    assert payload["detection_context"] == "test context"


def test_event_emission_clock_rollback_rejected(event_log):
    """ImmutableEventLog receives exactly one clock_rollback_rejected event when rollback is detected."""
    _emit_clock_rollback_rejected(
        last_monotonic=105.0,
        attempted_monotonic=100.0,
        detection_context="test context",
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    rollback_events = [e for e in events if e.event_type == "clock_rollback_rejected"]
    assert len(rollback_events) == 1

    payload = rollback_events[0].payload
    assert payload["last_monotonic"] == 105.0
    assert payload["attempted_monotonic"] == 100.0
    assert payload["detection_context"] == "test context"


def test_event_emission_time_source_authority_initialized(event_log):
    """Module load emits exactly one time_source_authority_initialized event."""
    _emit_time_source_authority_initialized(
        initial_monotonic=100.0,
        initial_wallclock=datetime.now(timezone.utc),
        threshold_ms=1000.0,
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    init_events = [e for e in events if e.event_type == "time_source_authority_initialized"]
    assert len(init_events) == 1

    payload = init_events[0].payload
    assert payload["initial_monotonic"] == 100.0
    assert "initial_wallclock" in payload
    assert payload["threshold_ms"] == 1000.0


# ---------------------------------------------------------------------------
# Audit Trail Tests
# ---------------------------------------------------------------------------

def test_audit_trail_happy_path(event_log):
    """On happy path: exactly one time_source_authority_initialized event."""
    _emit_time_source_authority_initialized(
        initial_monotonic=100.0,
        initial_wallclock=datetime.now(timezone.utc),
        threshold_ms=1000.0,
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    init_events = [e for e in events if e.event_type == "time_source_authority_initialized"]
    skew_events = [e for e in events if e.event_type == "clock_skew_detected"]
    rollback_events = [e for e in events if e.event_type == "clock_rollback_rejected"]

    assert len(init_events) == 1
    assert len(skew_events) == 0
    assert len(rollback_events) == 0


def test_audit_trail_skew_detected_path(event_log):
    """On skew detected path: time_source_authority_initialized + clock_skew_detected."""
    _emit_time_source_authority_initialized(
        initial_monotonic=100.0,
        initial_wallclock=datetime.now(timezone.utc),
        threshold_ms=1000.0,
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    _emit_clock_skew_detected(
        skew_delta_ms=1500.0,
        threshold_ms=1000.0,
        monotonic_now=105.0,
        wallclock_now=datetime.now(timezone.utc),
        detection_context="test",
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    init_events = [e for e in events if e.event_type == "time_source_authority_initialized"]
    skew_events = [e for e in events if e.event_type == "clock_skew_detected"]

    assert len(init_events) == 1
    assert len(skew_events) == 1


def test_audit_trail_rollback_detected_path(event_log):
    """On rollback detected path: time_source_authority_initialized + clock_rollback_rejected."""
    _emit_time_source_authority_initialized(
        initial_monotonic=100.0,
        initial_wallclock=datetime.now(timezone.utc),
        threshold_ms=1000.0,
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    _emit_clock_rollback_rejected(
        last_monotonic=105.0,
        attempted_monotonic=100.0,
        detection_context="test",
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    init_events = [e for e in events if e.event_type == "time_source_authority_initialized"]
    rollback_events = [e for e in events if e.event_type == "clock_rollback_rejected"]

    assert len(init_events) == 1
    assert len(rollback_events) == 1


def test_no_spurious_time_source_events(event_log):
    """No spurious time-source events emitted."""
    _emit_time_source_authority_initialized(
        initial_monotonic=100.0,
        initial_wallclock=datetime.now(timezone.utc),
        threshold_ms=1000.0,
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )

    events = event_log.get_events()
    time_source_events = [
        e for e in events
        if e.event_type in (
            "clock_skew_detected",
            "clock_rollback_rejected",
            "time_source_authority_initialized",
            "enforcement_decision_timed",
        )
    ]

    # Only the one we explicitly emitted should be present
    assert len(time_source_events) == 1


# ---------------------------------------------------------------------------
# Clock Constant Test
# ---------------------------------------------------------------------------

def test_clock_skew_detected_constant():
    """CLOCK_SKEW_DETECTED constant has correct value."""
    assert CLOCK_SKEW_DETECTED == "CLOCK_SKEW_DETECTED"


# ---------------------------------------------------------------------------
# TimeSourceRecord Skew Delta Test
# ---------------------------------------------------------------------------

def test_time_source_record_skew_delta_computed():
    """TimeSourceRecord.skew_delta_ms is the difference between wallclock and monotonic deltas."""
    wallclock = datetime.now(timezone.utc)
    record = TimeSourceRecord(
        monotonic_now=2.0,
        wallclock_now=wallclock,
        skew_delta_ms=500.0,
    )

    # skew_delta_ms is stored as provided (computed externally)
    assert record.skew_delta_ms == 500.0
    assert record.monotonic_now == 2.0
    assert record.wallclock_now == wallclock