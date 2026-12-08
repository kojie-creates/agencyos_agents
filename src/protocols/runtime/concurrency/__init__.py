"""
Concurrency primitives for the InnerLight runtime.

Provides:
    - LockRegistry: centralized RLock provider per scope (org/workflow/resource)
    - VersionedRecord: mixin for records with monotonically increasing version
    - Exceptions: ConcurrencyConflictError, ConcurrencyExhaustedError

All locks in the runtime must be threading.RLock (reentrant) to avoid deadlocks
from nested acquisition.
"""
from runtime.concurrency.lock_registry import LockRegistry
from runtime.concurrency.versioned import VersionedRecord
from runtime.concurrency.exceptions import (
    ConcurrencyConflictError,
    ConcurrencyExhaustedError,
)

__all__ = [
    "LockRegistry",
    "VersionedRecord",
    "ConcurrencyConflictError",
    "ConcurrencyExhaustedError",
]