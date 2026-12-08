"""
Per-(subsystem, org_id) sliding-window rate limiter — WQ-UNI-3030.

In-memory: process-local. 3009 calls with limit=20, window_seconds=86400.
Caller maps RateLimitExceeded to HTTP 429.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque, Dict, Tuple


class RateLimitExceeded(Exception):
    """Raised when adding a new event would exceed `limit` within `window_seconds`."""


_lock = threading.Lock()
_buckets: Dict[Tuple[str, str], Deque[float]] = {}


def _clear_for_tests() -> None:
    """Test-only helper — wipes the rate-limit state."""
    with _lock:
        _buckets.clear()


def check_and_record(
    *,
    subsystem: str,
    org_id: str,
    limit: int,
    window_seconds: int,
    now: float | None = None,
) -> None:
    """
    Record a request and raise RateLimitExceeded if it overflows the window.

    Per-(subsystem, org_id) isolation: each pair has its own bucket.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    if window_seconds <= 0:
        raise ValueError("window_seconds must be positive")
    if not subsystem or not org_id:
        raise ValueError("subsystem and org_id must be non-empty")

    ts = now if now is not None else time.time()
    key = (subsystem, org_id)

    with _lock:
        bucket = _buckets.setdefault(key, deque())
        # Drop entries older than the sliding window.
        cutoff = ts - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            raise RateLimitExceeded(
                f"Rate limit exceeded for subsystem={subsystem!r}, "
                f"org_id={org_id!r}: {len(bucket)}/{limit} within {window_seconds}s"
            )
        bucket.append(ts)
