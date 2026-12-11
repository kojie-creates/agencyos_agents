"""
Tests for usage_visibility/metrics.py — WQ-UNI-219.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.usage_visibility.metrics import (
    get_usage_events,
    get_usage_summary,
)
from src.protocols.runtime.usage_visibility.schemas import (
    UsageEventCounts,
    UsagePeriodSummary,
)


class TestGetUsageEvents:
    """Tests for get_usage_events."""

    def test_returns_usage_event_counts(self):
        result = get_usage_events(org_id="tenant-123")
        assert isinstance(result, UsageEventCounts)
        assert result.org_id == "tenant-123"

    def test_includes_event_counts_dict(self):
        result = get_usage_events(org_id="tenant-123")
        assert isinstance(result.event_counts, dict)
        # Stub returns counts with 6 categories initialized to 0
        assert set(result.event_counts.keys()) == {
            "submission", "evaluation", "violation",
            "exception", "exception_approved", "exception_denied",
        }

    def test_period_boundaries_set(self):
        result = get_usage_events(
            org_id="tenant-123",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
        )
        assert result.period_start == "2026-04-01T00:00:00Z"
        assert result.period_end == "2026-04-17T23:59:59Z"

    def test_default_period_start_is_set(self):
        result = get_usage_events(org_id="tenant-123")
        assert result.period_start is not None
        assert result.period_end is not None

    def test_generated_at_is_iso8601(self):
        result = get_usage_events(org_id="tenant-123")
        # Should be parseable as ISO8601
        dt = datetime.fromisoformat(result.generated_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None


class TestGetUsageSummary:
    """Tests for get_usage_summary."""

    def test_returns_usage_period_summary(self):
        result = get_usage_summary(org_id="tenant-123")
        assert isinstance(result, UsagePeriodSummary)
        assert result.org_id == "tenant-123"

    def test_default_period_type(self):
        result = get_usage_summary(org_id="tenant-123")
        assert result.period_type == "monthly"

    def test_custom_period_type(self):
        result = get_usage_summary(
            org_id="tenant-123",
            period_type="weekly",
        )
        assert result.period_type == "weekly"

    def test_period_boundaries_set(self):
        result = get_usage_summary(
            org_id="tenant-123",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
        )
        assert result.period_start is not None
        assert result.period_end is not None

    def test_summary_data_structure(self):
        result = get_usage_summary(org_id="tenant-123")
        assert hasattr(result.summary, "total_events")
        assert hasattr(result.summary, "active_users")
        assert hasattr(result.summary, "sessions")
        assert hasattr(result.summary, "compliance_rate")