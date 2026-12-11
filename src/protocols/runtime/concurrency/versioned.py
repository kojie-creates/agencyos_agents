"""
Versioned record mixin and atomic write utilities — WQ-331.

Provides:
    - VersionedRecord: mixin for records with monotonically increasing version
    - atomic_write: context manager for lock-guarded operations with retry
"""
from __future__ import annotations

import time
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Optional, TypeVar

from src.protocols.runtime.concurrency.exceptions import ConcurrencyConflictError, ConcurrencyExhaustedError

_T = TypeVar("_T")


@dataclass(frozen=True)
class VersionedRecord:
    """
    Mixin for records that carry a monotonically increasing version field.

    Subclasses must have a `version: int` field. The `mutate()` method
    returns a new instance with version+1 and applied field updates,
    enabling optimistic-lock semantics: read version, validate on write.

    Usage::

        @dataclass(frozen=True)
        class MyRecord(VersionedRecord):
            name: str
            data: dict

        record = MyRecord(version=1, name="foo", data={})
        updated = record.mutate(version=2, name="bar")  # version auto-increments
    """

    version: int

    def mutate(self, **updates: Any) -> "VersionedRecord":
        """
        Return a new instance with version+1 and applied field updates.

        This is the core of optimistic-lock copy-on-write semantics: the caller
        reads the current record (including version), makes changes, and writes
        the new record with an incremented version. If another thread modified
        the record in the meantime, the version will not match and the write
        will raise ConcurrencyConflictError.

        Args:
            **updates: Field names and their new values. Version is always
                       incremented regardless of whether a version= kwarg
                       is provided.

        Returns:
            New instance of the same type with version+1 and applied updates.

        Raises:
            TypeError: if a field name is not part of the dataclass.
        """
        # Get current fields as dict
        cls = type(self)
        # Build new fields dict from current instance
        new_fields: dict[str, Any] = {}
        for field in getattr(cls, "__dataclass_fields__", {}):
            new_fields[field] = getattr(self, field)

        # Apply updates
        for key, val in updates.items():
            if key not in new_fields:
                raise TypeError(f"{cls.__name__} has no field {key!r}")
            new_fields[key] = val

        # Always increment version from the current record's version (self.version),
        # NOT from any caller-supplied version kwarg. The caller-supplied version
        # is replaced entirely; we always derive the next version from self.version.
        new_fields["version"] = self.version + 1

        return cls(**new_fields)


@contextmanager
def atomic_write(
    lock: threading.RLock,
    operation: Callable[[], _T],
    *,
    max_retries: int = 3,
    base_backoff_ms: float = 50.0,
) -> _T:
    """
    Execute an operation under a lock with automatic retry on ConcurrencyConflictError.

    The lock is acquired once at the start and released when the operation completes
    (success or after all retries exhausted). If the operation raises
    ConcurrencyConflictError, it is retried up to max_retries times with
    exponential backoff.

    Args:
        lock:           threading.RLock to acquire for the duration of the operation.
        operation:      Callable that performs the atomic operation. Must be
                        idempotent and must raise ConcurrencyConflictError to trigger retry.
        max_retries:    Maximum retry attempts (default 3). First attempt is not a retry.
        base_backoff_ms: Base backoff in milliseconds for exponential backoff (default 50).

    Returns:
        The return value of the operation.

    Raises:
        ConcurrencyExhaustedError: all retries exhausted.
        Any exception from operation (other than ConcurrencyConflictError) is not caught.
    """
    last_error: Optional[Exception] = None

    for attempt in range(max_retries):
        with lock:
            try:
                return operation()
            except ConcurrencyConflictError as exc:
                last_error = exc
                if attempt < max_retries - 1:
                    # Exponential backoff: 0ms, 50ms, 100ms
                    backoff_seconds = base_backoff_ms * (2 ** attempt) / 1000.0
                    # Don't sleep on first attempt (attempt 0); sleep before retry
                    if attempt > 0:
                        time.sleep(backoff_seconds)
                    continue
                # All retries exhausted
                raise ConcurrencyExhaustedError(
                    operation=getattr(operation, "__name__", repr(operation)),
                    attempts=max_retries,
                    last_cause=str(last_error),
                ) from last_error

    # Should not reach here; exhausts loop
    raise ConcurrencyExhaustedError(
        operation=getattr(operation, "__name__", repr(operation)),
        attempts=max_retries,
        last_cause=str(last_error),
    )