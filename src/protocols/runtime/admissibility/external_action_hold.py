"""
WQ-207 — External Action Hold Pattern

Provides an execution-hold-and-confirm pattern for any execution path that
would cross the runtime boundary. Integrations register at bind time with
a rollback handler and a consequence window. The runtime holds the action,
surfaces it for approval, then proceeds or rolls back.

Zero-cost when no integrations are registered — the hold path short-circuits
on a dict lookup with no threads, no timers, no events created.

Does not modify proof_emitter.py. Emission is via an injected callable.

Authority: WQ-207
"""

from __future__ import annotations

import logging
import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from src.protocols.runtime.admissibility.construction_gates import UNCONSTRUCTABLE_UNOWNED_ACTION
from src.protocols.runtime.admissibility.speculative_language import SPECULATIVE_PATTERNS as _SPECULATIVE_PATTERNS

logger = logging.getLogger(__name__)


def _is_speculative(value: str) -> bool:
    """Return True if value contains speculative language patterns."""
    if not value:
        return True
    lower = value.lower()
    return any(pattern in lower for pattern in _SPECULATIVE_PATTERNS)


_ROLE_CACHE: set[str] = set()


def _resolve_role(role_name: str) -> bool:
    """
    Return True iff role_name is one of the roles defined in
    role_descriptions.md. Case-insensitive match on the role header.
    Loads the file once at module import.
    """
    if not _ROLE_CACHE:
        _load_role_descriptions()
    return role_name.lower().strip() in _ROLE_CACHE


def _load_role_descriptions() -> None:
    """Load role names from role_descriptions.md into _ROLE_CACHE."""
    global _ROLE_CACHE
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "knowledge" / "wiki" / "raw" / "role_descriptions.md"
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        import re
        headers = re.findall(r"^##\s+(.+)$", content, re.MULTILINE)
        for header in headers:
            normalized = header.strip().lower().replace("_", " ")
            _ROLE_CACHE.add(normalized)
    except FileNotFoundError:
        pass


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HoldResult:
    """
    Result of a hold attempt.

    Fields:
        skipped:  True when integration_id is not registered — zero-cost path,
                  no threads or timers were started.
        decision: 'confirmed' | 'denied' | None (when skipped=True).
        hold_id:  The hold identifier; None when skipped=True.
    """

    skipped: bool = False
    decision: Optional[str] = None
    hold_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Hold record
# ---------------------------------------------------------------------------


