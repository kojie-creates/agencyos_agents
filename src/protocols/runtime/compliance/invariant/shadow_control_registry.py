"""
ShadowControlRegistry — Per-Control Enforcement Mode Registry
==============================================================
WQ-UNI-188 — Per-control shadow mode with telemetry and graduation workflow.

Stores per-control enforcement mode (SHADOW or ENFORCED), shadow telemetry
(would_block_count, would_allow_count), and graduation deadline. All shadow
evaluations emit shadow_decision_recorded events to ImmutableEventLog.

Design rationale: UCLCriticalityEntry is a governed artifact. Adding an
operational field (enforcement_mode) would couple governance metadata to
runtime operational state. A separate registry is non-breaking and preserves
the separation of concerns.
"""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementState
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


# ---------------------------------------------------------------------------
# EnforcementMode enum
# ---------------------------------------------------------------------------

class EnforcementMode(str, Enum):
    """Per-control enforcement mode."""
    SHADOW = "shadow"
    CANDIDATE = "candidate"
    ENFORCED = "enforced"
    RETIRED = "retired"


# ---------------------------------------------------------------------------
# ShadowControlEntry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ShadowControlEntry:
    """Frozen record of per-control shadow state."""
    control_id: str
    mode: EnforcementMode
    shadow_started_at: str          # ISO8601 UTC
    last_evaluated_at: str          # ISO8601 UTC
    would_block_count: int          # shadow records where would_have_been != ALLOWED
    would_allow_count: int          # shadow records where would_have_been == ALLOWED
    graduation_deadline: str        # ISO8601 UTC — shadow_started_at + max_shadow_duration


# ---------------------------------------------------------------------------
# ShadowTelemetry (immutable snapshot)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ShadowTelemetry:
    """Immutable snapshot of shadow telemetry for a control."""
    control_id: str
    mode: EnforcementMode
    days_in_shadow: float
    would_block_count: int
    would_allow_count: int
    total_evaluations: int
    false_positive_rate: float
    shadow_started_at: str
    graduation_deadline: str
    last_evaluated_at: str


# ---------------------------------------------------------------------------
# GraduationEligibility
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GraduationEligibility:
    """Result of graduation eligibility check."""
    eligible: bool
    reason: str
    days_in_shadow: float
    false_positive_rate: float


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

#: Default minimum days in shadow before eligible for graduation
OBEXGATE_MIN_SHADOW_DAYS: float = float(os.environ.get("OBEXGATE_MIN_SHADOW_DAYS", "7"))

#: Default maximum shadow duration before forced decision
OBEXGATE_MAX_SHADOW_DURATION_DAYS: int = int(os.environ.get("OBEXGATE_MAX_SHADOW_DURATION_DAYS", "30"))

#: Default minimum allow rate (false positive rate threshold)
OBEXGATE_MIN_ALLOW_RATE: float = float(os.environ.get("OBEXGATE_MIN_ALLOW_RATE", "0.80"))

#: Days after max duration before auto-retire
OBEXGATE_FORCED_DECISION_DAYS: int = int(os.environ.get("OBEXGATE_FORCED_DECISION_DAYS", "7"))


# ---------------------------------------------------------------------------
# ShadowControlRegistry
# ---------------------------------------------------------------------------

