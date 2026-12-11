"""
ResourceLimitsEnforcer -- WQ-364.

Responsibilities:
  - Evaluate incoming payload sizes against the configured max_payload_bytes
    threshold and reject oversized inputs before any processing occurs.
  - Evaluate execution durations against the configured max_execution_seconds
    threshold and signal that an execution context must be aborted when the
    budget is exceeded.
  - Evaluate tracked memory allocations against the configured
    max_memory_bytes threshold and reject allocations that would exceed the
    limit.
  - Produce a ResourceCheckResult artifact for every evaluation.
  - Raise ResourceViolation from check_*() methods when a limit is exceeded,
    so callers can use either the exception path or the result-return path.

Design decisions:
  - Each dimension has both an evaluate_*() method (returns result, never
    raises) and a check_*() method (returns result on pass, raises
    ResourceViolation on failure). This mirrors the evaluate()/check()
    pattern used by RateLimiter and ActionAuthorizer.
  - The enforcer is stateless: it takes measured values as arguments rather
    than reading them internally. This makes it easy to unit-test and
    compose with any measurement mechanism (e.g. len(body), time.monotonic(),
    tracemalloc).
  - No threading lock is needed because there is no mutable state.
"""

from __future__ import annotations

from src.protocols.runtime.resource_limits.schema import (
    ResourceCheckResult,
    ResourceLimitsConfig,
    ResourceViolation,
)


class ResourceLimitsEnforcer:
    """
    Stateless enforcer for payload, execution-time, and memory guardrails.

    Constructor args:
      config -- ResourceLimitsConfig holding all three limit thresholds

    Usage (raising path):
      config = ResourceLimitsConfig(
          max_payload_bytes=1_048_576,       # 1 MiB
          max_execution_seconds=30.0,
          max_memory_bytes=134_217_728,      # 128 MiB
      )
      enforcer = ResourceLimitsEnforcer(config)

      # Raises ResourceViolation if body is too large:
      enforcer.check_payload(len(request_body))

      # Raises ResourceViolation if elapsed time is too long:
      enforcer.check_execution_time(time.monotonic() - start_time)

      # Raises ResourceViolation if allocation is too large:
      enforcer.check_memory(current_bytes)

    Usage (non-raising path):
      result = enforcer.evaluate_payload(len(request_body))
      if not result.allowed:
          return http_413(result.reason)
    """

    def __init__(self, config: ResourceLimitsConfig) -> None:
        self._config = config

    # ------------------------------------------------------------------
    # Payload
    # ------------------------------------------------------------------

    def evaluate_payload(self, size_bytes: int) -> ResourceCheckResult:
        """
        Evaluate a payload size and return a ResourceCheckResult.

        Args:
          size_bytes -- measured size of the request/input payload in bytes

        Returns:
          ResourceCheckResult with allowed=True if within limit, False if
          exceeded.
        """
        allowed = size_bytes <= self._config.max_payload_bytes
        if allowed:
            reason = (
                f"payload size {size_bytes} bytes is within limit of "
                f"{self._config.max_payload_bytes} bytes"
            )
        else:
            reason = (
                f"payload size {size_bytes} bytes exceeds limit of "
                f"{self._config.max_payload_bytes} bytes"
            )
        return ResourceCheckResult(
            allowed=allowed,
            dimension="payload",
            measured=float(size_bytes),
            limit=float(self._config.max_payload_bytes),
            reason=reason,
        )

    def check_payload(self, size_bytes: int) -> ResourceCheckResult:
        """
        Evaluate payload size and raise ResourceViolation if exceeded.

        Raises:
          ResourceViolation -- if size_bytes > max_payload_bytes
        """
        result = self.evaluate_payload(size_bytes)
        if not result.allowed:
            raise ResourceViolation(result)
        return result

    # ------------------------------------------------------------------
    # Execution time
    # ------------------------------------------------------------------

    def evaluate_execution_time(self, elapsed_seconds: float) -> ResourceCheckResult:
        """
        Evaluate an execution duration and return a ResourceCheckResult.

        Args:
          elapsed_seconds -- wall-clock seconds elapsed for the execution
                             context being evaluated

        Returns:
          ResourceCheckResult with allowed=True if within budget, False if
          exceeded.
        """
        allowed = elapsed_seconds <= self._config.max_execution_seconds
        if allowed:
            reason = (
                f"elapsed time {elapsed_seconds:.3f}s is within limit of "
                f"{self._config.max_execution_seconds:.3f}s"
            )
        else:
            reason = (
                f"elapsed time {elapsed_seconds:.3f}s exceeds limit of "
                f"{self._config.max_execution_seconds:.3f}s"
            )
        return ResourceCheckResult(
            allowed=allowed,
            dimension="execution_time",
            measured=elapsed_seconds,
            limit=self._config.max_execution_seconds,
            reason=reason,
        )

    def check_execution_time(self, elapsed_seconds: float) -> ResourceCheckResult:
        """
        Evaluate execution time and raise ResourceViolation if exceeded.

        Raises:
          ResourceViolation -- if elapsed_seconds > max_execution_seconds
        """
        result = self.evaluate_execution_time(elapsed_seconds)
        if not result.allowed:
            raise ResourceViolation(result)
        return result

    # ------------------------------------------------------------------
    # Memory
    # ------------------------------------------------------------------

    def evaluate_memory(self, bytes_used: int) -> ResourceCheckResult:
        """
        Evaluate a memory allocation and return a ResourceCheckResult.

        Args:
          bytes_used -- currently tracked memory allocation in bytes

        Returns:
          ResourceCheckResult with allowed=True if within limit, False if
          exceeded.
        """
        allowed = bytes_used <= self._config.max_memory_bytes
        if allowed:
            reason = (
                f"memory usage {bytes_used} bytes is within limit of "
                f"{self._config.max_memory_bytes} bytes"
            )
        else:
            reason = (
                f"memory usage {bytes_used} bytes exceeds limit of "
                f"{self._config.max_memory_bytes} bytes"
            )
        return ResourceCheckResult(
            allowed=allowed,
            dimension="memory",
            measured=float(bytes_used),
            limit=float(self._config.max_memory_bytes),
            reason=reason,
        )

    def check_memory(self, bytes_used: int) -> ResourceCheckResult:
        """
        Evaluate memory usage and raise ResourceViolation if exceeded.

        Raises:
          ResourceViolation -- if bytes_used > max_memory_bytes
        """
        result = self.evaluate_memory(bytes_used)
        if not result.allowed:
            raise ResourceViolation(result)
        return result
