"""
Schema types for Rate Limiting & Abuse Protection -- WQ-334.

Design decisions:
  - WindowConfig is frozen so a single config object may be shared across threads
    without risk of mutation.
  - RateLimitOutcome uses string literals rather than an IntEnum so serialised
    artifacts remain human-readable without an enum registry.
  - RateLimitDecision carries the full count and limit so callers can include
    Retry-After semantics without coupling to the limiter internals.
  - RateLimitViolation wraps the decision so the call site can catch the
    exception and still inspect the structured artifact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


class RateLimitOutcome:
    ALLOWED = "allowed"
    THROTTLED = "throttled"   # soft limit: slow down
    BLOCKED = "blocked"       # hard limit: reject


@dataclass(frozen=True)
class WindowConfig:
    """
    Sliding-window parameters for a single rate-limit dimension.

    Attributes:
      window_seconds  -- length of the sliding window in seconds
      max_requests    -- maximum requests permitted within the window
      burst_threshold -- requests-per-window count at which a burst is flagged
                         (must be <= max_requests; set equal to max_requests to
                          disable burst detection for this dimension)
      block_threshold -- requests-per-window count at which the caller is blocked
                         rather than throttled (must be >= max_requests)
    """
    window_seconds: float
    max_requests: int
    burst_threshold: int
    block_threshold: int

    def __post_init__(self) -> None:
        if self.window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        if self.max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if self.burst_threshold > self.max_requests:
            raise ValueError("burst_threshold must be <= max_requests")
        if self.block_threshold < self.max_requests:
            raise ValueError("block_threshold must be >= max_requests")


@dataclass(frozen=True)
class RateLimitDecision:
    """
    Structured artifact produced by RateLimiter for every evaluation.

    Attributes:
      caller_key    -- the API key or identifier that was evaluated
      caller_ip     -- the IP address evaluated (None if IP limiting is disabled)
      outcome       -- one of RateLimitOutcome.{ALLOWED, THROTTLED, BLOCKED}
      dimension     -- "key", "ip", or "key+ip" indicating which window triggered
      count         -- current request count within the window at decision time
      limit         -- the max_requests limit for the triggering dimension
      window_seconds-- the window duration for the triggering dimension
      burst_detected-- True when count exceeded burst_threshold
      timestamp     -- ISO-8601 UTC timestamp of the decision
      reason        -- human-readable explanation
    """
    caller_key: str
    caller_ip: Optional[str]
    outcome: str
    dimension: str
    count: int
    limit: int
    window_seconds: float
    burst_detected: bool
    timestamp: str
    reason: str


@dataclass
class RateLimitEvent:
    """
    Append-only log record for a single rate-limit evaluation.

    Mutable only through RateLimitLog.record(); the log itself is append-only.
    """
    caller_key: str
    caller_ip: Optional[str]
    outcome: str
    dimension: str
    count: int
    limit: int
    burst_detected: bool
    timestamp: str
    reason: str


class RateLimitViolation(Exception):
    """
    Raised by RateLimiter.check() when a caller is throttled or blocked.

    Attributes:
      decision -- the RateLimitDecision that triggered the violation
    """

    def __init__(self, decision: RateLimitDecision) -> None:
        self.decision = decision
        super().__init__(
            f"Rate limit {decision.outcome} for key='{decision.caller_key}' "
            f"ip={decision.caller_ip!r}: {decision.reason}"
        )
