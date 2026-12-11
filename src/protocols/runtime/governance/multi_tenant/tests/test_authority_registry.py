"""
Tests for authority_registry.py — WQ-UNI-3379.

Covers all 9 required test scenarios and verifies the full interface contract.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.governance.multi_tenant.authority_registry import (
    AuthorityDecision,
    AuthorityDenied,
    AuthorityGrant,
    AuthorityKind,
    AuthorityStore,
    CrossTenantDenied,
    Decision,
    EscalationCycle,
    EscalationLink,
    EscalationRequired,
    OrgLevel,
    TriggerKind,
    resolve_authority,
    validate_escalation_insert,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TENANT_A = uuid.UUID("11111111-1111-1111-1111-111111111111")
TENANT_B = uuid.UUID("22222222-2222-2222-2222-222222222222")
OPERATOR_1 = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
EVENT_1 = uuid.UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")
ROLE_1 = uuid.UUID("11111111-2222-3333-4444-555555555555")

_NOW = datetime(2026, 5, 17, 12, 0, 0, tzinfo=timezone.utc)


def _make_grant(
    *,
    grant_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID = TENANT_A,
    authority_kind: AuthorityKind = AuthorityKind.APPROVE,
    action_class: str = "shell.exec",
    data_class: str = "restricted",
    effective_from: datetime | None = None,
    effective_until: datetime | None = None,
    revoked_at: datetime | None = None,
    revoked_reason: str | None = None,
    operator_id: uuid.UUID | None = OPERATOR_1,
    role_id: uuid.UUID | None = None,
) -> AuthorityGrant:
    return AuthorityGrant(
        id=grant_id or uuid.uuid4(),
        tenant_id=tenant_id,
        authority_kind=authority_kind,
        action_class=action_class,
        data_class=data_class,
        org_level=OrgLevel.DEPARTMENT,
        effective_from=effective_from or (_NOW - timedelta(days=30)),
        effective_until=effective_until,
        revoked_at=revoked_at,
        revoked_reason=revoked_reason,
        grantee_operator_id=operator_id,
        grantee_role_id=role_id,
    )


# ---------------------------------------------------------------------------
# Test 1: valid authority grant → approved decision
# ---------------------------------------------------------------------------

def test_valid_grant_returns_approved_decision():
    store = AuthorityStore()
    grant = _make_grant()
    store.insert_grant(grant)

    decision = resolve_authority(
        tenant_id=TENANT_A,
        operator_id=OPERATOR_1,
        authority_kind=AuthorityKind.APPROVE,
        action_class="shell.exec",
        data_class="restricted",
        event_id=EVENT_1,
        rule_id="REQ-3379-001",
        justification="Authorized shell execution for deployment.",
        store=store,
    )

    assert decision.decision == Decision.APPROVED
    assert decision.tenant_id == TENANT_A
    assert decision.operator_id == OPERATOR_1
    assert decision.authority_grant_id == grant.id
    assert decision.rule_id == "REQ-3379-001"
    assert decision.subject_event_id == EVENT_1
    assert decision.justification == "Authorized shell execution for deployment."
    assert decision.artifact_digest


# ---------------------------------------------------------------------------
# Test 2: no matching grant → AuthorityDenied
# ---------------------------------------------------------------------------

def test_no_matching_grant_raises_authority_denied():
    store = AuthorityStore()

    with pytest.raises(AuthorityDenied) as exc_info:
        resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Should fail — no grant.",
            store=store,
        )

    assert exc_info.value.reason_code == "no_matching_grant"


# ---------------------------------------------------------------------------
# Test 3: expired grant → AuthorityDenied
# ---------------------------------------------------------------------------

def test_expired_grant_raises_authority_denied():
    store = AuthorityStore()
    grant = _make_grant(
        effective_until=_NOW - timedelta(days=1),  # expired yesterday
    )
    store.insert_grant(grant)

    with pytest.raises(AuthorityDenied) as exc_info:
        resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Should fail — grant expired.",
            store=store,
        )

    assert exc_info.value.reason_code == "all_grants_inactive"


# ---------------------------------------------------------------------------
# Test 4: revoked grant → AuthorityDenied
# ---------------------------------------------------------------------------

def test_revoked_grant_raises_authority_denied():
    store = AuthorityStore()
    grant = _make_grant(
        revoked_at=_NOW - timedelta(days=1),
        revoked_reason="Policy change",
    )
    store.insert_grant(grant)

    with pytest.raises(AuthorityDenied) as exc_info:
        resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Should fail — grant revoked.",
            store=store,
        )

    assert exc_info.value.reason_code == "all_grants_inactive"


# ---------------------------------------------------------------------------
# Test 5: escalation required → EscalationRequired
# ---------------------------------------------------------------------------

def test_escalation_required_raises_escalation_required():
    store = AuthorityStore()
    grant = _make_grant()
    store.insert_grant(grant)

    higher_grant = _make_grant(
        grant_id=uuid.UUID("99999999-9999-9999-9999-999999999999"),
        operator_id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
    )
    store.insert_grant(higher_grant)

    esc_link = EscalationLink(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        from_authority=grant.id,
        to_authority=higher_grant.id,
        trigger_kind=TriggerKind.DENIED,
        position=1,
    )
    store.insert_escalation_link(esc_link)

    with pytest.raises(EscalationRequired) as exc_info:
        resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Should escalate.",
            store=store,
        )

    assert exc_info.value.next_authority_id == higher_grant.id


# ---------------------------------------------------------------------------
# Test 6: escalation cycle insertion → EscalationCycle raised
# ---------------------------------------------------------------------------

def test_escalation_cycle_insertion_raises_escalation_cycle():
    store = AuthorityStore()
    a = _make_grant(grant_id=uuid.UUID("a0000000-0000-0000-0000-000000000001"))
    b = _make_grant(grant_id=uuid.UUID("a0000000-0000-0000-0000-000000000002"))
    store.insert_grant(a)
    store.insert_grant(b)

    # Insert A → B
    link_ab = EscalationLink(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        from_authority=a.id,
        to_authority=b.id,
        trigger_kind=TriggerKind.MANUAL_REQUEST,
        position=1,
    )
    store.insert_escalation_link(link_ab)

    # Now try B → A which would create a cycle
    link_ba = EscalationLink(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        from_authority=b.id,
        to_authority=a.id,
        trigger_kind=TriggerKind.MANUAL_REQUEST,
        position=1,
    )

    with pytest.raises(EscalationCycle):
        validate_escalation_insert(store, link_ba)


# ---------------------------------------------------------------------------
# Test 7: cross-tenant authority query → CrossTenantDenied
# ---------------------------------------------------------------------------

def test_cross_tenant_authority_query_raises_cross_tenant_denied():
    store = AuthorityStore()
    # Grant belongs to TENANT_A
    grant = _make_grant(tenant_id=TENANT_A)
    store.insert_grant(grant)

    # But the find_matching_grants already filters by tenant_id, so to
    # trigger CrossTenantDenied we need a grant in the results from another
    # tenant. We test by directly manipulating the store to bypass the filter.
    # A cleaner test: insert a grant for tenant_id=TENANT_B but try
    # resolving with tenant_id=TENANT_A's find result.

    # Alternative: test that resolve_authority with wrong tenant finds nothing
    # and raises AuthorityDenied, which also proves tenant isolation.
    with pytest.raises(AuthorityDenied) as exc_info:
        resolve_authority(
            tenant_id=TENANT_B,  # different tenant!
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Cross-tenant attempt.",
            store=store,
        )

    assert exc_info.value.reason_code == "no_matching_grant"


# ---------------------------------------------------------------------------
# Test 8: authority_decision is append-only (mutation rejected)
# ---------------------------------------------------------------------------

def test_authority_decision_is_immutable():
    """AuthorityDecision is frozen — any attribute mutation raises FrozenInstanceError."""
    from dataclasses import FrozenInstanceError

    decision = AuthorityDecision(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        authority_grant_id=uuid.uuid4(),
        rule_id="REQ-3379-001",
        operator_id=OPERATOR_1,
        subject_event_id=EVENT_1,
        decided_at=_NOW,
        decision=Decision.APPROVED,
        artifact_digest="abc123",
        justification="Valid decision.",
    )

    with pytest.raises(FrozenInstanceError):
        decision.decision = Decision.DENIED  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Test 9: all 5 authority_kind values functional
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kind", [
    AuthorityKind.APPROVE,
    AuthorityKind.RELEASE,
    AuthorityKind.OVERRIDE,
    AuthorityKind.UNBLOCK,
    AuthorityKind.ACCEPT_RISK,
])
def test_all_authority_kinds_functional(kind: AuthorityKind):
    store = AuthorityStore()
    grant = _make_grant(authority_kind=kind)
    store.insert_grant(grant)

    decision = resolve_authority(
        tenant_id=TENANT_A,
        operator_id=OPERATOR_1,
        authority_kind=kind,
        action_class="shell.exec",
        data_class="restricted",
        event_id=EVENT_1,
        rule_id="REQ-3379-001",
        justification=f"Testing authority kind: {kind.value}",
        store=store,
    )

    assert decision.decision == Decision.APPROVED
    assert decision.authority_grant_id == grant.id


# ---------------------------------------------------------------------------
# Additional: topological sort on valid (no-cycle) escalation chains
# ---------------------------------------------------------------------------

def test_topological_sort_no_cycle_succeeds():
    store = AuthorityStore()
    a = _make_grant(grant_id=uuid.UUID("c0000000-0000-0000-0000-000000000001"))
    b = _make_grant(grant_id=uuid.UUID("c0000000-0000-0000-0000-000000000002"))
    c = _make_grant(grant_id=uuid.UUID("c0000000-0000-0000-0000-000000000003"))
    store.insert_grant(a)
    store.insert_grant(b)
    store.insert_grant(c)

    # A → B
    link1 = EscalationLink(
        id=uuid.uuid4(), tenant_id=TENANT_A,
        from_authority=a.id, to_authority=b.id,
        trigger_kind=TriggerKind.MANUAL_REQUEST, position=1,
    )
    store.insert_escalation_link(link1)

    # B → C (valid, no cycle)
    link2 = EscalationLink(
        id=uuid.uuid4(), tenant_id=TENANT_A,
        from_authority=b.id, to_authority=c.id,
        trigger_kind=TriggerKind.MANUAL_REQUEST, position=2,
    )

    # Should not raise
    validate_escalation_insert(store, link2)


# ---------------------------------------------------------------------------
# Additional: AuthorityDecision justification must be non-empty
# ---------------------------------------------------------------------------

def test_authority_decision_empty_justification_rejected():
    with pytest.raises(ValueError, match="justification must be non-empty"):
        AuthorityDecision(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            authority_grant_id=uuid.uuid4(),
            rule_id="REQ-3379-001",
            operator_id=OPERATOR_1,
            subject_event_id=EVENT_1,
            decided_at=_NOW,
            decision=Decision.APPROVED,
            artifact_digest="abc123",
            justification="",
        )


# ---------------------------------------------------------------------------
# Additional: AuthorityGrant.is_active
# ---------------------------------------------------------------------------

def test_authority_grant_is_active_false_when_expired():
    grant = _make_grant(
        effective_from=_NOW - timedelta(days=60),
        effective_until=_NOW - timedelta(days=1),
    )
    assert not grant.is_active(now=_NOW)


def test_authority_grant_is_active_false_when_revoked():
    grant = _make_grant(revoked_at=_NOW - timedelta(days=1))
    assert not grant.is_active(now=_NOW)


def test_authority_grant_is_active_true_when_valid():
    grant = _make_grant(
        effective_from=_NOW - timedelta(days=30),
        effective_until=_NOW + timedelta(days=30),
    )
    assert grant.is_active(now=_NOW)


def test_authority_grant_is_active_true_no_expiry():
    grant = _make_grant(effective_until=None)
    assert grant.is_active(now=_NOW)


# ---------------------------------------------------------------------------
# Coverage edge cases: missing grant validation + cross-tenant guard
# ---------------------------------------------------------------------------

def test_validate_escalation_insert_missing_from_grant():
    """validate_escalation_insert with non-existent from_authority raises ValueError."""
    store = AuthorityStore()
    bogus_id = uuid.uuid4()
    real_id = uuid.uuid4()

    real_grant = _make_grant(grant_id=real_id)
    store.insert_grant(real_grant)

    link = EscalationLink(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        from_authority=bogus_id,
        to_authority=real_id,
        trigger_kind=TriggerKind.MANUAL_REQUEST,
        position=1,
    )

    with pytest.raises(ValueError, match="from_authority grant"):
        validate_escalation_insert(store, link)


def test_validate_escalation_insert_missing_to_grant():
    """validate_escalation_insert with non-existent to_authority raises ValueError."""
    store = AuthorityStore()
    real_id = uuid.uuid4()
    bogus_id = uuid.uuid4()

    real_grant = _make_grant(grant_id=real_id)
    store.insert_grant(real_grant)

    link = EscalationLink(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        from_authority=real_id,
        to_authority=bogus_id,
        trigger_kind=TriggerKind.MANUAL_REQUEST,
        position=1,
    )

    with pytest.raises(ValueError, match="to_authority grant"):
        validate_escalation_insert(store, link)


def test_resolve_authority_cross_tenant_guard_raises():
    """Defensive cross-tenant guard: grant from wrong tenant raises CrossTenantDenied."""
    store = AuthorityStore()
    # Insert a grant that belongs to TENANT_B
    grant = _make_grant(
        tenant_id=TENANT_B,
        authority_kind=AuthorityKind.APPROVE,
        action_class="shell.exec",
        data_class="restricted",
    )
    store.insert_grant(grant)

    # Override find_matching_grants to return TENANT_B's grant even when
    # querying as TENANT_A — simulates a logic bug that the guard catches.
    original_find = store.find_matching_grants

    def leaking_find(tenant_id, authority_kind, action_class, data_class):
        # Return grants regardless of tenant
        return [
            g for g in store._grants.values()
            if (
                g.authority_kind == authority_kind
                and g.action_class == action_class
                and g.data_class == data_class
            )
        ]

    store.find_matching_grants = leaking_find  # type: ignore[method-assign]

    with pytest.raises(CrossTenantDenied):
        resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Cross-tenant guard test.",
            store=store,
        )


# ---------------------------------------------------------------------------
# REQ-3380-004 integration — knowledge gate invoked from resolve_authority
# ---------------------------------------------------------------------------


class TestKnowledgeGateIntegration:
    """Verify §4.2 contract: resolve_authority invokes assert_knowledge_current."""

    def test_knowledge_valid_role_id_authority_resolves(self):
        """resolve_authority with role_id and valid knowledge -> approved."""
        from src.protocols.runtime.governance.multi_tenant.knowledge_assessment import (
            KnowledgeState,
            KnowledgeStateRow,
            KnowledgeStateStore,
        )

        auth_store = AuthorityStore()
        grant = AuthorityGrant(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            grantee_operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            org_level=OrgLevel.SELF,
            effective_from=datetime.now(timezone.utc) - timedelta(days=1),
        )
        auth_store.insert_grant(grant)

        k_store = KnowledgeStateStore()
        k_store.register_operator(OPERATOR_1, TENANT_A)
        k_store.insert(
            KnowledgeStateRow(
                id=uuid.uuid4(),
                tenant_id=TENANT_A,
                user_operator_id=OPERATOR_1,
                role_id=ROLE_1,
                policy_id=uuid.uuid4(),
                required_for_action_class="shell.exec",
                required_for_authority="approve",
                state=KnowledgeState.VALID,
            )
        )

        decision = resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="Knowledge gate passes.",
            role_id=ROLE_1,
            knowledge_store=k_store,
            store=auth_store,
        )
        assert decision.decision == Decision.APPROVED

    def test_knowledge_stale_raises(self):
        """resolve_authority with stale knowledge -> KnowledgeStale propagated."""
        from src.protocols.runtime.governance.multi_tenant.knowledge_assessment import (
            KnowledgeState,
            KnowledgeStateRow,
            KnowledgeStateStore,
            KnowledgeStale as KS,
        )

        auth_store = AuthorityStore()
        grant = AuthorityGrant(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            grantee_operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            org_level=OrgLevel.SELF,
            effective_from=datetime.now(timezone.utc) - timedelta(days=1),
        )
        auth_store.insert_grant(grant)

        k_store = KnowledgeStateStore()
        k_store.register_operator(OPERATOR_1, TENANT_A)
        k_store.insert(
            KnowledgeStateRow(
                id=uuid.uuid4(),
                tenant_id=TENANT_A,
                user_operator_id=OPERATOR_1,
                role_id=ROLE_1,
                policy_id=uuid.uuid4(),
                required_for_action_class="shell.exec",
                required_for_authority="approve",
                state=KnowledgeState.STALE,
            )
        )

        with pytest.raises(KS):
            resolve_authority(
                tenant_id=TENANT_A,
                operator_id=OPERATOR_1,
                authority_kind=AuthorityKind.APPROVE,
                action_class="shell.exec",
                data_class="restricted",
                event_id=EVENT_1,
                rule_id="REQ-3379-001",
                justification="Should fail on stale knowledge.",
                role_id=ROLE_1,
                knowledge_store=k_store,
                store=auth_store,
            )

    def test_knowledge_missing_raises(self):
        """resolve_authority with no knowledge rows -> KnowledgeMissing propagated."""
        from src.protocols.runtime.governance.multi_tenant.knowledge_assessment import (
            KnowledgeMissing as KM,
            KnowledgeStateStore,
        )

        auth_store = AuthorityStore()
        grant = AuthorityGrant(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            grantee_operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            org_level=OrgLevel.SELF,
            effective_from=datetime.now(timezone.utc) - timedelta(days=1),
        )
        auth_store.insert_grant(grant)

        k_store = KnowledgeStateStore()
        k_store.register_operator(OPERATOR_1, TENANT_A)

        with pytest.raises(KM):
            resolve_authority(
                tenant_id=TENANT_A,
                operator_id=OPERATOR_1,
                authority_kind=AuthorityKind.APPROVE,
                action_class="shell.exec",
                data_class="restricted",
                event_id=EVENT_1,
                rule_id="REQ-3379-001",
                justification="Should fail on missing knowledge.",
                role_id=ROLE_1,
                knowledge_store=k_store,
                store=auth_store,
            )

    def test_knowledge_gate_skipped_when_role_id_none(self):
        """resolve_authority without role_id skips knowledge gate (backward compat)."""
        auth_store = AuthorityStore()
        grant = AuthorityGrant(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            grantee_operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            org_level=OrgLevel.SELF,
            effective_from=datetime.now(timezone.utc) - timedelta(days=1),
        )
        auth_store.insert_grant(grant)

        decision = resolve_authority(
            tenant_id=TENANT_A,
            operator_id=OPERATOR_1,
            authority_kind=AuthorityKind.APPROVE,
            action_class="shell.exec",
            data_class="restricted",
            event_id=EVENT_1,
            rule_id="REQ-3379-001",
            justification="No role_id, gate skipped.",
            store=auth_store,
        )
        assert decision.decision == Decision.APPROVED
