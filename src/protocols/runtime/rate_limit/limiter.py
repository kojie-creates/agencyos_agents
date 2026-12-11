"""
RateLimiter -- WQ-334.

Responsibilities:
  - Maintain per-API-key and (optionally) per-IP sliding-window request counters.
  - Evaluate every incoming request against configured WindowConfig thresholds.
  - Produce a RateLimitDecision artifact for every evaluation (allowed,
    throttled, or blocked).
  - Detect burst patterns when the count within the window exceeds the
    configured burst_threshold.
  - Raise RateLimitViolation from check() when outcome is not ALLOWED, so
    callers can use either the exception path or the decision-return path.

Design decisions:
  - Uses a deque-based sliding window per caller dimension. Each entry in the
    deque is a float timestamp (time.time()). On every evaluate(), stale
    entries older than window_seconds are evicted before counting. This gives
    O(n) eviction where n is the number of requests in the window -- acceptable
    given that n is bounded by block_threshold.
  - A single threading.Lock per (dimension, caller_id) is held only for the
    duration of the append-and-evict operation. The global _windows dict is
    protected by a separate _registry_lock to allow concurrent creation of new
    caller windows without blocking existing callers.
  - IP-based limiting is opt-in: if ip_config is None at construction time,
    the limiter skips IP evaluation entirely and sets caller_ip=None on all
    decisions.
  - When both key and IP windows are violated, the more severe outcome (blocked
    > throttled) is returned and dimension is set to "key+ip".
  - The limiter is stateful in-process only. There is no persistence layer in
    this module; callers needing distributed enforcement should wrap this with
    a shared backend (e.g. Redis). That is a future concern outside WQ-334 scope.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

from src.protocols.runtime.rate_limit.schema import (
    RateLimitDecision,
    RateLimitOutcome,
    RateLimitViolation,
    WindowConfig,
)

try:
    from src.protocols.runtime.rate_limit.redis_backend import RedisSlidingWindow
except ImportError:
    RedisSlidingWindow = None  # type: ignore[assignment,misc]


class RateLimiter:
    """
    Sliding-window rate limiter supporting per-API-key and per-IP enforcement.

    WQ-UNI-3178: Accepts an optional RedisSlidingWindow backend for distributed
    rate limiting. When redis_backend is provided, _record_and_evaluate delegates
    to Redis instead of the in-memory deque. When Redis is unavailable, degrades
    to in-memory mode (local protection only, logged).

    Constructor args:
      key_config     -- WindowConfig for per-API-key limiting (required)
      ip_config      -- WindowConfig for per-IP limiting (optional; pass None to
                        disable IP-based enforcement)
      redis_backend  -- Optional RedisSlidingWindow for distributed rate limiting.
                        When None, uses in-memory deques (single-node / dev).

    Usage:
      limiter = RateLimiter(
          key_config=WindowConfig(
              window_seconds=60.0,
              max_requests=100,
              burst_threshold=80,
              block_threshold=150,
          ),
          ip_config=WindowConfig(
              window_seconds=60.0,
              max_requests=200,
              burst_threshold=160,
              block_threshold=300,
          ),
      )

      # With Redis backend (distributed):
      redis_window = RedisSlidingWindow(redis_client=redis_client)
      limiter = RateLimiter(key_config=..., redis_backend=redis_window)

      # Non-raising path:
      decision = limiter.evaluate(caller_key="key-abc", caller_ip="1.2.3.4")
      if decision.outcome != RateLimitOutcome.ALLOWED:
          return http_429(decision)

      # Raising path (matches check() pattern used by authorizer and SoD enforcer):
      limiter.check(caller_key="key-abc", caller_ip="1.2.3.4")
    """

    def __init__(
        self,
        key_config: WindowConfig,
        ip_config: Optional[WindowConfig] = None,
        redis_backend: Optional["RedisSlidingWindow"] = None,
    ) -> None:
        self._key_config = key_config
        self._ip_config = ip_config
        self._redis_backend = redis_backend

        # Registry maps (dimension_prefix, caller_id) -> (deque, lock).
        # dimension_prefix is "k" for key windows and "i" for IP windows.
        self._windows: dict[tuple[str, str], tuple[deque, threading.Lock]] = {}
        self._registry_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(
        self,
        caller_key: str,
        caller_ip: Optional[str] = None,
    ) -> RateLimitDecision:
        """
        Record one request and return a RateLimitDecision.

        Always records the request regardless of the outcome, so callers that
        log-and-continue (rather than blocking) still accumulate counts.

        Args:
          caller_key -- the API key identifying the caller (required)
          caller_ip  -- the source IP address (optional; ignored if ip_config
                        was not provided at construction time)

        Returns:
          RateLimitDecision with outcome ALLOWED, THROTTLED, or BLOCKED.
        """
        now = time.time()
        timestamp = datetime.now(timezone.utc).isoformat()

        key_count, key_outcome, key_burst = self._record_and_evaluate(
            "k", caller_key, self._key_config, now
        )

        ip_count = 0
        ip_outcome = RateLimitOutcome.ALLOWED
        ip_burst = False

        if self._ip_config is not None and caller_ip:
            ip_count, ip_outcome, ip_burst = self._record_and_evaluate(
                "i", caller_ip, self._ip_config, now
            )

        # Merge: pick the more severe outcome.
        outcome, dimension, count, limit, window_secs, burst = self._merge(
            caller_key,
            caller_ip,
            key_count, key_outcome, key_burst, self._key_config,
            ip_count, ip_outcome, ip_burst, self._ip_config,
        )

        reason = self._build_reason(outcome, dimension, count, limit, burst)

        return RateLimitDecision(
            caller_key=caller_key,
            caller_ip=caller_ip if self._ip_config is not None else None,
            outcome=outcome,
            dimension=dimension,
            count=count,
            limit=limit,
            window_seconds=window_secs,
            burst_detected=burst,
            timestamp=timestamp,
            reason=reason,
        )

    def check(
        self,
        caller_key: str,
        caller_ip: Optional[str] = None,
    ) -> RateLimitDecision:
        """
        Evaluate and raise RateLimitViolation if the outcome is not ALLOWED.

        Mirrors the .check() pattern used by ActionAuthorizer and SoDEnforcer:
        returns the decision on success, raises on violation.

        Raises:
          RateLimitViolation -- if outcome is THROTTLED or BLOCKED
        """
        decision = self.evaluate(caller_key=caller_key, caller_ip=caller_ip)
        if decision.outcome != RateLimitOutcome.ALLOWED:
            raise RateLimitViolation(decision)
        return decision

    def reset(self, caller_key: Optional[str] = None, caller_ip: Optional[str] = None) -> None:
        """
        Clear window state for a specific caller or for all callers.

        Passing no arguments clears all windows (useful in tests).
        Passing caller_key and/or caller_ip clears only those windows.
        """
        with self._registry_lock:
            if caller_key is None and caller_ip is None:
                self._windows.clear()
                return
            keys_to_remove = []
            if caller_key is not None:
                keys_to_remove.append(("k", caller_key))
            if caller_ip is not None:
                keys_to_remove.append(("i", caller_ip))
            for k in keys_to_remove:
                self._windows.pop(k, None)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_or_create_window(
        self, prefix: str, caller_id: str
    ) -> tuple[deque, threading.Lock]:
        key = (prefix, caller_id)
        with self._registry_lock:
            if key not in self._windows:
                self._windows[key] = (deque(), threading.Lock())
            return self._windows[key]

    def _record_and_evaluate(
        self,
        prefix: str,
        caller_id: str,
        config: WindowConfig,
        now: float,
    ) -> tuple[int, str, bool]:
        """
        Append now to the caller's window, evict stale entries, and evaluate.

        When self._redis_backend is set, delegates to Redis for distributed
        rate limiting. Falls back to in-memory deque if Redis is unavailable.

        Returns:
          (count, outcome, burst_detected)
        """
        if self._redis_backend is not None:
            try:
                return self._redis_backend.evaluate(
                    prefix=prefix,
                    caller_id=caller_id,
                    window_seconds=config.window_seconds,
                    max_requests=config.max_requests,
                    burst_threshold=config.burst_threshold,
                    block_threshold=config.block_threshold,
                )
            except Exception:
                logger.warning(
                    "Redis rate limit backend unavailable, falling back to in-memory "
                    "for prefix=%s caller=%s",
                    prefix,
                    caller_id,
                )

        window_deque, lock = self._get_or_create_window(prefix, caller_id)
        cutoff = now - config.window_seconds

        with lock:
            window_deque.append(now)
            # Evict stale entries from the left.
            while window_deque and window_deque[0] < cutoff:
                window_deque.popleft()
            count = len(window_deque)

        burst_detected = count >= config.burst_threshold
        if count >= config.block_threshold:
            return count, RateLimitOutcome.BLOCKED, burst_detected
        if count > config.max_requests:
            return count, RateLimitOutcome.THROTTLED, burst_detected
        return count, RateLimitOutcome.ALLOWED, burst_detected

    @staticmethod
    def _merge(
        caller_key: str,
        caller_ip: Optional[str],
        key_count: int,
        key_outcome: str,
        key_burst: bool,
        key_config: WindowConfig,
        ip_count: int,
        ip_outcome: str,
        ip_burst: bool,
        ip_config: Optional[WindowConfig],
    ) -> tuple[str, str, int, int, float, bool]:
        """
        Merge key and IP outcomes into a single (outcome, dimension, count,
        limit, window_seconds, burst) tuple.

        BLOCKED > THROTTLED > ALLOWED.
        """
        _severity = {
            RateLimitOutcome.ALLOWED: 0,
            RateLimitOutcome.THROTTLED: 1,
            RateLimitOutcome.BLOCKED: 2,
        }

        key_sev = _severity[key_outcome]
        ip_sev = _severity.get(ip_outcome, 0)

        if ip_config is None or key_sev >= ip_sev:
            outcome = key_outcome
            dimension = "key"
            count = key_count
            limit = key_config.max_requests
            window_secs = key_config.window_seconds
            burst = key_burst
        else:
            outcome = ip_outcome
            dimension = "ip"
            count = ip_count
            limit = ip_config.max_requests
            window_secs = ip_config.window_seconds
            burst = ip_burst

        # If both triggered non-allowed, mark combined dimension.
        if (ip_config is not None and key_sev > 0 and ip_sev > 0):
            dimension = "key+ip"

        return outcome, dimension, count, limit, window_secs, burst

    @staticmethod
    def _build_reason(
        outcome: str,
        dimension: str,
        count: int,
        limit: int,
        burst: bool,
    ) -> str:
        burst_note = "; burst pattern detected" if burst else ""
        if outcome == RateLimitOutcome.ALLOWED:
            return f"request allowed ({count}/{limit} in window{burst_note})"
        if outcome == RateLimitOutcome.THROTTLED:
            return (
                f"request throttled on {dimension} dimension: "
                f"{count} requests exceeds limit of {limit} per window{burst_note}"
            )
        return (
            f"request blocked on {dimension} dimension: "
            f"{count} requests exceeds block threshold (limit {limit}){burst_note}"
        )
