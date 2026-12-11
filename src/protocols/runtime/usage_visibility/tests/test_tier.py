"""
Tests for usage_visibility/tier.py — WQ-UNI-219.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.usage_visibility.tier import (
    get_usage_tier,
)
from src.protocols.runtime.usage_visibility.schemas import (
    UsageTierUtilization,
    TierLimits,
    TierUtilization,
)


class TestGetUsageTier:
    """Tests for get_usage_tier."""

    def test_returns_usage_tier_utilization(self):
        result = get_usage_tier(org_id="tenant-123")
        assert isinstance(result, UsageTierUtilization)
        assert result.org_id == "tenant-123"

    def test_tier_is_professional_by_default(self):
        result = get_usage_tier(org_id="tenant-123")
        assert result.tier == "professional"

    def test_limits_are_set(self):
        result = get_usage_tier(org_id="tenant-123")
        assert isinstance(result.limits, TierLimits)
        assert result.limits.max_events > 0
        assert result.limits.max_users > 0
        assert result.limits.max_sessions > 0

    def test_utilization_is_set(self):
        result = get_usage_tier(org_id="tenant-123")
        assert isinstance(result.utilization, TierUtilization)

    def test_period_boundaries_set(self):
        result = get_usage_tier(
            org_id="tenant-123",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-17T23:59:59Z",
        )
        assert result.period_start == "2026-04-01T00:00:00Z"
        assert result.period_end == "2026-04-17T23:59:59Z"

    def test_generated_at_is_iso8601(self):
        result = get_usage_tier(org_id="tenant-123")
        dt = datetime.fromisoformat(result.generated_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_overage_defaults_to_false(self):
        result = get_usage_tier(org_id="tenant-123")
        assert result.overage is False