"""
Tenant Surface Registry — WQ-UNI-216

Must-log surface declarations for tenant isolation operations.
Per surface_registry_enforcement.md (WQ-159): all tenant isolation violation
writers must be declared as must-log surfaces.

This module registers the surfaces through which cross-tenant access is blocked:
    - tenant_data          — Evidence, candidates, submissions
    - control_bindings     — Per-tenant control-to-workflow assignments
    - audit_log            — ImmutableEventLog records scoped to org
    - role_bindings        — Actor-to-role assignments
    - egress_config        — Delivery transports and endpoints
    - exception_registry   — Exception grants and expiry state
    - scheduled_reports    — Report subscriptions and delivery configs
    - intake_sessions      — EVF intake sessions and submission state

Authority: runtime/compliance/tenant_surface_registry.py
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Surface category constants — match architect design §4.1 table
# ---------------------------------------------------------------------------

TENANT_SURFACES = {
    "tenant_data": {
        "description": "All candidate state, evidence, submissions, and derived artifacts",
        "isolation": "strict",
        "examples": ["evidence", "candidate", "submission", "derived_artifact"],
    },
    "control_bindings": {
        "description": "Per-tenant control-to-workflow assignments",
        "isolation": "strict",
        "examples": ["control_id → workflow_id mapping"],
    },
    "audit_log": {
        "description": "ImmutableEventLog records scoped to this org",
        "isolation": "strict",
        "examples": ["immutable_event_log records"],
    },
    "role_bindings": {
        "description": "Actor-to-role assignments for this org",
        "isolation": "strict",
        "examples": ["actor → role assignments"],
    },
    "egress_config": {
        "description": "Delivery transports, endpoints, and delivery preferences",
        "isolation": "strict",
        "examples": ["email_transport", "webhook_endpoint", "api_pull_path"],
    },
    "exception_registry": {
        "description": "Exception grants, justifications, and expiry state",
        "isolation": "strict",
        "examples": ["exception_grant", "justification", "expiry_state"],
    },
    "scheduled_reports": {
        "description": "Report subscriptions and delivery configurations",
        "isolation": "strict",
        "examples": ["report_subscription", "cadence_config", "report_content"],
    },
    "intake_sessions": {
        "description": "EVF intake sessions and submission state",
        "isolation": "strict",
        "examples": ["session_data", "field_values", "evidence_bindings"],
    },
}


# ---------------------------------------------------------------------------
# Shared surfaces constants — match architect design §5 table
# ---------------------------------------------------------------------------

SHARED_SURFACES = {
    "runtime_engine": {
        "description": "Decision logic, invariant evaluation, and UCL/SoD checks",
        "examples": ["enforcement_gate.py"],
    },
    "control_definitions": {
        "description": "Canonical control definitions (WQ-100 equivalents)",
        "examples": ["runtime/compliance/rules/"],
    },
    "schemas": {
        "description": "EVF and PRISM schemas — shared definitions",
        "examples": ["runtime/evf/schema.py", "runtime/prism/schema.py"],
    },
    "invariant_definitions": {
        "description": "Invariant logic — shared; org_id only for audit logging",
        "examples": ["runtime/compliance/invariant/*.py"],
    },
    "surface_registry": {
        "description": "Must-log surface declarations",
        "examples": ["runtime/compliance/audit_surface_registry.py"],
    },
    "event_type_enum": {
        "description": "Canonical event types in ImmutableEventLog",
        "examples": ["runtime/state/immutable_event_log.py::EventType"],
    },
}


# ---------------------------------------------------------------------------
# Enforcement point constants
# ---------------------------------------------------------------------------

ENFORCEMENT_LAYERS = {
    "query_layer": {
        "description": "All database queries",
        "mechanism": "org_id filter is mandatory on every query against tenant-scoped tables",
        "failure": "MISSING_ORG_ID_FILTER",
    },
    "application_layer": {
        "description": "Service/API entry points",
        "mechanism": "org_id extracted from session context; verified before operation",
        "failure": "CROSS_TENANT_ISOLATION_VIOLATION",
    },
    "event_layer": {
        "description": "ImmutableEventLog emission",
        "mechanism": "org_id required in every event payload; cross-org emission is rejected",
        "failure": "MISSING_ORG_ID_IN_EVENT",
    },
}


# ---------------------------------------------------------------------------
# Surface access validation helper
# ---------------------------------------------------------------------------

def is_tenant_isolated_surface(surface_name: str) -> bool:
    """
    Return True if surface_name is a tenant-isolated surface.

    Tenant-isolated surfaces require org_id filter on all operations.
    """
    return surface_name in TENANT_SURFACES


def is_shared_surface(surface_name: str) -> bool:
    """
    Return True if surface_name is a shared surface.

    Shared surfaces are identical across all tenants and do not require
    org_id partitioning for the schema/definition itself.
    """
    return surface_name in SHARED_SURFACES


def get_isolation_category(surface_name: str) -> str | None:
    """
    Return the isolation category for a surface name.

    Returns "strict", "shared", or None (unknown surface).
    """
    if surface_name in TENANT_SURFACES:
        return "strict"
    if surface_name in SHARED_SURFACES:
        return "shared"
    return None