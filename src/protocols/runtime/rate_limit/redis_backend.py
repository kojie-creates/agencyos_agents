"""
RedisSlidingWindow -- WQ-UNI-3178 (Item 5)
===========================================
Redis-backed sliding window counter for distributed rate limiting.

Uses Redis Sorted Sets (ZADD + ZREMRANGEBYSCORE + ZCARD) for each
caller dimension. Replaces the per-process in-memory deque with a
cross-node shared window.

Key format: rl:{dimension_prefix}:{caller_id}
  - dimension_prefix: "k" for key windows, "i" for IP windows.
  - caller_id: the API key or IP address.
  - Members: timestamps as float. Score: same timestamp.

When Redis is unavailable or not configured, the caller falls back to
the existing in-memory RateLimiter (no cross-node coordination, but
local protection is still enforced).

Design:
  - evaluate(): evict stale entries, get current count, append new entry.
  - TTL on sorted set: window_seconds + 60 (auto-cleanup by Redis).
  - Uses Python's redis client (redis-py).
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from src.protocols.runtime.rate_limit.schema import RateLimitOutcome

logger = logging.getLogger(__name__)


class RedisNotAvailable(RuntimeError):
    """Raised when Redis is not configured or unreachable."""


class RedisSlidingWindow:
    """
    Redis-backed sliding window rate limiter backend.

    Evaluates rate limit state for a single caller dimension using
    Redis Sorted Sets. Expected to be called from RateLimiter.

    Usage:
        redis_window = RedisSlidingWindow(redis_client=redis_client)
        count, outcome, burst = redis_window.evaluate(
            prefix="k", caller_id="key-abc",
            window_seconds=60.0, max_requests=100,
            burst_threshold=80, block_threshold=150,
        )
    """

    def __init__(self, redis_client: Any) -> None:
        """
        Parameters
        ----------
        redis_client:
            A redis.Redis client instance. Must support ZADD, ZREMRANGEBYSCORE,
            ZCARD, EXPIRE commands.
        """
        self._redis = redis_client

    def evaluate(
        self,
        prefix: str,
        caller_id: str,
        window_seconds: float,
        max_requests: int,
        burst_threshold: int,
        block_threshold: int,
    ) -> tuple[int, str, bool]:
        """
        Record one request and evaluate the sliding window.

        Atomically evicts stale entries, appends the current timestamp,
        and returns the current count and outcome.

        Args:
            prefix: Dimension prefix ("k" for key, "i" for IP).
            caller_id: The caller identifier.
            window_seconds: Width of the sliding window.
            max_requests: Soft limit before throttling.
            burst_threshold: Count threshold for burst detection.
            block_threshold: Absolute limit before blocking.

        Returns:
            (count, outcome, burst_detected)
            outcome is one of RateLimitOutcome.ALLOWED / THROTTLED / BLOCKED.
        """
        key = f"rl:{prefix}:{caller_id}"
        now = time.time()
        cutoff = now - window_seconds

        try:
            # Atomic Lua script or MULTI/EXEC for the evict+add+count operation.
            # Use MULTI/EXEC for v1 simplicity (acceptable consistency for rate limiting).
            pipeline = self._redis.pipeline()

            # Evict stale entries
            pipeline.zremrangebyscore(key, 0, cutoff)
            # Append current timestamp (member=timestamp, score=timestamp)
            pipeline.zadd(key, {str(now): now})
            # Get current count
            pipeline.zcard(key)
            # Set TTL for auto-cleanup
            pipeline.expire(key, int(window_seconds) + 60)

            results = pipeline.execute()
            # zremrangebyscore -> 1, zadd -> 2, zcard -> 3, expire -> 4
            count = int(results[2]) if len(results) > 2 else 1

        except Exception as exc:
            logger.warning("Redis rate limit backend unavailable: %s", exc)
            raise RedisNotAvailable(f"Redis unavailable: {exc}") from exc

        burst_detected = count >= burst_threshold
        if count >= block_threshold:
            return count, RateLimitOutcome.BLOCKED, burst_detected
        if count > max_requests:
            return count, RateLimitOutcome.THROTTLED, burst_detected
        return count, RateLimitOutcome.ALLOWED, burst_detected
