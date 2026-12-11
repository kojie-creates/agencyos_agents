"""
Centralized lock registry for InnerLight runtime — WQ-331.

Provides lazily-created, cached RLock instances per (scope_type, scope_id).
All locks in the runtime are threading.RLock (reentrant) to avoid deadlocks
from nested acquisition within the same thread.

Usage::

    from src.protocols.runtime.concurrency import LockRegistry
    registry = LockRegistry()
    with registry.get_lock("org", org_id):
        # atomic per-org operations
        ...
"""
from __future__ import annotations

import threading
from typing import Dict, Tuple


LOCK_TIMEOUT_SECONDS = 5.0


def acquire_with_timeout(
    lock: threading.RLock,
    timeout: float = LOCK_TIMEOUT_SECONDS,
) -> bool:
    """
    Attempt to acquire the lock within the timeout period.

    Uses the lock's acquire() method with a timeout to prevent indefinite
    blocking. On timeout, raises RuntimeError indicating lock-holder crash
    suspected.

    Parameters
    ----------
    lock : threading.RLock
        The lock to acquire.
    timeout : float
        Maximum seconds to wait. Defaults to LOCK_TIMEOUT_SECONDS.

    Returns
    -------
    bool
        True if acquired.

    Raises
    ------
    RuntimeError
        If the lock cannot be acquired within the timeout period,
        indicating a potential lock-holder crash.
    """
    acquired = lock.acquire(timeout=timeout)
    if not acquired:
        raise RuntimeError(
            f"Lock acquisition timed out after {timeout}s. "
            f"Lock-holder crash suspected. Manual intervention required."
        )
    return True


class LockRegistry:
    """
    Centralized lock provider for InnerLight runtime.

    Lazily creates and caches RLock instances per (scope_type, scope_id).
    Scope types: "org", "workflow", "resource"
    Scope ids: org_id, workflow_id, or resource-specific string.

    This class is a module-level singleton — all callers share the same registry
    so that lock scope is globally consistent (same inputs = same lock instance).
    """

    _instance: "LockRegistry | None" = None

    def __new__(cls) -> "LockRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._locks: Dict[Tuple[str, str], threading.RLock] = {}
            cls._instance._locks_lock = threading.Lock()
        return cls._instance

    def get_lock(self, scope_type: str, scope_id: str) -> threading.RLock:
        """
        Return a cached RLock for the given scope.

        Lazily creates the RLock on first request for this (scope_type, scope_id).
        All subsequent calls with the same pair return the same RLock instance.

        Args:
            scope_type: One of "org", "workflow", "resource".
            scope_id:   The identifier for this scope (e.g. org_id, workflow_id,
                        or "proposal:{proposal_id}" for resource-level).

        Returns:
            threading.RLock — reentrant, safe to acquire multiple times from
            the same thread without deadlock.
        """
        key = (scope_type, scope_id)
        # Fast path: lock already cached (no lock needed for read)
        if key in self._locks:
            return self._locks[key]

        # Slow path: create and cache (lock needed to update shared dict)
        with self._locks_lock:
            # Double-check after acquiring lock
            if key in self._locks:
                return self._locks[key]
            new_lock = threading.RLock()
            self._locks[key] = new_lock
            return new_lock

    def reset(self) -> None:
        """
        Reset all cached locks. For testing only.

        Clears the internal lock cache. Subsequent get_lock() calls will
        create fresh RLock instances. This method is not safe to call
        while other threads hold any of the cached locks.
        """
        with self._locks_lock:
            self._locks.clear()
