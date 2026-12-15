"""
Usage Visibility API — Tier Utilization.

Per WQ-UNI-219 architectural design section 3.3.
Computes tier utilization and overage detection.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.usage_visibility.schemas import (
    UsageTierUtilization,
    TierLimits,
    TierUtilization,
)


# ---------------------------------------------------------------------------
# Tier Configuration (Stub — would come from tenant subscription service)
# ---------------------------------------------------------------------------

_TIER_CONFIGS = {
    "starter": {"max_events": 100, "max_users": 5, "max_sessions": 20},
    "professional": {"max_events": 1000, "max_users": 50, "max_sessions": 200},
    "enterprise": {"max_events": 10000, "max_users": 500, "max_sessions": 2000},
}


def _get_tenant_tier(org_id: str) -> str:
    """
    Get tier name for a tenant.

    This is a stub implementation. In production, this would query
    the tenant subscription/plan service.

    Args:
        org_id:  Tenant identifier.

    Returns:
        Tier name (e.g. "starter", "professional", "enterprise").
    """
    # TODO: Integrate with actual tenant subscription service
    return "professional"


def _get_tier_limits(tier: str) -> TierLimits:
    """
    Get tier limits configuration.

    Args:
        tier:  Tier name.

    Returns:
        TierLimits dataclass.
    """
    config = _TIER_CONFIGS.get(tier, _TIER_CONFIGS["professional"])
    return TierLimits(
        max_events=config["max_events"],
        max_users=config["max_users"],
        max_sessions=config["max_sessions"],
    )


def _get_current_usage(org_id: str) -> dict:
    """
    Get current usage for a tenant.

    This is a stub implementation. In production, this would query
    the metering framework.

    Args:
        org_id:  Tenant identifier.

    Returns:
        Dict with events_used, users_used, sessions_used.
    """
    # TODO: Integrate with actual WQ-UNI-218 metering framework
    return {
        "events_used": 0,
        "users_used": 0,
        "sessions_used": 0,
    }


# ---------------------------------------------------------------------------
# Tier Utilization
# ---------------------------------------------------------------------------


def get_usage_tier(
    org_id: str,
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
) -> UsageTierUtilization:
    """
    Get tier utilization for a tenant.

    Args:
        org_id:        Tenant identifier.
        period_start:  ISO8601 UTC, defaults to start of current month.
        period_end:    ISO8601 UTC, defaults to end of current month.

    Returns:
        UsageTierUtilization dataclass.
    """
    # Default period boundaries
    now = datetime.now(timezone.utc)
    if period_start is None:
        period_start = f"{now.replace(day=1, hour=0, minute=0, second=0):%Y-%m-%dT%H:%M:%SZ}"
    if period_end is None:
        period_end = f"{now:%Y-%m-%dT%H:%M:%SZ}"

    tier = _get_tenant_tier(org_id)
    limits = _get_tier_limits(tier)

    try:  # pragma: no cover
        usage = _get_current_usage(org_id)  # pragma: no cover
    except Exception as exc:  # pragma: no cover
        from src.protocols.runtime.usage_visibility.exceptions import MetricsNotAvailableError  # pragma: no cover
        raise MetricsNotAvailableError(str(exc)) from exc  # pragma: no cover

    events_used = usage.get("events_used", 0)
    users_used = usage.get("users_used", 0)
    sessions_used = usage.get("sessions_used", 0)

    events_pct = events_used / limits.max_events if limits.max_events > 0 else 0.0
    users_pct = users_used / limits.max_users if limits.max_users > 0 else 0.0
    sessions_pct = sessions_used / limits.max_sessions if limits.max_sessions > 0 else 0.0

    overage = events_pct > 1.0 or users_pct > 1.0 or sessions_pct > 1.0

    utilization = TierUtilization(
        events_used=events_used,
        events_pct=events_pct,
        users_used=users_used,
        users_pct=users_pct,
        sessions_used=sessions_used,
        sessions_pct=sessions_pct,
    )

    return UsageTierUtilization(
        org_id=org_id,
        tier=tier,
        limits=limits,
        utilization=utilization,
        overage=overage,
        period_start=period_start,
        period_end=period_end,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )