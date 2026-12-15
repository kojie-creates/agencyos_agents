"""WQ-UNI-2957 -- RetryPolicy (GAP-RETRY).

Immutable, constructor-frozen retry policy. No hot-reload.

Boundary (architect design sec 1):
- Exponential backoff + full jitter.
- base_delay_s=0.5, factor=2.0, max_in_call_attempts=3, total_in_call_budget_s=5.0.
- Retryable: network errors, 5xx, 408, 429. Non-retryable: other 4xx.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet


class RetryableHTTPError(Exception):
    """Transport raises this (or a subclass) to signal an HTTP-layer failure.

    ``status_code`` drives the retryable/non-retryable decision in RetryPolicy.
    A transport that raises a plain network error (e.g. ConnectionError,
    TimeoutError, socket.error) is treated as retryable by default.
    """

    def __init__(self, status_code: int, message: str = "") -> None:
        super().__init__(f"HTTP {status_code}: {message}" if message else f"HTTP {status_code}")
        self.status_code = status_code


_DEFAULT_RETRYABLE_STATUS: FrozenSet[int] = frozenset({408, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    """Constructor-frozen retry policy."""

    base_delay_s: float = 0.5
    factor: float = 2.0
    max_in_call_attempts: int = 3
    total_in_call_budget_s: float = 5.0
    retryable_status_codes: FrozenSet[int] = _DEFAULT_RETRYABLE_STATUS

    def backoff_delay(self, attempt_index: int, random_unit: float) -> float:
        """Full-jitter delay for ``attempt_index`` (0-based).

        ``random_unit`` in [0.0, 1.0) is injected so tests are deterministic.
        Formula: uniform(0, base * factor**attempt_index).
        """
        if attempt_index < 0:
            raise ValueError("attempt_index must be >= 0")
        if not (0.0 <= random_unit < 1.0):
            raise ValueError("random_unit must be in [0, 1)")
        ceiling = self.base_delay_s * (self.factor ** attempt_index)
        return random_unit * ceiling

    def is_retryable_status(self, status_code: int) -> bool:
        """True if an HTTP ``status_code`` is in the retryable set.

        5xx (500-599) are always retryable per architect sec 1 even if not
        explicitly enumerated; 408/429 are in the default set.
        """
        if 500 <= status_code <= 599:
            return True
        return status_code in self.retryable_status_codes
