"""
StubSandboxAdapter — WQ-263.

A no-op reference implementation of SandboxAdapter used for:
  - Testing the interface contract and trace linker without a real sandbox.
  - Documentation-by-example of how concrete adapters should be written.
  - CI/CD environments where no external sandbox is available.

The stub never makes network calls. It returns a configurable canned response
supplied at construction time, or a default SUCCESS response if none is given.

Usage::

    from src.protocols.runtime.sandbox import StubSandboxAdapter, SandboxTraceLinker, SandboxStatus

    adapter = StubSandboxAdapter(
        endpoint="https://sandbox.example.com/v1/execute",
        canned_status=SandboxStatus.SUCCESS,
        canned_outputs={"result": "42"},
    )
    linker = SandboxTraceLinker(turn_number=1)
    metadata = adapter.execute(
        execution_id="exec_test_001",
        workflow_id="wf_test",
        trace_id="trace_1_1",
        inputs={"expression": "6 * 7"},
    )
    event = linker.record(metadata)
"""

from __future__ import annotations

import time
from typing import Any, Optional

from src.protocols.runtime.sandbox.interface import SandboxAdapter, SandboxStatus
from src.protocols.runtime.sandbox.metadata import SandboxMetadata


class StubSandboxAdapter(SandboxAdapter):
    """
    Configurable no-op sandbox adapter for testing — WQ-263.

    Parameters
    ----------
    endpoint        : URL to report as the sandbox endpoint in metadata.
    canned_status   : SandboxStatus to embed in every returned metadata.
                      Defaults to SandboxStatus.SUCCESS.
    canned_outputs  : dict to embed as outputs in every returned metadata.
                      Defaults to {"stub": True}.
    canned_duration_ms : Simulated duration to report in milliseconds.
                         Defaults to 0 (no sleep; purely a reported value).
    error_detail    : Optional error string — set when canned_status is not
                      SUCCESS to simulate a failed execution.
    """

    def __init__(
        self,
        endpoint: str = "https://stub.sandbox.invalid/execute",
        canned_status: SandboxStatus = SandboxStatus.SUCCESS,
        canned_outputs: Optional[dict[str, Any]] = None,
        canned_duration_ms: int = 0,
        error_detail: Optional[str] = None,
    ) -> None:
        self._endpoint = endpoint
        self._canned_status = canned_status
        self._canned_outputs = dict(canned_outputs) if canned_outputs else {"stub": True}
        self._canned_duration_ms = canned_duration_ms
        self._error_detail = error_detail

        # Track calls for test assertions
        self._call_log: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # SandboxAdapter contract
    # ------------------------------------------------------------------

    @property
    def endpoint(self) -> str:
        return self._endpoint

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
        Return a canned SandboxMetadata without making any network call.

        Records the call in self._call_log so tests can assert on invocations.
        """
        from datetime import datetime, timezone

        dispatched_at = datetime.now(timezone.utc).isoformat()

        # Log the call
        self._call_log.append(
            {
                "execution_id": execution_id,
                "workflow_id": workflow_id,
                "trace_id": trace_id,
                "inputs": dict(inputs),
                "timeout_seconds": timeout_seconds,
            }
        )

        completed_at = datetime.now(timezone.utc).isoformat()

        return SandboxMetadata.build(
            execution_id=execution_id,
            workflow_id=workflow_id,
            trace_id=trace_id,
            endpoint=self._endpoint,
            status=self._canned_status.value,
            inputs=dict(inputs),
            outputs=dict(self._canned_outputs),
            duration_ms=self._canned_duration_ms,
            dispatched_at=dispatched_at,
            completed_at=completed_at,
            error_detail=self._error_detail,
            provider_meta={"adapter": "stub"},
        )

    def health_check(self) -> bool:
        """Stub always reports healthy."""
        return True

    # ------------------------------------------------------------------
    # Test helpers
    # ------------------------------------------------------------------

    @property
    def call_count(self) -> int:
        """Number of times execute() was called."""
        return len(self._call_log)

    @property
    def call_log(self) -> list[dict[str, Any]]:
        """Ordered list of call argument dicts (copies)."""
        return list(self._call_log)

    def reset_call_log(self) -> None:
        """Clear recorded calls — useful for parameterised tests."""
        self._call_log.clear()
