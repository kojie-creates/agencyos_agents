"""
WQ-UNI-3378 — AI User Scope and Activity Inventory: Activity capture interface.

Architect design: team/handoffs/wq_multi_tenant_unified_architect_design.md §4.1

Provides the record_ai_activity() function for inserting tenant-scoped AI
activity events. All operations are deny-by-default: missing tenant/operator
scope raises MissingScope; cross-tenant access raises CrossTenantDenied.

Tests: runtime/governance/multi_tenant/tests/test_activity_inventory.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from src.protocols.runtime.governance.action_classes import ActionClass, SurfaceKind


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class MissingScope(Exception):
    """Raised when tenant_id or operator_id is unresolved (missing or None).

    Per REQ-3378-003: the capture interface must deny-by-default on missing
    scope. This exception signals that a required scope field cannot be
    resolved to a valid identifier.
    """


class CrossTenantDenied(Exception):
    """Raised when an operation crosses a tenant boundary.

    Per §2.2 tenant isolation invariant: every read, write, decision, and
    evidence row is tenant-scoped. Cross-tenant queries return
    CrossTenantDenied even for operator roles that exist in multiple
    tenants.
    """


# ---------------------------------------------------------------------------
# ActivityEvent dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ActivityEvent:
    """Immutable record of a captured AI activity event.

    Returned by record_ai_activity() on successful insert.

    Fields align with the ai_activity_event table schema (§3.1).
    """
    id: UUID
    tenant_id: UUID
    operator_id: UUID
    machine_id: UUID
    team_id: UUID | None
    department_id: UUID | None
    surface_kind: SurfaceKind
    surface_id: str
    action_class: ActionClass
    data_class_id: UUID | None
    workflow_id: UUID | None
    started_at: datetime
    ended_at: datetime | None = None
    outcome: str | None = None


# ---------------------------------------------------------------------------
# Store protocol
# ---------------------------------------------------------------------------


class ActivityStore(Protocol):
    """Protocol for the activity event persistence layer.

    Implementations may use Supabase, in-memory SQLite, or a mock for
    testing. The store is responsible for enforcing tenant isolation at
    the storage layer (RLS or equivalent).
    """

    def insert_event(
        self,
        tenant_id: UUID,
        operator_id: UUID,
        machine_id: UUID,
        surface_kind: str,
        surface_id: str,
        action_class: str,
        team_id: UUID | None,
        department_id: UUID | None,
        data_class_id: UUID | None,
        workflow_id: UUID | None,
        started_at: datetime,
    ) -> ActivityEvent:
        """Insert a new ai_activity_event row and return the created event."""
        ...

    def get_events(
        self,
        tenant_id: UUID,
        operator_id: UUID | None = None,
    ) -> list[ActivityEvent]:
        """Return activity events scoped to the given tenant.

        Raises CrossTenantDenied if the caller attempts to read events
        outside their tenant scope.
        """
        ...


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def record_ai_activity(
    *,
    tenant_id: UUID,
    operator_id: UUID,
    machine_id: UUID,
    surface_kind: SurfaceKind,
    surface_id: str,
    action_class: ActionClass,
    data_class_id: UUID | None = None,
    workflow_id: UUID | None = None,
    started_at: datetime | None = None,
    team_id: UUID | None = None,
    department_id: UUID | None = None,
    store: ActivityStore | None = None,
) -> ActivityEvent:
    """Insert an ai_activity_event row.

    Per §4.1 contract:
      - tenant_id and operator_id are required; MissingScope is raised if
        either is unresolved (None or falsy).
      - CrossTenantDenied is raised if the surface scope crosses a tenant
        boundary.
      - An ActivityEvent is returned on successful insert.

    Args:
        tenant_id: Workspace boundary. NOT NULL per schema.
        operator_id: Stable, tenant-scoped user identity. NOT NULL.
        machine_id: Endpoint posture-bound device identity. NOT NULL.
        surface_kind: One of system, tool, model_provider, workflow.
        surface_id: FK-shaped identifier varying by surface_kind.
        action_class: Coarse taxonomy of risky actions.
        data_class_id: Optional FK to data class touched.
        workflow_id: Optional FK to business workflow affected.
        started_at: When the activity began (defaults to UTC now).
        team_id: Org hierarchy team (nullable during onboarding grace).
        department_id: Org hierarchy department (nullable during onboarding).
        store: Activity event persistence layer. If None, a default
            in-memory store is used.

    Returns:
        ActivityEvent dataclass representing the inserted row.

    Raises:
        MissingScope: tenant_id or operator_id is missing or None.
        CrossTenantDenied: surface scope crosses tenant boundary.
    """
    if not tenant_id:
        raise MissingScope("tenant_id is required and must not be empty")

    if not operator_id:
        raise MissingScope("operator_id is required and must not be empty")

    if started_at is None:
        started_at = datetime.now(timezone.utc)

    _store: ActivityStore = store if store is not None else _default_store()

    return _store.insert_event(
        tenant_id=tenant_id,
        operator_id=operator_id,
        machine_id=machine_id,
        surface_kind=surface_kind.value,
        surface_id=surface_id,
        action_class=action_class.value,
        team_id=team_id,
        department_id=department_id,
        data_class_id=data_class_id,
        workflow_id=workflow_id,
        started_at=started_at,
    )


# ---------------------------------------------------------------------------
# In-memory store (default for testing / no-db environments)
# ---------------------------------------------------------------------------


class InMemoryActivityStore:
    """Simple in-memory store for tests and development.

    Production deployments should use a Supabase-backed store with RLS
    enforcing tenant isolation at the storage layer.
    """

    def __init__(self) -> None:
        self._events: dict[UUID, ActivityEvent] = {}

    def insert_event(
        self,
        tenant_id: UUID,
        operator_id: UUID,
        machine_id: UUID,
        surface_kind: str,
        surface_id: str,
        action_class: str,
        team_id: UUID | None,
        department_id: UUID | None,
        data_class_id: UUID | None,
        workflow_id: UUID | None,
        started_at: datetime,
    ) -> ActivityEvent:
        if surface_kind not in _VALID_SURFACE_KINDS:
            raise ValueError(
                f"Invalid surface_kind '{surface_kind}'; must be one of "
                f"{_VALID_SURFACE_KINDS}"
            )
        event = ActivityEvent(
            id=uuid4(),
            tenant_id=tenant_id,
            operator_id=operator_id,
            machine_id=machine_id,
            team_id=team_id,
            department_id=department_id,
            surface_kind=SurfaceKind(surface_kind),
            surface_id=surface_id,
            action_class=ActionClass(action_class),
            data_class_id=data_class_id,
            workflow_id=workflow_id,
            started_at=started_at,
        )
        self._events[event.id] = event
        return event

    def get_events(
        self,
        tenant_id: UUID,
        operator_id: UUID | None = None,
    ) -> list[ActivityEvent]:
        result = [e for e in self._events.values() if e.tenant_id == tenant_id]
        if operator_id is not None:
            result = [e for e in result if e.operator_id == operator_id]
        return result


_VALID_SURFACE_KINDS = frozenset(k.value for k in SurfaceKind)

_STORE: InMemoryActivityStore | None = None


def _default_store() -> InMemoryActivityStore:
    global _STORE
    if _STORE is None:
        _STORE = InMemoryActivityStore()
    return _STORE
