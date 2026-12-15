"""
Schema types for Resource Limits & Execution Guardrails -- WQ-364.

Design decisions:
  - ResourceLimitsConfig is frozen so a single config object can be shared
    safely across threads without risk of mutation.
  - ResourceCheckResult carries the dimension and measured value so callers
    can log structured artifacts and produce human-readable responses without
    coupling to enforcer internals.
  - ResourceViolation wraps ResourceCheckResult so the call site can catch
    the exception and still inspect the structured artifact (mirrors
    RateLimitViolation in runtime.rate_limit.schema).
  - Limits use int for byte-based fields and float for time-based fields to
    match the precision needs of each dimension.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ResourceLimitsConfig:
    """
    Configuration for all three resource guardrail dimensions.

    Attributes:
      max_payload_bytes     -- Maximum acceptable request/input payload size in
                               bytes. Requests with a measured size above this
                               value are rejected. Must be >= 1.
      max_execution_seconds -- Maximum wall-clock duration for a single
                               execution context in seconds. Contexts that
                               exceed this budget are aborted. Must be > 0.
      max_memory_bytes      -- Maximum tracked memory allocation in bytes.
                               Allocations exceeding this value are rejected.
                               Must be >= 1.
    """
    max_payload_bytes: int
    max_execution_seconds: float
    max_memory_bytes: int

    def __post_init__(self) -> None:
        if self.max_payload_bytes < 1:
            raise ValueError("max_payload_bytes must be >= 1")
        if self.max_execution_seconds <= 0:
            raise ValueError("max_execution_seconds must be > 0")
        if self.max_memory_bytes < 1:
            raise ValueError("max_memory_bytes must be >= 1")


@dataclass(frozen=True)
class ResourceCheckResult:
    """
    Structured artifact produced by ResourceLimitsEnforcer for every check.

    Attributes:
      allowed      -- True when the check passed; False when the limit was
                      exceeded.
      dimension    -- Which limit was evaluated: "payload", "execution_time",
                      or "memory".
      measured     -- The value that was measured (bytes for payload/memory,
                      seconds for execution_time).
      limit        -- The configured limit for this dimension.
      reason       -- Human-readable explanation of the outcome.
    """
    allowed: bool
    dimension: str
    measured: float
    limit: float
    reason: str


class ResourceViolation(Exception):
    """
    Raised by ResourceLimitsEnforcer.check_*() methods when a limit is
    exceeded.

    Attributes:
      result -- the ResourceCheckResult that triggered the violation
    """

    def __init__(self, result: ResourceCheckResult) -> None:
        self.result = result
        super().__init__(
            f"Resource limit exceeded on '{result.dimension}' dimension: "
            f"{result.reason}"
        )