class ShadowControlRegistry:
    """
    Thread-safe, per-control enforcement mode registry.

    Manages SHADOW/ENFORCED mode per control, records shadow evaluations,
    and tracks graduation eligibility. New controls default to SHADOW mode.

    All shadow evaluations emit shadow_decision_recorded events to the
    ImmutableEventLog for audit completeness (WQ-UNI-185).
    """

    def __init__(
        self,
        event_log: Optional[ImmutableEventLog] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, ShadowControlEntry] = {}
        self._event_log = event_log

    # ------------------------------------------------------------------
    # Mode management
    # ------------------------------------------------------------------

    def get_mode(self, control_id: str) -> EnforcementMode:
        """
        Return the enforcement mode for a control.

        Controls not in the registry default to ENFORCED.
        """
        with self._lock:
            entry = self._entries.get(control_id)
            if entry is None:
                return EnforcementMode.ENFORCED
            return entry.mode

    def set_mode(
        self,
        control_id: str,
        mode: EnforcementMode,
        transitioned_by: str,
        reason: str = "",
    ) -> None:
        """
        Set a control's enforcement mode and emit a transition event.

        Parameters
        ----------
        control_id:
            The UCL control ID.
        mode:
            EnforcementMode.SHADOW or EnforcementMode.ENFORCED.
        transitioned_by:
            Role or actor that triggered the transition (for audit).
        reason:
            Human-readable reason for the transition.
        """
        with self._lock:
            now = datetime.now(tz=timezone.utc)
            now_iso = now.isoformat()

            existing = self._entries.get(control_id)

            if mode == EnforcementMode.SHADOW:
                # Entering shadow mode — initialize shadow entry
                max_duration = timedelta(days=OBEXGATE_MAX_SHADOW_DURATION_DAYS)
                deadline = now + max_duration
                entry = ShadowControlEntry(
                    control_id=control_id,
                    mode=EnforcementMode.SHADOW,
                    shadow_started_at=now_iso,
                    last_evaluated_at=now_iso,
                    would_block_count=0,
                    would_allow_count=0,
                    graduation_deadline=deadline.isoformat(),
                )
            else:
                # Exiting shadow — update existing entry or create enforced entry
                if existing is not None:
                    entry = ShadowControlEntry(
                        control_id=control_id,
                        mode=EnforcementMode.ENFORCED,
                        shadow_started_at=existing.shadow_started_at,
                        last_evaluated_at=now_iso,
                        would_block_count=existing.would_block_count,
                        would_allow_count=existing.would_allow_count,
                        graduation_deadline=existing.graduation_deadline,
                    )
                else:
                    entry = ShadowControlEntry(
                        control_id=control_id,
                        mode=EnforcementMode.ENFORCED,
                        shadow_started_at=now_iso,
                        last_evaluated_at=now_iso,
                        would_block_count=0,
                        would_allow_count=0,
                        graduation_deadline=now_iso,
                    )

            self._entries[control_id] = entry

        # Emit transition event outside the lock
        if existing is not None and existing.mode != mode:
            self._emit_transition_event(
                control_id=control_id,
                from_mode=existing.mode,
                to_mode=mode,
                trigger=self._get_trigger_for_mode_change(mode),
                graduated_by=transitioned_by if mode == EnforcementMode.ENFORCED else None,
                reason=reason,
                telemetry_snapshot={
                    "would_block_count": existing.would_block_count,
                    "would_allow_count": existing.would_allow_count,
                    "days_in_shadow": self._days_since(existing.shadow_started_at),
                },
            )

    def _get_trigger_for_mode_change(self, to_mode: EnforcementMode) -> str:
        """Determine the trigger string for a mode transition."""
        if to_mode == EnforcementMode.ENFORCED:
            return "graduated"
        return "initialized"

    # ------------------------------------------------------------------
    # Entry access
    # ------------------------------------------------------------------

    def get_entry(self, control_id: str) -> Optional[ShadowControlEntry]:
        """Return the ShadowControlEntry for a control, or None if not registered."""
        with self._lock:
            return self._entries.get(control_id)

    def get_all_shadow_controls(self) -> tuple[ShadowControlEntry, ...]:
        """Return all controls currently in SHADOW mode."""
        with self._lock:
            return tuple(
                entry for entry in self._entries.values()
                if entry.mode == EnforcementMode.SHADOW
            )

    # ------------------------------------------------------------------
    # Shadow evaluation recording
    # ------------------------------------------------------------------

    def record_shadow_evaluation(
        self,
        control_id: str,
        would_have_been: EnforcementState,
    ) -> None:
        """
        Record a shadow evaluation and emit a shadow_decision_recorded event.

        Increments would_block_count or would_allow_count based on the
        enforcement state that would have been returned.

        Parameters
        ----------
        control_id:
            The UCL control ID evaluated.
        would_have_been:
            The EnforcementState the gate would have returned.
        """
        with self._lock:
            entry = self._entries.get(control_id)
            now = datetime.now(tz=timezone.utc)
            now_iso = now.isoformat()

            if entry is None or entry.mode != EnforcementMode.SHADOW:
                # Not in shadow mode — create shadow entry on-the-fly
                max_duration = timedelta(days=OBEXGATE_MAX_SHADOW_DURATION_DAYS)
                deadline = now + max_duration
                entry = ShadowControlEntry(
                    control_id=control_id,
                    mode=EnforcementMode.SHADOW,
                    shadow_started_at=now_iso,
                    last_evaluated_at=now_iso,
                    would_block_count=0,
                    would_allow_count=0,
                    graduation_deadline=deadline.isoformat(),
                )
                self._entries[control_id] = entry

            # Increment appropriate counter
            if would_have_been == EnforcementState.ALLOWED:
                new_allow = entry.would_allow_count + 1
                new_block = entry.would_block_count
            else:
                new_block = entry.would_block_count + 1
                new_allow = entry.would_allow_count

            entry = ShadowControlEntry(
                control_id=control_id,
                mode=entry.mode,
                shadow_started_at=entry.shadow_started_at,
                last_evaluated_at=now_iso,
                would_block_count=new_block,
                would_allow_count=new_allow,
                graduation_deadline=entry.graduation_deadline,
            )
            self._entries[control_id] = entry

        # Emit shadow_decision_recorded event outside the lock
        self._emit_shadow_decision_recorded(
            control_id=control_id,
            would_have_been=would_have_been,
            violation_id=f"shadow-{uuid.uuid4()}",  # shadow evaluations don't have real violation IDs
        )

    # ------------------------------------------------------------------
    # Telemetry
    # ------------------------------------------------------------------

    def get_telemetry(self, control_id: str) -> ShadowTelemetry:
        """
        Return a telemetry snapshot for a control.

        Returns zeros/defaults for unregistered controls.
        """
        with self._lock:
            entry = self._entries.get(control_id)
            if entry is None:
                return ShadowTelemetry(
                    control_id=control_id,
                    mode=EnforcementMode.ENFORCED,
                    days_in_shadow=0.0,
                    would_block_count=0,
                    would_allow_count=0,
                    total_evaluations=0,
                    false_positive_rate=1.0,
                    shadow_started_at="",
                    graduation_deadline="",
                    last_evaluated_at="",
                )

            total = entry.would_block_count + entry.would_allow_count
            fpr = (
                entry.would_allow_count / total
                if total > 0
                else 1.0
            )
            days = self._days_since(entry.shadow_started_at)

            return ShadowTelemetry(
                control_id=control_id,
                mode=entry.mode,
                days_in_shadow=days,
                would_block_count=entry.would_block_count,
                would_allow_count=entry.would_allow_count,
                total_evaluations=total,
                false_positive_rate=fpr,
                shadow_started_at=entry.shadow_started_at,
                graduation_deadline=entry.graduation_deadline,
                last_evaluated_at=entry.last_evaluated_at,
            )

    # ------------------------------------------------------------------
    # Graduation eligibility
    # ------------------------------------------------------------------

    def check_graduation_eligibility(self, control_id: str) -> GraduationEligibility:
        """
        Check whether a shadow control is eligible to graduate to candidate.

        Eligibility requires BOTH:
          1. At least OBEXGATE_MIN_SHADOW_DAYS days in shadow
          2. false_positive_rate >= OBEXGATE_MIN_ALLOW_RATE

        Parameters
        ----------
        control_id:
            The UCL control ID to check.

        Returns
        -------
        GraduationEligibility
            Frozen dataclass with eligible flag, reason, and metrics.
        """
        with self._lock:
            entry = self._entries.get(control_id)

        if entry is None or entry.mode != EnforcementMode.SHADOW:
            return GraduationEligibility(
                eligible=False,
                reason="Control is not in shadow mode",
                days_in_shadow=0.0,
                false_positive_rate=0.0,
            )

        days = self._days_since(entry.shadow_started_at)
        total = entry.would_block_count + entry.would_allow_count
        fpr = (
            entry.would_allow_count / total
            if total > 0
            else 0.0
        )

        # Check time minimum
        if days < OBEXGATE_MIN_SHADOW_DAYS:
            return GraduationEligibility(
                eligible=False,
                reason=f"Not enough time in shadow: {days:.1f} days < {OBEXGATE_MIN_SHADOW_DAYS} minimum",
                days_in_shadow=days,
                false_positive_rate=fpr,
            )

        # Check false-positive rate
        if fpr < OBEXGATE_MIN_ALLOW_RATE:
            return GraduationEligibility(
                eligible=False,
                reason=f"False-positive rate too high: {fpr:.2f} < {OBEXGATE_MIN_ALLOW_RATE} minimum",
                days_in_shadow=days,
                false_positive_rate=fpr,
            )

        return GraduationEligibility(
            eligible=True,
            reason="Meets both time and false-positive rate criteria for graduation",
            days_in_shadow=days,
            false_positive_rate=fpr,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _days_since(self, iso_timestamp: str) -> float:
        """Return days elapsed since an ISO8601 timestamp."""
        try:
            past = datetime.fromisoformat(iso_timestamp)
            if past.tzinfo is None:
                past = past.replace(tzinfo=timezone.utc)
            now = datetime.now(tz=timezone.utc)
            delta = now - past
            return delta.total_seconds() / 86400.0
        except (ValueError, TypeError):
            return 0.0

    def _emit_shadow_decision_recorded(
        self,
        control_id: str,
        would_have_been: EnforcementState,
        violation_id: str,
    ) -> None:
        """Emit a shadow_decision_recorded event to ImmutableEventLog."""
        if self._event_log is None:
            return
        try:
            self._event_log.append_event(
                trace_id=f"shadow-{control_id}",
                turn_number=0,
                sequence=0,
                event_type=EventType.shadow_decision_recorded.value,
                payload={
                    "record_id": str(uuid.uuid4()),
                    "violation_id": violation_id,
                    "control_id": control_id,
                    "would_have_been": would_have_been.value,
                    "tier": "unknown",  # tier not available at this layer
                    "resolution_type": "unknown",
                    "unblocking_conditions": [],
                    "observed_at": datetime.now(tz=timezone.utc).isoformat(),
                    "temporal_context": datetime.now(tz=timezone.utc).isoformat(),
                },
                ai_system_id="obexgate",
            )
        except Exception:
            # Non-blocking — event emission failure must not break shadow evaluation
            pass

    def _emit_transition_event(
        self,
        control_id: str,
        from_mode: EnforcementMode,
        to_mode: EnforcementMode,
        trigger: str,
        graduated_by: Optional[str],
        reason: str,
        telemetry_snapshot: dict,
    ) -> None:
        """Emit a shadow_mode_transition event to ImmutableEventLog."""
        if self._event_log is None:
            return
        try:
            self._event_log.append_event(
                trace_id=f"shadow-transition-{control_id}",
                turn_number=0,
                sequence=0,
                event_type=EventType.shadow_mode_transition.value,
                payload={
                    "transition_id": str(uuid.uuid4()),
                    "control_id": control_id,
                    "from_mode": from_mode.value,
                    "to_mode": to_mode.value,
                    "trigger": trigger,
                    "graduated_by": graduated_by,
                    "reason": reason,
                    "telemetry_snapshot": telemetry_snapshot,
                    "transitioned_at": datetime.now(tz=timezone.utc).isoformat(),
                },
                ai_system_id="obexgate",
            )
        except Exception:
            # Non-blocking — event emission failure must not break mode transitions
            pass


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_shadow_registry: Optional[ShadowControlRegistry] = None
_shadow_registry_lock = threading.Lock()


def get_shadow_registry() -> ShadowControlRegistry:
    """Return (or lazily create) the module-level ShadowControlRegistry singleton."""
    global _shadow_registry
    if _shadow_registry is None:
        with _shadow_registry_lock:
            if _shadow_registry is None:
                _shadow_registry = ShadowControlRegistry()
    return _shadow_registry


def init_shadow_registry(event_log: Optional[ImmutableEventLog] = None) -> ShadowControlRegistry:
    """Initialize the module-level ShadowControlRegistry singleton with an event log."""
    global _shadow_registry
    with _shadow_registry_lock:
        _shadow_registry = ShadowControlRegistry(event_log=event_log)
    return _shadow_registry
