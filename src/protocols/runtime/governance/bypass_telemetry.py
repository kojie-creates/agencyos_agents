"""
WQ-UNI-3364 — Governance Friction and Bypass Telemetry.

Tracks bypass events and governance friction patterns across the system.
Builds on the existing EvidenceType.bypass_detected pattern and the
design in team/handoffs/WQ-UNI-3364_architect_design.md.

Design:
  - Bypass events are recorded, not blocked — telemetry layer.
  - Friction patterns identified by aggregating bypass events over time.
  - Integrates with existing override store and enforcement gate events.
  - Does not duplicate ComplianceMonitor.PROCEDURE_BYPASSED — supplements it.

Friction signals:
  - repeated_override:   Same control overridden many times.
  - stale_approval:      Approval based on stale authority.
  - unclear_authority:   Override where approver authority was unclear.
  - abandoned_review:    Review started but never completed.
  - warning_fatigue:     Observe/warn repeatedly ignored.
  - routine_exception:   Exception pattern that has become routine.
  - convenience_override: Same-actor override with brief justification.

Bypass signals:
  - route_around:        Direct tool call instead of governed path.
  - cosmetic_green:      Observe/warn reported as enforced.
  - governance_suppression: Governance check suppressed or skipped.

Dependencies:
  - runtime/governance/override_store.py (override events)
  - runtime/compliance/invariant/exception_registry.py (exception events)
  - runtime/evidence/shared_envelope.py (EvidenceType.bypass_detected)
"""

from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Friction Signals
# ---------------------------------------------------------------------------

class FrictionSignalType(str, Enum):
    """Canonical friction and bypass signal types."""
    # Friction patterns
    REPEATED_OVERRIDE = "repeated_override"
    STALE_APPROVAL = "stale_approval"
    UNCLEAR_AUTHORITY = "unclear_authority"
    ABANDONED_REVIEW = "abandoned_review"
    WARNING_FATIGUE = "warning_fatigue"
    ROUTINE_EXCEPTION = "routine_exception"
    CONVENIENCE_OVERRIDE = "convenience_override"
    # Bypass patterns
    ROUTE_AROUND = "route_around"
    COSMETIC_GREEN = "cosmetic_green"
    GOVERNANCE_SUPPRESSION = "governance_suppression"


class SignalSeverity(str, Enum):
    """Severity level for a friction or bypass signal."""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


# ---------------------------------------------------------------------------
# Bypass Event Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BypassEvent:
    """Record of a single bypass or friction event.

    Fields:
      event_id:         Unique identifier.
      signal_type:      FrictionSignalType value.
      severity:         SignalSeverity level.
      actor_id:         Actor involved (if applicable).
      control_id:       Control or workflow identifier (if applicable).
      decision_id:      Decision identifier (if applicable).
      details:          Human-readable description.
      detected_at:      ISO8601 UTC timestamp.
      source:           Source module that detected the event.
      evidence_id:      Link to SharedEvidenceEnvelope if emitted.
    """
    event_id: str
    signal_type: str
    severity: str
    actor_id: str = ""
    control_id: str = ""
    decision_id: str = ""
    details: str = ""
    detected_at: str = ""
    source: str = ""
    evidence_id: str = ""

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "signal_type": self.signal_type,
            "severity": self.severity,
            "actor_id": self.actor_id,
            "control_id": self.control_id,
            "decision_id": self.decision_id,
            "details": self.details,
            "detected_at": self.detected_at,
            "source": self.source,
            "evidence_id": self.evidence_id,
        }


# ---------------------------------------------------------------------------
# Aggregated Friction Pattern
# ---------------------------------------------------------------------------

@dataclass
class FrictionPatternSummary:
    """Aggregated view of a friction pattern over a time window.

    Fields:
      signal_type:     FrictionSignalType value.
      event_count:     Number of events in this window.
      distinct_actors: Number of distinct actors involved.
      distinct_controls: Number of distinct controls involved.
      first_event_at:  ISO8601 of earliest event in window.
      last_event_at:   ISO8601 of latest event in window.
      severity:        Aggregated severity (highest seen).
    """
    signal_type: str = ""
    event_count: int = 0
    distinct_actors: int = 0
    distinct_controls: int = 0
    first_event_at: str = ""
    last_event_at: str = ""
    severity: str = "info"

    def to_dict(self) -> dict:
        return {
            "signal_type": self.signal_type,
            "event_count": self.event_count,
            "distinct_actors": self.distinct_actors,
            "distinct_controls": self.distinct_controls,
            "first_event_at": self.first_event_at,
            "last_event_at": self.last_event_at,
            "severity": self.severity,
        }


# ---------------------------------------------------------------------------
# Default thresholds for pattern detection
# ---------------------------------------------------------------------------

