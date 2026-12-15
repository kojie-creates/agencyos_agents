"""
Tenant Isolation Layer — WQ-UNI-216
runtime/tenants/

Singleton package for multi-tenant isolation enforcement in OBEXGATE.

Components:
    TenantResolver  — single shared org_id resolver (per Invariant 5)
    TenantContext   — execution context carrier for org_id
    CrossTenantIsolationViolation — typed failure payload

Exports:
    TenantResolver, TenantContext, CrossTenantIsolationViolation,
    TenantResolutionError, CROSS_TENANT_ISOLATION_VIOLATION
"""

from __future__ import annotations

from src.protocols.runtime.tenants.resolver import TenantResolver
from src.protocols.runtime.tenants.context import TenantContext
from src.protocols.runtime.tenants.violations import (
    CrossTenantIsolationViolation,
    TenantResolutionError,
    CROSS_TENANT_ISOLATION_VIOLATION,
)

__all__ = [
    "TenantResolver",
    "TenantContext",
    "CrossTenantIsolationViolation",
    "TenantResolutionError",
    "CROSS_TENANT_ISOLATION_VIOLATION",
]