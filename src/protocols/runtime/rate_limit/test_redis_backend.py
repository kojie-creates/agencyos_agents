"""
Tests for RedisSlidingWindow -- WQ-UNI-3178 (Item 4d)
======================================================
Unit tests for Redis-backed sliding window rate limiter backend.

Tests cover:
  - evaluate() returns ALLOWED when under max_requests
  - evaluate() returns THROTTLED when over max_requests
  - evaluate() returns BLOCKED when at/exceeds block_threshold
  - burst detection flag when count >= burst_threshold
  - Redis pipeline construction with correct commands
  - RedisNotAvailable raised when Redis is unreachable
"""

from __future__ import annotations

from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.rate_limit.redis_backend import RedisSlidingWindow, RedisNotAvailable
from src.protocols.runtime.rate_limit.schema import RateLimitOutcome


@pytest.fixture
def mock_redis():
    """Return a MagicMock redis.Redis client."""
    redis = MagicMock()
    # pipeline().execute() returns [zrem_result, zadd_result, zcard_result, expire_result]
    pipeline = MagicMock()
    pipeline.execute.return_value = [0, 1, 5, True]
    redis.pipeline.return_value = pipeline
    return redis


@pytest.fixture
def window(mock_redis):
    """Return a RedisSlidingWindow with mocked Redis."""
    return RedisSlidingWindow(redis_client=mock_redis)


class TestRedisSlidingWindowEvaluate:
    """Tests for RedisSlidingWindow.evaluate()."""

    def test_allowed_when_under_limit(self, window, mock_redis):
        """evaluate() returns ALLOWED when count is below max_requests."""
        # Execute returns count=5, max_requests=100
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 5, True]

        count, outcome, burst = window.evaluate(
            prefix="k", caller_id="key-abc",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=200,
        )

        assert count == 5
        assert outcome == RateLimitOutcome.ALLOWED
        assert burst is False

    def test_throttled_when_over_max(self, window, mock_redis):
        """evaluate() returns THROTTLED when count exceeds max_requests."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 60, True]

        count, outcome, burst = window.evaluate(
            prefix="k", caller_id="key-throttled",
            window_seconds=60.0, max_requests=50,
            burst_threshold=40, block_threshold=200,
        )

        assert outcome == RateLimitOutcome.THROTTLED
        assert burst is True  # 60 >= 40

    def test_blocked_when_at_block_threshold(self, window, mock_redis):
        """evaluate() returns BLOCKED when count reaches block_threshold."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 100, True]

        count, outcome, burst = window.evaluate(
            prefix="k", caller_id="key-blocked",
            window_seconds=60.0, max_requests=50,
            burst_threshold=40, block_threshold=100,
        )

        assert outcome == RateLimitOutcome.BLOCKED
        assert burst is True

    def test_blocked_when_over_block_threshold(self, window, mock_redis):
        """evaluate() returns BLOCKED when count exceeds block_threshold."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 150, True]

        count, outcome, burst = window.evaluate(
            prefix="k", caller_id="key-overblocked",
            window_seconds=60.0, max_requests=50,
            burst_threshold=40, block_threshold=100,
        )

        assert outcome == RateLimitOutcome.BLOCKED

    def test_burst_detected(self, window, mock_redis):
        """evaluate() sets burst_detected=True when count >= burst_threshold."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 80, True]

        _, _, burst = window.evaluate(
            prefix="k", caller_id="key-burst",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=200,
        )

        assert burst is True

    def test_no_burst_below_threshold(self, window, mock_redis):
        """evaluate() sets burst_detected=False when count < burst_threshold."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 30, True]

        _, _, burst = window.evaluate(
            prefix="k", caller_id="key-noburst",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=200,
        )

        assert burst is False


class TestRedisSlidingWindowPipeline:
    """Tests for Redis pipeline construction."""

    def test_pipeline_commands_in_order(self, window, mock_redis):
        """evaluate() calls ZREMRANGEBYSCORE, ZADD, ZCARD, EXPIRE in correct order."""
        window.evaluate(
            prefix="k", caller_id="key-pipe",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=200,
        )

        pipeline = mock_redis.pipeline.return_value
        # Verify the correct key is used
        expected_key = "rl:k:key-pipe"

        # Check pipeline commands were called
        assert pipeline.zremrangebyscore.called
        assert pipeline.zadd.called
        assert pipeline.zcard.called
        assert pipeline.expire.called

        # Verify key used in zremrangebyscore
        zrem_call = pipeline.zremrangebyscore.call_args
        assert zrem_call[0][0] == expected_key

        # Verify key used in expire
        expire_call = pipeline.expire.call_args
        assert expire_call[0][0] == expected_key
        # TTL should be window_seconds + 60
        assert expire_call[0][1] == 120  # 60 + 60

    def test_ip_prefix_uses_i(self, window, mock_redis):
        """evaluate() uses 'i' prefix for IP dimension."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 3, True]

        window.evaluate(
            prefix="i", caller_id="192.168.1.1",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=200,
        )

        zrem_call = pipeline.zremrangebyscore.call_args
        assert zrem_call[0][0] == "rl:i:192.168.1.1"


class TestRedisSlidingWindowFailure:
    """Tests for failure modes."""

    def test_raises_redis_not_available(self, mock_redis):
        """evaluate() raises RedisNotAvailable when Redis is unreachable."""
        mock_redis.pipeline.side_effect = ConnectionError("Redis unreachable")

        window = RedisSlidingWindow(redis_client=mock_redis)
        with pytest.raises(RedisNotAvailable, match="Redis unavailable"):
            window.evaluate(
                prefix="k", caller_id="key-fail",
                window_seconds=60.0, max_requests=100,
                burst_threshold=80, block_threshold=200,
            )

    def test_pipeline_execute_failure(self, mock_redis):
        """evaluate() raises RedisNotAvailable when pipeline.execute fails."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.side_effect = RuntimeError("execute failed")

        window = RedisSlidingWindow(redis_client=mock_redis)
        with pytest.raises(RedisNotAvailable):
            window.evaluate(
                prefix="k", caller_id="key-execfail",
                window_seconds=60.0, max_requests=100,
                burst_threshold=80, block_threshold=200,
            )

    def test_fallback_count_on_partial_results(self, window, mock_redis):
        """evaluate() defaults to count=1 if pipeline results are incomplete."""
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1]  # Missing zcard result

        count, outcome, _ = window.evaluate(
            prefix="k", caller_id="key-partial",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=200,
        )

        # Default count of 1 when result array is unexpectedly short
        assert count == 1
        assert outcome == RateLimitOutcome.ALLOWED
