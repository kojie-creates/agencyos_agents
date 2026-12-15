"""
GovernanceEventContract — WQ-UNI-239 (GAP-207-2 CI gate foundation).

A Pillar-5-style governance admission gate that validates event quality
BEFORE emission, without modifying the ImmutableEventLog schema.

Scope: Governance events with category in:
  - governance_decision
  - enforcement_decision
  - governance_incident
  - ucl_control_violation
  - sod_violation
  - appeal_filed
  - human_override
  - override_applied

Failure modes:
  1. MISSING_ACTOR_ID     — event appended without actor_id in payload
  2. INVALID_ACTOR_ID_FORMAT — actor_id present but not a non-empty string

Waiver path: GovernanceEventContractError can be caught at call site ONLY if:
  - calling code passes allow_waiver=True
  - event is explicitly allowlisted in the waiver registry
  - waiver is time-limited (expires_at field)

Retroactivity: existing events without actor_id are NOT invalidated.
Gate applies only to NEW events after activation date 2026-04-20T00:00:00Z.

Architect design: team/handoffs/WQ-UNI-239_architect_design.md
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Governance event categories subject to this contract
# ---------------------------------------------------------------------------

GOVERNANCE_EVENT_CATEGORIES: frozenset[str] = frozenset({
    "governance_decision",
    "enforcement_decision",
    "governance_incident",
    "ucl_control_violation",
    "sod_violation",
    "appeal_filed",
    "human_override",
    "override_applied",
})

# Violation code for UCL-GOV-001
UCL_GOV_001_VIOLATION = "UCL-GOV-001"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class GovernanceEventContractError(Exception):
    """
    Raised when a governance event fails the GovernedEventContract gate.

    Failure modes:
      MISSING_ACTOR_ID              — actor_id absent from payload
      INVALID_ACTOR_ID_FORMAT       — actor_id present but not a non-empty string

    Can be raised at the call site ONLY if:
      - calling code passes allow_waiver=True
      - event is explicitly allowlisted in the waiver registry
      - waiver is time-limited (expires_at field)
    """

    MISSING_ACTOR_ID = "MISSING_ACTOR_ID"
    INVALID_ACTOR_ID_FORMAT = "INVALID_ACTOR_ID_FORMAT"

    def __init__(
        self,
        failure_mode: str,
        event_type: str,
        payload: dict,
        violation_code: str = UCL_GOV_001_VIOLATION,
    ) -> None:
        self.failure_mode = failure_mode
        self.event_type = event_type
        self.payload = payload
        self.violation_code = violation_code
        super().__init__(
            f"GovernanceEventContractError: {failure_mode} "
            f"for event_type={event_type!r}; "
            f"violation={violation_code}"
        )


# ---------------------------------------------------------------------------
# Waiver registry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WaiverEntry:
    """
    A time-limited waiver for a specific governed event type.

    Attributes:
        event_type:      The event type this waiver applies to.
        reason:          Human-readable justification for the waiver.
        expires_at:      ISO8601 UTC datetime when this waiver expires.
        granted_by:      Identifier for who granted this waiver.
        granted_at:      ISO8601 UTC datetime when the waiver was granted.
    """

    event_type: str
    reason: str
    expires_at: datetime
    granted_by: str
    granted_at: datetime


class WaiverRegistry:
    """
    Thread-safe registry of time-limited waivers for governed event types.

    Architect-only writes. Engineering reads only.
    """

    def __init__(self) -> None:
        self._entries: list[WaiverEntry] = []
        self._lock = __import__("threading").Lock()

    def add_waiver(self, entry: WaiverEntry) -> None:
        """Add a waiver entry. Thread-safe."""
        with self._lock:
            self._entries.append(entry)

    def is_waived(self, event_type: str, *, now: Optional[datetime] = None) -> bool:
        """
        Return True if event_type has a currently-active waiver.

        Args:
            event_type: The event type string to check.
            now: Optional datetime for time comparison; defaults to UTC now.
        """
        if now is None:
            now = datetime.now(timezone.utc)
        with self._lock:
            for entry in self._entries:
                if entry.event_type == event_type and entry.expires_at > now:
                    return True
        return False

    def clear_expired(self, *, now: Optional[datetime] = None) -> int:
        """
        Remove all expired waivers. Returns count of entries removed.

        Args:
            now: Optional datetime for time comparison; defaults to UTC now.
        """
        if now is None:
            now = datetime.now(timezone.utc)
        with self._lock:
            before = len(self._entries)
            self._entries = [e for e in self._entries if e.expires_at > now]
            return before - len(self._entries)


# Global registry instance (singleton)
_waiver_registry = WaiverRegistry()


def get_waiver_registry() -> WaiverRegistry:
    """Return the global WaiverRegistry singleton."""
    return _waiver_registry


# ---------------------------------------------------------------------------
# GovernedEventContract — the gate class
# ---------------------------------------------------------------------------

# Activation date — gate applies only to events emitted after this time
ACTIVATION_DATE = datetime(2026, 4, 20, 0, 0, 0, tzinfo=timezone.utc)


class GovernedEventContract:
    """
    Governance admission gate that validates actor_id on governed events.

    This gate validates event quality BEFORE emission to ImmutableEventLog,
    without modifying the log schema. It applies to governance events with
    category in GOVERNANCE_EVENT_CATEGORIES.

    Usage::

        contract = GovernedEventContract()
        contract.validate(event_type="governance_decision", payload={"actor_id": "user_123"})
        # Valid — passes through

        contract.validate(
            event_type="governance_decision",
            payload={},
            allow_waiver=True,  # Will check waiver registry
        )
        # May raise GovernanceEventContractError if no active waiver

    Integration point: Call validate() from AuditedWriter._emit() before
    calling event_log.append_event().
    """

    def __init__(
        self,
        *,
        waiver_registry: Optional[WaiverRegistry] = None,
        activation_date: Optional[datetime] = None,
    ) -> None:
        self._waiver_registry = waiver_registry or _waiver_registry
        self._activation_date = activation_date or ACTIVATION_DATE

    def validate(
        self,
        event_type: str,
        payload: dict,
        *,
        allow_waiver: bool = False,
        now: Optional[datetime] = None,
    ) -> None:
        """
        Validate that a governance event has a valid actor_id.

        Args:
            event_type: The event type string (e.g. "governance_decision").
            payload:    The event payload dict — must contain "actor_id".
            allow_waiver: If True, an active waiver in the registry will
                          suppress the GovernanceEventContractError.
            now:        Optional datetime for time comparison; defaults to UTC now.

        Raises:
            GovernanceEventContractError: If validation fails and no active
                                          waiver applies.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        # Gate only applies to governed event types
        if not self._is_governed_event(event_type):
            return

        # Gate only applies to events after activation date
        if now <= self._activation_date:
            return

        # Check actor_id presence and format
        actor_id = payload.get("actor_id") if payload else None

        if actor_id is None:
            failure_mode = GovernanceEventContractError.MISSING_ACTOR_ID
            self._raise_or_waive(failure_mode, event_type, payload, allow_waiver)
            return

        if not isinstance(actor_id, str) or not actor_id.strip():
            failure_mode = GovernanceEventContractError.INVALID_ACTOR_ID_FORMAT
            self._raise_or_waive(failure_mode, event_type, payload, allow_waiver)
            return

    def _is_governed_event(self, event_type: str) -> bool:
        """Return True if event_type is in the governed categories."""
        # Check by string value match against known event types
        from src.protocols.runtime.state.immutable_event_log import EventType

        # Governed events are exactly the event types in GOVERNANCE_EVENT_CATEGORIES.
        # This is an explicit closed set — we do NOT fall back to checking category.
        # This ensures the gate only applies to the 8 specific event types listed
        # in the architect design, not to all events in decision/action/override categories.
        return event_type in GOVERNANCE_EVENT_CATEGORIES

    def _raise_or_waive(
        self,
        failure_mode: str,
        event_type: str,
        payload: dict,
        allow_waiver: bool,
    ) -> None:
        """Raise or waive based on waiver registry state."""
        if allow_waiver and self._waiver_registry.is_waived(event_type):
            # Waiver applies — do not raise
            return

        raise GovernanceEventContractError(
            failure_mode=failure_mode,
            event_type=event_type,
            payload=payload,
            violation_code=UCL_GOV_001_VIOLATION,
        )


# ---------------------------------------------------------------------------
# Module-level singleton for convenience
# ---------------------------------------------------------------------------

_default_contract: Optional[GovernedEventContract] = None


def get_contract() -> GovernedEventContract:
    """Return the module-level GovernedEventContract singleton."""
    global _default_contract
    if _default_contract is None:
        _default_contract = GovernedEventContract()
    return _default_contract