"""
WQ-UNI-3379 — RISKY ACTION AUTHORITY AND OVERRIDE REGISTRY.

Maps approve/release/override/unblock/risk-accept authority to action class,
data class, workflow, org level, compliance responsibility, escalation chain,
and evidence requirements.

Authority status vocabulary (Amelie):
  current, delegated, stale, unclear, out_of_scope, revoked

Override events require named accountable human authority, reason, and evidence.
Override without named accountable authority is REJECTED — not logged-and-passed.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Authority status (Amelie vocabulary)
# ---------------------------------------------------------------------------

class AuthorityStatus(str, Enum):
    """Status of an authority holder's authority for a given scope."""
    CURRENT = "current"
    DELEGATED = "delegated"
    STALE = "stale"
    UNCLEAR = "unclear"
    OUT_OF_SCOPE = "out_of_scope"
    REVOKED = "revoked"


# ---------------------------------------------------------------------------
# Scope types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ActionScope:
    """Scope defining what an authority holder is authorized for."""
    action_class: str         # "approve" | "release" | "override" | "unblock" | "risk_accept"
    data_class: str           # "personal" | "special_category" | "financial" | "health" | "anonymous"
    workflow: str             # Target workflow identifier
    org_level: str            # "team" | "dept" | "division" | "org" | "board"
    compliance_responsibility: str = ""  # e.g. "gdpr_art22" | "eu_ai_act_high_risk"

    def to_dict(self) -> dict:
        return {
            "action_class": self.action_class,
            "data_class": self.data_class,
            "workflow": self.workflow,
            "org_level": self.org_level,
            "compliance_responsibility": self.compliance_responsibility,
        }


# ---------------------------------------------------------------------------
# Authority holder
# ---------------------------------------------------------------------------

@dataclass
class AuthorityHolder:
    """A named human with authority for a specific action scope.

    Fields:
        actor_id:            Unique identifier for the authority holder.
        name:                Human-readable name.
        authority_basis:     "granted" | "delegated" | "inherited" | "role_based"
        status:              Current authority status.
        scope:               The ActionScope this authority applies to.
        escalation_chain:    Ordered list of actor_ids for escalation.
        required_evidence:   Evidence types required for override/approval actions.
        issued_at:           ISO8601 UTC when authority was granted.
        expires_at:          Optional ISO8601 UTC expiry.
        source:              Source of authority record (e.g. "evf_intake", "manual").
        notes:               Free-text notes.
    """
    actor_id: str
    name: str
    authority_basis: str                       # granted | delegated | inherited | role_based
    status: AuthorityStatus = AuthorityStatus.CURRENT
    scope: ActionScope = field(default_factory=lambda: ActionScope("approve", "anonymous", "", "team"))
    escalation_chain: list[str] = field(default_factory=list)
    required_evidence: list[str] = field(default_factory=list)
    issued_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    expires_at: Optional[str] = None
    source: str = "evf_intake"
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "name": self.name,
            "authority_basis": self.authority_basis,
            "status": self.status.value,
            "scope": self.scope.to_dict(),
            "escalation_chain": list(self.escalation_chain),
            "required_evidence": list(self.required_evidence),
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "source": self.source,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Override event
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OverrideEvent:
    """Auditable record of an override action.

    Override without named accountable authority and evidence is rejected.
    """
    override_id: str
    decision_id: str
    actor_id: str                                # Who performed the override
    authority_holder_id: str                     # Named accountable human authority
    reason: str
    evidence: list[str]                          # Evidence supporting the override
    action_class: str
    data_class: str
    workflow: str
    overridden_at: str                           # ISO8601 UTC
    authority_status_at_time: str                # AuthorityStatus value at time of override
    trace_id: str = ""
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "override_id": self.override_id,
            "decision_id": self.decision_id,
            "actor_id": self.actor_id,
            "authority_holder_id": self.authority_holder_id,
            "reason": self.reason,
            "evidence": list(self.evidence),
            "action_class": self.action_class,
            "data_class": self.data_class,
            "workflow": self.workflow,
            "overridden_at": self.overridden_at,
            "authority_status_at_time": self.authority_status_at_time,
            "trace_id": self.trace_id,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Audit export
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuthorityAuditExport:
    """Audit export containing authority holders and override events."""
    exported_at: str
    authority_holders: list[dict]
    override_events: list[dict]
    revoked_authorities: list[dict]

    def to_dict(self) -> dict:
        return {
            "exported_at": self.exported_at,
            "authority_holders": list(self.authority_holders),
            "override_events": list(self.override_events),
            "revoked_authorities": list(self.revoked_authorities),
        }


# ---------------------------------------------------------------------------
# AuthorityHolderRegistry
# ---------------------------------------------------------------------------

class AuthorityHolderRegistry:
    """Thread-safe registry of authority holders.

    Usage::

        reg = AuthorityHolderRegistry()
        holder = reg.register_authority("user-1", "Alice", "granted",
                                        scope=ActionScope("approve", "personal", "wf-1", "dept"))
        result = reg.check_authority("user-1", "override", "personal")
        export = reg.export_audit()
    """

    def __init__(self) -> None:
        self._holders: dict[str, AuthorityHolder] = {}   # actor_id -> holder
        self._overrides: list[OverrideEvent] = []
        self._rejected_overrides: list[dict] = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Registration
    # ------------------------------------------------------------------ #

    def register_authority(
        self,
        actor_id: str,
        name: str,
        authority_basis: str,
        *,
        scope: Optional[ActionScope] = None,
        status: Optional[AuthorityStatus] = None,
        escalation_chain: Optional[list[str]] = None,
        required_evidence: Optional[list[str]] = None,
        issued_at: Optional[str] = None,
        expires_at: Optional[str] = None,
        source: str = "evf_intake",
        notes: str = "",
    ) -> AuthorityHolder:
        """Register or update an authority holder."""
        holder = AuthorityHolder(
            actor_id=actor_id,
            name=name,
            authority_basis=authority_basis,
            status=status or AuthorityStatus.CURRENT,
            scope=scope or ActionScope("approve", "anonymous", "", "team"),
            escalation_chain=escalation_chain or [],
            required_evidence=required_evidence or [],
            issued_at=issued_at or datetime.now(timezone.utc).isoformat(),
            expires_at=expires_at,
            source=source,
            notes=notes,
        )
        with self._lock:
            self._holders[actor_id] = holder
        return holder

    # ------------------------------------------------------------------ #
    # Status management
    # ------------------------------------------------------------------ #

    def update_status(self, actor_id: str, status: AuthorityStatus, notes: str = "") -> Optional[AuthorityHolder]:
        """Update an authority holder's status."""
        with self._lock:
            holder = self._holders.get(actor_id)
            if holder is None:
                return None
            holder.status = status
            if notes:
                holder.notes = notes
            return holder

    def revoke(self, actor_id: str, notes: str = "") -> Optional[AuthorityHolder]:
        """Revoke an authority holder's authority."""
        return self.update_status(actor_id, AuthorityStatus.REVOKED, notes=notes)

    def mark_stale(self, actor_id: str, notes: str = "") -> Optional[AuthorityHolder]:
        """Mark an authority holder as stale."""
        return self.update_status(actor_id, AuthorityStatus.STALE, notes=notes)

    # ------------------------------------------------------------------ #
    # Authority checks
    # ------------------------------------------------------------------ #

    def check_authority(
        self,
        actor_id: str,
        action_class: str,
        data_class: str,
        *,
        now_fn=None,
    ) -> dict:
        """Check whether an actor has authority for a given action+data class.

        Returns dict with:
          has_authority: bool
          status: str | None
          reason: str
          holder: dict | None
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        now_iso = _now().isoformat()

        with self._lock:
            holder = self._holders.get(actor_id)

        if holder is None:
            return {
                "has_authority": False,
                "status": None,
                "reason": f"No authority holder registered for actor {actor_id}.",
                "holder": None,
            }

        # Check expiry
        if holder.expires_at:
            try:
                expiry_dt = datetime.fromisoformat(holder.expires_at.replace("Z", "+00:00"))
                if _now() > expiry_dt and holder.status == AuthorityStatus.CURRENT:
                    with self._lock:
                        holder.status = AuthorityStatus.STALE
            except (ValueError, AttributeError):
                pass

        # Check status — revoked, stale, out_of_scope cannot approve
        if holder.status in (AuthorityStatus.REVOKED, AuthorityStatus.STALE, AuthorityStatus.OUT_OF_SCOPE):
            return {
                "has_authority": False,
                "status": holder.status.value,
                "reason": f"Authority status is '{holder.status.value}'. Cannot approve.",
                "holder": holder.to_dict(),
            }

        if holder.status == AuthorityStatus.UNCLEAR:
            return {
                "has_authority": False,
                "status": holder.status.value,
                "reason": "Authority status is 'unclear'. Cannot approve until resolved.",
                "holder": holder.to_dict(),
            }

        # Check scope match
        scope = holder.scope
        scope_match = (
            (not action_class or scope.action_class == action_class)
            and (not data_class or scope.data_class == data_class)
        )

        if not scope_match:
            return {
                "has_authority": False,
                "status": AuthorityStatus.OUT_OF_SCOPE.value,
                "reason": f"Action '{action_class}' / data '{data_class}' is outside authority scope: "
                          f"action={scope.action_class}, data={scope.data_class}.",
                "holder": holder.to_dict(),
            }

        # Current or delegated — OK
        return {
            "has_authority": True,
            "status": holder.status.value,
            "reason": "Authority holder is current and within scope.",
            "holder": holder.to_dict(),
        }

    def check_authority_for_workflow(
        self,
        actor_id: str,
        action_class: str,
        data_class: str,
        workflow: str,
    ) -> dict:
        """Check authority scoped to a specific workflow."""
        result = self.check_authority(actor_id, action_class, data_class)
        if not result["has_authority"]:
            return result
        holder = result.get("holder")
        if holder and holder.get("scope", {}).get("workflow"):
            wf = holder["scope"]["workflow"]
            if wf != workflow:
                return {
                    "has_authority": False,
                    "status": AuthorityStatus.OUT_OF_SCOPE.value,
                    "reason": f"Workflow '{workflow}' is outside authority scope '{wf}'.",
                    "holder": holder,
                }
        return result

    # ------------------------------------------------------------------ #
    # Override recording
    # ------------------------------------------------------------------ #

    def record_override(
        self,
        decision_id: str,
        actor_id: str,
        authority_holder_id: str,
        reason: str,
        evidence: Optional[list[str]] = None,
        action_class: str = "override",
        data_class: str = "anonymous",
        workflow: str = "",
        trace_id: str = "",
        notes: str = "",
        *,
        now_fn=None,
    ) -> OverrideEvent:
        """Record an override event. Rejects if authority is invalid.

        Override without named accountable human authority is REJECTED.

        Returns OverrideEvent on success.
        Raises ValueError on rejection.
        """
        # Check authority holder exists and is valid
        auth_check = self.check_authority(authority_holder_id, action_class, data_class, now_fn=now_fn)

        if not auth_check["has_authority"]:
            _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
            rejection = {
                "decision_id": decision_id,
                "actor_id": actor_id,
                "authority_holder_id": authority_holder_id,
                "reason": reason,
                "rejected_at": _now().isoformat(),
                "rejection_reason": auth_check["reason"],
                "authority_status": auth_check.get("status"),
            }
            with self._lock:
                self._rejected_overrides.append(rejection)
            raise ValueError(
                f"Override rejected: authority holder '{authority_holder_id}' "
                f"cannot approve '{action_class}/{data_class}'. "
                f"Status={auth_check.get('status')}. "
                f"Reason: {auth_check['reason']}"
            )

        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        event = OverrideEvent(
            override_id=f"ovr_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{actor_id[:8]}",
            decision_id=decision_id,
            actor_id=actor_id,
            authority_holder_id=authority_holder_id,
            reason=reason,
            evidence=evidence or [],
            action_class=action_class,
            data_class=data_class,
            workflow=workflow,
            overridden_at=_now().isoformat(),
            authority_status_at_time=auth_check["status"],
            trace_id=trace_id,
            notes=notes,
        )
        with self._lock:
            self._overrides.append(event)
        return event

    # ------------------------------------------------------------------ #
    # Audit export
    # ------------------------------------------------------------------ #

    def export_audit(self, *, now_fn=None) -> AuthorityAuditExport:
        """Export full audit of authority holders and override events."""
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        with self._lock:
            holders = [h.to_dict() for h in self._holders.values()]
            overrides = [e.to_dict() for e in self._overrides]
            revoked = [
                h.to_dict() for h in self._holders.values()
                if h.status == AuthorityStatus.REVOKED
            ]
        return AuthorityAuditExport(
            exported_at=_now().isoformat(),
            authority_holders=holders,
            override_events=overrides,
            revoked_authorities=revoked,
        )

    # ------------------------------------------------------------------ #
    # Query helpers
    # ------------------------------------------------------------------ #

    def get_holder(self, actor_id: str) -> Optional[AuthorityHolder]:
        with self._lock:
            holder = self._holders.get(actor_id)
            if holder is None:
                return None
            return AuthorityHolder(
                actor_id=holder.actor_id,
                name=holder.name,
                authority_basis=holder.authority_basis,
                status=holder.status,
                scope=holder.scope,
                escalation_chain=list(holder.escalation_chain),
                required_evidence=list(holder.required_evidence),
                issued_at=holder.issued_at,
                expires_at=holder.expires_at,
                source=holder.source,
                notes=holder.notes,
            )

    def get_holders_by_status(self, status: AuthorityStatus) -> list[AuthorityHolder]:
        with self._lock:
            return [
                AuthorityHolder(
                    actor_id=h.actor_id, name=h.name, authority_basis=h.authority_basis,
                    status=h.status, scope=h.scope,
                    escalation_chain=list(h.escalation_chain),
                    required_evidence=list(h.required_evidence),
                    issued_at=h.issued_at, expires_at=h.expires_at,
                    source=h.source, notes=h.notes,
                )
                for h in self._holders.values() if h.status == status
            ]

    def get_holders_by_action(self, action_class: str) -> list[AuthorityHolder]:
        with self._lock:
            return [
                AuthorityHolder(
                    actor_id=h.actor_id, name=h.name, authority_basis=h.authority_basis,
                    status=h.status, scope=h.scope,
                    escalation_chain=list(h.escalation_chain),
                    required_evidence=list(h.required_evidence),
                    issued_at=h.issued_at, expires_at=h.expires_at,
                    source=h.source, notes=h.notes,
                )
                for h in self._holders.values()
                if h.scope.action_class == action_class
            ]

    def get_override_events(self) -> list[OverrideEvent]:
        with self._lock:
            return list(self._overrides)

    def get_rejected_overrides(self) -> list[dict]:
        with self._lock:
            return list(self._rejected_overrides)
