"""
RateLimitLog -- WQ-334.

Append-only in-process log of rate-limit evaluations.

Design decisions:
  - Records are appended without eviction. The log is bounded only by the
    max_records constructor argument (default 10 000). When the limit is
    reached, the oldest record is dropped (FIFO). This prevents unbounded
    memory growth in long-running processes while preserving recent history
    for diagnostics.
  - A single threading.Lock protects all mutations. The log is not intended
    as a high-throughput analytics sink; it is a local audit trail for
    diagnostic use. For high-volume production logging, callers should drain
    records() and forward to an external sink.
  - record() is the only write path. All other methods are read-only.
"""

from __future__ import annotations

import threading
from collections import deque
from typing import Iterable, Optional

from src.protocols.runtime.rate_limit.schema import RateLimitDecision, RateLimitEvent, RateLimitOutcome


_DEFAULT_MAX_RECORDS: int = 10_000


class RateLimitLog:
    """
    Append-only log of RateLimitEvent records.

    Constructor args:
      max_records -- maximum number of records to retain in memory (FIFO eviction)

    Usage:
      log = RateLimitLog()
      log.record(decision)
      violations = log.violations()
    """

    def __init__(self, max_records: int = _DEFAULT_MAX_RECORDS) -> None:
        if max_records < 1:
            raise ValueError("max_records must be >= 1")
        self._max_records = max_records
        self._records: deque[RateLimitEvent] = deque()
        self._lock = threading.Lock()

    def record(self, decision: RateLimitDecision) -> None:
        """
        Append a RateLimitEvent derived from the given decision.

        If the log is full, the oldest record is dropped.
        """
        event = RateLimitEvent(
            caller_key=decision.caller_key,
            caller_ip=decision.caller_ip,
            outcome=decision.outcome,
            dimension=decision.dimension,
            count=decision.count,
            limit=decision.limit,
            burst_detected=decision.burst_detected,
            timestamp=decision.timestamp,
            reason=decision.reason,
        )
        with self._lock:
            if len(self._records) >= self._max_records:
                self._records.popleft()
            self._records.append(event)

    def records(self) -> list[RateLimitEvent]:
        """Return a snapshot of all stored records (oldest first)."""
        with self._lock:
            return list(self._records)

    def violations(
        self,
        caller_key: Optional[str] = None,
        outcomes: Optional[Iterable[str]] = None,
    ) -> list[RateLimitEvent]:
        """
        Return records where the outcome is not ALLOWED.

        Args:
          caller_key -- if provided, filter to this caller only
          outcomes   -- if provided, filter to these outcome strings;
                        defaults to {THROTTLED, BLOCKED}
        """
        if outcomes is None:
            outcome_set = {RateLimitOutcome.THROTTLED, RateLimitOutcome.BLOCKED}
        else:
            outcome_set = set(outcomes)

        with self._lock:
            return [
                r for r in self._records
                if r.outcome in outcome_set
                and (caller_key is None or r.caller_key == caller_key)
            ]

    def burst_events(self, caller_key: Optional[str] = None) -> list[RateLimitEvent]:
        """Return records where a burst pattern was detected."""
        with self._lock:
            return [
                r for r in self._records
                if r.burst_detected
                and (caller_key is None or r.caller_key == caller_key)
            ]

    def clear(self) -> None:
        """Remove all records. Intended for testing only."""
        with self._lock:
            self._records.clear()
