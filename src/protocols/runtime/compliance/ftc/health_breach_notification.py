"""
WQ-UNI-445 — FTC Health Breach Notification Rule.

Implements an evaluation engine for compliance with the FTC Health Breach
Notification Rule (16 C.F.R. Part 318). Vendors of personal health records
and related entities must notify the FTC (and affected individuals) following
a breach of unsecured PHR identifiable health information.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. Breaches affecting 500+ individuals that are unnotified are violations.
  4. Notified breaches without a notification_date are violations.
  5. Breaches below 500 individuals that are unnotified are compliant
     (below the FTC threshold for mandatory FTC notification).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

_FTC_NOTIFICATION_THRESHOLD = 500


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""

    compliant: bool
    reason: str = ""


class HealthBreachNotificationEngine:
    """
    Evaluates health data breaches against FTC Health Breach Notification Rule
    requirements (16 C.F.R. Part 318).

    Args:
        control_writer: Optional ControlViolationWriter for emitting
                        violation events to the ImmutableEventLog.
    """

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(self, breach_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id="FTC-HBNR",
            rule_id="ftc-health-breach-notification",
            actor_id=breach_id,
            violation_type="breach_notification_failure",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns FTC Health Breach "
                "Notification Rule compliance gate implementation; FTC-HBNR fires "
                "when a breach fails notification requirements under 16 C.F.R. Part 318"
            ),
        )
        trace_id = f"ftc-hbnr-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate_breach(
        self,
        breach_id: str,
        affected_count: int,
        notified: bool,
        notification_date: Optional[str] = None,
    ) -> ComplianceResult:
        """
        Evaluate a health data breach for FTC notification compliance.

        Args:
            breach_id:         Unique identifier for the breach event.
            affected_count:    Number of individuals whose data was affected.
            notified:          True if the FTC has been notified of the breach.
            notification_date: ISO8601 date/timestamp of FTC notification.
                               Required when notified=True.

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions:
            - affected_count >= 500 and notified is False.
            - notified is True and notification_date is None.

        Compliant conditions:
            - affected_count < 500 and notified is False (below threshold).
            - notified is True and notification_date is provided.
        """
        if affected_count >= _FTC_NOTIFICATION_THRESHOLD and not notified:
            result = ComplianceResult(
                compliant=False,
                reason="breach affecting 500+ not notified to FTC",
            )
            self._emit_violation(breach_id, result.reason)
            return result

        if notified and notification_date is None:
            result = ComplianceResult(
                compliant=False,
                reason="notification_date required when notified=True",
            )
            self._emit_violation(breach_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
