"""WQ-300: Emergency Shutdown / Kill Switch (System Control Authority).

Provides:
- KillSwitch: current activation state per scope
- KillSwitchEvent: append-only audit log entry (immutable after creation)
- KillSwitchStore: thread-safe state + audit trail manager

Scope model:
- "global" — all governed execution halted
- "workflow:<id>" — specific workflow halted
- "org:<id>" — all workflows for an org halted

Authority:
- The store records who acted but does NOT perform authorization.
- Callers must validate admin authority before calling activate/deactivate.

Historical data:
- Activation blocks new execution only. No data is deleted or modified.

Reversibility:
- deactivate() restores normal execution for a scope.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# KillSwitchEvent — immutable audit record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KillSwitchEvent:
    """Append-only audit record for kill switch activations and deactivations."""

    event_id: str
    switch_id: str
    scope: str
    action: str              # "activate" | "deactivate"
    actor_id: str
    reason: str
    timestamp: str           # ISO8601 UTC

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "switch_id": self.switch_id,
            "scope": self.scope,
            "action": self.action,
            "actor_id": self.actor_id,
            "reason": self.reason,
            "timestamp": self.timestamp,
        }


# ---------------------------------------------------------------------------
# KillSwitch — current state per scope
# ---------------------------------------------------------------------------

@dataclass
class KillSwitch:
    """Represents the current activation state for a given scope."""

    switch_id: str               # Matches scope string for stable key
    scope: str                   # "global" | "workflow:<id>" | "org:<id>"
    activated: bool = False

    activated_by: Optional[str] = None
    activated_at: Optional[str] = None
    reason: Optional[str] = None

    deactivated_by: Optional[str] = None
    deactivated_at: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "switch_id": self.switch_id,
            "scope": self.scope,
            "activated": self.activated,
            "activated_by": self.activated_by,
            "activated_at": self.activated_at,
            "reason": self.reason,
            "deactivated_by": self.deactivated_by,
            "deactivated_at": self.deactivated_at,
        }


# ---------------------------------------------------------------------------
# KillSwitchStore
# ---------------------------------------------------------------------------

class KillSwitchStore:
    """Thread-safe store for KillSwitch state and audit events.

    Maintains:
    - One KillSwitch per scope (current state)
    - Append-only list of KillSwitchEvents (audit trail)

    Authorization:
    - This store does NOT validate actor_id against admin roles.
    - Callers are responsible for role validation before calling activate/deactivate.
    """

    def __init__(self) -> None:
        self._switches: Dict[str, KillSwitch] = {}
        self._events: List[KillSwitchEvent] = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Activation
    # ------------------------------------------------------------------ #

    def activate(self, scope: str, actor_id: str, reason: str) -> KillSwitchEvent:
        """Activate the kill switch for a scope.

        Creates or updates the KillSwitch record for this scope.
        Appends a KillSwitchEvent to the audit log.

        Args:
            scope:    Scope to halt ("global", "workflow:<id>", "org:<id>").
            actor_id: ID of the admin activating the switch.
            reason:   Required reason for activation.

        Returns:
            The KillSwitchEvent that was appended to the audit log.

        Raises:
            ValueError: if reason is empty.
        """
        if not reason or not reason.strip():
            raise ValueError("reason is required to activate a kill switch")

        now = _utc_now()
        event_id = f"kse_{uuid.uuid4().hex[:16]}"

        with self._lock:
            switch = self._switches.get(scope)
            if switch is None:
                switch = KillSwitch(switch_id=scope, scope=scope)
                self._switches[scope] = switch

            switch.activated = True
            switch.activated_by = actor_id
            switch.activated_at = now
            switch.reason = reason
            # Clear prior deactivation metadata on re-activation
            switch.deactivated_by = None
            switch.deactivated_at = None

            event = KillSwitchEvent(
                event_id=event_id,
                switch_id=scope,
                scope=scope,
                action="activate",
                actor_id=actor_id,
                reason=reason,
                timestamp=now,
            )
            self._events.append(event)

        return event

    # ------------------------------------------------------------------ #
    # WQ-325 — Gated entry point
    # ------------------------------------------------------------------ #

    def submit(self, envelope, *, sod_enforcer=None) -> "KillSwitchEvent":
        """
        Admit the envelope and call activate() with payload kwargs.

        Payload must carry: scope, actor_id, reason.
        """
        from src.protocols.runtime.isolation.input_gate import admit
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        return self.activate(
            scope=payload["scope"],
            actor_id=payload["actor_id"],
            reason=payload["reason"],
        )

    # ------------------------------------------------------------------ #
    # Deactivation (recovery)
    # ------------------------------------------------------------------ #

    def deactivate(self, scope: str, actor_id: str, reason: str) -> KillSwitchEvent:
        """Deactivate the kill switch for a scope (recovery path).

        Restores normal execution for the scope. Historical data is unaffected.
        Appends a KillSwitchEvent to the audit log.

        Args:
            scope:    Scope to restore.
            actor_id: ID of the admin deactivating the switch.
            reason:   Required reason for deactivation.

        Returns:
            The KillSwitchEvent that was appended to the audit log.

        Raises:
            ValueError: if reason is empty, or if scope was not previously activated.
        """
        if not reason or not reason.strip():
            raise ValueError("reason is required to deactivate a kill switch")

        now = _utc_now()
        event_id = f"kse_{uuid.uuid4().hex[:16]}"

        with self._lock:
            switch = self._switches.get(scope)
            if switch is None or not switch.activated:
                raise ValueError(
                    f"Cannot deactivate kill switch for scope '{scope}': "
                    "not currently active"
                )

            switch.activated = False
            switch.deactivated_by = actor_id
            switch.deactivated_at = now

            event = KillSwitchEvent(
                event_id=event_id,
                switch_id=scope,
                scope=scope,
                action="deactivate",
                actor_id=actor_id,
                reason=reason,
                timestamp=now,
            )
            self._events.append(event)

        return event

    # ------------------------------------------------------------------ #
    # State checks
    # ------------------------------------------------------------------ #

    def is_active(self, scope: str) -> bool:
        """Return True if the kill switch is currently active for the given scope.

        Also returns True if the global kill switch is active (regardless of scope).
        """
        with self._lock:
            # Check global switch first
            global_switch = self._switches.get("global")
            if global_switch and global_switch.activated:
                return True
            # Check specific scope
            switch = self._switches.get(scope)
            return switch.activated if switch else False

    def get_state(self, scope: str) -> Optional[KillSwitch]:
        """Return the current KillSwitch state for a scope, or None if never set."""
        with self._lock:
            return self._switches.get(scope)

    def get_events(self, scope: Optional[str] = None) -> List[KillSwitchEvent]:
        """Return audit events, optionally filtered by scope."""
        with self._lock:
            events = list(self._events)
        if scope is not None:
            events = [e for e in events if e.scope == scope]
        return events

    def list_active_scopes(self) -> List[str]:
        """Return all scopes that currently have an active kill switch."""
        with self._lock:
            return [
                s.scope for s in self._switches.values()
                if s.activated
            ]
