"""
Tests for usage_visibility/trends.py — WQ-UNI-219.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.usage_visibility.trends import (
    compute_direction,
    compute_change_pct,
    get_usage_trends,
    VALID_METRICS,
)
from src.protocols.runtime.usage_visibility.schemas import (
    UsageTrend,
    TrendPeriod,
)
from src.protocols.runtime.usage_visibility.exceptions import InvalidMetricError


class TestComputeDirection:
    """Tests for compute_direction function."""

    def test_stable_when_equal(self):
        assert compute_direction(100, 100) == "stable"

    def test_up_when_increased(self):
        assert compute_direction(120, 100) == "up"

    def test_down_when_decreased(self):
        assert compute_direction(80, 100) == "down"

    def test_up_when_significantly_increased(self):
        assert compute_direction(110, 100) == "up"

    def test_down_when_significantly_decreased(self):
        assert compute_direction(90, 100) == "down"

    def test_stable_when_no_change(self):
        assert compute_direction(102, 100) == "stable"
        assert compute_direction(98, 100) == "stable"

    def test_up_from_zero(self):
        assert compute_direction(100, 0) == "up"

    def test_stable_when_both_zero(self):
        assert compute_direction(0, 0) == "stable"


class TestComputeChangePct:
    """Tests for compute_change_pct function."""

    def test_zero_change(self):
        assert compute_change_pct(100, 100) == 0.0

    def test_positive_change(self):
        result = compute_change_pct(120, 100)
        assert result == 20.0

    def test_negative_change(self):
        result = compute_change_pct(80, 100)
        assert result == -20.0

    def test_from_zero(self):
        result = compute_change_pct(100, 0)
        assert result == 100.0

    def test_to_zero(self):
        result = compute_change_pct(0, 100)
        assert result == -100.0


class TestGetUsageTrends:
    """Tests for get_usage_trends."""

    def test_returns_usage_trend(self):
        result = get_usage_trends(org_id="tenant-123")
        assert isinstance(result, UsageTrend)
        assert result.org_id == "tenant-123"

    def test_default_metric_is_events(self):
        result = get_usage_trends(org_id="tenant-123")
        assert result.metric == "events"

    def test_valid_metrics(self):
        assert VALID_METRICS == frozenset({"events", "violations", "sessions", "eval_score"})

    def test_custom_metric(self):
        result = get_usage_trends(org_id="tenant-123", metric="violations")
        assert result.metric == "violations"

    def test_invalid_metric_raises(self):
        with pytest.raises(InvalidMetricError) as exc_info:
            get_usage_trends(org_id="tenant-123", metric="invalid_metric")
        assert exc_info.value.code == "INVALID_METRIC"

    def test_direction_is_set(self):
        result = get_usage_trends(org_id="tenant-123")
        assert result.direction in ("up", "down", "stable")

    def test_periods_tuple(self):
        result = get_usage_trends(org_id="tenant-123")
        assert isinstance(result.periods, tuple)

    def test_generated_at_is_iso8601(self):
        result = get_usage_trends(org_id="tenant-123")
        dt = datetime.fromisoformat(result.generated_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_change_pct_is_float(self):
        result = get_usage_trends(org_id="tenant-123")
        assert isinstance(result.change_pct, float)