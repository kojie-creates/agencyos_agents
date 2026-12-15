"""
OBEXGATE PSSI — Capture Hooks
WQ-UNI-405 Phase 2 — Deliverable 1

Browser-side UI event instrumentation for PSSI signal capture.

Capture surface: browser instrumentation / UI event hooks only.
No cross-origin surveillance, no API middleware for this layer.
Raw signals are pseudo-anonymous — identifier separation required.
Local-only storage — no network transmission of raw signals outside
the governance instance.

HIPAA note: if PHI is in scope, de-identify trace_id binding before signal
capture (Safe Harbor preferred).

Public interface:
  PSICaptureSession   — per-submission capture context
  HesitationTracker  — measures time-to-response before submission
  RevisionTracker    — counts and measures edit density
  ConfidenceCapture — collects explicit user-declared certainty
  assemble_signal_vector() — derives DSISignalVector from captured signals
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Noise Handling — per INTEGRATION.md noise thresholds
# ---------------------------------------------------------------------------

HESITATION_CAP_MS: int = 300_000     # 5 min cap
REVISION_COUNT_CAP: int = 1_000      # 1000 max edits
REVISION_DENSITY_CAP: float = 10.0   # 10 edits/char max
CONFIDENCE_MIN: float = 0.0
CONFIDENCE_MAX: float = 1.0


def _clamp_hesitation(ms: int) -> int:
    return max(0, min(ms, HESITATION_CAP_MS))


def _clamp_revision_count(count: int) -> int:
    return max(0, min(count, REVISION_COUNT_CAP))


def _clamp_revision_density(density: float) -> float:
    return max(0.0, min(density, REVISION_DENSITY_CAP))


def _clamp_confidence(score: float) -> float:
    return max(CONFIDENCE_MIN, min(CONFIDENCE_MAX, score))


# ---------------------------------------------------------------------------
# Hesitation Tracker
# ---------------------------------------------------------------------------

class HesitationTracker:
    """
    Measures time-to-response before submission.

    Tracks elapsed time from session start (or first interaction) to the
    moment the user initiates submission.

    Usage:
        tracker = HesitationTracker()
        tracker.start()          # called when user first interacts with form
        ... user fills form ...
        tracker.stop()           # called when user clicks submit
        latency_ms = tracker.latency_ms
    """

    def __init__(self) -> None:
        self._start_ms: int | None = None
        self._stop_ms: int | None = None

    def start(self, start_ms: int | None = None) -> None:
        """
        Mark the start of the hesitation window.

        Args:
            start_ms: Optional epoch-ms override. Defaults to now.
        """
        self._start_ms = start_ms if start_ms is not None else _now_ms()
        self._stop_ms = None

    def stop(self, stop_ms: int | None = None) -> int:
        """
        Mark the end of the hesitation window and return latency in ms.

        Args:
            stop_ms: Optional epoch-ms override. Defaults to now.

        Returns:
            Hesitation latency in ms, clamped to HESITATION_CAP_MS.
        """
        if self._start_ms is None:
            raise RuntimeError("HesitationTracker.stop() called without start()")
        if self._stop_ms is not None:
            raise RuntimeError("HesitationTracker.stop() called twice")
        self._stop_ms = stop_ms if stop_ms is not None else _now_ms()
        raw = self._stop_ms - self._start_ms
        return _clamp_hesitation(raw)

    @property
    def latency_ms(self) -> int | None:
        """Latency in ms if stopped, else None."""
        if self._stop_ms is None:
            return None
        return _clamp_hesitation(self._stop_ms - self._start_ms)

    @property
    def is_running(self) -> bool:
        """True if start() called but stop() not yet called."""
        return self._start_ms is not None and self._stop_ms is None


# ---------------------------------------------------------------------------
# Revision Tracker
# ---------------------------------------------------------------------------

@dataclass
class RevisionEntry:
    """A single revision event with timestamp and character delta."""
    timestamp_ms: int
    char_delta: int    # net characters added (+n) or removed (-n)


class RevisionTracker:
    """
    Tracks revision behavior — count and density of edits.

    Records each distinct edit operation with a timestamp and character
    delta.  Revision density is computed as edits / characters typed.

    Usage:
        tracker = RevisionTracker()
        tracker.record_edit(char_delta=5)   # called on every keystroke/edit
        ... more edits ...
        count, density = tracker.summary()
    """

    def __init__(self) -> None:
        self._entries: list[RevisionEntry] = []
        self._total_chars: int = 0

    def record_edit(self, char_delta: int, timestamp_ms: int | None = None) -> None:
        """
        Record a single edit operation.

        Args:
            char_delta: Net character change (+ve = chars added, -ve = removed).
            timestamp_ms: Optional epoch-ms. Defaults to now.
        """
        ts = timestamp_ms if timestamp_ms is not None else _now_ms()
        self._entries.append(RevisionEntry(timestamp_ms=ts, char_delta=char_delta))
        self._total_chars += char_delta

    @property
    def revision_count(self) -> int:
        """Number of distinct edit operations recorded."""
        return _clamp_revision_count(len(self._entries))

    @property
    def revision_density(self) -> float:
        """
        Ratio of edits to characters typed (edits/char).

        Returns 0.0 if no characters were typed (avoid division by zero).
        """
        if self._total_chars <= 0:
            return 0.0
        return _clamp_revision_density(len(self._entries) / abs(self._total_chars))

    def summary(self) -> tuple[int, float]:
        """
        Return (revision_count, revision_density).

        Revision density is clamped to [0.0, REVISION_DENSITY_CAP].
        """
        return self.revision_count, self.revision_density


# ---------------------------------------------------------------------------
# Confidence Capture
# ---------------------------------------------------------------------------

class ConfidenceCapture:
    """
    Collects explicit user-declared certainty.

    The user directly inputs their confidence in the decision being made.
    This is NOT derived from behavior — it is a direct self-report.

    Usage:
        capture = ConfidenceCapture()
        capture.set_score(0.75)   # user selected 75% confidence
        score = capture.score     # returns clamped score
    """

    def __init__(self) -> None:
        self._score: float | None = None

    def set_score(self, score: float) -> None:
        """Set the explicit confidence score, clamped to [0.0, 1.0]."""
        self._score = _clamp_confidence(float(score))

    @property
    def score(self) -> float:
        """
        The explicit confidence score, or 0.5 (midpoint) if not set.

        Default 0.5 reflects no explicit confidence declaration.
        """
        return self._score if self._score is not None else 0.5

    @property
    def is_declared(self) -> bool:
        """True if the user explicitly declared a confidence score."""
        return self._score is not None


# ---------------------------------------------------------------------------
# Full Capture Session
# ---------------------------------------------------------------------------

@dataclass
class PSICaptureState:
    """
    Frozen snapshot of a PSSI capture session for audit/replay.

    Fields:
        hesitation_latency_ms:  Clamped hesitation time in ms.
        revision_count:         Number of edit operations.
        revision_density:       Edits per character typed.
        confidence_score:       Explicit user-declared score (0.0–1.0).
        confidence_declared:     Whether the user explicitly set confidence.
        trace_id:              Binding identifier — de-identified if PHI in scope.
    """
    hesitation_latency_ms: int
    revision_count: int
    revision_density: float
    confidence_score: float
    confidence_declared: bool
    trace_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "hesitation_latency_ms": self.hesitation_latency_ms,
            "revision_count": self.revision_count,
            "revision_density": self.revision_density,
            "confidence_score": self.confidence_score,
            "confidence_declared": self.confidence_declared,
            "trace_id": self.trace_id,
        }


class PSICaptureSession:
    """
    Per-submission capture context for PSSI signals.

    Orchestrates HesitationTracker, RevisionTracker, and ConfidenceCapture
    into a single session with a trace_id binding.

    HIPAA note: trace_id must be de-identified (Safe Harbor) if PHI is in scope.

    Usage:
        session = PSICaptureSession(trace_id="session-abc")
        session.start()
        ... user interacts ...
        session.record_edit(char_delta=5)
        ... user sets confidence ...
        session.set_confidence(0.8)
        ... user submits ...
        state = session.stop()
        signal = session.assemble_signal_vector()
    """

    def __init__(
        self,
        trace_id: str,
        start_ms: int | None = None,
    ) -> None:
        self._trace_id = trace_id
        self._hesitation = HesitationTracker()
        self._revision = RevisionTracker()
        self._confidence = ConfidenceCapture()
        self._char_count: int = 0
        if start_ms is not None:
            self._hesitation.start(start_ms)

    @property
    def trace_id(self) -> str:
        """The trace_id binding for this capture session."""
        return self._trace_id

    def start(self, start_ms: int | None = None) -> None:
        """Start the hesitation tracking window."""
        self._hesitation.start(start_ms)

    def record_edit(self, char_delta: int, timestamp_ms: int | None = None) -> None:
        """
        Record a single edit operation and update total character count.

        Args:
            char_delta: Net character change from this edit.
            timestamp_ms: Optional epoch-ms.
        """
        self._char_count += char_delta
        self._revision.record_edit(char_delta=char_delta, timestamp_ms=timestamp_ms)

    def set_confidence(self, score: float) -> None:
        """Set the explicit confidence score."""
        self._confidence.set_score(score)

    def set_char_count(self, total_chars: int) -> None:
        """
        Set the total character count for revision density computation.

        Called when the form submission contains the full text content
        so we can compute density = edits / total_chars.

        Args:
            total_chars: Total characters typed in the form field.
        """
        self._char_count = total_chars

    def stop(self, stop_ms: int | None = None) -> PSICaptureState:
        """
        Stop tracking and return a frozen capture state.

        Args:
            stop_ms: Optional epoch-ms for hesitation stop time.

        Returns:
            PSICaptureState with all captured signals.

        Raises:
            RuntimeError: If stop() was already called.
        """
        latency_ms = self._hesitation.stop(stop_ms)
        revision_count, revision_density = self._revision.summary()

        # Recompute density using total char count if available
        if self._char_count > 0:
            revision_density = _clamp_revision_density(
                revision_count / abs(self._char_count)
            )

        return PSICaptureState(
            hesitation_latency_ms=latency_ms,
            revision_count=revision_count,
            revision_density=revision_density,
            confidence_score=self._confidence.score,
            confidence_declared=self._confidence.is_declared,
            trace_id=self._trace_id,
        )

    def assemble_signal_vector(self) -> dict[str, Any]:
        """
        Assemble a raw signal dict compatible with DSISignalVector.from_dict().

        Returns:
            Dict with the four raw signal fields:
              hesitation_latency_ms, revision_count, revision_density, confidence_score
        """
        state = self.stop()
        return {
            "hesitation_latency_ms": state.hesitation_latency_ms,
            "revision_count": state.revision_count,
            "revision_density": state.revision_density,
            "confidence_score": state.confidence_score,
        }


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def _now_ms() -> int:
    """Return current epoch milliseconds."""
    import time
    return int(time.time() * 1000)