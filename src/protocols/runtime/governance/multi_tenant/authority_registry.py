"""
WQ-UNI-3379 — Risky Action Authority and Override Registry.

Provides the authority resolution interface per the unified architect design
(Section 4.2). Maps authority kind to action class, data class, workflow,
org level, and compliance responsibility. Enforces escalation chains,
append-only decisions, and tenant isolation.

Design constraints:
  - Tenant-scoped: every operation is bound to a tenant_id
  - Deny-by-default: missing, expired, or revoked authority raises AuthorityDenied
  - Acyclic escalation: cycle insertion into escalation_link raises EscalationCycle
  - Append-only decisions: authority_decision rows are immutable after creation
"""

from __future__ import annotations

import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field

from src.protocols.runtime.governance.multi_tenant.knowledge_assessment import (
    KnowledgeMissing,
    KnowledgeStale,
    assert_knowledge_current,
)
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AuthorityKind(str, Enum):
    """Closed taxonomy of authority types per §3.4."""
    APPROVE = "approve"
    RELEASE = "release"
    OVERRIDE = "override"
    UNBLOCK = "unblock"
    ACCEPT_RISK = "accept_risk"


class OrgLevel(str, Enum):
    """Organizational scope of an authority grant per §3.4."""
    SELF = "self"
    TEAM = "team"
    DEPARTMENT = "department"
    TENANT = "tenant"


class Decision(str, Enum):
    """Outcome of an authority resolution per §3.6."""
    APPROVED = "approved"
    DENIED = "denied"
    ESCALATED = "escalated"


class TriggerKind(str, Enum):
    """What triggered an escalation per §3.5."""
    TIMEOUT = "timeout"
    DENIED = "denied"
    DATA_CLASS_UPLIFT = "data_class_uplift"
    MANUAL_REQUEST = "manual_request"


# ---------------------------------------------------------------------------
# Dataclasses (row representations)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthorityGrant:
    """A row from the authority_grant table (§3.4)."""
    id: uuid.UUID
    tenant_id: uuid.UUID
    authority_kind: AuthorityKind
    action_class: str
    data_class: str
    org_level: OrgLevel
    effective_from: datetime
    grantee_operator_id: Optional[uuid.UUID] = None
    grantee_role_id: Optional[uuid.UUID] = None
    workflow_id: Optional[uuid.UUID] = None
    compliance_responsibility: Optional[str] = None
    effective_until: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    revoked_reason: Optional[str] = None

    def is_active(self, *, now: Optional[datetime] = None) -> bool:
        """Return True if the grant is not expired and not revoked."""
        _now = now or datetime.now(timezone.utc)
        if self.revoked_at is not None:
            return False
        if self.effective_until is not None and _now > self.effective_until:
            return False
        return True


@dataclass(frozen=True)
class EscalationLink:
    """A row from the escalation_link table (§3.5)."""
    id: uuid.UUID
    tenant_id: uuid.UUID
    from_authority: uuid.UUID
    to_authority: uuid.UUID
    trigger_kind: TriggerKind
    position: int


@dataclass(frozen=True)
class AuthorityDecision:
    """A row from the authority_decision table (§3.6). Immutable after creation."""
    id: uuid.UUID
    tenant_id: uuid.UUID
    authority_grant_id: uuid.UUID
    rule_id: str
    operator_id: uuid.UUID
    subject_event_id: uuid.UUID
    decided_at: datetime
    decision: Decision
    artifact_digest: str
    justification: str

    def __post_init__(self) -> None:
        """Reject creation of a decision with an empty justification."""
        if not self.justification or not self.justification.strip():
            raise ValueError("authority_decision.justification must be non-empty")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AuthorityDenied(Exception):
    """Raised when no matching grant is found or all matching grants are
    revoked/expired (§4.2)."""

    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


class EscalationRequired(Exception):
    """Raised when a matching grant requires escalation per escalation_link
    (§4.2)."""

    def __init__(self, next_authority_id: uuid.UUID, message: str) -> None:
        super().__init__(message)
        self.next_authority_id = next_authority_id


class EscalationCycle(Exception):
    """Raised when inserting an escalation_link would create a cycle (§3.5)."""


