"""
WQ-UNI-3542 -- Human Decision Quality & Reliability Monitoring.

Monitors human override decisions across enforcement, exception, and appeal
pathways. Detects rubber-stamping patterns (rapid sequential approvals,
copy-paste rationales) and computes per-control-point reliability scores.

Design:
    - Consumer-agnostic: no enforcement/exception module imports.
    - Privacy-preserving: session_hash + rationale_short_hash only.
    - Aggregate patterns only: no individual labeling.
    - Thread-safe FIFO buffer for observations.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable


# ── Enums ──────────────────────────────────────────────────────────────────


class OverrideType(str, Enum):
    EXCEPTION = "exception"
    APPEAL = "appeal"
    HUMAN_REVIEW = "human_review"


class RubberStampType(str, Enum):
    RAPID_SEQUENTIAL = "rapid_sequential"
    COPY_PASTE_RATIONALE = "copy_paste_rationale"


class DecisionQualityFlag(str, Enum):
    NORMAL = "normal"       # score >= 0.7
    ELEVATED = "elevated"   # score >= 0.4 and < 0.7
    CRITICAL = "critical"   # score < 0.4


# ── Data Types ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class OverrideEvent:
    """Single human override observation -- privacy-preserving by design."""
    event_id: str
    control_point: str
    session_hash: str
    rationale_short_hash: str
    override_type: OverrideType
    timestamp: str  # ISO-8601 UTC


@dataclass(frozen=True)
class ControlPointStats:
    """Aggregate stats per control point."""
    control_point: str
    total_overrides: int
    unique_sessions: int
    unique_rationales: int
    override_rate: float
    window_start: str
    window_end: str


@dataclass(frozen=True)
class RubberStampPattern:
    """Detected rubber-stamping pattern -- no individual labels."""
    pattern_id: str
    pattern_type: RubberStampType
    control_point: str
    session_count: int
    event_count: int
    median_interval_seconds: float
    rationale_collision_rate: float
    detected_at: str
    detail: str


@dataclass(frozen=True)
class DecisionReliabilitySignal:
    """Per-control-point reliability assessment."""
    signal_id: str
    control_point: str
    score: float
    override_rate: float
    rationale_diversity: float
    rubber_stamp_penalty: float
    flag: DecisionQualityFlag
    computed_at: str


@dataclass(frozen=True)
class DecisionQualityReport:
    """Aggregate report across all monitored control points."""
    report_id: str
    generated_at: str
    overall_score: float
    signals: tuple[DecisionReliabilitySignal, ...]
    patterns: tuple[RubberStampPattern, ...]
    flagged_control_points: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "overall_score": self.overall_score,
            "signals": [
                {
                    "signal_id": s.signal_id,
                    "control_point": s.control_point,
                    "score": s.score,
                    "override_rate": s.override_rate,
                    "rationale_diversity": s.rationale_diversity,
                    "rubber_stamp_penalty": s.rubber_stamp_penalty,
                    "flag": s.flag.value,
                    "computed_at": s.computed_at,
                }
                for s in self.signals
            ],
            "patterns": [
                {
                    "pattern_id": p.pattern_id,
                    "pattern_type": p.pattern_type.value,
                    "control_point": p.control_point,
                    "session_count": p.session_count,
                    "event_count": p.event_count,
                    "median_interval_seconds": p.median_interval_seconds,
                    "rationale_collision_rate": p.rationale_collision_rate,
                    "detected_at": p.detected_at,
                    "detail": p.detail,
                }
                for p in self.patterns
            ],
            "flagged_control_points": list(self.flagged_control_points),
        }


# ── Monitor ────────────────────────────────────────────────────────────────


class DecisionQualityMonitor:
    """Monitor human decision quality from override observations.

    Consumer-agnostic: never imports enforcement modules. Thread-safe.
    """

    def __init__(
        self,
        max_events: int = 10_000,
        rapid_threshold_seconds: float = 30.0,
        rationale_collision_threshold: int = 3,
        non_override_counter: Callable[[str, str, str], int] | None = None,
    ):
        self._max_events = max_events
        self._rapid_threshold_seconds = rapid_threshold_seconds
        self._rationale_collision_threshold = rationale_collision_threshold
        self._non_override_counter: Callable[[str, str, str], int] = (
            non_override_counter if non_override_counter is not None
            else lambda cp, ws, we: 0
        )
        self._events: list[OverrideEvent] = []
        self._lock = threading.Lock()

    # ── Mutation ───────────────────────────────────────────────────────

    def record_override(self, event: OverrideEvent) -> None:
        """Ingest a single human override observation.

        Thread-safe. Appends to in-memory store. Evicts oldest if
        max_events exceeded. Never raises.
        """
        try:
            with self._lock:
                self._events.append(event)
                while len(self._events) > self._max_events:
                    self._events.pop(0)
        except Exception:
            pass

    # ── Stats ──────────────────────────────────────────────────────────

    def get_control_point_stats(
        self,
        control_point: str | None = None,
        window_start: str | None = None,
        window_end: str | None = None,
    ) -> tuple[ControlPointStats, ...]:
        """Return aggregate stats per control point.

        If control_point is None, returns stats for all monitored points.
        window_start/window_end filter by OverrideEvent.timestamp.
        Uses non_override_counter callable to compute override_rate.
        """
        events: list[OverrideEvent] = []
        with self._lock:
            events = list(self._events)

        if window_start is not None:
            events = [e for e in events if e.timestamp >= window_start]
        if window_end is not None:
            events = [e for e in events if e.timestamp <= window_end]

        effective_start = window_start or (
            events[0].timestamp if events else datetime.now(timezone.utc).isoformat()
        )
        effective_end = window_end or (
            events[-1].timestamp if events else datetime.now(timezone.utc).isoformat()
        )

        points = (control_point,) if control_point is not None else None
        if points is not None:
            events = [e for e in events if e.control_point in points]

        cp_events: dict[str, list[OverrideEvent]] = {}
        for e in events:
            cp_events.setdefault(e.control_point, []).append(e)

        if control_point is not None and control_point not in cp_events:
            cp_events[control_point] = []

        results: list[ControlPointStats] = []
        for cp, evts in cp_events.items():
            total = len(evts)
            unique_sessions = len({e.session_hash for e in evts})
            unique_rationales = len({e.rationale_short_hash for e in evts})
            non_overrides = self._non_override_counter(cp, effective_start, effective_end)
            denominator = total + non_overrides
            override_rate = total / denominator if denominator > 0 else 0.0
            results.append(ControlPointStats(
                control_point=cp,
                total_overrides=total,
                unique_sessions=unique_sessions,
                unique_rationales=unique_rationales,
                override_rate=override_rate,
                window_start=effective_start,
                window_end=effective_end,
            ))

        if results:
            return tuple(results)

        if control_point is not None:
            return (ControlPointStats(
                control_point=control_point,
                total_overrides=0,
                unique_sessions=0,
                unique_rationales=0,
                override_rate=0.0,
                window_start=effective_start,
                window_end=effective_end,
            ),)

        return ()

    # ── Rubber-Stamp Detection ─────────────────────────────────────────

    def detect_rubber_stamping(
        self,
        control_point: str | None = None,
        window_minutes: int = 60,
    ) -> tuple[RubberStampPattern, ...]:
        """Detect rubber-stamping patterns.

        Two detection modes:
          1. RAPID_SEQUENTIAL: Same session_hash, successive approvals
             < rapid_threshold_seconds.
          2. COPY_PASTE_RATIONALE: Same rationale_short_hash appears
             >= rationale_collision_threshold times within the window.

        If control_point is None, scans all control points.
        """
        events: list[OverrideEvent] = []
        with self._lock:
            events = list(self._events)

        if not events:
            return ()

        now_dt = datetime.now(timezone.utc)
        from datetime import timedelta
        window_start_dt = now_dt - timedelta(minutes=window_minutes)
        cutoff = window_start_dt.isoformat()

        events = [e for e in events if e.timestamp >= cutoff]

        if control_point is not None:
            events = [e for e in events if e.control_point == control_point]

        cp_events: dict[str, list[OverrideEvent]] = {}
        for e in events:
            cp_events.setdefault(e.control_point, []).append(e)

        patterns: list[RubberStampPattern] = []

        for cp, evts in cp_events.items():
            evts_sorted = sorted(evts, key=lambda e: e.timestamp)

            # RAPID_SEQUENTIAL detection: group by session_hash
            session_events: dict[str, list[OverrideEvent]] = {}
            for e in evts_sorted:
                session_events.setdefault(e.session_hash, []).append(e)

            for session_hash, sevts in session_events.items():
                if len(sevts) < 2:
                    continue
                rapid_intervals: list[float] = []
                for i in range(1, len(sevts)):
                    try:
                        t_prev = datetime.fromisoformat(sevts[i - 1].timestamp)
                        t_curr = datetime.fromisoformat(sevts[i].timestamp)
                        interval = (t_curr - t_prev).total_seconds()
                        if interval < self._rapid_threshold_seconds:
                            rapid_intervals.append(interval)
                    except ValueError:
                        continue

                if len(rapid_intervals) >= 1:
                    rapid_intervals.sort()
                    n = len(rapid_intervals)
                    if n % 2 == 1:
                        median = rapid_intervals[n // 2]
                    else:
                        median = (rapid_intervals[n // 2 - 1] + rapid_intervals[n // 2]) / 2.0

                    patterns.append(RubberStampPattern(
                        pattern_id=str(uuid.uuid4()),
                        pattern_type=RubberStampType.RAPID_SEQUENTIAL,
                        control_point=cp,
                        session_count=1,
                        event_count=len(rapid_intervals) + 1,
                        median_interval_seconds=median,
                        rationale_collision_rate=0.0,
                        detected_at=datetime.now(timezone.utc).isoformat(),
                        detail=(
                            f"Rapid sequential approvals detected on {cp}: "
                            f"{len(rapid_intervals) + 1} events with median interval "
                            f"{median:.1f}s (threshold: {self._rapid_threshold_seconds}s)."
                        ),
                    ))

            # COPY_PASTE_RATIONALE detection
            rationale_counts: dict[str, list[OverrideEvent]] = {}
            for e in evts_sorted:
                rationale_counts.setdefault(e.rationale_short_hash, []).append(e)

            for rhash, revts in rationale_counts.items():
                if len(revts) >= self._rationale_collision_threshold:
                    collision_rate = len(revts) / len(evts_sorted) if evts_sorted else 0.0
                    patterns.append(RubberStampPattern(
                        pattern_id=str(uuid.uuid4()),
                        pattern_type=RubberStampType.COPY_PASTE_RATIONALE,
                        control_point=cp,
                        session_count=len({e.session_hash for e in revts}),
                        event_count=len(revts),
                        median_interval_seconds=0.0,
                        rationale_collision_rate=collision_rate,
                        detected_at=datetime.now(timezone.utc).isoformat(),
                        detail=(
                            f"Copy-paste rationale detected on {cp}: "
                            f"{len(revts)} events share the same rationale hash "
                            f"(collision threshold: {self._rationale_collision_threshold})."
                        ),
                    ))

        return tuple(patterns)

    # ── Reliability ────────────────────────────────────────────────────

    def compute_reliability(
        self,
        control_point: str | None = None,
    ) -> DecisionReliabilitySignal | tuple[DecisionReliabilitySignal, ...]:
        """Compute the human decision reliability signal.

        Scoring formula:
            score = 1.0 - override_penalty - rubber_stamp_penalty - diversity_penalty
        Clamped to [0.0, 1.0].

        If control_point is None, returns a tuple of signals for all
        control points.
        """
        stats = self.get_control_point_stats(control_point=control_point)
        patterns = self.detect_rubber_stamping(control_point=control_point)

        has_patterns: dict[str, bool] = {}
        for p in patterns:
            has_patterns[p.control_point] = True

        signals: list[DecisionReliabilitySignal] = []

        for stat in stats:
            override_penalty = min(stat.override_rate * 0.3, 0.3)
            has_rubber = has_patterns.get(stat.control_point, False)
            rubber_stamp_penalty = 0.5 if has_rubber else 0.0

            if stat.total_overrides > 0:
                rationale_diversity = stat.unique_rationales / stat.total_overrides
            else:
                rationale_diversity = 1.0

            diversity_penalty = (1.0 - rationale_diversity) * 0.2

            score = 1.0 - override_penalty - rubber_stamp_penalty - diversity_penalty
            score = max(0.0, min(1.0, score))

            if score >= 0.7:
                flag = DecisionQualityFlag.NORMAL
            elif score >= 0.4:
                flag = DecisionQualityFlag.ELEVATED
            else:
                flag = DecisionQualityFlag.CRITICAL

            signals.append(DecisionReliabilitySignal(
                signal_id=str(uuid.uuid4()),
                control_point=stat.control_point,
                score=score,
                override_rate=stat.override_rate,
                rationale_diversity=rationale_diversity,
                rubber_stamp_penalty=rubber_stamp_penalty,
                flag=flag,
                computed_at=datetime.now(timezone.utc).isoformat(),
            ))

        if control_point is not None:
            return signals[0] if signals else DecisionReliabilitySignal(
                signal_id=str(uuid.uuid4()),
                control_point=control_point,
                score=1.0,
                override_rate=0.0,
                rationale_diversity=1.0,
                rubber_stamp_penalty=0.0,
                flag=DecisionQualityFlag.NORMAL,
                computed_at=datetime.now(timezone.utc).isoformat(),
            )

        return tuple(signals)

    # ── Report ─────────────────────────────────────────────────────────

    def generate_report(self) -> DecisionQualityReport:
        """Generate aggregate report across all monitored control points.

        Calls detect_rubber_stamping() + compute_reliability() for each
        control point.
        """
        signals = self.compute_reliability(control_point=None)
        patterns = self.detect_rubber_stamping(control_point=None)
        flagged = tuple(
            s.control_point for s in signals
            if s.flag == DecisionQualityFlag.CRITICAL
        )

        if isinstance(signals, DecisionReliabilitySignal):
            overall_score = signals.score
            signals_tuple = (signals,)
        else:
            scores = [s.score for s in signals]
            overall_score = sum(scores) / len(scores) if scores else 1.0
            signals_tuple = signals

        return DecisionQualityReport(
            report_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc).isoformat(),
            overall_score=overall_score,
            signals=signals_tuple,
            patterns=patterns,
            flagged_control_points=flagged,
        )
