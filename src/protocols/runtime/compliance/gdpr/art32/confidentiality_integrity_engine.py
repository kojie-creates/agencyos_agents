"""
WQ-UNI-449 — GDPR Art 32 Confidentiality and Integrity Enforcement Engine.

Art 32(1) requires controllers and processors to implement appropriate technical
and organisational measures to ensure a level of security appropriate to the
risk, including the ability to ensure the ongoing confidentiality and integrity
of processing systems and services.

This engine evaluates whether a described system meets minimum confidentiality
and integrity obligations under GDPR Art 32(1).

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All outputs deterministic and reproducible under identical conditions.
  3. Missing or empty system_id is always a violation.
  4. Absence of confidentiality controls is a violation.
  5. Absence of integrity controls is a violation.
  6. Control ID for violations: GDPR-ART32-SECURITY.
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
    _WRITER_AVAILABLE = True
except ImportError:  # pragma: no cover
    _WRITER_AVAILABLE = False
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


class ConfidentialityIntegrityEngine:
    """
    Evaluates confidentiality and integrity controls under GDPR Art 32(1).

    Art 32(1) requires appropriate measures ensuring ongoing confidentiality
    and integrity of processing systems and services.

    Args:
        control_writer: Optional ControlViolationWriter for emitting
                        violation events to the ImmutableEventLog.
    """

    CONTROL_ID = "GDPR-ART32-SECURITY"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(self, system_id: str, reason: str) -> None:
        if not self._control_writer or not _WRITER_AVAILABLE:
            return
        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="gdpr-art32-confidentiality-integrity",
            actor_id=system_id,
            violation_type="confidentiality_or_integrity_control_absent",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "GDPR Art 32(1): controller/processor must implement measures "
                "ensuring ongoing confidentiality and integrity of processing systems."
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"gdpr-art32-ci-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def evaluate(
        self,
        system_id: str,
        confidentiality_controls_documented: bool,
        integrity_controls_documented: bool,
    ) -> ComplianceResult:
        """
        Evaluate confidentiality and integrity controls for a processing system.

        Args:
            system_id:                          Unique identifier for the system.
            confidentiality_controls_documented: True if access controls,
                                                 encryption, and need-to-know
                                                 policies are documented.
            integrity_controls_documented:       True if checksums, audit logs,
                                                 and change-control measures
                                                 are documented.

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions:
            - Empty or blank system_id.
            - confidentiality_controls_documented is False.
            - integrity_controls_documented is False.
        """
        if not system_id or not system_id.strip():
            result = ComplianceResult(
                compliant=False,
                reason="system_id must not be empty",
            )
            self._emit_violation("unknown", result.reason)
            return result

        if not confidentiality_controls_documented:
            result = ComplianceResult(
                compliant=False,
                reason="confidentiality controls are not documented",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if not integrity_controls_documented:
            result = ComplianceResult(
                compliant=False,
                reason="integrity controls are not documented",
            )
            self._emit_violation(system_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
