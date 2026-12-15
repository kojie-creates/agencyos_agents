"""
SandboxMetadata schema — WQ-263.

Captures the full execution record for one sandbox invocation.
Frozen at construction: every field is immutable once created.

This schema is the unit of exchange between:
  - SandboxAdapter.execute()  (producer)
  - SandboxTraceLinker.record()  (consumer → governance trace)

All fields are primitive or dicts so the record can be serialised to
JSON for the governance trace payload without custom encoders.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_record_id() -> str:
    return f"sbx_{uuid.uuid4().hex}"


@dataclass(frozen=True)
class SandboxMetadata:
    """
    Immutable record of a single sandbox execution — WQ-263.

    Fields
    ------
    record_id       : Globally unique identifier for this metadata record.
                      Auto-generated as "sbx_<uuid4_hex>" if not supplied.
    execution_id    : Caller-supplied idempotency key, matches the value
                      passed to SandboxAdapter.execute().
    workflow_id     : Workflow that triggered this execution.
    trace_id        : Causal trace_id active at dispatch time.
                      SandboxTraceLinker uses this to locate the right trace.
    endpoint        : Full URL of the sandbox endpoint that was called.
    status          : One of SandboxStatus values (stored as string for
                      JSON-safe serialisation without import cycle).
    inputs          : Copy of the inputs dict sent to the sandbox.
    outputs         : Response payload returned by the sandbox, or empty
                      dict on failure/timeout.
    duration_ms     : Wall-clock duration from dispatch to final response
                      in milliseconds. -1 if measurement was not possible.
    dispatched_at   : ISO8601 UTC timestamp when the request was sent.
    completed_at    : ISO8601 UTC timestamp when the response was received
                      or the error/timeout was detected. None if unknown.
    error_detail    : Human-readable error description. None on success.
    provider_meta   : Arbitrary provider-specific metadata (e.g. region,
                      version, resource consumption). May be empty dict.
    """

    # --- Identity ---
    execution_id: str
    workflow_id: str
    trace_id: str
    endpoint: str
    status: str                         # SandboxStatus value (str for JSON safety)

    # --- Payload ---
    inputs: dict[str, Any]
    outputs: dict[str, Any]

    # --- Timing ---
    duration_ms: int                    # -1 if not measured
    dispatched_at: str                  # ISO8601 UTC

    # --- Optional ---
    completed_at: Optional[str] = None  # ISO8601 UTC or None
    error_detail: Optional[str] = None  # None on success
    provider_meta: dict[str, Any] = field(default_factory=dict)

    # --- Auto-generated ---
    record_id: str = field(default_factory=_new_record_id)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict of all fields."""
        return asdict(self)

    @classmethod
    def build(
        cls,
        *,
        execution_id: str,
        workflow_id: str,
        trace_id: str,
        endpoint: str,
        status: str,
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        duration_ms: int,
        dispatched_at: Optional[str] = None,
        completed_at: Optional[str] = None,
        error_detail: Optional[str] = None,
        provider_meta: Optional[dict[str, Any]] = None,
        record_id: Optional[str] = None,
    ) -> "SandboxMetadata":
        """
        Convenience factory with sensible defaults for missing timestamps.

        Use this instead of the constructor when the caller does not have
        an explicit dispatched_at value (defaults to current UTC time).
        """
        return cls(
            execution_id=execution_id,
            workflow_id=workflow_id,
            trace_id=trace_id,
            endpoint=endpoint,
            status=status,
            inputs=dict(inputs),
            outputs=dict(outputs),
            duration_ms=duration_ms,
            dispatched_at=dispatched_at or _now_utc(),
            completed_at=completed_at,
            error_detail=error_detail,
            provider_meta=dict(provider_meta) if provider_meta else {},
            record_id=record_id or _new_record_id(),
        )
