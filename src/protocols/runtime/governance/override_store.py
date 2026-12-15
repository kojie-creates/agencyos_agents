"""
Override Store — WQ-237.

Persists OverrideRequest records and supports status transitions:
  PENDING -> APPROVED, PENDING -> REJECTED,
  APPROVED -> APPLIED, APPROVED -> EXPIRED/BLOCKED.

References:
- runtime/governance/override_request.py — schema
- context/governance/authority_legitimacy_contract.md — approver pre-adjudication
- context/governance/governance_decision_binding_contract.md — governance_action enum
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

from src.protocols.runtime.governance.override_request import (
    ApproverAuthorityContext,
    OverrideClassification,
    OverrideRequest,
    OverrideStatus,
    validate_override_request,
)


class OverrideStore:
    """
    Thread-safe in-memory + file-backed store for OverrideRequest records.

    Supports:
    - Create (request an override)
    - Status transitions with validation
    - Retrieval by override_id
    - List all overrides for a target_workflow_id or target_trace_id
    """

    def __init__(self, store_path: str | Path | None = None) -> None:
        self._store: dict[str, OverrideRequest] = {}
        self._lock = threading.Lock()
        self._store_path = Path(store_path) if store_path else None
        if self._store_path:
            self._load()

    # ------------------------------------------------------------------ #
    # Persistence helpers
    # ------------------------------------------------------------------ #

    def _load(self) -> None:
        """Load overrides from file (idempotent on read)."""
        if not self._store_path or not self._store_path.exists():
            return
        with open(self._store_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for override_id, record in data.items():
            self._store[override_id] = _dict_to_override(record)

    def _save(self) -> None:
        """Persist overrides to file."""
        if not self._store_path:
            return
        data = {oid: _override_to_dict(o) for oid, o in self._store.items()}
        with open(self._store_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)

    # ------------------------------------------------------------------ #
    # CRUD
    # ------------------------------------------------------------------ #

    def create(self, request: OverrideRequest) -> list[str]:
        """
        Store a new OverrideRequest.

        Returns list of validation errors (empty = valid).
        """
        errors = validate_override_request(request)
        if errors:
            return errors

        with self._lock:
            self._store[request.override_id] = request
            self._save()
        return []

    def submit(self, envelope, *, sod_enforcer=None) -> list[str]:
        """
        WQ-325 — Gated entry point.

        Admit the envelope and record the override request. Payload must be a
        serialized OverrideRequest dict (same shape as _override_to_dict
        produces). Returns the same validation-error list as create().
        """
        from src.protocols.runtime.isolation.input_gate import admit
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        request = _dict_to_override(payload)
        return self.create(request)

    def get(self, override_id: str) -> Optional[OverrideRequest]:
        """Retrieve an override by ID."""
        with self._lock:
            return self._store.get(override_id)

    def list_by_workflow(self, target_workflow_id: str) -> list[OverrideRequest]:
        """List all overrides targeting a workflow."""
        with self._lock:
            return [o for o in self._store.values() if o.target_workflow_id == target_workflow_id]

    def list_by_trace(self, target_trace_id: str) -> list[OverrideRequest]:
        """List all overrides targeting a trace."""
        with self._lock:
            return [o for o in self._store.values() if o.target_trace_id == target_trace_id]

    def list_all(self) -> list[OverrideRequest]:
        """List all override records."""
        with self._lock:
            return list(self._store.values())

    # ------------------------------------------------------------------ #
    # Status transitions
    # ------------------------------------------------------------------ #

    def approve(
        self,
        override_id: str,
        approver_context: ApproverAuthorityContext,
        governance_decision_id: str,
    ) -> tuple[bool, str]:
        """
        Transition PENDING -> APPROVED.

        Requires approver_context (authority must be pre-adjudicated as legitimate
        per authority_legitimacy_contract.md). Caller must validate legitimacy
        BEFORE calling approve.

        Returns (success, error_message).
        """
        with self._lock:
            override = self._store.get(override_id)
            if not override:
                return False, f"Override {override_id} not found"
            if override.status != OverrideStatus.PENDING:
                return False, f"Cannot approve override in status {override.status.value}"

            # Approver context required (must be pre-adjudicated by caller)
            if approver_context is None:
                return False, "approver_context is required for APPROVED status"

            override.status = OverrideStatus.APPROVED
            override.approver_context = approver_context
            override.governance_decision_id = governance_decision_id
            self._save()
        return True, ""

    def reject(self, override_id: str) -> tuple[bool, str]:
        """
        Transition PENDING -> REJECTED.
        Returns (success, error_message).
        """
        with self._lock:
            override = self._store.get(override_id)
            if not override:
                return False, f"Override {override_id} not found"
            if override.status != OverrideStatus.PENDING:
                return False, f"Cannot reject override in status {override.status.value}"
            override.status = OverrideStatus.REJECTED
            self._save()
        return True, ""

    def apply(self, override_id: str) -> tuple[bool, str]:
        """
        Transition APPROVED -> APPLIED.
        Called at apply-time after expiration check passes.
        Returns (success, error_message).
        """
        with self._lock:
            override = self._store.get(override_id)
            if not override:
                return False, f"Override {override_id} not found"
            if override.status != OverrideStatus.APPROVED:
                return False, f"Cannot apply override in status {override.status.value}"
            override.status = OverrideStatus.APPLIED
            override.applied_at = _utc_now()
            self._save()
        return True, ""

    def expire(self, override_id: str) -> tuple[bool, str]:
        """
        Transition APPROVED -> EXPIRED.
        Called at apply-time when expires_at has passed.
        Returns (success, error_message).
        """
        with self._lock:
            override = self._store.get(override_id)
            if not override:
                return False, f"Override {override_id} not found"
            if override.status != OverrideStatus.APPROVED:
                return False, f"Cannot expire override in status {override.status.value}"
            override.status = OverrideStatus.EXPIRED
            self._save()
        return True, ""

    def block(
        self, override_id: str, supersedes_decision_id: str
    ) -> tuple[bool, str]:
        """
        Transition APPROVED -> BLOCKED.
        Called at apply-time when an expired override is explicitly re-blocked
        via a new governance_decision with governance_action: block.
        Records supersedes_decision_id for the block chain.
        Returns (success, error_message).
        """
        with self._lock:
            override = self._store.get(override_id)
            if not override:
                return False, f"Override {override_id} not found"
            if override.status != OverrideStatus.APPROVED:
                return False, f"Cannot block override in status {override.status.value}"
            override.status = OverrideStatus.BLOCKED
            override.supersedes_decision_id = supersedes_decision_id
            self._save()
        return True, ""


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def _override_to_dict(o: OverrideRequest) -> dict:
    """Serialize OverrideRequest to dict for JSON persistence."""
    return {
        "override_id": o.override_id,
        "governance_decision_id": o.governance_decision_id,
        "requesting_actor_id": o.requesting_actor_id,
        "reason": o.reason,
        "classification": o.classification.value if o.classification else None,
        "requested_at": o.requested_at,
        "target_trace_id": o.target_trace_id,
        "target_workflow_id": o.target_workflow_id,
        "target_state_id": o.target_state_id,
        "expires_at": o.expires_at,
        "applied_at": o.applied_at,
        "approver_context": _approver_to_dict(o.approver_context) if o.approver_context else None,
        "status": o.status.value,
        "supersedes_decision_id": o.supersedes_decision_id,
        "original_decision_id": o.original_decision_id,
    }


def _approver_to_dict(ctx: ApproverAuthorityContext) -> dict:
    """Serialize ApproverAuthorityContext to dict."""
    return {
        "actor_id": ctx.actor_id,
        "state_id": ctx.state_id,
        "authority_basis": ctx.authority_basis,
        "provenance_chain": list(ctx.provenance_chain),
        "context_scope": ctx.context_scope,
        "issued_at": ctx.issued_at,
        "expires_at": ctx.expires_at,
        "continuity_rule": ctx.continuity_rule,
        "revocation_status": ctx.revocation_status,
        "supersession_status": ctx.supersession_status,
    }


def _dict_to_approver(data: dict) -> ApproverAuthorityContext:
    """Deserialize ApproverAuthorityContext from dict."""
    return ApproverAuthorityContext(
        actor_id=data["actor_id"],
        state_id=data["state_id"],
        authority_basis=data["authority_basis"],
        provenance_chain=tuple(data["provenance_chain"]),
        context_scope=data["context_scope"],
        issued_at=data["issued_at"],
        expires_at=data.get("expires_at"),
        continuity_rule=data["continuity_rule"],
        revocation_status=data["revocation_status"],
        supersession_status=data["supersession_status"],
    )


def _dict_to_override(data: dict) -> OverrideRequest:
    """Deserialize OverrideRequest from dict."""
    raw_classification = data.get("classification")
    return OverrideRequest(
        override_id=data["override_id"],
        governance_decision_id=data.get("governance_decision_id"),
        requesting_actor_id=data["requesting_actor_id"],
        reason=data["reason"],
        classification=OverrideClassification(raw_classification) if raw_classification else None,
        requested_at=data["requested_at"],
        target_trace_id=data["target_trace_id"],
        target_workflow_id=data["target_workflow_id"],
        target_state_id=data["target_state_id"],
        expires_at=data["expires_at"],
        applied_at=data.get("applied_at"),
        approver_context=_dict_to_approver(data["approver_context"]) if data.get("approver_context") else None,
        status=OverrideStatus(data["status"]),
        supersedes_decision_id=data.get("supersedes_decision_id"),
        original_decision_id=data["original_decision_id"],
    )


def _utc_now() -> str:
    """Return current UTC time in ISO8601 format."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
