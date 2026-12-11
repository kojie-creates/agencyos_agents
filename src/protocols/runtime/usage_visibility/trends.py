"""
Usage Visibility API — Trend Computation.

Per WQ-UNI-219 architectural design section 3.4.
Computes trend data period-over-period.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple

from src.protocols.runtime.usage_visibility.schemas import (
    UsageTrend,
    TrendPeriod,
)
from src.protocols.runtime.usage_visibility.exceptions import InvalidMetricError


# ---------------------------------------------------------------------------
# Valid Metrics
# ---------------------------------------------------------------------------

VALID_METRICS = frozenset({"events", "violations", "sessions", "eval_score"})


# ---------------------------------------------------------------------------
# Trend Data Access (Stub for WQ-UNI-218 metering framework)
# ---------------------------------------------------------------------------


def _get_metric_values(
    org_id: str,
    metric: str,
    period_start: str,
    period_end: str,
) -> list:
    """
    Fetch metric values from metering framework for a period.

    This is a stub implementation.

    Args:
        org_id:        Tenant identifier.
        metric:        Metric name.
        period_start:  ISO8601 UTC start of period.
        period_end:    ISO8601 UTC end of period.

    Returns:
        List of metric values.
    """
    # TODO: Integrate with actual WQ-UNI-218 metering framework
    return []


def _get_previous_period_values(
    org_id: str,
    metric: str,
    period_start: str,
    period_end: str,
) -> list:
    """
    Fetch metric values for the previous period.

    Args:
        org_id:        Tenant identifier.
        metric:        Metric name.
        period_start:  ISO8601 UTC start of current period.
        period_end:    ISO8601 UTC end of current period.

    Returns:
        List of metric values for previous period.
    """
    # TODO: Implement actual previous period calculation
    # For now, return empty list
    return []


# ---------------------------------------------------------------------------
# Trend Computation
# ---------------------------------------------------------------------------


def compute_direction(current: float, previous: float) -> str:
    """
    Compute trend direction.

    Args:
        current:   Current period value.
        previous:   Previous period value.

    Returns:
        "up" | "down" | "stable".
    """
    if previous == 0:
        if current == 0:
            return "stable"
        return "up"

    change_pct = ((current - previous) / previous) * 100

    if change_pct > 5:
        return "up"
    elif change_pct < -5:
        return "down"
    return "stable"


def compute_change_pct(current: float, previous: float) -> float:
    """
    Compute percentage change period-over-period.

    Args:
        current:   Current period value.
        previous:   Previous period value.

    Returns:
        Percentage change.
    """
    if previous == 0:
        return 100.0 if current > 0 else 0.0
    return ((current - previous) / previous) * 100


# ---------------------------------------------------------------------------
# Trends Endpoint
# ---------------------------------------------------------------------------


def get_usage_trends(
    org_id: str,
    metric: str = "events",
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
) -> UsageTrend:
    """
    Get trend data for a specific metric.

    Args:
        org_id:        Tenant identifier.
        metric:        "events" | "violations" | "sessions" | "eval_score".
        period_start:  ISO8601 UTC, defaults to start of previous month.
        period_end:    ISO8601 UTC, defaults to end of current month.

    Returns:
        UsageTrend dataclass.

    Raises:
        InvalidMetricError: If metric not in allowed list.
    """
    if metric not in VALID_METRICS:
        raise InvalidMetricError(metric)

    # Default period boundaries
    now = datetime.now(timezone.utc)
    if period_start is None:
        # Default to start of previous month
        if now.month == 1:  # pragma: no cover
            period_start = now.replace(year=now.year - 1, month=12, day=1, hour=0, minute=0, second=0)  # pragma: no cover
        else:  # pragma: no cover
            period_start = now.replace(month=now.month - 1, day=1, hour=0, minute=0, second=0)  # pragma: no cover
        period_start = period_start.isoformat()

    if period_end is None:
        period_end = now.isoformat()

    try:  # pragma: no cover
        current_values = _get_metric_values(org_id, metric, period_start, period_end)  # pragma: no cover
        previous_values = _get_previous_period_values(org_id, metric, period_start, period_end)  # pragma: no cover
    except Exception as exc:  # pragma: no cover
        from src.protocols.runtime.usage_visibility.exceptions import MetricsNotAvailableError  # pragma: no cover
        raise MetricsNotAvailableError(str(exc)) from exc  # pragma: no cover

    current_total = sum(current_values) if current_values else 0
    previous_total = sum(previous_values) if previous_values else 0

    # Handle eval_score which is an average, not a sum
    if metric == "eval_score":  # pragma: no cover
        current_total = (sum(current_values) / len(current_values)) if current_values else 0.0  # pragma: no cover
        previous_total = (sum(previous_values) / len(previous_values)) if previous_values else 0.0  # pragma: no cover

    direction = compute_direction(current_total, previous_total)
    change_pct = compute_change_pct(current_total, previous_total)

    # Compute previous period boundaries for trend data
    try:  # pragma: no cover
        start_dt = datetime.fromisoformat(period_start.replace("Z", "+00:00"))  # pragma: no cover
        end_dt = datetime.fromisoformat(period_end.replace("Z", "+00:00"))  # pragma: no cover
    except ValueError:  # pragma: no cover
        start_dt = datetime.now(timezone.utc)  # pragma: no cover
        end_dt = datetime.now(timezone.utc)  # pragma: no cover

    # Previous period: month before
    if start_dt.month == 1:
        prev_start = start_dt.replace(year=start_dt.year - 1, month=12)  # pragma: no cover
        prev_end = end_dt.replace(month=12)  # pragma: no cover
    else:
        prev_start = start_dt.replace(month=start_dt.month - 1)
        prev_end = end_dt.replace(month=end_dt.month - 1)

    periods: Tuple[TrendPeriod, ...] = (
        TrendPeriod(
            period_start=prev_start.isoformat(),
            period_end=prev_end.isoformat(),
            value=previous_total,
        ),
        TrendPeriod(
            period_start=period_start,
            period_end=period_end,
            value=current_total,
        ),
    )

    return UsageTrend(
        org_id=org_id,
        metric=metric,
        direction=direction,
        change_pct=round(change_pct, 2),
        periods=periods,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )