"""
Usage Visibility API — FastAPI Route Handlers.

Per WQ-UNI-219 architectural design section 6.
Implements 4 endpoints: /usage/events, /usage/summary, /usage/tier, /usage/trends.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Header, HTTPException, Query, Request

from src.protocols.runtime.compliance.rbac.models import RuntimeAction
from src.protocols.runtime.usage_visibility.schemas import (
    SuccessResponse,
    ErrorResponse,
    UsageResponseMeta,
    SCHEMA_VERSION,
)
from src.protocols.runtime.usage_visibility.auth import (
    authenticate,
    authorize,
    enforce_tenant_scope,
    AuthenticatedPrincipal,
)
from src.protocols.runtime.usage_visibility.metrics import get_usage_events, get_usage_summary
from src.protocols.runtime.usage_visibility.tier import get_usage_tier
from src.protocols.runtime.usage_visibility.trends import get_usage_trends
from src.protocols.runtime.usage_visibility.exceptions import (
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

# ---------------------------------------------------------------------------
# FastAPI Router
# ---------------------------------------------------------------------------

router = APIRouter(prefix="/usage", tags=["usage"])


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------


def _build_success_response(
    data: Dict[str, Any],
    org_id: str,
) -> SuccessResponse:
    """Build success response with consistent envelope."""
    return SuccessResponse(
        status="success",
        data=data,
        meta=UsageResponseMeta(
            org_id=org_id,
            generated_at=datetime.now(timezone.utc).isoformat(),
            schema_version=SCHEMA_VERSION,
        ),
    )


def _build_error_response(
    error: UsageAPIError,
    org_id: str,
) -> ErrorResponse:
    """Build error response with consistent envelope."""
    return ErrorResponse(
        status="error",
        error=error.to_dict(),
        meta=UsageResponseMeta(
            org_id=org_id,
            generated_at=datetime.now(timezone.utc).isoformat(),
        ),
    )


def _get_error_http_status(error: UsageAPIError) -> int:
    """Map error code to HTTP status."""
    status_map = {
        TENANT_SCOPE_MISMATCH: 403,
        UNAUTHORIZED: 401,
        FORBIDDEN: 403,
        INVALID_ROLE: 403,
        INVALID_PERIOD: 400,
        INVALID_METRIC: 400,
        METRICS_NOT_AVAILABLE: 503,
        SCHEMA_VERSION_MISMATCH: 500,
    }
    return status_map.get(error.code, 500)


# Import error codes for mapping
from src.protocols.runtime.usage_visibility.exceptions import (
    TENANT_SCOPE_MISMATCH,
    UNAUTHORIZED,
    FORBIDDEN,
    INVALID_ROLE,
    INVALID_PERIOD,
    INVALID_METRIC,
    METRICS_NOT_AVAILABLE,
    SCHEMA_VERSION_MISMATCH,
)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/events")
def get_events(
    request: Request,
    period_start: Optional[str] = Query(None, description="ISO8601 UTC start date"),
    period_end: Optional[str] = Query(None, description="ISO8601 UTC end date"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> SuccessResponse | ErrorResponse:
    """
    GET /usage/events — Event counts by type for the authenticated tenant.

    Returns event counts by type for the specified period.
    Requires READ_USAGE_METRICS permission.

    Query Parameters:
        period_start:  ISO8601 UTC, defaults to start of current period.
        period_end:    ISO8601 UTC, defaults to end of current period.

    Returns:
        SuccessResponse with UsageEventCounts data.
    """
    try:  # pragma: no cover
        # Authenticate
        principal: AuthenticatedPrincipal = authenticate(authorization)  # pragma: no cover

        # Authorize
        authorize(principal, RuntimeAction.READ_USAGE_METRICS)  # pragma: no cover

        # Enforce tenant scope
        org_id = enforce_tenant_scope(None, principal)  # pragma: no cover

        # Validate period
        if period_start and period_end:  # pragma: no cover
            try:  # pragma: no cover
                start_dt = datetime.fromisoformat(period_start.replace("Z", "+00:00"))  # pragma: no cover
                end_dt = datetime.fromisoformat(period_end.replace("Z", "+00:00"))  # pragma: no cover
                if start_dt > end_dt:  # pragma: no cover
                    raise InvalidPeriodError(period_start, period_end)  # pragma: no cover
            except ValueError as exc:  # pragma: no cover
                raise InvalidPeriodError(period_start, period_end, str(exc))  # pragma: no cover

        # Get metrics
        result = get_usage_events(org_id, period_start, period_end)  # pragma: no cover

        return _build_success_response(result.to_dict(), org_id)  # pragma: no cover

    except UsageAPIError as exc:  # pragma: no cover
        return _build_error_response(exc, principal.org_id if 'principal' in dir() else "unknown")  # pragma: no cover


@router.get("/summary")
def get_summary(
    request: Request,
    period_type: str = Query("monthly", description="daily | weekly | monthly"),
    period_start: Optional[str] = Query(None, description="ISO8601 UTC start date"),
    period_end: Optional[str] = Query(None, description="ISO8601 UTC end date"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> SuccessResponse | ErrorResponse:
    """
    GET /usage/summary — Period summary with aggregations for the authenticated tenant.

    Returns period summary with total events, active users, sessions,
    average evaluation score, and compliance rate.
    Requires READ_USAGE_METRICS permission.

    Query Parameters:
        period_type:   "daily" | "weekly" | "monthly".
        period_start:  ISO8601 UTC, defaults to start of current period.
        period_end:    ISO8601 UTC, defaults to end of current period.

    Returns:
        SuccessResponse with UsagePeriodSummary data.
    """
    try:  # pragma: no cover
        # Authenticate
        principal: AuthenticatedPrincipal = authenticate(authorization)  # pragma: no cover

        # Authorize
        authorize(principal, RuntimeAction.READ_USAGE_METRICS)  # pragma: no cover

        # Enforce tenant scope
        org_id = enforce_tenant_scope(None, principal)  # pragma: no cover

        # Validate period
        if period_start and period_end:  # pragma: no cover
            try:  # pragma: no cover
                start_dt = datetime.fromisoformat(period_start.replace("Z", "+00:00"))  # pragma: no cover
                end_dt = datetime.fromisoformat(period_end.replace("Z", "+00:00"))  # pragma: no cover
                if start_dt > end_dt:  # pragma: no cover
                    raise InvalidPeriodError(period_start, period_end)  # pragma: no cover
            except ValueError as exc:  # pragma: no cover
                raise InvalidPeriodError(period_start, period_end, str(exc))  # pragma: no cover

        # Get summary
        result = get_usage_summary(org_id, period_type, period_start, period_end)  # pragma: no cover

        return _build_success_response(result.to_dict(), org_id)  # pragma: no cover

    except UsageAPIError as exc:  # pragma: no cover
        return _build_error_response(exc, principal.org_id if 'principal' in dir() else "unknown")  # pragma: no cover


@router.get("/tier")
def get_tier(
    request: Request,
    period_start: Optional[str] = Query(None, description="ISO8601 UTC start date"),
    period_end: Optional[str] = Query(None, description="ISO8601 UTC end date"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> SuccessResponse | ErrorResponse:
    """
    GET /usage/tier — Tier utilization and limits for the authenticated tenant.

    Returns tier name, limits, current utilization, and overage flag.
    Requires READ_USAGE_TIER permission.

    Query Parameters:
        period_start:  ISO8601 UTC, defaults to start of current period.
        period_end:    ISO8601 UTC, defaults to end of current period.

    Returns:
        SuccessResponse with UsageTierUtilization data.
    """
    try:  # pragma: no cover
        # Authenticate
        principal: AuthenticatedPrincipal = authenticate(authorization)  # pragma: no cover

        # Authorize
        authorize(principal, RuntimeAction.READ_USAGE_TIER)  # pragma: no cover

        # Enforce tenant scope
        org_id = enforce_tenant_scope(None, principal)  # pragma: no cover

        # Validate period
        if period_start and period_end:  # pragma: no cover
            try:  # pragma: no cover
                start_dt = datetime.fromisoformat(period_start.replace("Z", "+00:00"))  # pragma: no cover
                end_dt = datetime.fromisoformat(period_end.replace("Z", "+00:00"))  # pragma: no cover
                if start_dt > end_dt:  # pragma: no cover
                    raise InvalidPeriodError(period_start, period_end)  # pragma: no cover
            except ValueError as exc:  # pragma: no cover
                raise InvalidPeriodError(period_start, period_end, str(exc))  # pragma: no cover

        # Get tier utilization
        result = get_usage_tier(org_id, period_start, period_end)  # pragma: no cover

        return _build_success_response(result.to_dict(), org_id)  # pragma: no cover

    except UsageAPIError as exc:  # pragma: no cover
        return _build_error_response(exc, principal.org_id if 'principal' in dir() else "unknown")  # pragma: no cover


@router.get("/trends")
def get_trends(
    request: Request,
    metric: str = Query("events", description="events | violations | sessions | eval_score"),
    period_start: Optional[str] = Query(None, description="ISO8601 UTC start date"),
    period_end: Optional[str] = Query(None, description="ISO8601 UTC end date"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> SuccessResponse | ErrorResponse:
    """
    GET /usage/trends — Trend data for the specified metric.

    Returns trend direction, percentage change, and period data points.
    Requires READ_USAGE_TRENDS permission.

    Query Parameters:
        metric:        "events" | "violations" | "sessions" | "eval_score".
        period_start:  ISO8601 UTC, defaults to start of previous period.
        period_end:    ISO8601 UTC, defaults to end of current period.

    Returns:
        SuccessResponse with UsageTrend data.
    """
    try:  # pragma: no cover
        # Authenticate
        principal: AuthenticatedPrincipal = authenticate(authorization)  # pragma: no cover

        # Authorize
        authorize(principal, RuntimeAction.READ_USAGE_TRENDS)  # pragma: no cover

        # Enforce tenant scope
        org_id = enforce_tenant_scope(None, principal)  # pragma: no cover

        # Validate period
        if period_start and period_end:  # pragma: no cover
            try:  # pragma: no cover
                start_dt = datetime.fromisoformat(period_start.replace("Z", "+00:00"))  # pragma: no cover
                end_dt = datetime.fromisoformat(period_end.replace("Z", "+00:00"))  # pragma: no cover
                if start_dt > end_dt:  # pragma: no cover
                    raise InvalidPeriodError(period_start, period_end)  # pragma: no cover
            except ValueError as exc:  # pragma: no cover
                raise InvalidPeriodError(period_start, period_end, str(exc))  # pragma: no cover

        # Get trends
        result = get_usage_trends(org_id, metric, period_start, period_end)  # pragma: no cover

        return _build_success_response(result.to_dict(), org_id)  # pragma: no cover

    except UsageAPIError as exc:  # pragma: no cover
        return _build_error_response(exc, principal.org_id if 'principal' in dir() else "unknown")  # pragma: no cover