"""
WQ-355 — Background Job Processing & Retry Guarantees

Job schema: status enum, job record, and result record.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class JobStatus(str, Enum):
    """Lifecycle states for a background job."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass
class Job:
    """
    A unit of async work.

    Attributes:
        job_id:          Unique identifier, auto-generated.
        task_name:       Human-readable name for the task (for logging/query).
        fn:              Callable to execute.
        args:            Positional arguments forwarded to fn.
        kwargs:          Keyword arguments forwarded to fn.
        max_attempts:    Maximum total execution attempts (1 = no retry).
        base_delay_s:    Base delay in seconds for exponential backoff.
        status:          Current lifecycle status.
        attempt:         Number of execution attempts made so far.
        created_at:      ISO-8601 UTC timestamp of job creation.
        last_attempt_at: ISO-8601 UTC timestamp of the most recent attempt.
        error:           Last error message, populated on failure.
        result:          Return value of fn on success.
    """

    task_name: str
    fn: Callable[..., Any]
    args: tuple = field(default_factory=tuple)
    kwargs: Dict[str, Any] = field(default_factory=dict)
    max_attempts: int = 3
    base_delay_s: float = 1.0
    job_id: str = field(default_factory=lambda: secrets.token_hex(12))
    status: JobStatus = JobStatus.PENDING
    attempt: int = 0
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    last_attempt_at: Optional[str] = None
    error: Optional[str] = None
    result: Any = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "task_name": self.task_name,
            "status": self.status.value,
            "attempt": self.attempt,
            "max_attempts": self.max_attempts,
            "created_at": self.created_at,
            "last_attempt_at": self.last_attempt_at,
            "error": self.error,
        }


@dataclass(frozen=True)
class JobResult:
    """
    Outcome of a single job execution attempt.

    Attributes:
        job_id:    Identifier of the job.
        status:    Terminal or intermediate status after this attempt.
        attempt:   Which attempt produced this result.
        error:     Error string on failure; None on success.
        value:     Return value from fn on success; None otherwise.
    """

    job_id: str
    status: JobStatus
    attempt: int
    error: Optional[str] = None
    value: Any = None
