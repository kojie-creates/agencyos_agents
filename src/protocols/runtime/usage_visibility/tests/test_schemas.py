"""
Tests for usage_visibility/schemas.py — WQ-UNI-219.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.usage_visibility.schemas import (
    SCHEMA_VERSION,
    UsageResponseMeta,
    SuccessResponse,
    ErrorResponse,
    UsageEventCounts,
    UsagePeriodSummary,
    PeriodSummaryData,
    UsageTierUtilization,
    TierLimits,
    TierUtilization,
    UsageTrend,
    TrendPeriod,
    PeriodParams,
    TrendParams,
)


class TestUsageResponseMeta:
    """Tests for UsageResponseMeta."""

    def test_default_schema_version(self):
        meta = UsageResponseMeta(org_id="tenant-123")
        assert meta.schema_version == SCHEMA_VERSION == "1.0"

    def test_generated_at_is_iso8601_utc(self):
        meta = UsageResponseMeta(org_id="tenant-123")
        # Should be parseable as ISO8601
        dt = datetime.fromisoformat(meta.generated_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_explicit_values(self):
        meta = UsageResponseMeta(
            org_id="tenant-123",
            generated_at="2026-04-01T00:00:00Z",
            schema_version="1.0",
        )
        assert meta.org_id == "tenant-123"
        assert meta.generated_at == "2026-04-01T00:00:00Z"


class TestSuccessResponse:
    """Tests for SuccessResponse envelope."""

    def test_to_dict_format(self):
        meta = UsageResponseMeta(org_id="tenant-123")
        response = SuccessResponse(
            status="success",
            data={"events": 42},
            meta=meta,
        )
        result = response.to_dict()
        assert result["status"] == "success"
        assert result["data"] == {"events": 42}
        assert result["meta"]["org_id"] == "tenant-123"
        assert result["meta"]["schema_version"] == "1.0"

    def test_default_status_is_success(self):
        response = SuccessResponse(
            status="success",
            data={},
            meta=UsageResponseMeta(org_id="test-tenant"),
        )
        assert response.status == "success"


class TestErrorResponse:
    """Tests for ErrorResponse envelope."""

    def test_to_dict_format(self):
        meta = UsageResponseMeta(org_id="tenant-123")
        response = ErrorResponse(
            status="error",
            error={"code": "TEST_ERROR", "message": "Test error"},
            meta=meta,
        )
        result = response.to_dict()
        assert result["status"] == "error"
        assert result["error"]["code"] == "TEST_ERROR"
        assert result["meta"]["org_id"] == "tenant-123"


class TestUsageEventCounts:
    """Tests for UsageEventCounts schema."""

    def test_to_dict(self):
        counts = UsageEventCounts(
            org_id="tenant-123",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
            event_counts={
                "submission": 100,
                "evaluation": 50,
                "violation": 10,
                "exception": 5,
                "exception_approved": 4,
                "exception_denied": 1,
            },
        )
        result = counts.to_dict()
        assert result["event_counts"]["submission"] == 100
        assert result["period_start"] == "2026-04-01T00:00:00Z"
        assert result["period_end"] == "2026-04-17T23:59:59Z"

    def test_default_generated_at(self):
        counts = UsageEventCounts(
            org_id="tenant-123",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
            event_counts={},
        )
        assert counts.generated_at is not None


class TestUsagePeriodSummary:
    """Tests for UsagePeriodSummary schema."""

    def test_to_dict(self):
        summary = UsagePeriodSummary(
            org_id="tenant-123",
            period_type="monthly",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
            summary=PeriodSummaryData(
                total_events=200,
                active_users=15,
                sessions=50,
                avg_eval_score=0.85,
                compliance_rate=0.95,
            ),
        )
        result = summary.to_dict()
        assert result["period_type"] == "monthly"
        assert result["summary"]["total_events"] == 200
        assert result["summary"]["compliance_rate"] == 0.95


class TestUsageTierUtilization:
    """Tests for UsageTierUtilization schema."""

    def test_to_dict(self):
        tier = UsageTierUtilization(
            org_id="tenant-123",
            tier="professional",
            limits=TierLimits(max_events=1000, max_users=50, max_sessions=200),
            utilization=TierUtilization(
                events_used=200,
                events_pct=0.2,
                users_used=15,
                users_pct=0.3,
                sessions_used=50,
                sessions_pct=0.25,
            ),
            overage=False,
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
        )
        result = tier.to_dict()
        assert result["tier"] == "professional"
        assert result["limits"]["max_events"] == 1000
        assert result["utilization"]["events_used"] == 200
        assert result["overage"] is False

    def test_overage_true(self):
        tier = UsageTierUtilization(
            org_id="tenant-123",
            tier="enterprise",
            limits=TierLimits(max_events=100, max_users=10, max_sessions=20),
            utilization=TierUtilization(
                events_used=150,
                events_pct=1.5,
                users_used=12,
                users_pct=1.2,
                sessions_used=25,
                sessions_pct=1.25,
            ),
            overage=True,
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
        )
        assert tier.overage is True


class TestUsageTrend:
    """Tests for UsageTrend schema."""

    def test_to_dict(self):
        trend = UsageTrend(
            org_id="tenant-123",
            metric="events",
            direction="up",
            change_pct=12.5,
            periods=(
                TrendPeriod(
                    period_start="2026-03-01T00:00:00Z",
                    period_end="2026-03-31T23:59:59Z",
                    value=100,
                ),
                TrendPeriod(
                    period_start="2026-04-01T00:00:00Z",
                    period_end="2026-04-17T23:59:59Z",
                    value=112,
                ),
            ),
        )
        result = trend.to_dict()
        assert result["metric"] == "events"
        assert result["direction"] == "up"
        assert result["change_pct"] == 12.5
        assert len(result["periods"]) == 2
        assert result["periods"][0]["value"] == 100


class TestPeriodParams:
    """Tests for PeriodParams schema."""

    def test_defaults(self):
        params = PeriodParams()
        assert params.period_start is None
        assert params.period_end is None


class TestTrendParams:
    """Tests for TrendParams schema."""

    def test_default_metric(self):
        params = TrendParams()
        assert params.metric == "events"

    def test_custom_values(self):
        params = TrendParams(metric="violations")
        assert params.metric == "violations"