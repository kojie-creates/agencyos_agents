"""
OBEXGATE Shadow Mode
====================
WQ-UNI-167 — Calibration layer for the enforcement gate.
WQ-UNI-188 — Per-control shadow mode with telemetry and graduation workflow.

Shadow mode lets operators observe what OBEXGATE would block before
flipping to full enforcement.  In SHADOW mode the gate evaluates fully
but dispatch always proceeds; the decision is logged as an immutable
ShadowDecisionRecord.  Default mode is ENFORCE.

Mode selection
--------------
Controlled by the env var ``OBEXGATE_MODE``:

  OBEXGATE_MODE=shadow   → ShadowMode.SHADOW  (master override — all controls shadow)
  OBEXGATE_MODE=enforce → ShadowMode.ENFORCE  (default when absent)
  (anything else)        → ShadowMode.ENFORCE

When OBEXGATE_MODE=shadow, all controls behave as if in shadow mode
(legacy calibration mode). When OBEXGATE_MODE=enforce or absent, the
per-control ShadowControlRegistry drives behavior.

DEPRECATION NOTICE
------------------
ShadowDecisionStore is deprecated as of WQ-UNI-188. Shadow evaluations
are now written to ImmutableEventLog as shadow_decision_recorded events.
ShadowDecisionStore is preserved for backwards compatibility only.

Usage
-----
The module exposes a module-level singleton ``shadow_store`` for use by
host_router._apply_enforcement_gate().  Server endpoints query the same
singleton via ``get_shadow_store()``.
"""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementState,
    ResolutionType,
    UnblockingCondition,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
    EnforcementMode,
    ShadowControlRegistry,
    get_shadow_registry,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


# ---------------------------------------------------------------------------
# ShadowMode enum
# ---------------------------------------------------------------------------

class ShadowMode(str, Enum):
    ENFORCE = "enforce"   # full enforcement — blocks on violations (default)
    SHADOW  = "shadow"    # observe-only — logs decisions, never blocks


# ---------------------------------------------------------------------------
# ShadowModeConfig
# ---------------------------------------------------------------------------

class ShadowModeConfig:
    """Reads the current operating mode from the environment.

    Note: OBEXGATE_MODE=shadow is now a master override. When set, all
    controls behave as shadow regardless of the per-control registry state.
    Per-control mode is driven by ShadowControlRegistry when OBEXGATE_MODE
    is not shadow.
    """

    @staticmethod
    def current_mode() -> ShadowMode:
        """Return the active ShadowMode.

        Reads ``OBEXGATE_MODE`` from the environment at call time so that
        the value can be toggled without restarting the process (useful for
        tests and live calibration sessions).

        Returns
        -------
        ShadowMode.SHADOW  if OBEXGATE_MODE == "shadow" (case-insensitive)
        ShadowMode.ENFORCE otherwise (including when the variable is absent)
        """
        raw = os.environ.get("OBEXGATE_MODE", "").strip().lower()
        if raw == ShadowMode.SHADOW.value:
            return ShadowMode.SHADOW
        return ShadowMode.ENFORCE

    @staticmethod
    def is_shadow_override() -> bool:
        """Return True if OBEXGATE_MODE=shadow (master override is active)."""
        raw = os.environ.get("OBEXGATE_MODE", "").strip().lower()
        return raw == ShadowMode.SHADOW.value


# ---------------------------------------------------------------------------
# ShadowDecisionRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ShadowDecisionRecord:
    """Immutable log entry capturing what the enforcement gate would have done."""

    record_id: str
    """Unique identifier for this shadow record."""

    violation_id: str
    """The violation identifier passed to EnforcementGate.evaluate()."""

    control_id: str
    """The UCL control ID associated with the violation."""

    would_have_been: EnforcementState
    """The enforcement state the gate produced (what *would* have blocked)."""

    tier: ViolationTier
    """Tier of the violating control."""

    resolution_type: ResolutionType
    """How the violation can be resolved."""

    unblocking_conditions: tuple
    """Ordered unblocking conditions from the gate decision (may be empty)."""

    observed_at: str
    """ISO 8601 timestamp at which the shadow record was created."""

    temporal_context: str
    """ISO 8601 temporal_context from the EnforcementDecision itself."""


# Module-level event log (set via init_event_log)
_event_log: Optional[ImmutableEventLog] = None


def init_event_log(event_log: ImmutableEventLog) -> None:
    """Set the ImmutableEventLog for shadow mode event emission."""
    global _event_log
    _event_log = event_log


# ---------------------------------------------------------------------------
# ShadowDecisionStore (DEPRECATED — WQ-UNI-188)
# ---------------------------------------------------------------------------
# DEPRECATION NOTICE:
#   ShadowDecisionStore is deprecated. Shadow evaluations are now written to
#   ImmutableEventLog as shadow_decision_recorded events.
#   ShadowDecisionStore is preserved for backwards compatibility only.
#   New code should use ShadowControlRegistry.record_shadow_evaluation().
# ---------------------------------------------------------------------------

