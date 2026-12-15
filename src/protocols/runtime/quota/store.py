"""
runtime/quota/store.py — WQ-346.

QuotaStore: per-org, per-resource-type in-process counter store.

Design decisions:
  - Counters are held in a dict keyed by (org_id, resource_type).
  - Each counter has its own threading.Lock obtained from LockRegistry using
    scope_type="quota" and scope_id="{org_id}:{resource_type}".  This means
    the lock granularity is per (org, resource) — no single global bottleneck.
  - increment_if_under() is the atomic primitive: it reads the counter, checks
    against the limit, and increments — all inside the lock.  There is no
    separate read-then-write path exposed to callers.
  - get() and reset() exist for inspection and test reset only.  They are NOT
    safe to use as part of a check-then-act flow (that is exactly the race
    condition WQ-346 is designed to prevent).
  - Standard library only.
"""
from __future__ import annotations

import threading
from typing import Dict, Tuple

from src.protocols.runtime.concurrency import LockRegistry


class QuotaStore:
    """
    Atomic per-org counter store for quota enforcement.

    Usage::

        store = QuotaStore()

        # Atomically increment if under limit; returns new counter value.
        new_count = store.increment_if_under(
            org_id="org-1",
            resource_type="workflow_submission",
            limit=100,
        )
        # Raises QuotaAtLimitError (internal signal) if at or over limit.

        # Read current count (inspection only — do NOT use for check-and-act).
        count = store.get("org-1", "workflow_submission")

        # Reset counter (period rollover or test teardown).
        store.reset("org-1", "workflow_submission")

    This class is a module-level singleton so that all callers in a process
    share the same counters.  Tests may call reset() between runs.
    """

    _instance: "QuotaStore | None" = None

    def __new__(cls) -> "QuotaStore":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._counters: Dict[Tuple[str, str], int] = {}
            cls._instance._lock_registry = LockRegistry()
        return cls._instance

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def increment_if_under(
        self,
        org_id: str,
        resource_type: str,
        limit: int,
    ) -> int:
        """
        Atomically check and increment the counter for (org_id, resource_type).

        If the current counter is strictly less than limit, increments and
        returns the new counter value.

        If the current counter is already >= limit, raises _QuotaAtLimitSignal
        (an internal exception consumed by QuotaEnforcer — callers should use
        QuotaEnforcer.check() instead of this method directly).

        Args:
            org_id:        Organisation identifier.
            resource_type: Quota dimension being consumed.
            limit:         Maximum allowed count.  -1 means unlimited.

        Returns:
            New counter value after increment.

        Raises:
            _QuotaAtLimitSignal: When the counter is at or over the limit.
        """
        key = (org_id, resource_type)
        lock = self._lock_registry.get_lock("quota", f"{org_id}:{resource_type}")
        with lock:
            current = self._counters.get(key, 0)
            if limit != -1 and current >= limit:
                raise _QuotaAtLimitSignal(current=current, limit=limit)
            new_count = current + 1
            self._counters[key] = new_count
            return new_count

    def get(self, org_id: str, resource_type: str) -> int:
        """
        Return current counter value for (org_id, resource_type).

        This is a snapshot — the value may change immediately after return.
        Do NOT use this to make admission decisions; use increment_if_under().

        Returns 0 if no submissions have been recorded for this dimension.
        """
        key = (org_id, resource_type)
        lock = self._lock_registry.get_lock("quota", f"{org_id}:{resource_type}")
        with lock:
            return self._counters.get(key, 0)

    def reset(self, org_id: str, resource_type: str) -> None:
        """
        Reset the counter for (org_id, resource_type) to zero.

        Used for period rollover (e.g. daily quota reset) and test teardown.
        Safe to call while no submissions are in flight for this dimension.
        """
        key = (org_id, resource_type)
        lock = self._lock_registry.get_lock("quota", f"{org_id}:{resource_type}")
        with lock:
            self._counters[key] = 0

    def reset_all(self) -> None:
        """
        Reset all counters to zero.  For testing only.

        Not safe to call while other threads may be submitting.
        """
        # Acquire all known locks before clearing.
        # Build a consistent snapshot of keys first (no new keys can appear
        # while we hold _lock_registry._locks_lock, but we don't have access
        # to that here — clear under our own lock is best-effort for tests).
        with threading.Lock():
            self._counters.clear()


class _QuotaAtLimitSignal(Exception):
    """
    Internal signal raised by QuotaStore.increment_if_under() when the counter
    is at or over the limit.  Not part of the public API — consumed by
    QuotaEnforcer to produce a QuotaExceededError.
    """

    def __init__(self, current: int, limit: int) -> None:
        self.current = current
        self.limit = limit
        super().__init__(f"quota at limit: {current}/{limit}")
