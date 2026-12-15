"""
RtkCrossFrameworkViolationWriter — append-only RTK cross-framework violation event writer
(WQ-UNI-074).

Responsibilities:
  - Accept a RtkCrossFrameworkViolationRecord and write it as a
    ``rtk_cross_framework_violation`` event to the ImmutableEventLog.
  - Carry no enforcement logic; this module is purely a persistence adapter.

Design decisions:
- ImmutableEventLog is constructor-injected.  The writer holds no log path and
  creates no log file itself.  This preserves testability and allows the same
  log instance to receive events from multiple subsystems.
- The event_type constant RTK_CROSS_FRAMEWORK_VIOLATION is imported from
  runtime.diagnostics.causal_trace (registered by WQ-UNI-074).  The string is
  never hardcoded here so that the single registration remains authoritative.
- trace_id, turn_number, and sequence are required by ImmutableEventLog's
  append_event() API.  Callers must supply a causal trace context; the writer
  does not fabricate trace identity.
- Write failure propagates as an exception — no silent failure paths are
  permitted per the WQ-UNI-074 success criteria.
- The payload mirrors RtkCrossFrameworkViolationRecord fields verbatim plus the
  source module for downstream filtering.

Pattern reference: runtime/compliance/control_violation_writer.py
(ControlViolationWriter, WQ-UNI-073).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.protocols.runtime.compliance.audit_markers import must_emit
from src.protocols.runtime.diagnostics.causal_trace import RTK_CROSS_FRAMEWORK_VIOLATION

if TYPE_CHECKING:
    # Imported for type hints only to avoid circular imports at runtime.
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


@dataclass(frozen=True)
class RtkCrossFrameworkViolationRecord:
    """
    Immutable record of a detected RTK cross-framework violation.

    Fields:
      violation_id    — unique identifier for this violation instance
      source_framework — the governance framework that originated the rule
                         (e.g. "ucl", "iso27001", "soc2")
      target_framework — the governance framework whose boundary was crossed
                         (e.g. "gdpr", "hipaa")
      rule_id         — identifier of the rule that triggered detection
      actor_id        — unique identifier of the actor who triggered the
                        violation
      violation_type  — short label describing the category of violation
                        (e.g. "cross_boundary_write", "unauthorised_read")
      detected_at     — ISO 8601 UTC timestamp of detection
      blocked         — True if the action was denied; False if the violation
                        was recorded for audit only (observation mode)
      region          — jurisdiction region binding (WQ-UNI-204); required for
                        ImmutableEventLog append. Must be non-empty.
      jurisdiction    — specific jurisdiction code binding (WQ-UNI-204);
                        required for ImmutableEventLog append. Must be non-empty.
    """

    violation_id: str
    source_framework: str
    target_framework: str
    rule_id: str
    actor_id: str
    violation_type: str
    detected_at: str
    blocked: bool
    region: str
    jurisdiction: str


class RtkCrossFrameworkViolationWriter:
    """
    Writes RTK cross-framework violation events to an ImmutableEventLog.

    Constructor args:
      event_log — a fully constructed ImmutableEventLog instance.  The writer
                  holds a reference but does not own the log lifecycle.

    Usage::

        writer = RtkCrossFrameworkViolationWriter(event_log=log)
        event_id = writer.write(
            violation=record,
            trace_id="trace_abc123",
            turn_number=4,
            sequence=1,
        )

    The resulting EventRecord written to the log will have::

        event_type = "rtk_cross_framework_violation"
        payload    = {
            "violation_id":      ...,
            "source_framework":  ...,
            "target_framework":  ...,
            "rule_id":           ...,
            "actor_id":          ...,
            "violation_type":    ...,
            "detected_at":       ...,
            "blocked":           ...,
            "source":            "runtime.state",
        }

    Write failure propagates as an exception (ImmutableLogError or OSError).
    No silent failure paths exist.
    """

    EVENT_TYPE = RTK_CROSS_FRAMEWORK_VIOLATION

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        self._log = event_log

    @must_emit("rtk_cross_framework_violation")
    def write(
        self,
        violation: RtkCrossFrameworkViolationRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """
        Append a rtk_cross_framework_violation event to the ImmutableEventLog.

        Args:
          violation    — the RtkCrossFrameworkViolationRecord produced by the
                         detection layer
          trace_id     — causal trace identifier from the enclosing operation
          turn_number  — turn number from the enclosing causal trace context
          sequence     — sequence number within the trace for this event

        Returns:
          The event_id assigned by ImmutableEventLog.

        Raises:
          ImmutableLogError — if the event_id is a duplicate or write fails.
          OSError           — if the underlying file write fails and no fallback
                              is configured.
        """
        payload = {
            "violation_id": violation.violation_id,
            "source_framework": violation.source_framework,
            "target_framework": violation.target_framework,
            "rule_id": violation.rule_id,
            "actor_id": violation.actor_id,
            "violation_type": violation.violation_type,
            "detected_at": violation.detected_at,
            "blocked": violation.blocked,
            "source": "runtime.state",
        }
        return self._log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=self.EVENT_TYPE,
            payload=payload,
            region=violation.region,
            jurisdiction=violation.jurisdiction,
            ai_system_id="obexgate",
        )
