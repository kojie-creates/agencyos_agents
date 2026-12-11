"""
Ontario Bill 194 — IPC Breach Notification.

WQ-UNI-2968

Delegates to runtime.compliance.lgpd.breach_notification.
Control ID: BILL194-BREACH-IPC
PENDING_PROCLAMATION: False

Ontario overrides:
  - Regulator: IPC (Information and Privacy Commissioner of Ontario)
  - Notification window: None (no fixed hours); "without unreasonable delay"
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.canada.ontario.bill_194.schema import OntarioApplicabilityContext

PENDING_PROCLAMATION: bool = False

CONTROL_ID = "BILL194-BREACH-IPC"

# Ontario-specific overrides
IPC_REGULATOR = "IPC"
IPC_NOTIFICATION_WINDOW_HOURS: Optional[int] = None
IPC_NOTIFICATION_WINDOW = "without unreasonable delay"


@dataclass(frozen=True)
class ComplianceResult:
    """Result of a Bill 194 IPC breach notification evaluation."""

    compliant: bool
    reason: str = ""


class IPCBreachNotification:
    """
    Bill 194 IPC Breach Notification surface wrapping LGPD breach_notification module.

    Ontario institutions must notify the IPC of privacy breaches without unreasonable delay.
    This differs from LGPD's 72-hour ANPD window — Ontario does not specify a fixed window.

    Args:
        control_writer — optional ControlViolationWriter for emitting violations.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def evaluate(
        self,
        incident_id: str,
        breach_detected: bool,
        ipc_notified: bool,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate whether the IPC has been notified of a detected breach.

        Compliant when breach_detected=False OR (breach_detected=True AND ipc_notified=True).
        Violation when breach_detected=True AND ipc_notified=False.
        """
        if PENDING_PROCLAMATION:
            return ComplianceResult(
                compliant=True,
                reason="pending_proclamation: evaluation deferred — IPC breach notification regulations not yet proclaimed.",
            )

        if not breach_detected:
            return ComplianceResult(compliant=True, reason="")

        if ipc_notified:
            return ComplianceResult(compliant=True, reason="")

        reason = (
            f"BILL194-BREACH-IPC: Breach detected for incident '{incident_id}' but "
            f"IPC not notified. Ontario Bill 194 requires notification to IPC "
            f"{IPC_NOTIFICATION_WINDOW}."
        )
        self._emit_violation(incident_id, reason)
        return ComplianceResult(compliant=False, reason=reason)

    def _emit_violation(self, incident_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=CONTROL_ID,
            rule_id="bill194-breach-ipc-not-notified",
            actor_id=incident_id,
            violation_type="bill194_breach_ipc_notification_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Ontario Bill 194: Institutions must notify the IPC of privacy breaches "
                "without unreasonable delay."
            ),
        )
        trace_id = f"bill194-breach-ipc-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)
