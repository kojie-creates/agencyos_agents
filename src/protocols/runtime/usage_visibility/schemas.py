"""
Usage Visibility API — Request/Response Schemas.

Per WQ-UNI-219 architectural design sections 3 and 5.
All dataclasses are frozen (immutable) per constraint 5.

Schema version: "1.0" on all responses per constraint 3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Response Envelope
# ---------------------------------------------------------------------------

SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class UsageResponseMeta:
    """
    Common metadata carried on every Usage Visibility API response.

    Attributes:
        org_id:          Tenant identifier — required.
        generated_at:    ISO8601 UTC timestamp.
        schema_version:  Fixed "1.0".
    """

    org_id: str
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    schema_version: str = SCHEMA_VERSION


@dataclass(frozen=True)
class SuccessResponse:
    """
    Success response envelope for all Usage Visibility API endpoints.

    Attributes:
        status:   Always "success".
        data:      Endpoint-specific payload.
        meta:      Response metadata.
    """

    status: str = "success"
    data: Dict[str, Any] = field(default_factory=dict)
    meta: UsageResponseMeta = field(default_factory=UsageResponseMeta)

    def to_dict(self) -> dict:
        """Return dict for JSON serialization."""
        return {
            "status": self.status,
            "data": self.data,
            "meta": {
                "org_id": self.meta.org_id,
                "generated_at": self.meta.generated_at,
                "schema_version": self.meta.schema_version,
            },
        }


@dataclass(frozen=True)
class ErrorResponse:
    """
    Error response envelope for all Usage Visibility API endpoints.

    Attributes:
        status:   Always "error".
        error:    Error details dict.
        meta:     Response metadata (org_id + generated_at only).
    """

    status: str = "error"
    error: Dict[str, Any] = field(default_factory=dict)
    meta: UsageResponseMeta = field(default_factory=UsageResponseMeta)

    def to_dict(self) -> dict:
        """Return dict for JSON serialization."""
        return {
            "status": self.status,
            "error": self.error,
            "meta": {
                "org_id": self.meta.org_id,
                "generated_at": self.meta.generated_at,
            },
        }


# ---------------------------------------------------------------------------
# Event Counts by Type (§3.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class UsageEventCounts:
    """
    Event counts by type for a tenant in a period.

    Attributes:
        org_id:           Tenant identifier.
        period_start:     ISO8601 UTC — inclusive.
        period_end:       ISO8601 UTC — inclusive.
        event_counts:      Counts by event type.
        generated_at:     ISO8601 UTC — when this report was generated.
    """

    org_id: str
    period_start: str
    period_end: str
    event_counts: Dict[str, int] = field(default_factory=dict)
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return {
            "event_counts": self.event_counts,
            "period_start": self.period_start,
            "period_end": self.period_end,
        }


# ---------------------------------------------------------------------------
# Period Summary (§3.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PeriodSummaryData:
    """
    Period summary aggregation data.

    Attributes:
        total_events:    Total event count.
        active_users:     Distinct actors in period.
        sessions:         EVF intake sessions.
        avg_eval_score:   Average PRISM score, null if no evaluations.
        compliance_rate:  (events - violations) / events, 0.0-1.0.
    """

    total_events: int
    active_users: int
    sessions: int
    avg_eval_score: Optional[float] = None
    compliance_rate: float = 0.0


@dataclass(frozen=True)
class UsagePeriodSummary:
    """
    Period summary for a tenant.

    Attributes:
        org_id:           Tenant identifier.
        period_type:      "daily" | "weekly" | "monthly".
        period_start:     ISO8601 UTC.
        period_end:       ISO8601 UTC.
        summary:          PeriodSummaryData aggregation.
        generated_at:     ISO8601 UTC.
    """

    org_id: str
    period_type: str
    period_start: str
    period_end: str
    summary: PeriodSummaryData = field(default_factory=PeriodSummaryData)
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return {
            "period_type": self.period_type,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "summary": {
                "total_events": self.summary.total_events,
                "active_users": self.summary.active_users,
                "sessions": self.summary.sessions,
                "avg_eval_score": self.summary.avg_eval_score,
                "compliance_rate": self.summary.compliance_rate,
            },
        }


# ---------------------------------------------------------------------------
# Tier Utilization (§3.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TierLimits:
    """
    Tier limits for a tenant.

    Attributes:
        max_events:    Tier event limit per period.
        max_users:     Tier user limit.
        max_sessions:  Tier session limit.
    """

    max_events: int
    max_users: int
    max_sessions: int


@dataclass(frozen=True)
class TierUtilization:
    """
    Tier utilization for a tenant.

    Attributes:
        events_used:   Current events used.
        events_pct:    events_used / max_events, 0.0-1.0+.
        users_used:    Current users used.
        users_pct:     users_used / max_users.
        sessions_used: Current sessions used.
        sessions_pct:  sessions_used / max_sessions.
    """

    events_used: int
    events_pct: float
    users_used: int
    users_pct: float
    sessions_used: int
    sessions_pct: float


@dataclass(frozen=True)
class UsageTierUtilization:
    """
    Tier utilization for a tenant.

    Attributes:
        org_id:         Tenant identifier.
        tier:           Tier name (e.g. "starter" | "professional" | "enterprise").
        limits:         TierLimits.
        utilization:    TierUtilization.
        overage:        True if any utilization exceeds 1.0.
        period_start:   ISO8601 UTC.
        period_end:     ISO8601 UTC.
        generated_at:   ISO8601 UTC.
    """

    org_id: str
    tier: str
    limits: TierLimits = field(default_factory=TierLimits)
    utilization: TierUtilization = field(default_factory=TierUtilization)
    overage: bool = False
    period_start: str = ""
    period_end: str = ""
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return {
            "tier": self.tier,
            "limits": {
                "max_events": self.limits.max_events,
                "max_users": self.limits.max_users,
                "max_sessions": self.limits.max_sessions,
            },
            "utilization": {
                "events_used": self.utilization.events_used,
                "events_pct": self.utilization.events_pct,
                "users_used": self.utilization.users_used,
                "users_pct": self.utilization.users_pct,
                "sessions_used": self.utilization.sessions_used,
                "sessions_pct": self.utilization.sessions_pct,
            },
            "overage": self.overage,
            "period_start": self.period_start,
            "period_end": self.period_end,
        }


# ---------------------------------------------------------------------------
# Trend Data (§3.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrendPeriod:
    """
    Single period in a trend series.

    Attributes:
        period_start:  ISO8601 UTC.
        period_end:    ISO8601 UTC.
        value:         int | float for this period.
    """

    period_start: str
    period_end: str
    value: int | float = 0


@dataclass(frozen=True)
class UsageTrend:
    """
    Trend data for a specific metric.

    Attributes:
        org_id:         Tenant identifier.
        metric:          "events" | "violations" | "sessions" | "eval_score".
        direction:       "up" | "down" | "stable".
        change_pct:      Percentage change period-over-period.
        periods:        List of TrendPeriod data points.
        generated_at:   ISO8601 UTC.
    """

    org_id: str
    metric: str
    direction: str = "stable"
    change_pct: float = 0.0
    periods: Tuple[TrendPeriod, ...] = field(default_factory=tuple)
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return {
            "metric": self.metric,
            "direction": self.direction,
            "change_pct": self.change_pct,
            "periods": [
                {
                    "period_start": p.period_start,
                    "period_end": p.period_end,
                    "value": p.value,
                }
                for p in self.periods
            ],
        }


# ---------------------------------------------------------------------------
# Request Parameter Schemas (validation)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PeriodParams:
    """
    Request parameters for period-scoped endpoints.

    Attributes:
        period_start:  ISO8601 date, optional.
        period_end:    ISO8601 date, optional.
    """

    period_start: Optional[str] = None
    period_end: Optional[str] = None


@dataclass(frozen=True)
class TrendParams:
    """
    Request parameters for trends endpoint.

    Attributes:
        period_start:  ISO8601 date, optional.
        period_end:    ISO8601 date, optional.
        metric:        "events" | "violations" | "sessions" | "eval_score".
    """

    period_start: Optional[str] = None
    period_end: Optional[str] = None
    metric: str = "events"