"""
Token-bucket rate limiter for cloud scanners (WQ-UNI-3210).

Per-cloud architect-locked defaults (override via constructor):

  - AWS:   5 rps, burst 10
  - GCP:  10 rps, burst 20
  - Azure: 5 rps, burst 10

`TokenBucket.acquire()` blocks until a token is available. The clock and
sleep functions are injectable so tests can be deterministic without real
``time.sleep`` calls.
"""

from __future__ import annotations

import time
from typing import Callable


# Architect-locked per-cloud defaults (design §2.5).
DEFAULTS: dict[str, tuple[float, int]] = {
    "aws": (5.0, 10),
    "gcp": (10.0, 20),
    "azure": (5.0, 10),
}


class TokenBucket:
    """Deterministic token-bucket limiter with injectable clock/sleep.

    Tokens regenerate at ``rate_per_second``. The bucket holds at most
    ``burst`` tokens. ``acquire()`` consumes one token, sleeping (via the
    injected ``sleep`` callable) until one is available.
    """

    def __init__(
        self,
        rate_per_second: float,
        burst: int,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        if rate_per_second <= 0:
            raise ValueError("rate_per_second must be > 0")
        if burst <= 0:
            raise ValueError("burst must be > 0")
        self._rate = float(rate_per_second)
        self._burst = int(burst)
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._tokens = float(burst)
        self._last = self._clock()

    @property
    def tokens(self) -> float:
        return self._tokens

    def _refill(self) -> None:
        now = self._clock()
        elapsed = now - self._last
        if elapsed > 0:
            self._tokens = min(
                float(self._burst), self._tokens + elapsed * self._rate,
            )
            self._last = now

    def acquire(self) -> None:
        """Consume one token, sleeping until one is available."""
        self._refill()
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return
        needed = 1.0 - self._tokens
        wait = needed / self._rate
        self._sleep(wait)
        self._refill()
        # Defensive: even after sleep+refill, clamp to >= 1 token consumption.
        self._tokens = max(0.0, self._tokens - 1.0)


def default_bucket(cloud: str) -> TokenBucket:
    """Return a TokenBucket with the architect-locked default for ``cloud``."""
    if cloud not in DEFAULTS:
        raise ValueError(f"unknown cloud: {cloud!r}")
    rate, burst = DEFAULTS[cloud]
    return TokenBucket(rate, burst)
