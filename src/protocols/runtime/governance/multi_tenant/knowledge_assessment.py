"""
WQ-UNI-3380 — HUMAN GUARDRAILS KNOWLEDGE ASSESSMENT.

Multi-tenant knowledge state tracking and gate enforcement.
Per-user, per-role, per-policy acknowledgement and training status.
Fail-closed gate: authority decisions (3379) and AI invocations (3378)
must consult knowledge state and block when stale.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import UUID


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class KnowledgeState(str, Enum):
    """Knowledge state lifecycle: valid, stale, expired, revoked."""
    VALID = "valid"
    STALE = "stale"
    EXPIRED = "expired"
    REVOKED = "revoked"


class AuthorityKind(str, Enum):
    """Authority kinds from WQ-UNI-3379 authority_grant."""
    APPROVE = "approve"
    RELEASE = "release"
    OVERRIDE = "override"
    UNBLOCK = "unblock"
    ACCEPT_RISK = "accept_risk"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class KnowledgeStale(Exception):
    """One or more matching knowledge_state rows are not state=valid."""


class KnowledgeMissing(Exception):
    """No knowledge_state row exists for a required policy."""


class CrossTenantDenied(Exception):
    """Cross-tenant query denied per tenant isolation invariant."""


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class KnowledgeStateRow:
    """In-memory representation of a knowledge_state row per §3.7 schema."""
    id: UUID
    tenant_id: UUID
    user_operator_id: UUID
    role_id: UUID
    policy_id: UUID
    required_for_action_class: Optional[str] = None
    required_for_authority: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    training_completed_at: Optional[datetime] = None
    assessment_passed_at: Optional[datetime] = None
    state: KnowledgeState = KnowledgeState.VALID
    state_reason: Optional[str] = None
    next_recalibration_due: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Store (in-memory, tenant-scoped)
# ---------------------------------------------------------------------------

class KnowledgeStateStore:
    """In-memory store for knowledge_state rows.

    Enforces tenant isolation: cross-tenant access raises CrossTenantDenied.
    Unique constraint: (tenant_id, user_operator_id, role_id, policy_id).
    """

    def __init__(self) -> None:
        self._rows: dict[UUID, KnowledgeStateRow] = {}
        self._operator_tenants: dict[UUID, UUID] = {}

    def register_operator(self, operator_id: UUID, tenant_id: UUID) -> None:
        """Register which tenant an operator belongs to."""
        self._operator_tenants[operator_id] = tenant_id

    def _check_tenant_access(
        self, tenant_id: UUID, operator_id: UUID
    ) -> None:
        """Raise CrossTenantDenied if operator belongs to a different tenant."""
        registered_tenant = self._operator_tenants.get(operator_id)
        if registered_tenant is not None and registered_tenant != tenant_id:
            raise CrossTenantDenied(
                f"Operator {operator_id} belongs to tenant {registered_tenant}, "
                f"not {tenant_id}"
            )

    def insert(self, row: KnowledgeStateRow) -> None:
        """Insert a row. Raises ValueError on unique constraint violation."""
        for existing in self._rows.values():
            if (
                existing.tenant_id == row.tenant_id
                and existing.user_operator_id == row.user_operator_id
                and existing.role_id == row.role_id
                and existing.policy_id == row.policy_id
            ):
                raise ValueError(
                    f"Duplicate knowledge_state row for "
                    f"tenant={row.tenant_id} operator={row.user_operator_id} "
                    f"role={row.role_id} policy={row.policy_id}"
                )
        self._rows[row.id] = row

    def query(
        self,
        *,
        tenant_id: Optional[UUID] = None,
        user_operator_id: Optional[UUID] = None,
        role_id: Optional[UUID] = None,
        policy_id: Optional[UUID] = None,
        action_class: Optional[str] = None,
        authority_kind: Optional[str] = None,
    ) -> list[KnowledgeStateRow]:
        """Query rows. All parameters are optional filters."""
        results: list[KnowledgeStateRow] = []
        for row in self._rows.values():
            if tenant_id is not None and row.tenant_id != tenant_id:
                continue
            if (
                user_operator_id is not None
                and row.user_operator_id != user_operator_id
            ):
                continue
            if role_id is not None and row.role_id != role_id:
                continue
            if policy_id is not None and row.policy_id != policy_id:
                continue
            if (
                action_class is not None
                and row.required_for_action_class != action_class
            ):
                continue
            if (
                authority_kind is not None
                and row.required_for_authority != authority_kind
            ):
                continue
            results.append(row)
        return results

    def update_state(
        self,
        row_id: UUID,
        state: KnowledgeState,
        reason: Optional[str] = None,
    ) -> None:
        """Update state of a row by id."""
        row = self._rows.get(row_id)
        if row is None:
            raise KeyError(f"No knowledge_state row with id {row_id}")
        row.state = state
        if reason is not None:
            row.state_reason = reason

    def delete(self, row_id: UUID) -> None:
        """Delete a row by id."""
        del self._rows[row_id]


# ---------------------------------------------------------------------------
# Default store instance
# ---------------------------------------------------------------------------

_default_store = KnowledgeStateStore()


# ---------------------------------------------------------------------------
# Interface: Knowledge gate (§4.3)
# ---------------------------------------------------------------------------

def assert_knowledge_current(
    *,
    tenant_id: UUID,
    operator_id: UUID,
    role_id: UUID,
    action_class: Optional[str] = None,
    authority_kind: Optional[str] = None,
    store: Optional[KnowledgeStateStore] = None,
) -> None:
    """Fail-closed if user knowledge for matching policies is not valid.

    Per §4.3: queries knowledge_state for rows matching the operator, role,
    and optional action_class / authority_kind filters. Raises if any are
    not state=valid. Raises KnowledgeMissing if no matching rows exist.

    Args:
        tenant_id: Tenant scope for the query.
        operator_id: The operator whose knowledge to check.
        role_id: The role the operator is acting under.
        action_class: Optional filter — gate enforced on matching action classes.
        authority_kind: Optional filter — gate enforced on matching authority kinds.
        store: Override store (for testing). Defaults to module-level instance.

    Raises:
        KnowledgeStale: One or more matching rows are not state=valid.
        KnowledgeMissing: No knowledge_state rows match the criteria.
        CrossTenantDenied: Operator belongs to a different tenant.
    """
    _store = store if store is not None else _default_store
    _store._check_tenant_access(tenant_id, operator_id)

    rows = _store.query(
        tenant_id=tenant_id,
        user_operator_id=operator_id,
        role_id=role_id,
        action_class=action_class,
        authority_kind=authority_kind,
    )

    if not rows:
        raise KnowledgeMissing(
            f"No knowledge_state row for operator={operator_id} "
            f"role={role_id} tenant={tenant_id}"
        )

    stale_rows = [r for r in rows if r.state != KnowledgeState.VALID]
    if stale_rows:
        states = {r.state.value for r in stale_rows}
        raise KnowledgeStale(
            f"Knowledge not valid for operator={operator_id}: "
            f"{len(stale_rows)} row(s) in state(s) {states}"
        )


# ---------------------------------------------------------------------------
# Interface: Recalibration (§3.8)
# ---------------------------------------------------------------------------

def recalibrate(
    *,
    trigger: str,
    tenant_id: UUID,
    policy_id: Optional[UUID] = None,
    user_operator_id: Optional[UUID] = None,
    old_role_id: Optional[UUID] = None,
    new_role_id: Optional[UUID] = None,
    store: Optional[KnowledgeStateStore] = None,
) -> None:
    """Recalibrate knowledge_state rows per §3.8 trigger table.

    Triggers:
        - policy_revision: All rows matching policy_id -> stale.
        - role_change: old_role rows -> revoked, new_role rows -> stale.
        - scheduled_expiry: Rows past next_recalibration_due -> expired.

    Args:
        trigger: One of 'policy_revision', 'role_change', 'scheduled_expiry'.
        tenant_id: Tenant scope.
        policy_id: Required for policy_revision trigger.
        user_operator_id: Required for role_change trigger.
        old_role_id: Role being departed (revoked).
        new_role_id: Role being entered (stale until re-acknowledged).
        store: Override store (for testing). Defaults to module-level instance.
    """
    _store = store if store is not None else _default_store

    if trigger == "policy_revision":
        if policy_id is None:
            raise ValueError("policy_id is required for policy_revision trigger")
        rows = _store.query(tenant_id=tenant_id, policy_id=policy_id)
        for row in rows:
            _store.update_state(
                row.id, KnowledgeState.STALE, "Policy revision"
            )

    elif trigger == "role_change":
        if user_operator_id is None:
            raise ValueError(
                "user_operator_id is required for role_change trigger"
            )
        if old_role_id is not None:
            old_rows = _store.query(
                tenant_id=tenant_id,
                user_operator_id=user_operator_id,
                role_id=old_role_id,
            )
            for row in old_rows:
                _store.update_state(
                    row.id, KnowledgeState.REVOKED, "Role change"
                )
        if new_role_id is not None:
            new_rows = _store.query(
                tenant_id=tenant_id,
                user_operator_id=user_operator_id,
                role_id=new_role_id,
            )
            for row in new_rows:
                _store.update_state(
                    row.id, KnowledgeState.STALE,
                    "Role change — new role requires re-acknowledgement"
                )

    elif trigger == "scheduled_expiry":
        now = datetime.now(timezone.utc)
        all_rows = _store.query(tenant_id=tenant_id)
        for row in all_rows:
            if (
                row.next_recalibration_due is not None
                and row.next_recalibration_due < now
                and row.state == KnowledgeState.VALID
            ):
                _store.update_state(
                    row.id, KnowledgeState.EXPIRED, "Scheduled expiry"
                )

    else:
        raise ValueError(
            f"Unknown trigger '{trigger}'. "
            f"Expected: policy_revision, role_change, scheduled_expiry"
        )
