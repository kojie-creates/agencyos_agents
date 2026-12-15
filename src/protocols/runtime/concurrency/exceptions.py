"""
Concurrency exceptions — WQ-331.
"""


class ConcurrencyConflictError(Exception):
    """
    Raised when a write operation detects a version mismatch (optimistic lock failure).

    This indicates that another thread modified the same resource between
    read and write (TOCTOU), or that the expected version was stale.

    Not retried automatically — callers must re-read the resource and retry
    from the beginning if desired.
    """

    def __init__(
        self,
        resource_type: str,
        resource_id: str,
        expected_version: int | None = None,
        actual_version: int | None = None,
    ) -> None:
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.expected_version = expected_version
        self.actual_version = actual_version
        msg = f"Concurrency conflict on {resource_type}/{resource_id}"
        if expected_version is not None and actual_version is not None:
            msg += f": expected version {expected_version}, found {actual_version}"
        super().__init__(msg)


class ConcurrencyExhaustedError(Exception):
    """
    Raised when all retry attempts for a concurrency operation have been exhausted.

    This indicates that the operation could not complete even after the maximum
    number of retries (default: 3) with exponential backoff. The underlying cause
    is typically sustained lock contention or a deadlock cycle.

    Fail-fast (do not retry further) — escalate to operator intervention.
    """

    def __init__(
        self,
        operation: str,
        attempts: int,
        last_cause: str | None = None,
    ) -> None:
        self.operation = operation
        self.attempts = attempts
        self.last_cause = last_cause
        msg = f"Concurrency exhausted for '{operation}' after {attempts} attempts"
        if last_cause:
            msg += f"; last error: {last_cause}"
        super().__init__(msg)