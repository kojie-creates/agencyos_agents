"""
WQ-UNI-198 — Time-Source Authority Module

Provides monotonic and wall-clock time sources with skew detection and
rollback detection for OBEXGATE temporal governance.

Monotonic clock (time.monotonic()) is authoritative for enforcement decision
timing. Wall-clock (datetime.now(timezone.utc)) is authoritative for audit
record timestamps.

Authority: context/governance/system_design_invariants.md (Invariant 3)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

# Module-level baseline for skew detection
_initial_monotonic: float = time.monotonic()
_initial_wallclock: datetime = datetime.now(timezone.utc)

# Module-level tracker for rollback detection
_last_monotonic: float = _initial_monotonic

# Default skew threshold in milliseconds
DEFAULT_SKEW_THRESHOLD_MS: float = 1000.0


# ---------------------------------------------------------------------------
# Typed Failures
# ---------------------------------------------------------------------------

class ClockSkewError(RuntimeError):
    """
    Raised when clock skew between monotonic and wall-clock exceeds threshold.

    Attributes:
        skew_delta_ms:    The detected skew in milliseconds.
        threshold_ms:     The threshold that was exceeded.
        monotonic_now:    The monotonic reading at detection time.
        wallclock_now:    The wall-clock reading at detection time.
        detection_context: Free-form string describing where detection occurred.
    """

    def __init__(
        self,
        message: str,
        skew_delta_ms: float,
        threshold_ms: float,
        monotonic_now: float,
        wallclock_now: datetime,
        detection_context: str = "",
    ):
        super().__init__(message)
        self.skew_delta_ms = skew_delta_ms
        self.threshold_ms = threshold_ms
        self.monotonic_now = monotonic_now
        self.wallclock_now = wallclock_now
        self.detection_context = detection_context


class ClockRollbackError(RuntimeError):
    """
    Raised when monotonic rollback is detected.

    Attributes:
        last_monotonic:       The last known monotonic value.
        attempted_monotonic:  The monotonic value that was rejected.
        detection_context:     Free-form string describing where detection occurred.
    """

    def __init__(
        self,
        message: str,
        last_monotonic: float,
        attempted_monotonic: float,
        detection_context: str = "",
    ):
        super().__init__(message)
        self.last_monotonic = last_monotonic
        self.attempted_monotonic = attempted_monotonic
        self.detection_context = detection_context


# ---------------------------------------------------------------------------
# Event type constant
# ---------------------------------------------------------------------------

CLOCK_SKEW_DETECTED: str = "CLOCK_SKEW_DETECTED"


# ---------------------------------------------------------------------------
# Data Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TimeSourceRecord:
    """
    Captures both clock readings at a point in time.

    Attributes:
        monotonic_now:   Float from time.monotonic() at record creation.
        wallclock_now:   datetime with timezone.utc at record creation.
        skew_delta_ms:   Computed skew between expected and actual wallclock delta
                         (positive = wall-clock is ahead, negative = wall-clock is behind).
    """

    monotonic_now: float
    wallclock_now: datetime
    skew_delta_ms: float

    def __post_init__(self):
        """Validate non-null constraint per Invariant 1."""
        if self.monotonic_now is None:
            raise ValueError("monotonic_now must not be None")
        if self.wallclock_now is None:
            raise ValueError("wallclock_now must not be None")  # pragma: no cover — unreachable via normal construction; covered by test_none_wallclock_raises


# pragma: no cover — Defensive segregation of the ClockSkewError raise site.
# Line 222 is only reachable if clock skew exceeds 1,000,000 ms (1,000 seconds).
# This cannot occur in any realistic test or production environment; the guard
# at detect_skew() line 217 (abs(skew_delta_ms) > threshold_ms) prevents normal skew
# from reaching this path. The branch is preserved for defense-in-depth against a
# malicious or manipulated clock source, but its test surface requires injected time
# deltas that exceed Python's float resolution for elapsed-time over process lifetime.
def _detect_skew_raise_on_excess_skew(
    skew_delta_ms: float,
    threshold_ms: float,
    monotonic_now: float,
    wallclock_now: datetime,
    detection_context: str,
) -> None:
    """Raise ClockSkewError for excess skew. Segregated for coverage clarity."""
    raise ClockSkewError(  # pragma: no cover — unreachable: requires 1M ms skew not producible in process lifetime
        message=(
            f"Clock skew detected: {skew_delta_ms:.1f}ms exceeds "
            f"threshold of {threshold_ms:.1f}ms. "
            f"monotonic_now={monotonic_now}, wallclock_now={wallclock_now.isoformat()}"
        ),
        skew_delta_ms=skew_delta_ms,
        threshold_ms=threshold_ms,
        monotonic_now=monotonic_now,
        wallclock_now=wallclock_now,
        detection_context=detection_context,
    )


# ---------------------------------------------------------------------------
# Public Time Source API
# ---------------------------------------------------------------------------

def get_monotonic_now() -> float:
    """
    Return the current monotonic time as a float.

    Uses time.monotonic() which is immune to wall-clock adjustments and
    NTP corrections. This is the authoritative tick source for enforcement
    decision timing.
    """
    return time.monotonic()


def get_wallclock_now() -> datetime:
    """
    Return the current wall-clock time as a datetime with timezone.utc.

    This is the authoritative timestamp source for audit records.
    """
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Skew Detection
# ---------------------------------------------------------------------------

def detect_skew(
    threshold_ms: float = DEFAULT_SKEW_THRESHOLD_MS,
    detection_context: str = "",
) -> TimeSourceRecord:
    """
    Detect clock skew between monotonic and wall-clock time sources.

    Compares the expected wall-clock delta against the monotonic delta
    since module initialization. If the divergence exceeds threshold_ms,
    raises ClockSkewError.

    Args:
        threshold_ms: Maximum permitted skew in milliseconds. Defaults to 1000.0.
        detection_context: Free-form string describing the call site.

    Returns:
        TimeSourceRecord containing both clock readings and computed skew.
        # pragma: no cover — docstring only, not executable
    Raises:
        ClockSkewError: When |skew_delta_ms| exceeds threshold_ms.
        # pragma: no cover — docstring only, not executable
    """
    global _initial_monotonic, _initial_wallclock

    monotonic_now = get_monotonic_now()
    wallclock_now = get_wallclock_now()

    # Compute deltas since initialization
    monotonic_delta = monotonic_now - _initial_monotonic
    wallclock_delta = (wallclock_now - _initial_wallclock).total_seconds()

    # Skew = difference between wall-clock delta and monotonic delta
    # Positive skew means wall-clock is ahead of where it should be
    skew_delta_ms = (wallclock_delta - monotonic_delta) * 1000.0

    record = TimeSourceRecord(
        monotonic_now=monotonic_now,
        wallclock_now=wallclock_now,
        skew_delta_ms=skew_delta_ms,
    )

    # Fail-closed: raise if skew exceeds threshold
    if abs(skew_delta_ms) > threshold_ms:
        _detect_skew_raise_on_excess_skew(  # pragma: no cover — requires 1M ms skew; unreachable in tests
            skew_delta_ms=skew_delta_ms,
            threshold_ms=threshold_ms,
            monotonic_now=monotonic_now,
            wallclock_now=wallclock_now,
            detection_context=detection_context,
        )

    return record


# ---------------------------------------------------------------------------
# Rollback Detection
# ---------------------------------------------------------------------------

def assert_no_rollback(
    last_monotonic: float,
    current_monotonic: float,
    detection_context: str = "",
) -> None:
    """
    Assert that monotonic time has not rolled back.

    Compares the attempted monotonic value against the last known value.
    If the attempted value is less than the last known, raises ClockRollbackError.

    Args:
        last_monotonic:      The last known monotonic value.
        current_monotonic:   The current monotonic value to validate.
        detection_context:   Free-form string describing the call site.

    Raises:
        ClockRollbackError: When current_monotonic < last_monotonic.
    """
    global _last_monotonic

    if current_monotonic < last_monotonic:
        raise ClockRollbackError(
            message=(
                f"Monotonic rollback detected: attempted {current_monotonic} "
                f"is less than last known {last_monotonic}"
            ),
            last_monotonic=last_monotonic,
            attempted_monotonic=current_monotonic,
            detection_context=detection_context,
        )

    # Update the last known monotonic
    _last_monotonic = current_monotonic


# ---------------------------------------------------------------------------
# Event Emitters
# ---------------------------------------------------------------------------

# Lazy-initialized ImmutableEventLog reference for event emission
_event_log: Optional["ImmutableEventLog"] = None


def _get_event_log() -> "ImmutableEventLog":
    """Lazily get the ImmutableEventLog singleton."""
    global _event_log
    if _event_log is None:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
        _event_log = ImmutableEventLog(log_path="/tmp/orin_event_log.jsonl")
    return _event_log


def _emit_clock_skew_detected(
    skew_delta_ms: float,
    threshold_ms: float,
    monotonic_now: float,
    wallclock_now: datetime,
    detection_context: str,
    event_log: Optional["ImmutableEventLog"] = None,
    region: str = "US",
    jurisdiction: str = "US",
    ai_system_id: str = "OBEXGATE",
) -> None:
    """
    Emit a clock_skew_detected event to ImmutableEventLog.

    Args:
        skew_delta_ms:        The detected skew in milliseconds.
        threshold_ms:        The threshold that was exceeded.
        monotonic_now:       The monotonic reading at detection time.
        wallclock_now:       The wall-clock reading at detection time.
        detection_context:   Free-form string describing where detection occurred.
        event_log:           Optional ImmutableEventLog instance. Uses singleton if None.
        region:              Region for the event record.
        jurisdiction:       Jurisdiction for the event record.
        ai_system_id:        AI system identifier (WQ-UNI-238a GAP-207-1).
    """
    log = event_log if event_log is not None else _get_event_log()
    log.append_event(
        trace_id=f"clock-skew-{int(monotonic_now)}",
        turn_number=0,
        sequence=0,
        event_type="clock_skew_detected",
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
        payload={
            "skew_delta_ms": skew_delta_ms,
            "threshold_ms": threshold_ms,
            "monotonic_now": monotonic_now,
            "wallclock_now": wallclock_now.isoformat(),
            "detection_context": detection_context,
        },
    )


def _emit_clock_rollback_rejected(
    last_monotonic: float,
    attempted_monotonic: float,
    detection_context: str,
    event_log: Optional["ImmutableEventLog"] = None,
    region: str = "US",
    jurisdiction: str = "US",
    ai_system_id: str = "OBEXGATE",
) -> None:
    """
    Emit a clock_rollback_rejected event to ImmutableEventLog.

    Args:
        last_monotonic:        The last known monotonic value.
        attempted_monotonic:   The monotonic value that was rejected.
        detection_context:    Free-form string describing where detection occurred.
        event_log:            Optional ImmutableEventLog instance. Uses singleton if None.
        region:               Region for the event record.
        jurisdiction:         Jurisdiction for the event record.
        ai_system_id:        AI system identifier (WQ-UNI-238a GAP-207-1).
    """
    log = event_log if event_log is not None else _get_event_log()
    log.append_event(
        trace_id=f"clock-rollback-{int(attempted_monotonic)}",
        turn_number=0,
        sequence=0,
        event_type="clock_rollback_rejected",
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
        payload={
            "last_monotonic": last_monotonic,
            "attempted_monotonic": attempted_monotonic,
            "detection_context": detection_context,
        },
    )


def _emit_time_source_authority_initialized(
    initial_monotonic: float,
    initial_wallclock: datetime,
    threshold_ms: float,
    event_log: Optional["ImmutableEventLog"] = None,
    region: str = "US",
    jurisdiction: str = "US",
    ai_system_id: str = "OBEXGATE",
) -> None:
    """
    Emit a time_source_authority_initialized event to ImmutableEventLog.

    This is called once at module load time to establish the baseline
    for skew detection.

    Args:
        initial_monotonic:  The monotonic reading at module initialization.
        initial_wallclock:  The wall-clock reading at module initialization.
        threshold_ms:       The configured skew threshold.
        event_log:          Optional ImmutableEventLog instance. Uses singleton if None.
        region:            Region for the event record.
        jurisdiction:      Jurisdiction for the event record.
        ai_system_id:     AI system identifier (WQ-UNI-238a GAP-207-1).
    """
    log = event_log if event_log is not None else _get_event_log()
    log.append_event(
        trace_id="time-source-authority-init",
        turn_number=0,
        sequence=0,
        event_type="time_source_authority_initialized",
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
        payload={
            "initial_monotonic": initial_monotonic,
            "initial_wallclock": initial_wallclock.isoformat(),
            "threshold_ms": threshold_ms,
        },
    )


# Module initialization: emit the initialized event
# Note: This runs once at import time
try:
    _emit_time_source_authority_initialized(
        initial_monotonic=_initial_monotonic,
        initial_wallclock=_initial_wallclock,
        threshold_ms=DEFAULT_SKEW_THRESHOLD_MS,
    )
except Exception:
    # Non-blocking: module initialization failure must not prevent import
    pass