_DEFAULT_REPEATED_OVERRIDE_THRESHOLD = 5   # Per control per day
_DEFAULT_WARNING_FATIGUE_THRESHOLD = 10    # Per actor per day
_DEFAULT_ROUTINE_EXCEPTION_THRESHOLD = 3   # Per control per day
_DEFAULT_CONVENIENCE_OVERRIDE_THRESHOLD = 3  # Self-override per day


# ---------------------------------------------------------------------------
# Bypass Telemetry Store
# ---------------------------------------------------------------------------

class BypassTelemetryStore:
    """Thread-safe store for bypass and friction events.

    Accumulates bypass/friction events and provides pattern analysis.

    Usage::

        store = BypassTelemetryStore()
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE,
            severity=SignalSeverity.WARNING,
            actor_id="user-1",
            control_id="ctl-auth-001",
            details="3rd override of access control today",
            source="override_service",
        )
        patterns = store.analyze_patterns()
    """

    def __init__(self) -> None:
        self._events: list[BypassEvent] = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Record
    # ------------------------------------------------------------------ #

    def record_event(
        self,
        signal_type: str,
        severity: str,
        actor_id: str = "",
        control_id: str = "",
        decision_id: str = "",
        details: str = "",
        source: str = "",
        evidence_id: str = "",
        *,
        now_fn=None,
    ) -> BypassEvent:
        """Record a bypass or friction event.

        Parameters:
            signal_type:  FrictionSignalType value.
            severity:     SignalSeverity value.
            actor_id:     Actor involved.
            control_id:   Control or workflow identifier.
            decision_id:  Decision identifier.
            details:      Human-readable description.
            source:       Source module that detected the event.
            evidence_id:  Link to evidence envelope if emitted.
            now_fn:       Optional time source for deterministic testing.

        Returns:
            Frozen BypassEvent.
        """
        import uuid
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))

        event = BypassEvent(
            event_id=uuid.uuid4().hex,
            signal_type=signal_type,
            severity=severity,
            actor_id=actor_id,
            control_id=control_id,
            decision_id=decision_id,
            details=details,
            detected_at=_now().isoformat(),
            source=source,
            evidence_id=evidence_id,
        )

        with self._lock:
            self._events.append(event)

        return event

    # ------------------------------------------------------------------ #
    # Pattern analysis
    # ------------------------------------------------------------------ #

    def analyze_patterns(
        self,
        *,
        now_fn=None,
        override_threshold: Optional[int] = None,
        warning_threshold: Optional[int] = None,
        exception_threshold: Optional[int] = None,
        convenience_threshold: Optional[int] = None,
    ) -> list[FrictionPatternSummary]:
        """Analyze recorded events for friction patterns.

        Evaluates events within a 24-hour rolling window against
        configurable thresholds.

        Parameters:
            now_fn:               Optional time source.
            override_threshold:   Repeated-override threshold (default 5).
            warning_threshold:    Warning-fatigue threshold (default 10).
            exception_threshold:  Routine-exception threshold (default 3).
            convenience_threshold: Convenience-override threshold (default 3).

        Returns:
            List of FrictionPatternSummary for patterns exceeding thresholds.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        ovr_th = override_threshold if override_threshold is not None else _DEFAULT_REPEATED_OVERRIDE_THRESHOLD
        warn_th = warning_threshold if warning_threshold is not None else _DEFAULT_WARNING_FATIGUE_THRESHOLD
        exc_th = exception_threshold if exception_threshold is not None else _DEFAULT_ROUTINE_EXCEPTION_THRESHOLD
        conv_th = convenience_threshold if convenience_threshold is not None else _DEFAULT_CONVENIENCE_OVERRIDE_THRESHOLD

        # Filter events within 24h rolling window
        window_start = _now().isoformat()  # We'll filter by parsing

        with self._lock:
            events_24h = self._events_in_window(window_start, now_fn=_now)

        # Group by signal type
        by_type: dict[str, list[BypassEvent]] = defaultdict(list)
        for event in events_24h:
            by_type[event.signal_type].append(event)

        patterns: list[FrictionPatternSummary] = []

        # Check repeated_override threshold (per control)
        if FrictionSignalType.REPEATED_OVERRIDE.value in by_type:
            override_events = by_type[FrictionSignalType.REPEATED_OVERRIDE.value]
            per_control: dict[str, list[BypassEvent]] = defaultdict(list)
            for e in override_events:
                ctrl = e.control_id or "__unknown__"
                per_control[ctrl].append(e)

            max_count = max(len(evts) for evts in per_control.values())
            if max_count >= ovr_th:
                actors = {e.actor_id for events_list in per_control.values() for e in events_list}
                patterns.append(FrictionPatternSummary(
                    signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
                    event_count=len(override_events),
                    distinct_actors=len(actors),
                    distinct_controls=len(per_control),
                    first_event_at=override_events[0].detected_at if override_events else "",
                    last_event_at=override_events[-1].detected_at if override_events else "",
                    severity=SignalSeverity.WARNING.value if max_count < ovr_th * 2 else SignalSeverity.CRITICAL.value,
                ))

        # Check warning_fatigue threshold (per actor)
        if FrictionSignalType.WARNING_FATIGUE.value in by_type:
            fatigue_events = by_type[FrictionSignalType.WARNING_FATIGUE.value]
            if len(fatigue_events) >= warn_th:
                actors = {e.actor_id for e in fatigue_events}
                controls = {e.control_id for e in fatigue_events if e.control_id}
                patterns.append(FrictionPatternSummary(
                    signal_type=FrictionSignalType.WARNING_FATIGUE.value,
                    event_count=len(fatigue_events),
                    distinct_actors=len(actors),
                    distinct_controls=len(controls),
                    first_event_at=fatigue_events[0].detected_at if fatigue_events else "",
                    last_event_at=fatigue_events[-1].detected_at if fatigue_events else "",
                    severity=SignalSeverity.WARNING.value,
                ))

        # Check routine_exception threshold (per control)
        if FrictionSignalType.ROUTINE_EXCEPTION.value in by_type:
            exc_events = by_type[FrictionSignalType.ROUTINE_EXCEPTION.value]
            per_control_exc: dict[str, list[BypassEvent]] = defaultdict(list)
            for e in exc_events:
                ctrl = e.control_id or "__unknown__"
                per_control_exc[ctrl].append(e)

            max_exc = max(len(evts) for evts in per_control_exc.values())
            if max_exc >= exc_th:
                actors = {e.actor_id for events_list in per_control_exc.values() for e in events_list}
                patterns.append(FrictionPatternSummary(
                    signal_type=FrictionSignalType.ROUTINE_EXCEPTION.value,
                    event_count=len(exc_events),
                    distinct_actors=len(actors),
                    distinct_controls=len(per_control_exc),
                    first_event_at=exc_events[0].detected_at if exc_events else "",
                    last_event_at=exc_events[-1].detected_at if exc_events else "",
                    severity=SignalSeverity.WARNING.value,
                ))

        # Check convenience_override threshold (per actor)
        if FrictionSignalType.CONVENIENCE_OVERRIDE.value in by_type:
            conv_events = by_type[FrictionSignalType.CONVENIENCE_OVERRIDE.value]
            per_actor_conv: dict[str, list[BypassEvent]] = defaultdict(list)
            for e in conv_events:
                per_actor_conv[e.actor_id or "__unknown__"].append(e)

            max_conv = max(len(evts) for evts in per_actor_conv.values())
            if max_conv >= conv_th:
                actors = {e.actor_id for e in conv_events if e.actor_id}
                controls = {e.control_id for e in conv_events if e.control_id}
                patterns.append(FrictionPatternSummary(
                    signal_type=FrictionSignalType.CONVENIENCE_OVERRIDE.value,
                    event_count=len(conv_events),
                    distinct_actors=len(actors),
                    distinct_controls=len(controls),
                    first_event_at=conv_events[0].detected_at if conv_events else "",
                    last_event_at=conv_events[-1].detected_at if conv_events else "",
                    severity=SignalSeverity.INFO.value if max_conv < conv_th * 2 else SignalSeverity.WARNING.value,
                ))

        return patterns

    def _events_in_window(self, _window_start: str, *, now_fn) -> list[BypassEvent]:
        """Filter events within a 24-hour rolling window. Must be called under lock."""
        from datetime import timedelta
        _now = now_fn() if now_fn else datetime.now(timezone.utc)
        window_start_dt = _now - timedelta(hours=24)

        result: list[BypassEvent] = []
        for event in self._events:
            try:
                detected_dt = datetime.fromisoformat(event.detected_at.replace("Z", "+00:00"))
                if detected_dt >= window_start_dt:
                    result.append(event)
            except (ValueError, AttributeError):
                pass
        return result

    # ------------------------------------------------------------------ #
    # Query API
    # ------------------------------------------------------------------ #

    def get_events_by_type(self, signal_type: str) -> list[BypassEvent]:
        """Return all events of a given signal type."""
        with self._lock:
            return [
                e for e in self._events if e.signal_type == signal_type
            ]

    def get_events_by_actor(self, actor_id: str) -> list[BypassEvent]:
        """Return all events involving a given actor."""
        with self._lock:
            return [
                e for e in self._events if e.actor_id == actor_id
            ]

    def get_events_by_control(self, control_id: str) -> list[BypassEvent]:
        """Return all events for a given control."""
        with self._lock:
            return [
                e for e in self._events if e.control_id == control_id
            ]

    def get_critical_events(self) -> list[BypassEvent]:
        """Return all critical-severity events."""
        with self._lock:
            return [
                e for e in self._events
                if e.severity == SignalSeverity.CRITICAL.value
            ]

    def list_all_events(self) -> list[BypassEvent]:
        """Return all recorded events."""
        with self._lock:
            return list(self._events)

    def get_event_count(self) -> int:
        """Return total number of recorded events."""
        with self._lock:
            return len(self._events)
