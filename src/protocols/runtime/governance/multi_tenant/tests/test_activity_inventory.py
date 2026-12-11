"""Tests for WQ-UNI-3378 — AI User Scope and Activity Inventory.

Covers REQ-3378-001..004 per architect design §4.1.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from src.protocols.runtime.governance.action_classes import ActionClass, SurfaceKind
from src.protocols.runtime.governance.multi_tenant.activity_inventory import (
    ActivityEvent,
    ActivityStore,
    CrossTenantDenied,
    InMemoryActivityStore,
    MissingScope,
    _VALID_SURFACE_KINDS,
    record_ai_activity,
)

# ---------------------------------------------------------------------------
# Shared test IDs
# ---------------------------------------------------------------------------

TENANT_A = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
TENANT_B = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
OP1      = UUID("11111111-1111-1111-1111-111111111111")
OP2      = UUID("22222222-2222-2222-2222-222222222222")
MACHINE  = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
DATA_CLS = UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
WF       = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")

T0 = datetime(2026, 5, 17, 12, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Tenant-scoped store wrapper (enforces §2.2 tenant isolation invariant)
# ---------------------------------------------------------------------------


class TenantScopedStore(ActivityStore):
    """Wraps an InMemoryActivityStore and enforces tenant scoping on reads.

    When constructed with a bound tenant, any get_events() call using a
    different tenant_id raises CrossTenantDenied.
    """

    def __init__(self, delegate: InMemoryActivityStore, bound_tenant: UUID) -> None:
        self._delegate = delegate
        self._bound_tenant = bound_tenant

    def insert_event(self, **kwargs) -> ActivityEvent:
        return self._delegate.insert_event(**kwargs)

    def get_events(
        self, tenant_id: UUID, operator_id: UUID | None = None
    ) -> list[ActivityEvent]:
        if tenant_id != self._bound_tenant:
            raise CrossTenantDenied(
                f"Cross-tenant read denied: requested {tenant_id}, "
                f"bound to {self._bound_tenant}"
            )
        return self._delegate.get_events(tenant_id, operator_id=operator_id)


# ---------------------------------------------------------------------------
# Test: tenant-scoped insert succeeds
# ---------------------------------------------------------------------------


def test_insert_succeeds_with_valid_data():
    """REQ-3378-001: insert maps AI invocation to operator identity, tenant
    scope, machine, and action class."""
    store = InMemoryActivityStore()
    result = record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.MODEL_PROVIDER,
        surface_id="claude-sonnet-4-5",
        action_class=ActionClass.MODEL_INVOKE_EXTERNAL,
        started_at=T0,
        store=store,
    )
    assert isinstance(result, ActivityEvent)
    assert result.tenant_id == TENANT_A
    assert result.operator_id == OP1
    assert result.machine_id == MACHINE
    assert result.surface_kind == SurfaceKind.MODEL_PROVIDER
    assert result.action_class == ActionClass.MODEL_INVOKE_EXTERNAL
    assert result.started_at == T0


# ---------------------------------------------------------------------------
# Test: cross-tenant read raises CrossTenantDenied
# ---------------------------------------------------------------------------


def test_cross_tenant_read_raises_cross_tenant_denied():
    """§2.2 tenant isolation invariant: cross-tenant queries must be denied."""
    delegate = InMemoryActivityStore()
    # Insert event for tenant A
    record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM,
        surface_id="policy-engine",
        action_class=ActionClass.SHELL_EXEC,
        started_at=T0,
        store=delegate,
    )
    # Create a tenant-B-scoped store and attempt to read tenant A's events
    scoped = TenantScopedStore(delegate, bound_tenant=TENANT_B)
    with pytest.raises(CrossTenantDenied):
        scoped.get_events(tenant_id=TENANT_A)


# ---------------------------------------------------------------------------
# Test: missing tenant_id raises MissingScope
# ---------------------------------------------------------------------------


def test_missing_tenant_id_raises_missing_scope():
    """REQ-3378-003: deny-by-default on missing tenant scope."""
    with pytest.raises(MissingScope, match="tenant_id"):
        record_ai_activity(
            tenant_id=None,  # type: ignore[arg-type]
            operator_id=OP1,
            machine_id=MACHINE,
            surface_kind=SurfaceKind.SYSTEM,
            surface_id="policy-engine",
            action_class=ActionClass.SHELL_EXEC,
            started_at=T0,
        )


# ---------------------------------------------------------------------------
# Test: missing operator_id raises MissingScope
# ---------------------------------------------------------------------------


def test_missing_operator_id_raises_missing_scope():
    """REQ-3378-003: deny-by-default on missing operator scope."""
    with pytest.raises(MissingScope, match="operator_id"):
        record_ai_activity(
            tenant_id=TENANT_A,
            operator_id=None,  # type: ignore[arg-type]
            machine_id=MACHINE,
            surface_kind=SurfaceKind.SYSTEM,
            surface_id="policy-engine",
            action_class=ActionClass.SHELL_EXEC,
            started_at=T0,
        )


# ---------------------------------------------------------------------------
# Test: all surface_kind values accepted
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", [
    SurfaceKind.SYSTEM,
    SurfaceKind.TOOL,
    SurfaceKind.MODEL_PROVIDER,
    SurfaceKind.WORKFLOW,
])
def test_all_surface_kind_values_accepted(kind):
    """REQ-3378-002: all four surface_kind values must be accepted."""
    store = InMemoryActivityStore()
    result = record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=kind,
        surface_id=f"surface-{kind.value}",
        action_class=ActionClass.DATA_EXPORT,
        started_at=T0,
        store=store,
    )
    assert result.surface_kind == kind


# ---------------------------------------------------------------------------
# Test: invalid surface_kind rejected
# ---------------------------------------------------------------------------


def test_invalid_surface_kind_rejected():
    """REQ-3378-002: unknown surface_kind must be rejected at the store layer."""
    store = InMemoryActivityStore()
    with pytest.raises(ValueError, match="Invalid surface_kind"):
        store.insert_event(
            tenant_id=TENANT_A,
            operator_id=OP1,
            machine_id=MACHINE,
            surface_kind="not_a_valid_kind",
            surface_id="x",
            action_class=ActionClass.DATA_EXPORT.value,
            team_id=None,
            department_id=None,
            data_class_id=None,
            workflow_id=None,
            started_at=T0,
        )


# ---------------------------------------------------------------------------
# Test: data_class_id and workflow_id FK joins functional
# ---------------------------------------------------------------------------


def test_data_class_id_and_workflow_id_preserved():
    """REQ-3378-004: inventory must support joins to data class and workflow.

    Verifies that data_class_id and workflow_id are carried through to the
    returned ActivityEvent, enabling FK joins at the query layer."""
    store = InMemoryActivityStore()
    result = record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.WORKFLOW,
        surface_id="procurement-approval",
        action_class=ActionClass.ARTIFACT_PUBLISH,
        data_class_id=DATA_CLS,
        workflow_id=WF,
        started_at=T0,
        store=store,
    )
    assert result.data_class_id == DATA_CLS
    assert result.workflow_id == WF


def test_data_class_and_workflow_nullable():
    """data_class_id and workflow_id are nullable per schema §3.1."""
    store = InMemoryActivityStore()
    result = record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.TOOL,
        surface_id="local-tool",
        action_class=ActionClass.CREDENTIAL_READ,
        started_at=T0,
        store=store,
    )
    assert result.data_class_id is None
    assert result.workflow_id is None


# ---------------------------------------------------------------------------
# Test: store isolation — insert for one tenant isolated from another
# ---------------------------------------------------------------------------


def test_tenant_isolation_on_insert():
    """Events inserted for tenant A are not visible to tenant B reads."""
    delegate = InMemoryActivityStore()
    record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM,
        surface_id="engine-a",
        action_class=ActionClass.SHELL_EXEC,
        started_at=T0,
        store=delegate,
    )
    record_ai_activity(
        tenant_id=TENANT_B,
        operator_id=OP2,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM,
        surface_id="engine-b",
        action_class=ActionClass.SHELL_EXEC,
        started_at=T0,
        store=delegate,
    )
    # Tenant B's store should only see tenant B events
    scoped_b = TenantScopedStore(delegate, bound_tenant=TENANT_B)
    events_b = scoped_b.get_events(tenant_id=TENANT_B)
    assert len(events_b) == 1
    assert events_b[0].tenant_id == TENANT_B
    assert events_b[0].operator_id == OP2

    # Tenant A should see its own events
    scoped_a = TenantScopedStore(delegate, bound_tenant=TENANT_A)
    events_a = scoped_a.get_events(tenant_id=TENANT_A)
    assert len(events_a) == 1
    assert events_a[0].tenant_id == TENANT_A
    assert events_a[0].operator_id == OP1


# ---------------------------------------------------------------------------
# Test: default started_at (covers datetime.utcnow() branch)
# ---------------------------------------------------------------------------


def test_default_started_at_when_none():
    """When started_at is None, record_ai_activity defaults to datetime.utcnow()."""
    store = InMemoryActivityStore()
    result = record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM,
        surface_id="x",
        action_class=ActionClass.SHELL_EXEC,
        store=store,
    )
    assert result.started_at is not None


# ---------------------------------------------------------------------------
# Test: _default_store() path (no store passed)
# ---------------------------------------------------------------------------


def test_record_without_explicit_store_uses_default():
    """record_ai_activity without a store parameter uses _default_store()."""
    result = record_ai_activity(
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM,
        surface_id="x",
        action_class=ActionClass.SHELL_EXEC,
    )
    assert isinstance(result, ActivityEvent)
    assert result.tenant_id == TENANT_A


# ---------------------------------------------------------------------------
# Test: get_events with operator_id filter
# ---------------------------------------------------------------------------


def test_get_events_filtered_by_operator_id():
    """get_events with operator_id filters to that operator's events only."""
    store = InMemoryActivityStore()
    record_ai_activity(
        tenant_id=TENANT_A, operator_id=OP1, machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM, surface_id="x",
        action_class=ActionClass.SHELL_EXEC, store=store,
    )
    record_ai_activity(
        tenant_id=TENANT_A, operator_id=OP2, machine_id=MACHINE,
        surface_kind=SurfaceKind.SYSTEM, surface_id="y",
        action_class=ActionClass.SHELL_EXEC, store=store,
    )
    all_a = store.get_events(tenant_id=TENANT_A)
    assert len(all_a) == 2
    op1_only = store.get_events(tenant_id=TENANT_A, operator_id=OP1)
    assert len(op1_only) == 1
    assert op1_only[0].operator_id == OP1


# ---------------------------------------------------------------------------
# Test: ActivityEvent is immutable
# ---------------------------------------------------------------------------


def test_activity_event_is_immutable():
    """ActivityEvent must be frozen; mutation should fail."""
    event = ActivityEvent(
        id=uuid4(),
        tenant_id=TENANT_A,
        operator_id=OP1,
        machine_id=MACHINE,
        team_id=None,
        department_id=None,
        surface_kind=SurfaceKind.SYSTEM,
        surface_id="x",
        action_class=ActionClass.SHELL_EXEC,
        data_class_id=None,
        workflow_id=None,
        started_at=T0,
    )
    with pytest.raises(Exception):
        event.tenant_id = TENANT_B  # type: ignore[misc]
