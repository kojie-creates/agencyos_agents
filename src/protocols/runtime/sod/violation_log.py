"""
SoDViolationWriter — append-only SoD violation event writer (WQ-271).

Responsibilities:
  - Accept a SoDViolationRecord and write it as a `sod_violation` event to
    the ImmutableEventLog.
  - Carry no enforcement logic; this module is purely a persistence adapter.

Design decisions:
- ImmutableEventLog is constructor-injected. The writer holds no log path and
  creates no log file itself. This preserves testability and allows the same
  log instance to receive events from multiple subsystems.
- The event_type string "sod_violation" is a new canonical event type.
  Engineering must register it in the causal_trace_schema event type registry
  when implementing WQ-271.
- trace_id and turn_number are required by EventRecord (see
  runtime/state/immutable_event_log.py). Callers must supply a causal
  trace context; the writer does not fabricate trace identity.
- `sequence` within a turn is managed by the ImmutableEventLog's internal
  counter — the writer does not assign sequence numbers directly.
- The payload mirrors SoDViolationRecord fields verbatim plus the source
  module for downstream filtering.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.protocols.runtime.compliance.audit_markers import AuditedWriter
from src.protocols.runtime.sod.schema import SoDViolationRecord

if TYPE_CHECKING:
    # Imported for type hints only to avoid circular imports at runtime.
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


class SoDViolationWriter(AuditedWriter):
    """
    Writes SoD violation events to an ImmutableEventLog.

    Constructor args:
      event_log — a fully constructed ImmutableEventLog instance. The writer
                  holds a reference but does not own the log lifecycle.

    Usage:
      writer = SoDViolationWriter(event_log=log)
      writer.write(
          violation=record,
          trace_id="trace_abc123",
          turn_number=4,
      )

    The resulting EventRecord written to the log will have:
      event_type = "sod_violation"
      payload    = {
          "actor_id": ...,
          "action": ...,
          "conflicting_role": ...,   # SoDRole.value (str)
          "attempted_at": ...,
          "blocked": ...,
          "source": "runtime.sod",
      }
    """

    REQUIRED_EVENT_TYPE = "sod_violation"

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        super().__init__(event_log)

    def write(
        self,
        violation: SoDViolationRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """
        Append a sod_violation event to the ImmutableEventLog.

        Args:
          violation    — the SoDViolationRecord produced by SoDEnforcer.check()
          trace_id     — causal trace identifier from the enclosing operation
          turn_number  — turn number from the enclosing causal trace context
          sequence     — sequence number within the trace for this event

        Returns:
          The event_id assigned by ImmutableEventLog
        """
        payload = {
            "actor_id": violation.actor_id,
            "action": violation.action,
            "conflicting_role": violation.conflicting_role.value,
            "attempted_at": violation.attempted_at,
            "blocked": violation.blocked,
            "source": "runtime.sod",
        }
        return self._emit(
            payload=payload,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )
