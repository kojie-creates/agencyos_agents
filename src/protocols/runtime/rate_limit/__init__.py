"""
Rate Limiting & Abuse Protection -- WQ-334 / WQ-UNI-3178.

WQ-UNI-3178 additions:
    RedisSlidingWindow -- Redis-backed sliding window for distributed rate limiting.

Public surface:
    RateLimiter        -- sliding-window counter enforcing per-key and per-IP limits
    RedisSlidingWindow -- Redis-backed sliding window (distributed)
    RateLimitDecision  -- structured throttle/block artifact
    RateLimitEvent     -- log record for a rate-limit evaluation
    RateLimitViolation -- raised by RateLimiter.check() when a caller is blocked
"""

from src.protocols.runtime.rate_limit.schema import (
    RateLimitDecision,
    RateLimitEvent,
    RateLimitOutcome,
    RateLimitViolation,
    WindowConfig,
)
from src.protocols.runtime.rate_limit.limiter import RateLimiter
from src.protocols.runtime.rate_limit.rate_limit_log import RateLimitLog

try:
    from src.protocols.runtime.rate_limit.redis_backend import RedisSlidingWindow
except ImportError:
    RedisSlidingWindow = None  # type: ignore[assignment,misc]

__all__ = [
    "RateLimiter",
    "RedisSlidingWindow",
    "RateLimitDecision",
    "RateLimitEvent",
    "RateLimitLog",
    "RateLimitOutcome",
    "RateLimitViolation",
    "WindowConfig",
]
