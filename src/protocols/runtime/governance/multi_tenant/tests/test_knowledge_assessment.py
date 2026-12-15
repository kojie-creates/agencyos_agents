"""WQ-UNI-3380 tests: Knowledge Assessment (multi-tenant)."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from src.protocols.runtime.governance.multi_tenant.knowledge_assessment import (
    AuthorityKind,
    CrossTenantDenied,
    KnowledgeMissing,
    KnowledgeStale,
    KnowledgeState,
    KnowledgeStateRow,
    KnowledgeStateStore,
    assert_knowledge_current,
    recalibrate,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store():
    return KnowledgeStateStore()


@pytest.fixture
def tenant_a():
    return uuid4()


@pytest.fixture
def tenant_b():
    return uuid4()


@pytest.fixture
def operator():
    return uuid4()


@pytest.fixture
def role():
    return uuid4()


@pytest.fixture
def policy():
    return uuid4()


def _make_row(
    *,
    tenant_id=None,
    user_operator_id=None,
    role_id=None,
    policy_id=None,
    state=KnowledgeState.VALID,
    action_class=None,
    authority_kind=None,
    next_due=None,
):
    """Helper to create a KnowledgeStateRow with generated defaults."""
    return KnowledgeStateRow(
        id=uuid4(),
        tenant_id=tenant_id or uuid4(),
        user_operator_id=user_operator_id or uuid4(),
        role_id=role_id or uuid4(),
        policy_id=policy_id or uuid4(),
        required_for_action_class=action_class,
        required_for_authority=authority_kind,
        state=state,
        next_recalibration_due=next_due,
    )


# ---------------------------------------------------------------------------
# KnowledgeState enum
# ---------------------------------------------------------------------------

class TestKnowledgeStateEnum:
    def test_values(self):
        assert KnowledgeState.VALID.value == "valid"
        assert KnowledgeState.STALE.value == "stale"
        assert KnowledgeState.EXPIRED.value == "expired"
        assert KnowledgeState.REVOKED.value == "revoked"

    def test_is_str_enum(self):
        assert isinstance(KnowledgeState.VALID, str)


# ---------------------------------------------------------------------------
# AuthorityKind enum
# ---------------------------------------------------------------------------

class TestAuthorityKindEnum:
    def test_values(self):
        assert AuthorityKind.APPROVE.value == "approve"
        assert AuthorityKind.RELEASE.value == "release"
        assert AuthorityKind.OVERRIDE.value == "override"
        assert AuthorityKind.UNBLOCK.value == "unblock"
        assert AuthorityKind.ACCEPT_RISK.value == "accept_risk"

    def test_is_str_enum(self):
        assert isinstance(AuthorityKind.APPROVE, str)


# ---------------------------------------------------------------------------
# KnowledgeStateRow dataclass
# ---------------------------------------------------------------------------

class TestKnowledgeStateRow:
    def test_default_state_is_valid(self):
        row = _make_row()
        assert row.state == KnowledgeState.VALID

    def test_optional_fields_default_to_none(self):
        row = _make_row()
        assert row.acknowledged_at is None
        assert row.next_recalibration_due is None
        assert row.required_for_action_class is None
        assert row.required_for_authority is None


# ---------------------------------------------------------------------------
# KnowledgeStateStore — insert
# ---------------------------------------------------------------------------

class TestStoreInsert:
    def test_insert_and_retrieve(self, store, tenant_a, operator, role, policy):
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy,
        )
        store.insert(row)
        rows = store.query(tenant_id=tenant_a)
        assert len(rows) == 1
        assert rows[0].id == row.id

    def test_insert_duplicate_raises(
        self, store, tenant_a, operator, role, policy,
    ):
        row1 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy,
        )
        row2 = KnowledgeStateRow(
            id=uuid4(),
            tenant_id=tenant_a,
            user_operator_id=operator,
            role_id=role,
            policy_id=policy,
        )
        store.insert(row1)
        with pytest.raises(ValueError, match="Duplicate knowledge_state"):
            store.insert(row2)


# ---------------------------------------------------------------------------
# KnowledgeStateStore — query
# ---------------------------------------------------------------------------

class TestStoreQuery:
    def test_query_by_tenant(self, store, tenant_a, tenant_b, operator, role, policy):
        row_a = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy,
        )
        row_b = _make_row(
            tenant_id=tenant_b, user_operator_id=operator,
            role_id=role, policy_id=policy,
        )
        store.insert(row_a)
        store.insert(row_b)
        assert len(store.query(tenant_id=tenant_a)) == 1
        assert len(store.query(tenant_id=tenant_b)) == 1

    def test_query_by_operator(self, store, tenant_a, operator, role, policy):
        other_op = uuid4()
        row1 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy,
        )
        row2 = _make_row(
            tenant_id=tenant_a, user_operator_id=other_op,
            role_id=role, policy_id=policy,
        )
        store.insert(row1)
        store.insert(row2)
        results = store.query(tenant_id=tenant_a, user_operator_id=operator)
        assert len(results) == 1
        assert results[0].user_operator_id == operator

    def test_query_by_action_class(
        self, store, tenant_a, operator, role, policy,
    ):
        row1 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), action_class="shell.exec",
        )
        row2 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), action_class="data.export",
        )
        store.insert(row1)
        store.insert(row2)
        results = store.query(tenant_id=tenant_a, action_class="shell.exec")
        assert len(results) == 1
        assert results[0].required_for_action_class == "shell.exec"

    def test_query_by_authority_kind(
        self, store, tenant_a, operator, role, policy,
    ):
        row1 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), authority_kind="approve",
        )
        row2 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), authority_kind="override",
        )
        store.insert(row1)
        store.insert(row2)
        results = store.query(tenant_id=tenant_a, authority_kind="approve")
        assert len(results) == 1
        assert results[0].required_for_authority == "approve"


# ---------------------------------------------------------------------------
# KnowledgeStateStore — update_state
# ---------------------------------------------------------------------------

class TestStoreUpdateState:
    def test_update_state(self, store, tenant_a, operator, role, policy):
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
        )
        store.insert(row)
        store.update_state(row.id, KnowledgeState.STALE, "test")
        updated = store.query(tenant_id=tenant_a)[0]
        assert updated.state == KnowledgeState.STALE
        assert updated.state_reason == "test"

    def test_update_state_missing_key(self, store):
        with pytest.raises(KeyError, match="No knowledge_state row"):
            store.update_state(uuid4(), KnowledgeState.STALE)


# ---------------------------------------------------------------------------
# KnowledgeStateStore — delete
# ---------------------------------------------------------------------------

class TestStoreDelete:
    def test_delete(self, store, tenant_a, operator, role, policy):
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy,
        )
        store.insert(row)
        store.delete(row.id)
        assert len(store.query(tenant_id=tenant_a)) == 0


# ---------------------------------------------------------------------------
# KnowledgeStateStore — operator registration and cross-tenant
# ---------------------------------------------------------------------------

class TestStoreCrossTenant:
    def test_register_and_access_own_tenant(
        self, store, tenant_a, operator,
    ):
        store.register_operator(operator, tenant_a)
        store._check_tenant_access(tenant_a, operator)

    def test_cross_tenant_denied(self, store, tenant_a, tenant_b, operator):
        store.register_operator(operator, tenant_a)
        with pytest.raises(CrossTenantDenied, match="belongs to tenant"):
            store._check_tenant_access(tenant_b, operator)

    def test_unregistered_operator_allowed(
        self, store, tenant_a, operator,
    ):
        store._check_tenant_access(tenant_a, operator)


# ---------------------------------------------------------------------------
# assert_knowledge_current — valid knowledge
# ---------------------------------------------------------------------------

class TestAssertKnowledgeCurrentValid:
    def test_valid_knowledge_passes(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
        )
        store.insert(row)
        assert_knowledge_current(
            tenant_id=tenant_a, operator_id=operator,
            role_id=role, store=store,
        )

    def test_valid_knowledge_with_action_class(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
            action_class="shell.exec",
        )
        store.insert(row)
        assert_knowledge_current(
            tenant_id=tenant_a, operator_id=operator,
            role_id=role, action_class="shell.exec", store=store,
        )

    def test_valid_knowledge_with_authority_kind(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
            authority_kind="approve",
        )
        store.insert(row)
        assert_knowledge_current(
            tenant_id=tenant_a, operator_id=operator,
            role_id=role, authority_kind="approve", store=store,
        )


# ---------------------------------------------------------------------------
# assert_knowledge_current — stale / expired / revoked
# ---------------------------------------------------------------------------

class TestAssertKnowledgeCurrentStale:
    def test_stale_raises(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.STALE,
        )
        store.insert(row)
        with pytest.raises(KnowledgeStale, match="Knowledge not valid"):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=role, store=store,
            )

    def test_expired_raises(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.EXPIRED,
        )
        store.insert(row)
        with pytest.raises(KnowledgeStale):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=role, store=store,
            )

    def test_revoked_raises(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.REVOKED,
        )
        store.insert(row)
        with pytest.raises(KnowledgeStale):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=role, store=store,
            )

    def test_mixed_states_raises(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        valid_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), state=KnowledgeState.VALID,
        )
        stale_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), state=KnowledgeState.STALE,
        )
        store.insert(valid_row)
        store.insert(stale_row)
        with pytest.raises(KnowledgeStale):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=role, store=store,
            )


# ---------------------------------------------------------------------------
# assert_knowledge_current — missing
# ---------------------------------------------------------------------------

class TestAssertKnowledgeCurrentMissing:
    def test_no_rows_raises(
        self, store, tenant_a, operator, role,
    ):
        store.register_operator(operator, tenant_a)
        with pytest.raises(KnowledgeMissing, match="No knowledge_state"):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=role, store=store,
            )

    def test_wrong_role_raises_missing(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
        )
        store.insert(row)
        other_role = uuid4()
        with pytest.raises(KnowledgeMissing):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=other_role, store=store,
            )

    def test_wrong_action_class_raises_missing(
        self, store, tenant_a, operator, role, policy,
    ):
        store.register_operator(operator, tenant_a)
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
            action_class="shell.exec",
        )
        store.insert(row)
        with pytest.raises(KnowledgeMissing):
            assert_knowledge_current(
                tenant_id=tenant_a, operator_id=operator,
                role_id=role, action_class="data.export", store=store,
            )


# ---------------------------------------------------------------------------
# assert_knowledge_current — cross-tenant
# ---------------------------------------------------------------------------

class TestAssertKnowledgeCurrentCrossTenant:
    def test_cross_tenant_denied(
        self, store, tenant_a, tenant_b, operator, role,
    ):
        store.register_operator(operator, tenant_a)
        with pytest.raises(CrossTenantDenied, match="belongs to tenant"):
            assert_knowledge_current(
                tenant_id=tenant_b, operator_id=operator,
                role_id=role, store=store,
            )


# ---------------------------------------------------------------------------
# recalibrate — policy_revision
# ---------------------------------------------------------------------------

class TestRecalibratePolicyRevision:
    def test_policy_revision_staleness(
        self, store, tenant_a, operator, role,
    ):
        policy_a = uuid4()
        policy_b = uuid4()

        row_a1 = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy_a, state=KnowledgeState.VALID,
        )
        row_a2 = _make_row(
            tenant_id=tenant_a, user_operator_id=uuid4(),
            role_id=role, policy_id=policy_a, state=KnowledgeState.VALID,
        )
        row_b = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy_b, state=KnowledgeState.VALID,
        )
        store.insert(row_a1)
        store.insert(row_a2)
        store.insert(row_b)

        recalibrate(
            trigger="policy_revision", tenant_id=tenant_a,
            policy_id=policy_a, store=store,
        )

        # Both rows for policy_a should now be stale
        assert store.query(tenant_id=tenant_a, policy_id=policy_a)[0].state == KnowledgeState.STALE
        assert store.query(tenant_id=tenant_a, policy_id=policy_a)[1].state == KnowledgeState.STALE
        # Row for policy_b should still be valid
        assert store.query(tenant_id=tenant_a, policy_id=policy_b)[0].state == KnowledgeState.VALID

    def test_policy_revision_requires_policy_id(
        self, store, tenant_a,
    ):
        with pytest.raises(ValueError, match="policy_id is required"):
            recalibrate(
                trigger="policy_revision", tenant_id=tenant_a, store=store,
            )


# ---------------------------------------------------------------------------
# recalibrate — role_change
# ---------------------------------------------------------------------------

class TestRecalibrateRoleChange:
    def test_role_change_old_revoked_new_stale(
        self, store, tenant_a, operator,
    ):
        old_role = uuid4()
        new_role = uuid4()
        policy = uuid4()

        old_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=old_role, policy_id=policy, state=KnowledgeState.VALID,
        )
        new_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=new_role, policy_id=policy, state=KnowledgeState.VALID,
        )
        store.insert(old_row)
        store.insert(new_row)

        recalibrate(
            trigger="role_change", tenant_id=tenant_a,
            user_operator_id=operator, old_role_id=old_role,
            new_role_id=new_role, store=store,
        )

        old_updated = store.query(
            tenant_id=tenant_a, role_id=old_role,
        )[0]
        assert old_updated.state == KnowledgeState.REVOKED
        assert old_updated.state_reason == "Role change"

        new_updated = store.query(
            tenant_id=tenant_a, role_id=new_role,
        )[0]
        assert new_updated.state == KnowledgeState.STALE
        assert "new role" in new_updated.state_reason

    def test_role_change_requires_operator_id(
        self, store, tenant_a,
    ):
        with pytest.raises(
            ValueError, match="user_operator_id is required"
        ):
            recalibrate(
                trigger="role_change", tenant_id=tenant_a, store=store,
            )

    def test_role_change_only_old_role(self, store, tenant_a, operator):
        old_role = uuid4()
        policy = uuid4()
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=old_role, policy_id=policy, state=KnowledgeState.VALID,
        )
        store.insert(row)
        recalibrate(
            trigger="role_change", tenant_id=tenant_a,
            user_operator_id=operator, old_role_id=old_role, store=store,
        )
        assert store.query(tenant_id=tenant_a)[0].state == KnowledgeState.REVOKED

    def test_role_change_only_new_role(self, store, tenant_a, operator):
        new_role = uuid4()
        policy = uuid4()
        row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=new_role, policy_id=policy, state=KnowledgeState.VALID,
        )
        store.insert(row)
        recalibrate(
            trigger="role_change", tenant_id=tenant_a,
            user_operator_id=operator, new_role_id=new_role, store=store,
        )
        assert store.query(tenant_id=tenant_a)[0].state == KnowledgeState.STALE


# ---------------------------------------------------------------------------
# recalibrate — scheduled_expiry
# ---------------------------------------------------------------------------

class TestRecalibrateScheduledExpiry:
    def test_scheduled_expiry(self, store, tenant_a, operator, role, policy):
        past = datetime.now(timezone.utc) - timedelta(days=1)
        future = datetime.now(timezone.utc) + timedelta(days=30)

        expired_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=policy, state=KnowledgeState.VALID,
            next_due=past,
        )
        future_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), state=KnowledgeState.VALID,
            next_due=future,
        )
        no_due_row = _make_row(
            tenant_id=tenant_a, user_operator_id=operator,
            role_id=role, policy_id=uuid4(), state=KnowledgeState.VALID,
        )
        store.insert(expired_row)
        store.insert(future_row)
        store.insert(no_due_row)

        recalibrate(
            trigger="scheduled_expiry", tenant_id=tenant_a, store=store,
        )

        # Expired row -> expired
        assert store.query(
            tenant_id=tenant_a, policy_id=policy,
        )[0].state == KnowledgeState.EXPIRED
        # Future row -> still valid
        assert store.query(
            tenant_id=tenant_a, policy_id=future_row.policy_id,
        )[0].state == KnowledgeState.VALID
        # No due row -> still valid
        assert store.query(
            tenant_id=tenant_a, policy_id=no_due_row.policy_id,
        )[0].state == KnowledgeState.VALID


# ---------------------------------------------------------------------------
# recalibrate — invalid trigger
# ---------------------------------------------------------------------------

class TestRecalibrateInvalid:
    def test_unknown_trigger_raises(self, store, tenant_a):
        with pytest.raises(ValueError, match="Unknown trigger"):
            recalibrate(
                trigger="bogus", tenant_id=tenant_a, store=store,
            )
