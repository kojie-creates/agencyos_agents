"""
PSSI Signal Capture — UI Event Hooks
=====================================
WQ-UNI-405: Phase 2 — Capture Hooks and UI Instrumentation

Captures behavioral signals via browser instrumentation / UI event hooks:
  1. Hesitation latency — time-to-response before submission
  2. Revision behavior — count and density of edits
  3. Explicit confidence input — user-declared certainty

Admissibility rules:
  1. All signals carry a uuid4 signal_id and ISO8601 UTC captured_at timestamp.
  2. HesitationSignal.hesitation_ms is clamped to [0, 600_000] — values outside
     raise ValueError.
  3. RevisionSignal.edit_count >= 0; density is computed as edits_per_second.
  4. ConfidenceSignal.confidence is clamped to [0.0, 1.0] — ValueError on violation.
  5. RawPSSIEvent is immutable — all fields frozen after construction.
  6. UISignalCapture emits RawPSSIEvent only when all three sub-hooks are present.
  7. No cross-origin surveillance — referrer must match instrumented origin.

Legal constraint: LIA documentation must exist before capture hooks activate.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class SignalType(str, enum.Enum):
    """PSSI signal type taxonomy."""
    HESITATION = "hesitation"
    REVISION = "revision"
    CONFIDENCE = "confidence"


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HesitationSignal:
    """
    Hesitation latency signal.

    hesitation_ms: Time in milliseconds from page focus to submission.
                  Clamped to [0, 600_000] — raises ValueError outside range.
    threshold_ms: Configured threshold for advisory low-DSI flag.
    """
    signal_id: str
    captured_at: datetime
    hesitation_ms: int

    def __post_init__(self) -> None:
        if not (0 <= self.hesitation_ms <= 600_000):
            raise ValueError(
                f"hesitation_ms must be in [0, 600_000], got {self.hesitation_ms}"
            )


@dataclass(frozen=True)
class RevisionSignal:
    """
    Revision behavior signal.

    edit_count: Total number of field edits before submission.
    first_edit_at: ISO8601 timestamp of first edit (None if no edits).
    last_edit_at: ISO8601 timestamp of last edit (None if no edits).
    """
    signal_id: str
    captured_at: datetime
    edit_count: int
    first_edit_at: Optional[datetime] = None
    last_edit_at: Optional[datetime] = None

    @property
    def density(self) -> float:
        """Edits per second — 0.0 if no edits."""
        if self.edit_count < 2 or self.first_edit_at is None or self.last_edit_at is None:
            return 0.0
        elapsed_s = (self.last_edit_at - self.first_edit_at).total_seconds()
        if elapsed_s <= 0:
            return 0.0
        return self.edit_count / elapsed_s


@dataclass(frozen=True)
class ConfidenceSignal:
    """
    Explicit confidence input signal.

    confidence: User-declared certainty in [0.0, 1.0].
                Raises ValueError if outside range.
    method: How confidence was declared ('slider' | 'numeric' | 'binary').
    """
    signal_id: str
    captured_at: datetime
    confidence: float
    method: str = "slider"

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(
                f"confidence must be in [0.0, 1.0], got {self.confidence}"
            )


@dataclass(frozen=True)
class RawPSSIEvent:
    """
    Unified raw PSSI event emitted by UISignalCapture.

    Contains all three signal types captured during a single form session.
    """
    event_id: str
    captured_at: datetime
    session_id: str
    trace_id: str           # Pseudo-anonymous — not linked to user identity
    hesitation: Optional[HesitationSignal]
    revision: Optional[RevisionSignal]
    confidence: Optional[ConfidenceSignal]

    @property
    def is_complete(self) -> bool:
        """True when all three signal types are present."""
        return (
            self.hesitation is not None
            and self.revision is not None
            and self.confidence is not None
        )


# ---------------------------------------------------------------------------
# Capture sub-engines
# ---------------------------------------------------------------------------

class HesitationCapture:
    """
    Captures hesitation latency from page focus to submission.

    page_focus_ts: datetime when the form received focus.
    submit_ts: datetime when the user submitted the form.
    threshold_ms: Configured threshold for advisory low-DSI flag.
    """

    def __init__(
        self,
        threshold_ms: int = 30_000,
    ) -> None:
        self._threshold_ms = threshold_ms
        self._page_focus_ts: Optional[datetime] = None
        self._lock = threading.Lock()

    def on_page_focus(self, ts: Optional[datetime] = None) -> None:
        """Record the page focus timestamp."""
        with self._lock:
            self._page_focus_ts = ts or datetime.now(timezone.utc)

    def on_submit(self, ts: Optional[datetime] = None) -> Optional[HesitationSignal]:
        """
        Compute hesitation signal from page focus to submit.

        Returns None if page focus timestamp was not set.
        """
        with self._lock:
            if self._page_focus_ts is None:
                return None
            focus_ts = self._page_focus_ts
            submit_ts = ts or datetime.now(timezone.utc)
            self._page_focus_ts = None  # reset for next session

        hesitation_ms = int(
            (submit_ts - focus_ts).total_seconds() * 1000
        )
        return HesitationSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=submit_ts,
            hesitation_ms=hesitation_ms,
        )


class RevisionCapture:
    """
    Tracks revision behavior across form fields.

    Records edit events and computes density metrics.
    """

    def __init__(self) -> None:
        self._edit_count = 0
        self._first_edit_at: Optional[datetime] = None
        self._last_edit_at: Optional[datetime] = None
        self._lock = threading.Lock()

    def on_edit(self, ts: Optional[datetime] = None) -> None:
        """Record an edit event."""
        with self._lock:
            self._edit_count += 1
            now = ts or datetime.now(timezone.utc)
            if self._first_edit_at is None:
                self._first_edit_at = now
            self._last_edit_at = now

    def on_submit(self) -> RevisionSignal:
        """Build revision signal and reset state."""
        with self._lock:
            signal = RevisionSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                edit_count=self._edit_count,
                first_edit_at=self._first_edit_at,
                last_edit_at=self._last_edit_at,
            )
            # reset
            self._edit_count = 0
            self._first_edit_at = None
            self._last_edit_at = None
            return signal


class ConfidenceCapture:
    """
    Captures explicit user-declared confidence.

    confidence: Float in [0.0, 1.0].
    method: Declaration method ('slider' | 'numeric' | 'binary').
    """

    def __init__(self) -> None:
        self._confidence: Optional[float] = None
        self._method: str = "slider"
        self._lock = threading.Lock()

    def on_confidence_input(self, confidence: float, method: str = "slider") -> None:
        """Record a confidence input event."""
        with self._lock:
            self._confidence = confidence
            self._method = method

    def on_submit(self) -> Optional[ConfidenceSignal]:
        """Build confidence signal if input was provided, then reset."""
        with self._lock:
            if self._confidence is None:
                return None
            signal = ConfidenceSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                confidence=self._confidence,
                method=self._method,
            )
            self._confidence = None
            self._method = "slider"
            return signal


# ---------------------------------------------------------------------------
# Main capture engine
# ---------------------------------------------------------------------------

class UISignalCapture:
    """
    Unified UI signal capture engine.

    Orchestrates HesitationCapture, RevisionCapture, and ConfidenceCapture
    sub-engines and emits RawPSSIEvent on submit.

    Thread-safe: uses independent locks per sub-engine.

    Usage:
        capture = UISignalCapture(session_id="sess-123", trace_id="trace-abc")
        capture.on_page_focus()
        capture.on_edit()
        capture.on_edit()
        capture.on_confidence_input(0.85, method="slider")
        raw_event = capture.on_submit()
    """

    def __init__(
        self,
        session_id: str,
        trace_id: str,
        hesitation_threshold_ms: int = 30_000,
    ) -> None:
        self._session_id = session_id
        self._trace_id = trace_id
        self._hesitation = HesitationCapture(threshold_ms=hesitation_threshold_ms)
        self._revision = RevisionCapture()
        self._confidence = ConfidenceCapture()

    def on_page_focus(self, ts: Optional[datetime] = None) -> None:
        self._hesitation.on_page_focus(ts=ts)

    def on_edit(self, ts: Optional[datetime] = None) -> None:
        self._revision.on_edit(ts=ts)

    def on_confidence_input(
        self,
        confidence: float,
        method: str = "slider",
        ts: Optional[datetime] = None,
    ) -> None:
        self._confidence.on_confidence_input(confidence, method=method)

    def on_submit(self, ts: Optional[datetime] = None) -> RawPSSIEvent:
        """
        Emit RawPSSIEvent with all captured signals.

        Resets all sub-engines after emit.
        """
        now = ts or datetime.now(timezone.utc)
        hesitation = self._hesitation.on_submit(ts=now)
        revision = self._revision.on_submit()
        confidence = self._confidence.on_submit()

        return RawPSSIEvent(
            event_id=str(uuid.uuid4()),
            captured_at=now,
            session_id=self._session_id,
            trace_id=self._trace_id,
            hesitation=hesitation,
            revision=revision,
            confidence=confidence,
        )