class ShadowDecisionStore:
    """Append-only, thread-safe, in-memory store for ShadowDecisionRecord entries.

    Designed as a module-level singleton (see ``shadow_store`` below).
    All public methods are safe for concurrent use.
    """

    def __init__(self) -> None:
        self._lock: threading.Lock = threading.Lock()
        self._records: list[ShadowDecisionRecord] = []

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def record(self, decision: ShadowDecisionRecord) -> None:
        """Append a ShadowDecisionRecord to the store.

        Parameters
        ----------
        decision:
            A fully constructed, frozen ShadowDecisionRecord.
        """
        with self._lock:
            self._records.append(decision)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_all(self) -> tuple[ShadowDecisionRecord, ...]:
        """Return all recorded shadow decisions as an immutable tuple."""
        with self._lock:
            return tuple(self._records)

    def get_since(self, since: str) -> tuple[ShadowDecisionRecord, ...]:
        """Return shadow decisions observed at or after *since*.

        Parameters
        ----------
        since:
            ISO 8601 timestamp string.  Records whose ``observed_at`` is
            lexicographically >= *since* are included (ISO 8601 timestamps
            sort correctly as strings when they share the same timezone
            representation).  If *since* cannot be parsed the method falls
            back to returning all records.

        Returns
        -------
        tuple[ShadowDecisionRecord, ...]
            Filtered records, in insertion order.
        """
        try:
            # Validate that since is a parseable ISO 8601 string.
            datetime.fromisoformat(since)
        except (ValueError, TypeError):
            # Fallback: return everything.
            return self.get_all()

        with self._lock:
            return tuple(r for r in self._records if r.observed_at >= since)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_shadow_store: Optional[ShadowDecisionStore] = None
_shadow_store_lock: threading.Lock = threading.Lock()


def get_shadow_store() -> ShadowDecisionStore:
    """Return (or lazily create) the module-level ShadowDecisionStore singleton.

    Consistent with the ``_EXCEPTION_REGISTRY`` singleton pattern in
    dashboard/server.py.
    """
    global _shadow_store
    if _shadow_store is None:
        with _shadow_store_lock:
            if _shadow_store is None:
                _shadow_store = ShadowDecisionStore()
    return _shadow_store


# Convenience alias used by host_router and server endpoints.
shadow_store: ShadowDecisionStore = None  # type: ignore[assignment]


def _init_shadow_store() -> None:
    """Initialise the module-level ``shadow_store`` alias.

    Called at import time so callers can use ``from shadow_mode import
    shadow_store`` and get the singleton directly.
    """
    global shadow_store
    shadow_store = get_shadow_store()


_init_shadow_store()


# ---------------------------------------------------------------------------
# Factory helper used by host_router
# ---------------------------------------------------------------------------

def build_shadow_record(
    *,
    violation_id: str,
    control_id: str,
    would_have_been: EnforcementState,
    tier: ViolationTier,
    resolution_type: ResolutionType,
    unblocking_conditions: tuple,
    temporal_context: str,
    event_log: Optional[ImmutableEventLog] = None,
) -> ShadowDecisionRecord:
    """Construct a ShadowDecisionRecord from gate decision fields.

    Parameters
    ----------
    violation_id:
        The violation_id passed to EnforcementGate.evaluate().
    control_id:
        The UCL control ID.
    would_have_been:
        The EnforcementState produced by the gate.
    tier:
        ViolationTier from the gate decision.
    resolution_type:
        ResolutionType from the gate decision.
    unblocking_conditions:
        Tuple of UnblockingCondition objects (may be empty).
    temporal_context:
        ISO 8601 string from EnforcementDecision.temporal_context.
    event_log:
        Optional ImmutableEventLog for emitting shadow_decision_recorded events.

    Returns
    -------
    ShadowDecisionRecord
        Frozen, ready to pass to shadow_store.record().

    Note
    ----
    As of WQ-UNI-188, shadow decisions are also emitted as
    shadow_decision_recorded events to the ImmutableEventLog for
    audit completeness. The ShadowDecisionStore is deprecated.
    """
    record = ShadowDecisionRecord(
        record_id=str(uuid.uuid4()),
        violation_id=violation_id,
        control_id=control_id,
        would_have_been=would_have_been,
        tier=tier,
        resolution_type=resolution_type,
        unblocking_conditions=unblocking_conditions,
        observed_at=datetime.now(tz=timezone.utc).isoformat(),
        temporal_context=temporal_context,
    )

    # Emit to ImmutableEventLog for audit completeness (WQ-UNI-185)
    log = event_log or _event_log
    if log is not None:
        try:
            log.append_event(
                trace_id=f"shadow-{control_id}",
                turn_number=0,
                sequence=0,
                event_type=EventType.shadow_decision_recorded.value,
                payload={
                    "record_id": record.record_id,
                    "violation_id": violation_id,
                    "control_id": control_id,
                    "would_have_been": would_have_been.value,
                    "tier": tier.value,
                    "resolution_type": resolution_type.value,
                    "unblocking_conditions": [
                        {
                            "condition_id": c.condition_id,
                            "condition_type": c.condition_type.value,
                            "parameters": c.parameters,
                            "description": c.description,
                        }
                        for c in unblocking_conditions
                    ],
                    "observed_at": record.observed_at,
                    "temporal_context": temporal_context,
                },
                ai_system_id="obexgate",
            )
        except Exception:
            # Non-blocking — event emission failure must not break shadow evaluation
            pass

    return record