@dataclass
class ExternalActionHold:
    """
    Live record of a held external action.

    Mutable: _event and _decision are updated by confirm/deny/auto_deny.
    Not frozen — internal fields must be settable.
    """

    integration_id: str
    action_description: str
    consequence_window_seconds: float
    registered_at: str  # ISO8601 UTC
    hold_id: str  # secrets.token_hex(8)
    consequence_owner: str  # role that owns downstream consequences
    accountable_role: str   # role with policy authority
    ownership_basis: str    # non-speculative grounding
    _event: threading.Event = field(default_factory=threading.Event, repr=False)
    _decision: Dict[str, Optional[str]] = field(
        default_factory=lambda: {"result": None}, repr=False
    )


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class ExternalActionHoldRegistry:
    """
    Registry for external integration hold patterns.

    Integrations call register() at bind time. The runtime calls hold() on
    any action that would cross the runtime boundary. If the integration_id
    is not registered, hold() returns immediately (zero-cost).
    """

    def __init__(self) -> None:
        # Keyed by integration_id
        # Value: {'consequence_window_seconds': float, 'rollback_fn': Callable}
        self._registrations: Dict[str, Dict[str, Any]] = {}
        # Keyed by hold_id
        self._active_holds: Dict[str, ExternalActionHold] = {}
        self._lock = threading.Lock()
        self._emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(
        self,
        integration_id: str,
        consequence_window_seconds: float,
        rollback_fn: Callable[[ExternalActionHold], None],
        *,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
    ) -> None:
        """Register an external integration at bind time.

        Args:
            integration_id:             Unique identifier for the integration.
            consequence_window_seconds: Max seconds a held action waits before auto-deny.
            rollback_fn:                Undo callable — provided by the integration,
                                        not owned by the runtime. Signature:
                                        (hold: ExternalActionHold) -> None
            consequence_owner:          Role that owns downstream consequences (required).
            accountable_role:           Role with policy authority (required).
            ownership_basis:            Non-speculative grounding string (required).

        Raises:
            ValueError: If any of consequence_owner, accountable_role, or ownership_basis
                        is null/empty/unresolvable/speculative.
        """
        # Validate consequence ownership fields at registration time
        missing_fields: list[str] = []
        errors: list[str] = []

        if not consequence_owner or not consequence_owner.strip():
            missing_fields.append("consequence_owner")
        elif not _resolve_role(consequence_owner):
            errors.append(f"consequence_owner '{consequence_owner}' is not a resolvable role")

        if not accountable_role or not accountable_role.strip():
            missing_fields.append("accountable_role")
        elif not _resolve_role(accountable_role):
            errors.append(f"accountable_role '{accountable_role}' is not a resolvable role")

        if not ownership_basis or not ownership_basis.strip():
            missing_fields.append("ownership_basis")
        elif _is_speculative(ownership_basis):
            errors.append(f"ownership_basis contains speculative language: '{ownership_basis}'")

        if missing_fields or errors:
            detail = "; ".join(errors) if errors else "null/empty fields"
            raise ValueError(
                f"{UNCONSTRUCTABLE_UNOWNED_ACTION}: "
                f"integration_id={integration_id}, "
                f"missing_fields={missing_fields}, detail={detail}"
            )

        with self._lock:
            self._registrations[integration_id] = {
                "consequence_window_seconds": consequence_window_seconds,
                "rollback_fn": rollback_fn,
                "consequence_owner": consequence_owner,
                "accountable_role": accountable_role,
                "ownership_basis": ownership_basis,
            }
        logger.info(
            "External integration registered: %s (window=%.2fs, owner=%s)",
            integration_id,
            consequence_window_seconds,
            consequence_owner,
        )

    # ------------------------------------------------------------------
    # Emission
    # ------------------------------------------------------------------

    def set_emit_fn(self, emit_fn: Callable[[str, Dict[str, Any]], None]) -> None:
        """Inject an emission callable. Called by the gate after construction."""
        self._emit_fn = emit_fn

    def _emit(self, event_name: str, fields: Dict[str, Any]) -> None:
        """Emit an attestation event via the injected callable. No-op if unset."""
        if self._emit_fn is None:
            return
        try:
            self._emit_fn(event_name, fields)
        except Exception as exc:
            logger.warning("Emission failed for event %s: %s", event_name, exc)

    # ------------------------------------------------------------------
    # Hold lifecycle
    # ------------------------------------------------------------------

    def hold(self, integration_id: str, action_description: str) -> HoldResult:
        """
        Hold an external action for approval within the consequence window.

        Zero-cost early return when integration_id is not registered.

        Args:
            integration_id:    Must match a registered integration.
            action_description: Human-readable description of the action to hold.

        Returns:
            HoldResult with skipped=True if not registered, or decision='confirmed'/'denied'.
        """
        # Zero-cost standalone guarantee — dict lookup only, no threads/timers
        if integration_id not in self._registrations:
            return HoldResult(skipped=True)

        registration = self._registrations[integration_id]
        window = registration["consequence_window_seconds"]
        consequence_owner = registration["consequence_owner"]
        accountable_role = registration["accountable_role"]
        ownership_basis = registration["ownership_basis"]

        hold_id = secrets.token_hex(8)
        registered_at = datetime.now(timezone.utc).isoformat()

        hold = ExternalActionHold(
            integration_id=integration_id,
            action_description=action_description,
            consequence_window_seconds=window,
            registered_at=registered_at,
            hold_id=hold_id,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            ownership_basis=ownership_basis,
        )

        with self._lock:
            self._active_holds[hold_id] = hold

        self._emit(
            "external_action_held",
            {
                "hold_id": hold_id,
                "integration_id": integration_id,
                "action_description": action_description,
                "consequence_window_seconds": window,
                "held_at": registered_at,
                "consequence_owner": consequence_owner,
                "accountable_role": accountable_role,
                "ownership_basis": ownership_basis,
            },
        )

        # Start auto-deny timer
        timer = threading.Timer(window, self._auto_deny, [hold_id])
        timer.daemon = True
        timer.start()

        # Block until confirmed, denied, or timed out
        # +0.1s lets the timer fire and set the event before the wait times out
        hold._event.wait(timeout=window + 0.1)

        result = hold._decision["result"]
        if result is None:
            # Spurious wake — treat as denied
            result = "denied"

        with self._lock:
            self._active_holds.pop(hold_id, None)

        return HoldResult(skipped=False, decision=result, hold_id=hold_id)

    def _auto_deny(self, hold_id: str) -> None:
        """Timer callback — auto-deny when consequence window expires."""
        with self._lock:
            hold = self._active_holds.get(hold_id)
            if hold is None:
                # Already resolved (confirmed or explicitly denied)
                return
            hold._decision["result"] = "denied"

        hold._event.set()

        now = datetime.now(timezone.utc).isoformat()
        self._emit(
            "external_action_denied",
            {
                "hold_id": hold_id,
                "integration_id": hold.integration_id,
                "denied_at": now,
                "reason": "timeout",
            },
        )

        # Execute rollback — provided by integration, not owned by runtime
        registration = self._registrations.get(hold.integration_id)
        if registration:
            rollback_fn = registration["rollback_fn"]
            try:
                rollback_fn(hold)
            except Exception as exc:
                logger.warning(
                    "Rollback handler raised for %s hold_id=%s: %s",
                    hold.integration_id,
                    hold_id,
                    exc,
                )

        self._emit(
            "external_action_rolled_back",
            {
                "hold_id": hold_id,
                "integration_id": hold.integration_id,
                "rolled_back_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    def confirm(self, hold_id: str) -> None:
        """Confirm a held action — allows execution to proceed."""
        with self._lock:
            hold = self._active_holds.get(hold_id)
            if hold is None:
                logger.warning("confirm called for unknown or expired hold_id: %s", hold_id)
                return
            hold._decision["result"] = "confirmed"

        hold._event.set()

        self._emit(
            "external_action_confirmed",
            {
                "hold_id": hold_id,
                "integration_id": hold.integration_id,
                "confirmed_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    def deny(self, hold_id: str) -> None:
        """Explicitly deny a held action — triggers rollback."""
        with self._lock:
            hold = self._active_holds.get(hold_id)
            if hold is None:
                logger.warning("deny called for unknown or expired hold_id: %s", hold_id)
                return
            hold._decision["result"] = "denied"

        hold._event.set()

        now = datetime.now(timezone.utc).isoformat()
        self._emit(
            "external_action_denied",
            {
                "hold_id": hold_id,
                "integration_id": hold.integration_id,
                "denied_at": now,
                "reason": "explicit",
            },
        )

        # Execute rollback — provided by integration, not owned by runtime
        registration = self._registrations.get(hold.integration_id)
        if registration:
            rollback_fn = registration["rollback_fn"]
            try:
                rollback_fn(hold)
            except Exception as exc:
                logger.warning(
                    "Rollback handler raised for %s hold_id=%s: %s",
                    hold.integration_id,
                    hold_id,
                    exc,
                )

        self._emit(
            "external_action_rolled_back",
            {
                "hold_id": hold_id,
                "integration_id": hold.integration_id,
                "rolled_back_at": datetime.now(timezone.utc).isoformat(),
            },
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_HOLD_REGISTRY: ExternalActionHoldRegistry = ExternalActionHoldRegistry()


# ---------------------------------------------------------------------------
# Public API — thin wrappers over singleton
# ---------------------------------------------------------------------------


def register_integration(
    integration_id: str,
    consequence_window_seconds: float,
    rollback_fn: Callable,
    *,
    consequence_owner: str,
    accountable_role: str,
    ownership_basis: str,
) -> None:
    """
    Register an external integration at bind time.

    See ExternalActionHoldRegistry.register for full documentation.
    The three ownership fields are required keyword-only arguments.
    """
    _HOLD_REGISTRY.register(
        integration_id,
        consequence_window_seconds,
        rollback_fn,
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        ownership_basis=ownership_basis,
    )


def set_emit_fn(emit_fn: Callable[[str, Dict[str, Any]], None]) -> None:
    """Inject an emission callable into the registry singleton."""
    _HOLD_REGISTRY.set_emit_fn(emit_fn)


def hold_external_action(integration_id: str, action_description: str) -> HoldResult:
    """Hold an external action for approval. See ExternalActionHoldRegistry.hold."""
    return _HOLD_REGISTRY.hold(integration_id, action_description)


def confirm_hold(hold_id: str) -> None:
    """Confirm a held action. See ExternalActionHoldRegistry.confirm."""
    _HOLD_REGISTRY.confirm(hold_id)


def deny_hold(hold_id: str) -> None:
    """Deny a held action. See ExternalActionHoldRegistry.deny."""
    _HOLD_REGISTRY.deny(hold_id)