class CrossTenantDenied(Exception):
    """Raised when an operation would cross a tenant boundary (§2.2)."""


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


class AuthorityStore:
    """Abstraction over the persistence layer for authority operations.

    Intended to be subclassed for real DB backends or replaced with mocks
    in tests. The default in-memory implementation is suitable for testing.
    """

    def __init__(self) -> None:
        self._grants: dict[uuid.UUID, AuthorityGrant] = {}
        self._links: list[EscalationLink] = []
        self._decisions: dict[uuid.UUID, AuthorityDecision] = {}

    # -- grants --

    def insert_grant(self, grant: AuthorityGrant) -> None:
        self._grants[grant.id] = grant

    def find_matching_grants(
        self,
        tenant_id: uuid.UUID,
        authority_kind: AuthorityKind,
        action_class: str,
        data_class: str,
    ) -> list[AuthorityGrant]:
        """Return active grants matching the given dimensions."""
        return [
            g for g in self._grants.values()
            if (
                g.tenant_id == tenant_id
                and g.authority_kind == authority_kind
                and g.action_class == action_class
                and g.data_class == data_class
            )
        ]

    def get_grant(self, grant_id: uuid.UUID) -> Optional[AuthorityGrant]:
        return self._grants.get(grant_id)

    # -- escalation links --

    def insert_escalation_link(self, link: EscalationLink) -> None:
        self._links.append(link)

    def get_escalation_links(
        self, from_authority_id: uuid.UUID
    ) -> list[EscalationLink]:
        return [l for l in self._links if l.from_authority == from_authority_id]

    def get_all_escalation_links(
        self, tenant_id: uuid.UUID, action_class: str
    ) -> list[EscalationLink]:
        """Return all escalation links for a (tenant, action_class) scope.
        Used by cycle detection."""
        grant_ids = {
            g.id for g in self._grants.values()
            if g.tenant_id == tenant_id and g.action_class == action_class
        }
        return [
            l for l in self._links
            if l.tenant_id == tenant_id and l.from_authority in grant_ids
        ]

    # -- decisions --

    def insert_decision(self, decision: AuthorityDecision) -> AuthorityDecision:
        self._decisions[decision.id] = decision
        return decision


# ---------------------------------------------------------------------------
# Topological sort / cycle detection
# ---------------------------------------------------------------------------


