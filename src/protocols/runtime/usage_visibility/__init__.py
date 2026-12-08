"""
Usage Visibility API — WQ-UNI-219.

Read-only customer-facing REST interface that exposes aggregated usage metrics
derived from the WQ-UNI-218 metering framework. All metrics are tenant-scoped
and RBAC-enforced.

Public exports:
    UsageEventCounts, UsagePeriodSummary, UsageTierUtilization, UsageTrend
    UsageAPIError, TenantScopeMismatchError, UnauthorizedError, ForbiddenError
    InvalidRoleError, InvalidPeriodError, InvalidMetricError
    MetricsNotAvailableError, SchemaVersionMismatchError
    RBACEnforcer, SharedCanonicalRoleResolver
    get_usage_events, get_usage_summary, get_usage_tier, get_usage_trends
"""

from __future__ import annotations

from runtime.usage_visibility.schemas import (
    UsageEventCounts,
    UsagePeriodSummary,
    UsageTierUtilization,
    UsageTrend,
    UsageResponseMeta,
    SuccessResponse,
    ErrorResponse,
)
from runtime.usage_visibility.exceptions import (
    UsageAPIError,
    TenantScopeMismatchError,
    UnauthorizedError,
    ForbiddenError,
    InvalidRoleError,
    InvalidPeriodError,
    InvalidMetricError,
    MetricsNotAvailableError,
    SchemaVersionMismatchError,
)
from runtime.usage_visibility.auth import RBACEnforcer, SharedCanonicalRoleResolver
from runtime.usage_visibility.metrics import get_usage_events, get_usage_summary
from runtime.usage_visibility.tier import get_usage_tier
from runtime.usage_visibility.trends import get_usage_trends

__all__ = [
    # Schemas
    "UsageEventCounts",
    "UsagePeriodSummary",
    "UsageTierUtilization",
    "UsageTrend",
    "UsageResponseMeta",
    "SuccessResponse",
    "ErrorResponse",
    # Exceptions
    "UsageAPIError",
    "TenantScopeMismatchError",
    "UnauthorizedError",
    "ForbiddenError",
    "InvalidRoleError",
    "InvalidPeriodError",
    "InvalidMetricError",
    "MetricsNotAvailableError",
    "SchemaVersionMismatchError",
    # Auth
    "RBACEnforcer",
    "SharedCanonicalRoleResolver",
    # Metrics
    "get_usage_events",
    "get_usage_summary",
    "get_usage_tier",
    "get_usage_trends",
]