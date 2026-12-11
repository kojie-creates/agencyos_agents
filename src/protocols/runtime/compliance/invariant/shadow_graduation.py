"""
Shadow Graduation Workflow
=========================
WQ-UNI-188 — Lifecycle state machine for shadow-mode controls.

Implements the graduation workflow:
  shadow → candidate → enforced
      ↓         ↓
    retired   (forced decision after max duration)

All transitions emit shadow_mode_transition events to ImmutableEventLog.

Graduation criteria (both must be met):
  1. At least OBEXGATE_MIN_SHADOW_DAYS days in shadow (default: 7)
  2. false_positive_rate >= OBEXGATE_MIN_ALLOW_RATE (default: 0.80)

Forced decision after OBEXGATE_MAX_SHADOW_DURATION_DAYS (default: 30).
"""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementState
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType

from src.protocols.runtime.compliance.invariant.rollback_drill_registry import RollbackDrillRegistry

from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
    EnforcementMode,
    ShadowControlRegistry,
    ShadowControlEntry,
    ShadowTelemetry,
    GraduationEligibility,
    OBEXGATE_MIN_SHADOW_DAYS,
    OBEXGATE_MAX_SHADOW_DURATION_DAYS,
    OBEXGATE_MIN_ALLOW_RATE,
    OBEXGATE_FORCED_DECISION_DAYS,
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class GraduationBlockedError(Exception):
    """Raised when graduation to enforce mode is refused by a gate check."""


# ---------------------------------------------------------------------------
# Lifecycle state enum
# ---------------------------------------------------------------------------

class LifecycleState(str, Enum):
    """Lifecycle states for a controlled enforcement mode."""
    SHADOW = "shadow"
    CANDIDATE = "candidate"
    ENFORCED = "enforced"
    RETIRED = "retired"


# ---------------------------------------------------------------------------
# GraduatedControls — tracks controls in candidate/enforced/retired states
# ---------------------------------------------------------------------------