def _topological_sort(
    nodes: set[uuid.UUID], edges: list[tuple[uuid.UUID, uuid.UUID]]
) -> list[uuid.UUID] | None:
    """Kahn's algorithm. Returns topological order or None if a cycle exists."""
    in_degree: dict[uuid.UUID, int] = {n: 0 for n in nodes}
    adj: dict[uuid.UUID, list[uuid.UUID]] = {n: [] for n in nodes}

    for src, dst in edges:
        if src in adj:
            adj[src].append(dst)
        if dst in in_degree:
            in_degree[dst] += 1

    queue: deque[uuid.UUID] = deque(n for n in nodes if in_degree[n] == 0)
    order: list[uuid.UUID] = []

    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbor in adj[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if len(order) != len(nodes):
        return None  # cycle detected
    return order


def validate_escalation_insert(
    store: AuthorityStore,
    proposed_link: EscalationLink,
) -> None:
    """Validate that inserting *proposed_link* would not create a cycle.

    Resolves the action_class from the from_authority grant, gathers all
    existing escalation links in the same (tenant_id, action_class) scope,
    adds the proposed link, and runs topological sort.

    Raises:
        EscalationCycle: if the proposed link would create a cycle.
        ValueError: if from_authority or to_authority grant does not exist.
    """
    from_grant = store.get_grant(proposed_link.from_authority)
    if from_grant is None:
        raise ValueError(
            f"from_authority grant {proposed_link.from_authority} not found"
        )
    to_grant = store.get_grant(proposed_link.to_authority)
    if to_grant is None:
        raise ValueError(
            f"to_authority grant {proposed_link.to_authority} not found"
        )

    action_class = from_grant.action_class

    existing_links = store.get_all_escalation_links(
        proposed_link.tenant_id, action_class
    )

    # Build the edge set including the proposed link
    edges: list[tuple[uuid.UUID, uuid.UUID]] = [
        (l.from_authority, l.to_authority) for l in existing_links
    ]
    edges.append((proposed_link.from_authority, proposed_link.to_authority))

    nodes: set[uuid.UUID] = set()
    for src, dst in edges:
        nodes.add(src)
        nodes.add(dst)

    if _topological_sort(nodes, edges) is None:
        raise EscalationCycle(
            f"Cannot insert escalation_link {proposed_link.id}: "
            f"would create a cycle in escalation chain for "
            f"tenant={proposed_link.tenant_id}"
        )


# ---------------------------------------------------------------------------
# Authority resolution (primary interface — §4.2)
# ---------------------------------------------------------------------------


def resolve_authority(
    *,
    tenant_id: uuid.UUID,
    operator_id: uuid.UUID,
    authority_kind: AuthorityKind,
    action_class: str,
    data_class: str,
    workflow_id: Optional[uuid.UUID] = None,
    event_id: uuid.UUID,
    rule_id: str,
    justification: str,
    role_id: Optional[uuid.UUID] = None,
    knowledge_store=None,
    store: Optional[AuthorityStore] = None,
) -> AuthorityDecision:
    """Resolve and record an authority decision per §4.2.

    Matching algorithm:
      1. If role_id is provided, invoke assert_knowledge_current (fail-closed).
      2. Find all authority_grant rows matching (tenant, kind, action, data).
      3. Filter to active grants (not expired, not revoked).
      4. If none match: raise AuthorityDenied(reason="no_matching_grant").
      5. Select the first active grant as the authority source.
      6. Check escalation_link for that grant:
         - If an escalation link exists for a trigger_kind matching the
           resolution path: raise EscalationRequired.
      7. Otherwise: record an approved AuthorityDecision and return it.

    Raises:
        AuthorityDenied:   no grant matches or all grants revoked/expired.
        EscalationRequired: matching grant has an active escalation link.
        KnowledgeStale:    user knowledge not valid (when role_id provided).
        KnowledgeMissing:  no knowledge state row for required policy.
        CrossTenantDenied: grant belongs to a different tenant (caught by
                           no-match; explicit guard added for direct calls).
    """
    _store = store or AuthorityStore()

    # §4.2: invoke knowledge gate before recording decision (fail-closed)
    if role_id is not None:
        assert_knowledge_current(
            tenant_id=tenant_id,
            operator_id=operator_id,
            role_id=role_id,
            action_class=action_class,
            authority_kind=authority_kind.value,
            store=knowledge_store,
        )

    grants = _store.find_matching_grants(
        tenant_id=tenant_id,
        authority_kind=authority_kind,
        action_class=action_class,
        data_class=data_class,
    )

    now = datetime.now(timezone.utc)

    # Defensive cross-tenant guard
    for g in grants:
        if g.tenant_id != tenant_id:
            raise CrossTenantDenied(
                f"Authority grant {g.id} belongs to tenant {g.tenant_id}, "
                f"not {tenant_id}. Cross-tenant authority is denied."
            )

    active_grants = [g for g in grants if g.is_active(now=now)]

    if not active_grants:
        reason_code = "no_matching_grant" if not grants else "all_grants_inactive"
        raise AuthorityDenied(
            reason_code=reason_code,
            message=(
                f"No active authority grant found for "
                f"tenant={tenant_id} kind={authority_kind.value} "
                f"action={action_class} data={data_class}"
            ),
        )

    matched_grant = active_grants[0]

    # Check escalation links
    esc_links = _store.get_escalation_links(matched_grant.id)
    if esc_links:
        next_link = esc_links[0]
        raise EscalationRequired(
            next_authority_id=next_link.to_authority,
            message=(
                f"Authority grant {matched_grant.id} requires escalation to "
                f"{next_link.to_authority} (trigger={next_link.trigger_kind.value})"
            ),
        )

    decision = AuthorityDecision(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        authority_grant_id=matched_grant.id,
        rule_id=rule_id,
        operator_id=operator_id,
        subject_event_id=event_id,
        decided_at=now,
        decision=Decision.APPROVED,
        artifact_digest=uuid.uuid4().hex,
        justification=justification,
    )

    _store.insert_decision(decision)
    return decision
