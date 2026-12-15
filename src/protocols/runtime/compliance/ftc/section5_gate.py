"""
WQ-UNI-444 — FTC Section 5 Enforcement Gate.

Implements an evaluation gate for unfair or deceptive acts or practices
under FTC Act Section 5 (15 U.S.C. § 45). Evaluates described practices
against consumer harm risk level and mitigation status.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. Empty description is always a violation regardless of risk level.
  4. High consumer harm risk with no documented mitigation is a violation.
  5. Medium or low risk with non-empty description is compliant.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""

    compliant: bool
    reason: str = ""


class FTCSection5Gate:
    """
    Evaluates business practices against FTC Act Section 5 criteria.

    Section 5 prohibits unfair or deceptive acts or practices in commerce.
    High consumer harm risk without documented mitigation constitutes a
    potential Section 5 violation.

    Args:
        control_writer: Optional ControlViolationWriter for emitting
                        violation events to the ImmutableEventLog.
    """

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(self, practice_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id="FTC-SECT5",
            rule_id="ftc-section5-consumer-harm",
            actor_id=practice_id,
            violation_type="unfair_or_deceptive_practice",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns FTC Section 5 compliance "
                "gate implementation; FTC-SECT5 fires when a practice presents "
                "unmitigated high consumer harm risk under 15 U.S.C. § 45"
            ),
        )
        trace_id = f"ftc-section5-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate_practice(
        self,
        practice_id: str,
        description: str,
        consumer_harm_risk: str,
        mitigation_documented: bool = False,
    ) -> ComplianceResult:
        """
        Evaluate a described business practice for FTC Section 5 compliance.

        Args:
            practice_id:           Unique identifier for the practice being evaluated.
            description:           Plain-text description of the practice.
            consumer_harm_risk:    Risk level — one of "low", "medium", "high".
            mitigation_documented: True if mitigation controls are documented
                                   for a high-risk practice. Default False.

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions:
            - Empty description, regardless of risk level.
            - consumer_harm_risk == "high" and mitigation_documented is False.
        """
        if not description or not description.strip():
            result = ComplianceResult(
                compliant=False,
                reason="description must not be empty",
            )
            self._emit_violation(practice_id, result.reason)
            return result

        if consumer_harm_risk == "high" and not mitigation_documented:
            result = ComplianceResult(
                compliant=False,
                reason="high consumer harm risk with no mitigation_documented",
            )
            self._emit_violation(practice_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
