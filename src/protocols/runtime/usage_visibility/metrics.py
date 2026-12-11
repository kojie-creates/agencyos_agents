"""
Usage Visibility API — Metrics Aggregation.

Per WQ-UNI-219 architectural design section 3.1 and 3.2.
Reads from WQ-UNI-218 metering framework (read-only consumer).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.usage_visibility.schemas import (
    UsageEventCounts,
    UsagePeriodSummary,
    PeriodSummaryData,
)


# ---------------------------------------------------------------------------
# Metering Data Access (Stub for WQ-UNI-218 metering framework)
# ---------------------------------------------------------------------------


def _get_metering_data(
    org_id: str,
    period_start: str,
    period_end: str,
) -> dict:
    """
    Fetch metering data from WQ-UNI-218 metering framework.

    This is a stub implementation. In production, this would query the
    actual metering framework (MeteringService.get_export()).

    Args:
        org_id:        Tenant identifier.
        period_start:  ISO8601 UTC start of period.
        period_end:    ISO8601 UTC end of period.

    Returns:
        Dict with event counts by category.

    Raises:
        MetricsNotAvailableError: If metering framework is unavailable.
    """
    # TODO: Integrate with actual WQ-UNI-218 metering framework
    # For now, return stub data
    return {
        "submission": 0,
        "evaluation": 0,
        "violation": 0,
        "exception": 0,
        "exception_approved": 0,
        "exception_denied": 0,
    }


def _get_period_aggregates(
    org_id: str,
    period_start: str,
    period_end: str,
    period_type: str = "monthly",
) -> dict:
    """
    Fetch period aggregates from metering framework.

    This is a stub implementation.

    Args:
        org_id:        Tenant identifier.
        period_start:  ISO8601 UTC start of period.
        period_end:    ISO8601 UTC end of period.
        period_type:   "daily" | "weekly" | "monthly".

    Returns:
        Dict with total_events, active_users, sessions, avg_eval_score.
    """
    # TODO: Integrate with actual WQ-UNI-218 metering framework
    return {
        "total_events": 0,
        "active_users": 0,
        "sessions": 0,
        "avg_eval_score": None,
    }


# ---------------------------------------------------------------------------
# Event Counts
# ---------------------------------------------------------------------------


def get_usage_events(
    org_id: str,
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
) -> UsageEventCounts:
    """
    Get event counts by type for a tenant.

    Args:
        org_id:        Tenant identifier.
        period_start:  ISO8601 UTC, defaults to start of current month.
        period_end:    ISO8601 UTC, defaults to end of current month.

    Returns:
        UsageEventCounts dataclass.
    """
    # Default period boundaries
    now = datetime.now(timezone.utc)
    if period_start is None:
        period_start = f"{now.replace(day=1, hour=0, minute=0, second=0):%Y-%m-%dT%H:%M:%SZ}"
    if period_end is None:
        period_end = f"{now:%Y-%m-%dT%H:%M:%SZ}"

    try:  # pragma: no cover
        metering = _get_metering_data(org_id, period_start, period_end)  # pragma: no cover
    except Exception as exc:  # pragma: no cover
        from src.protocols.runtime.usage_visibility.exceptions import MetricsNotAvailableError  # pragma: no cover
        raise MetricsNotAvailableError(str(exc)) from exc  # pragma: no cover

    return UsageEventCounts(
        org_id=org_id,
        period_start=period_start,
        period_end=period_end,
        event_counts=metering,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Period Summary
# ---------------------------------------------------------------------------


def get_usage_summary(
    org_id: str,
    period_type: str = "monthly",
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
) -> UsagePeriodSummary:
    """
    Get period summary for a tenant.

    Args:
        org_id:        Tenant identifier.
        period_type:   "daily" | "weekly" | "monthly".
        period_start:  ISO8601 UTC, defaults to start of current period.
        period_end:    ISO8601 UTC, defaults to end of current period.

    Returns:
        UsagePeriodSummary dataclass.
    """
    # Default period boundaries
    now = datetime.now(timezone.utc)
    if period_start is None:
        if period_type == "monthly":
            period_start = now.replace(day=1, hour=0, minute=0, second=0)
        elif period_type == "weekly":
            from datetime import timedelta
            period_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now.weekday())
        else:  # pragma: no cover
            period_start = now.replace(hour=0, minute=0, second=0)  # pragma: no cover
        period_start = period_start.isoformat()

    if period_end is None:
        period_end = now.isoformat()

    try:  # pragma: no cover
        aggregates = _get_period_aggregates(org_id, period_start, period_end, period_type)  # pragma: no cover
    except Exception as exc:  # pragma: no cover
        from src.protocols.runtime.usage_visibility.exceptions import MetricsNotAvailableError  # pragma: no cover
        raise MetricsNotAvailableError(str(exc)) from exc  # pragma: no cover

    total_events = aggregates.get("total_events", 0)
    violation_count = aggregates.get("violation_count", 0)
    compliance_rate = (
        (total_events - violation_count) / total_events if total_events > 0 else 0.0
    )

    summary = PeriodSummaryData(
        total_events=aggregates.get("total_events", 0),
        active_users=aggregates.get("active_users", 0),
        sessions=aggregates.get("sessions", 0),
        avg_eval_score=aggregates.get("avg_eval_score"),
        compliance_rate=compliance_rate,
    )

    return UsagePeriodSummary(
        org_id=org_id,
        period_type=period_type,
        period_start=period_start,
        period_end=period_end,
        summary=summary,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )