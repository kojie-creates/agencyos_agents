"""
Control Alert Service — WQ-UNI-007.

Hooks into the control evaluation layer. When a control evaluation fails,
this module surfaces the violation as an alert via two paths:

1. ControlViolationWriter → ImmutableEventLog (rtk_control_alert event)
2. NotificationService.notify() → runtime/data/compliance_notifications.json

No silent failure: write errors propagate as exceptions.

Design decisions:
- ControlEvaluator is NOT modified. ControlAlertService wraps the evaluator
  via evaluate_and_alert() — a thin pass-through that calls evaluate() then
  triggers alerting on passed=False.
- ImmutableEventLog and NotificationService are constructor-injected to
  preserve testability.
- No runtime/ state is mutated beyond ImmutableEventLog appends and the
  NotificationService JSON file, both of which are existing append-only surfaces.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from src.protocols.runtime.compliance.audit_markers import must_emit
from src.protocols.runtime.compliance.notification import NotificationService
from src.protocols.runtime.controls.evaluator import ControlEvaluator
from src.protocols.runtime.controls.schema import ControlResult
from src.protocols.runtime.diagnostics.causal_trace import RTK_CONTROL_ALERT

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


@dataclass(frozen=True)
class AlertRecord:
    """
    Immutable alert record produced when a control violation is detected.

    Fields:
        control_id:       Identifier of the UCL control that was violated.
        violation_reason: The reason the ControlResult failed.
        detected_at:      ISO 8601 UTC timestamp of detection.
        source:           Always "runtime.compliance".
    """
    control_id: str
    violation_reason: str
    detected_at: str
    source: str = "runtime.compliance"


class ControlAlertWriter:
    """
    Writes rtk_control_alert events to an ImmutableEventLog.

    Usage::

        writer = ControlAlertWriter(event_log=log)
        event_id = writer.write(
            alert=alert_record,
            trace_id="trace_abc123",
            turn_number=4,
            sequence=1,
        )
    """

    REQUIRED_EVENT_TYPE = RTK_CONTROL_ALERT

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        self._event_log = event_log

    @must_emit(RTK_CONTROL_ALERT)
    def write(
        self,
        alert: AlertRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """
        Append an rtk_control_alert event to the ImmutableEventLog.

        Args:
            alert:        The AlertRecord produced by ControlAlertService.
            trace_id:     Causal trace identifier from the enclosing operation.
            turn_number:  Turn number from the enclosing causal trace context.
            sequence:     Sequence number within the trace for this event.

        Returns:
            The event_id assigned by ImmutableEventLog.

        Raises:
            ImmutableLogError: If write fails.
            OSError: If underlying file write fails.
        """
        payload = {
            "control_id": alert.control_id,
            "violation_reason": alert.violation_reason,
            "detected_at": alert.detected_at,
            "source": alert.source,
        }
        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=self.REQUIRED_EVENT_TYPE,
            payload=payload,
            ai_system_id="obexgate",
        )


class ControlAlertService:
    """
    Evaluates controls and surfaces violations as alerts.

    Wraps a ControlEvaluator. On every evaluate_and_alert() call:

      1. Calls evaluator.evaluate(control_id, context).
      2. If result.passed is False:
         a. Writes an rtk_control_alert event via ControlAlertWriter.
         b. Calls NotificationService.notify() with the control_id as impacted rule.
      3. Returns the original ControlResult unchanged.

    No silent failure: any write error propagates as an exception.
    """

    def __init__(
        self,
        evaluator: ControlEvaluator,
        alert_writer: ControlAlertWriter,
        notification_service: NotificationService,
    ) -> None:
        self._evaluator = evaluator
        self._alert_writer = alert_writer
        self._notification_service = notification_service

    def evaluate_and_alert(
        self,
        control_id: str,
        context: dict,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> ControlResult:
        """
        Evaluate a control and alert if it fails.

        Args:
            control_id:   The control to evaluate.
            context:      Context dict passed to the evaluator.
            trace_id:     Causal trace identifier.
            turn_number:  Turn number from trace context.
            sequence:     Sequence number within trace.

        Returns:
            The ControlResult from the evaluator (unchanged).

        Raises:
            Any exception from alert_writer.write() or notification_service.notify().
        """
        result = self._evaluator.evaluate(control_id, context)

        if not result.passed:
            detected_at = datetime.now(timezone.utc).isoformat()
            alert = AlertRecord(
                control_id=control_id,
                violation_reason=result.reason or "control evaluation failed",
                detected_at=detected_at,
            )
            # Write to ImmutableEventLog — failure propagates (no silent failure)
            self._alert_writer.write(
                alert=alert,
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
            )
            # Notify via NotificationService — failure propagates
            from src.protocols.runtime.compliance.impact_detector import ImpactedRule
            impacted = [
                ImpactedRule(
                    rule_id=control_id,
                    framework_id="ucl",
                    reason=f"Control {control_id} violated: {result.reason}",
                )
            ]
            self._notification_service.notify(
                framework_id="ucl",
                version=detected_at[:10],  # Use date as version proxy
                impacted_rules=impacted,
            )

        return result
