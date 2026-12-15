"""
MeteringBuffer -- WQ-UNI-3178 (Item 2)
======================================
Batcher for async ImmutableEventLog writes.

Replaces per-event synchronous fsync with batched async flush. The
ImmutableEventLog write is moved off the request critical path. The PG
counter (MeteringStore) is the durability point; the event log is the
system of record that can lag behind by at most one flush interval.

Design:
  - MeteringBuffer(flush_interval_s=0.5, flush_batch_size=100)
  - buffer.append(event_record) -- adds to an in-memory deque (thread-safe).
  - Background timer flushes buffered events to ImmutableEventLog on
    every flush_interval_s seconds.
  - If the deque exceeds flush_batch_size, flush immediately.
  - On flush failure, events remain in the deque for retry.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.metering.metering_models import MeteringEvent
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

logger = logging.getLogger(__name__)


class MeteringBuffer:
    """
    Batcher for async ImmutableEventLog writes.

    Accumulates MeteringEvent records and flushes them to
    ImmutableEventLog on a configurable interval or count threshold.

    Thread-safe: uses a single threading.Lock for append and flush.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        flush_interval_s: float = 0.5,
        flush_batch_size: int = 100,
    ) -> None:
        """
        Parameters
        ----------
        event_log:
            ImmutableEventLog instance for event emission.
        flush_interval_s:
            Maximum seconds between flushes. Default 0.5.
        flush_batch_size:
            Maximum buffered events before an immediate flush. Default 100.
        """
        self._event_log = event_log
        self._flush_interval_s = flush_interval_s
        self._flush_batch_size = flush_batch_size
        self._buffer: deque[MeteringEvent] = deque()
        self._lock = threading.Lock()
        self._timer: Optional[threading.Timer] = None
        self._running = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def append(self, event: MeteringEvent) -> None:
        """
        Add a metering event to the buffer.

        If the buffer exceeds flush_batch_size, triggers an immediate
        flush (synchronous). Otherwise, the event is flushed by the
        background timer.

        Parameters
        ----------
        event:
            A MeteringEvent to write to ImmutableEventLog.
        """
        with self._lock:
            self._buffer.append(event)
            if len(self._buffer) >= self._flush_batch_size:
                self._flush()
        self._ensure_timer()

    def start(self) -> None:
        """Start the background flush timer."""
        self._running = True
        self._ensure_timer()

    def stop(self, flush_remaining: bool = True) -> None:
        """
        Stop the background flush timer.

        Parameters
        ----------
        flush_remaining:
            If True, flush any remaining buffered events synchronously.
        """
        self._running = False
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            if flush_remaining:
                self._flush()

    def flush(self) -> None:
        """Synchronously flush all buffered events."""
        with self._lock:
            self._flush()

    def pending_count(self) -> int:
        """Return the number of events currently buffered."""
        with self._lock:
            return len(self._buffer)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _ensure_timer(self) -> None:
        """Start the background timer if not already running."""
        if not self._running:
            return
        with self._lock:
            if self._timer is not None:
                return
            if not self._buffer:
                return
            self._timer = threading.Timer(self._flush_interval_s, self._tick)
            self._timer.daemon = True
            self._timer.start()

    def _tick(self) -> None:
        """Timer callback -- flush and restart the timer."""
        with self._lock:
            self._flush()
            self._timer = None
        if self._running:
            self._ensure_timer()

    def _flush(self) -> None:
        """
        Flush all buffered events to ImmutableEventLog.

        On failure, events remain in the buffer for retry on the next
        tick. The failure is logged but not raised -- the PG counter
        already recorded the event.
        """
        if not self._buffer:
            return

        batch = list(self._buffer)
        self._buffer.clear()

        failed_events: list[MeteringEvent] = []
        for event in batch:
            try:
                self._event_log.append_event(
                    trace_id=event.trace_id,
                    turn_number=0,
                    sequence=0,
                    event_type=event.canonical_event_type,
                    region=event.region,
                    jurisdiction=event.jurisdiction,
                    payload=event.to_payload(),
                    ai_system_id="obexgate",
                )
            except Exception as exc:
                logger.warning(
                    "MeteringBuffer flush failed for event %s: %s",
                    event.event_id,
                    exc,
                )
                failed_events.append(event)

        # Re-queue failed events for retry
        if failed_events:
            self._buffer.extendleft(reversed(failed_events))
