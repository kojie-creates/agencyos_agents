"""
SandboxAdapter protocol — WQ-263.

Defines the contract that any external sandbox integration must satisfy.
This is interface-only: no execution, no infrastructure dependency.

Design principles:
- Provider-agnostic: adapters reference an endpoint URL; the caller owns
  the transport, auth, and retry logic.
- Traceable: every invocation returns a SandboxMetadata record that the
  caller is responsible for passing to SandboxTraceLinker.
- No side effects inside the adapter contract itself — adapters must not
  mutate governance state directly.

Implementors must subclass SandboxAdapter and override `execute`.
"""

from __future__ import annotations

import abc
from enum import Enum
from typing import Any

from src.protocols.runtime.sandbox.metadata import SandboxMetadata


class SandboxStatus(str, Enum):
    """
    Closed enumeration of sandbox execution outcomes.

    Values
    ------
    SUCCESS   : Execution completed and outputs are available.
    FAILURE   : Execution completed but the sandbox reported an error condition.
    TIMEOUT   : Execution did not complete within the allowed duration.
    REJECTED  : Sandbox refused the request before execution began
                (e.g. policy violation, auth failure).
    UNKNOWN   : Status could not be determined (network error, malformed response).
    """

    SUCCESS = "success"
    FAILURE = "failure"
    TIMEOUT = "timeout"
    REJECTED = "rejected"
    UNKNOWN = "unknown"


class SandboxAdapter(abc.ABC):
    """
    Abstract base class for external sandbox adapters — WQ-263.

    Concrete adapters must implement `execute`. All other methods are
    optional helpers with default no-op behaviour.

    Usage pattern::

        adapter = MyConcreteSandboxAdapter(endpoint="https://sandbox.example.com/run")
        metadata = adapter.execute(
            execution_id="exec_abc123",
            workflow_id="wf_001",
            trace_id="trace_1_4",
            inputs={"code": "print('hello')", "language": "python"},
        )
        linker.record(metadata, trace_id="trace_1_4")
    """

    # ------------------------------------------------------------------
    # Required
    # ------------------------------------------------------------------

    @abc.abstractmethod
    def execute(
        self,
        *,
        execution_id: str,
        workflow_id: str,
        trace_id: str,
        inputs: dict[str, Any],
        timeout_seconds: float = 30.0,
    ) -> SandboxMetadata:
        """
        Dispatch a single execution request to the external sandbox.

        Implementors must:
        1. Call the sandbox endpoint referenced by `self.endpoint`.
        2. Capture wall-clock duration from dispatch to final response.
        3. Return a fully-populated SandboxMetadata record.
        4. Never raise — on error, return a record with status FAILURE or
           UNKNOWN and populate `error_detail`.

        Args:
            execution_id    : Caller-supplied idempotency key for this run.
                              Must be globally unique (e.g. uuid4 with prefix).
            workflow_id     : The workflow context in which this execution occurs.
            trace_id        : The causal trace_id active at dispatch time.
                              Used by SandboxTraceLinker to link the result.
            inputs          : Arbitrary key-value payload sent to the sandbox.
                              Content is sandbox-specific and opaque to this layer.
            timeout_seconds : Maximum wall-clock seconds to wait for a response.
                              Adapters should return status=TIMEOUT if exceeded.

        Returns:
            SandboxMetadata — fully populated execution record.
        """

    # ------------------------------------------------------------------
    # Optional — adapters may override for health-check or teardown
    # ------------------------------------------------------------------

    @property
    @abc.abstractmethod
    def endpoint(self) -> str:
        """
        Base URL of the external sandbox endpoint.

        Example: "https://sandbox.example.com/v1/execute"

        Must be a non-empty string. Adapters store this at construction time.
        """

    def health_check(self) -> bool:
        """
        Optional liveness check against the sandbox endpoint.

        Returns True if the sandbox is reachable and accepting requests.
        Default implementation always returns False (not implemented).
        Concrete adapters should override this when health-check support exists.
        """
        return False

    def close(self) -> None:
        """
        Release any resources held by this adapter (connection pools, etc.).

        Called by the owner when the adapter is no longer needed. Default
        implementation is a no-op; override when cleanup is required.
        """