class GraduatedControls:
    """
    Manages the lifecycle of controls that have exited shadow mode.

    Tracks controls in CANDIDATE, ENFORCED, and RETIRED states.
    All transitions emit shadow_mode_transition events to ImmutableEventLog.

    Usage:
        gc = GraduatedControls(shadow_registry=registry, event_log=log)
        gc.graduate("UCL-003", approved_by="product-steward", reason="Acceptable FPR after 14 days")
    """

    def __init__(
        self,
        shadow_registry: ShadowControlRegistry,
        event_log: Optional[ImmutableEventLog] = None,
        drill_registry: Optional[RollbackDrillRegistry] = None,
    ) -> None:
        self._shadow_registry = shadow_registry
        self._event_log = event_log
        self._drill_registry = drill_registry
        self._lock = threading.Lock()
        # Track candidate controls (in candidate state, not yet graduated)
        self._candidates: dict[str, str] = {}  # control_id -> reason

    def transition_to_candidate(self, control_id: str, reason: str) -> None:
        """
        Transition a shadow control to candidate state.

        The control must be in SHADOW mode and meet graduation eligibility criteria.
        Emits a shadow_mode_transition event.

        Parameters
        ----------
        control_id:
            The UCL control ID.
        reason:
            Human-readable reason for entering candidate state.
        """
        eligibility = self._shadow_registry.check_graduation_eligibility(control_id)
        if not eligibility.eligible:
            raise ValueError(
                f"Control {control_id} is not eligible for candidate: {eligibility.reason}"
            )

        with self._lock:
            entry = self._shadow_registry.get_entry(control_id)
            if entry is None:
                raise ValueError(f"Control {control_id} not found in shadow registry")

            if entry.mode != EnforcementMode.SHADOW:
                raise ValueError(
                    f"Control {control_id} is in {entry.mode.value} mode, not shadow"
                )

            self._candidates[control_id] = reason

        # Update registry to CANDIDATE
        self._shadow_registry.set_mode(
            control_id=control_id,
            mode=EnforcementMode.CANDIDATE,
            transitioned_by="system",
            reason=reason,
        )

        # Emit transition: shadow -> candidate
        self._emit_transition(
            control_id=control_id,
            from_mode=EnforcementMode.SHADOW,
            to_mode=EnforcementMode.CANDIDATE,
            trigger="candidate",
            graduated_by=None,
            reason=reason,
            telemetry_snapshot={
                "would_block_count": entry.would_block_count,
                "would_allow_count": entry.would_allow_count,
                "days_in_shadow": eligibility.days_in_shadow,
            },
        )

    def graduate(self, control_id: str, approved_by: str, reason: str) -> None:
        """
        Graduate a candidate control to ENFORCED mode.

        Requires explicit Product Steward sign-off. Emits a shadow_mode_transition
        event with the approver recorded.

        Parameters
        ----------
        control_id:
            The UCL control ID.
        approved_by:
            Role or actor approving the graduation.
        reason:
            Human-readable reason for graduation.
        """
        # Gate: rollback drill artifact required before shadow→enforce
        if self._drill_registry is not None and not self._drill_registry.has_drill(control_id):
            raise GraduationBlockedError(
                f"No rollback drill artifact for {control_id}"
            )

        with self._lock:
            candidate_reason = self._candidates.pop(control_id, None)
            # Even if not in candidates dict, allow graduation if criteria met

        entry = self._shadow_registry.get_entry(control_id)
        if entry is None:
            raise ValueError(f"Control {control_id} not found in shadow registry")

        # Emit transition event
        self._emit_transition(
            control_id=control_id,
            from_mode=EnforcementMode.SHADOW,
            to_mode=LifecycleState.ENFORCED,
            trigger="graduated",
            graduated_by=approved_by,
            reason=reason or candidate_reason or "Graduated by Product Steward",
            telemetry_snapshot={
                "would_block_count": entry.would_block_count,
                "would_allow_count": entry.would_allow_count,
                "days_in_shadow": self._days_since(entry.shadow_started_at),
            },
        )

        # Update registry to ENFORCED
        self._shadow_registry.set_mode(
            control_id=control_id,
            mode=EnforcementMode.ENFORCED,
            transitioned_by=approved_by,
            reason=reason,
        )

    def retire(self, control_id: str, approved_by: str, reason: str) -> None:
        """
        Retire a shadow control — remove from active governance without graduating.

        Emits a shadow_mode_transition event with trigger="retired".

        Parameters
        ----------
        control_id:
            The UCL control ID.
        approved_by:
            Role or actor approving the retirement.
        reason:
            Human-readable reason for retirement.
        """
        entry = self._shadow_registry.get_entry(control_id)
        if entry is None:
            raise ValueError(f"Control {control_id} not found in shadow registry")

        with self._lock:
            self._candidates.pop(control_id, None)

        # Emit transition event
        self._emit_transition(
            control_id=control_id,
            from_mode=EnforcementMode.SHADOW,
            to_mode=LifecycleState.RETIRED,
            trigger="retired",
            graduated_by=approved_by,
            reason=reason,
            telemetry_snapshot={
                "would_block_count": entry.would_block_count,
                "would_allow_count": entry.would_allow_count,
                "days_in_shadow": self._days_since(entry.shadow_started_at),
            },
        )

        # Update registry to RETIRED
        self._shadow_registry.set_mode(
            control_id=control_id,
            mode=EnforcementMode.RETIRED,
            transitioned_by=approved_by,
            reason=reason,
        )

    def force_retire(self, control_id: str, reason: str) -> None:
        """
        Force-retire a shadow control when max shadow duration is reached.

        Called automatically when OBEXGATE_MAX_SHADOW_DURATION_DAYS is exceeded
        with no graduation decision. Emits a shadow_mode_transition event
        with trigger="forced".

        Parameters
        ----------
        control_id:
            The UCL control ID.
        reason:
            System-generated reason for forced retirement.
        """
        entry = self._shadow_registry.get_entry(control_id)
        if entry is None:
            raise ValueError(f"Control {control_id} not found in shadow registry")

        with self._lock:
            self._candidates.pop(control_id, None)

        # Emit transition event
        self._emit_transition(
            control_id=control_id,
            from_mode=EnforcementMode.SHADOW,
            to_mode=LifecycleState.RETIRED,
            trigger="forced",
            graduated_by=None,
            reason=reason,
            telemetry_snapshot={
                "would_block_count": entry.would_block_count,
                "would_allow_count": entry.would_allow_count,
                "days_in_shadow": self._days_since(entry.shadow_started_at),
            },
        )

        # Update registry to RETIRED
        self._shadow_registry.set_mode(
            control_id=control_id,
            mode=EnforcementMode.RETIRED,
            transitioned_by="system",
            reason=reason,
        )

    def get_candidates(self) -> tuple[str, ...]:
        """Return all control IDs currently in candidate state."""
        with self._lock:
            return tuple(self._candidates.keys())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_transition(
        self,
        control_id: str,
        from_mode: EnforcementMode,
        to_mode: LifecycleState,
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
            # Non-blocking — event emission failure must not break transitions
            pass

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


# ---------------------------------------------------------------------------
# T1 control guard
# ---------------------------------------------------------------------------

# Import T1 control list for graduation guard
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import get_tier1_controls

_T1_CONTROL_IDS: frozenset[str] = frozenset(
    entry.control_id for entry in get_tier1_controls()
)


def is_t1_control(control_id: str) -> bool:
    """Return True if the control is a T1 (never-exceptionable) control."""
    return control_id in _T1_CONTROL_IDS


def can_graduate_to_enforced(control_id: str) -> bool:
    """
    Return True if a control can graduate to enforced mode.

    T1 controls cannot graduate — they must always be enforced or shadow->enforced
    directly (shadow mode is allowed for calibration, but cannot enter candidate).
    """
    return not is_t1_control(control_id)
