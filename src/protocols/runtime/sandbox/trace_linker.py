"""
SandboxTraceLinker — WQ-263.

Records sandbox execution metadata into the governance trace so that every
sandbox call is auditable and traceable within the same causal trace chain.

Architecture
------------
The linker writes a new EXECUTION_ATTEMPT event into the causal trace log
(runtime/state/causal_trace_log.py) using the trace_id carried inside the
SandboxMetadata. No new storage layer is introduced — the existing trace
infrastructure handles persistence.

One SandboxMetadata record produces exactly one TraceEvent of type
EXECUTION_ATTEMPT with the full metadata dict embedded in the payload.

Thread safety
-------------
append_trace_events() in causal_trace_log uses file append semantics and
is fire-and-forget. The linker inherits those same guarantees.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.sandbox.metadata import SandboxMetadata


# Event type constant for sandbox calls (extends causal trace taxonomy).
# Stored as-is in the trace payload; does not need to be in the closed
# EVENT_TYPES set because sandbox events are a sub-category of
# EXECUTION_ATTEMPT.
_SANDBOX_EVENT_TYPE = "execution_attempt"
_SANDBOX_ACTOR = "sandbox_adapter"


class SandboxTraceLinker:
    """
    Links sandbox execution metadata into the governance / causal trace.

    Instantiate once and reuse across the lifetime of a workflow execution.

    Example::

        linker = SandboxTraceLinker(turn_number=3)
        metadata = adapter.execute(
            execution_id="exec_001",
            workflow_id="wf_main",
            trace_id="trace_3_1",
            inputs={"prompt": "hello"},
        )
        event = linker.record(metadata)
    """

    def __init__(self, turn_number: int = 0) -> None:
        """
        Args:
            turn_number: The current turn number in the runtime session.
                         Defaults to 0 for stateless / one-shot usage.
        """
        self._turn_number = turn_number
        self._sequence: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def record(
        self,
        metadata: SandboxMetadata,
        *,
        extra_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Append a sandbox execution record to the governance trace.

        Constructs a TraceEvent-compatible dict from the SandboxMetadata
        and calls append_trace_events() in the causal_trace_log module.

        The trace entry is fire-and-forget — on failure, the exception is
        swallowed and a best-effort record is returned so the calling workflow
        is never blocked by trace infrastructure.

        Args:
            metadata      : Populated SandboxMetadata returned by the adapter.
            extra_context : Optional caller-supplied dict merged into
                            input_state for additional audit context.

        Returns:
            The trace event dict that was (attempted to be) written.
            Callers may inspect or log this but must not depend on it for
            correctness — it is observability only.
        """
        self._sequence += 1
        now = datetime.now(timezone.utc).isoformat()

        # Build input_state: captures what was sent INTO the sandbox
        input_state: dict[str, Any] = {
            "execution_id": metadata.execution_id,
            "workflow_id": metadata.workflow_id,
            "endpoint": metadata.endpoint,
            "inputs": metadata.inputs,
            "dispatched_at": metadata.dispatched_at,
        }
        if extra_context:
            input_state.update(extra_context)

        # Build output_state: captures what came back FROM the sandbox
        output_state: dict[str, Any] = {
            "record_id": metadata.record_id,
            "status": metadata.status,
            "outputs": metadata.outputs,
            "duration_ms": metadata.duration_ms,
            "completed_at": metadata.completed_at,
            "error_detail": metadata.error_detail,
            "provider_meta": metadata.provider_meta,
        }

        # Map sandbox status to causal trace verdict
        verdict = _status_to_verdict(metadata.status)

        # cause is set only when verdict is not "pass"
        cause: str | None = None
        if verdict != "pass":
            cause = f"sandbox_{metadata.status}"

        event: dict[str, Any] = {
            "trace_id": metadata.trace_id,
            "turn_number": self._turn_number,
            "sequence": self._sequence,
            "timestamp": now,
            "event_type": _SANDBOX_EVENT_TYPE,
            "actor": _SANDBOX_ACTOR,
            "input_state": input_state,
            "output_state": output_state,
            "verdict": verdict,
            "cause": cause,
        }

        # Persist — fire-and-forget
        try:
            from src.protocols.runtime.state.causal_trace_log import append_trace_events
            append_trace_events([event])
        except Exception:
            pass

        return event

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @property
    def turn_number(self) -> int:
        return self._turn_number

    @property
    def sequence(self) -> int:
        """Monotonic counter of events recorded by this linker instance."""
        return self._sequence


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _status_to_verdict(status: str) -> str:
    """
    Map a SandboxStatus value to a causal trace verdict string.

    Mapping
    -------
    success  → pass
    failure  → block
    timeout  → block
    rejected → block
    unknown  → error
    """
    _map = {
        "success": "pass",
        "failure": "block",
        "timeout": "block",
        "rejected": "block",
        "unknown": "error",
    }
    return _map.get(status, "error")
