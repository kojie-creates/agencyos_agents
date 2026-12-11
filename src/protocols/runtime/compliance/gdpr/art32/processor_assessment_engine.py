"""
WQ-UNI-449 — GDPR Art 32 Processor Assessment Engine.

Art 32(1) obligations apply equally to processors. Art 28 requires controllers
to use only processors that provide sufficient guarantees to implement
appropriate technical and organisational measures. Art 32(4) requires the
controller and processor to take steps to ensure that any natural person acting
under their authority who has access to personal data does not process it
without instruction.

This engine evaluates whether a processor has documented sufficient security
guarantees and instruction-bound access controls to satisfy Art 32 obligations.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All outputs deterministic and reproducible under identical conditions.
  3. Empty processor_id is always a violation.
  4. Absent security guarantees documentation is a violation.
  5. Absent instruction-bound access controls is a violation.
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


class ProcessorAssessmentEngine:
    """
    Evaluates processor security guarantees under GDPR Art 32 / Art 28.

    Processors must provide sufficient guarantees to implement appropriate
    technical and organisational measures (Art 28(1)). Access to personal
    data by persons under the processor's authority must be instruction-bound
    (Art 32(4)).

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

    def _emit_violation(self, processor_id: str, reason: str) -> None:
        if not self._control_writer or not _WRITER_AVAILABLE:
            return
        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="gdpr-art32-processor-assessment",
            actor_id=processor_id,
            violation_type="processor_security_guarantee_insufficient",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "GDPR Art 32(1)/Art 28(1): processors must provide sufficient "
                "guarantees for appropriate technical and organisational security "
                "measures; Art 32(4): access must be instruction-bound."
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"gdpr-art32-proc-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def evaluate(
        self,
        processor_id: str,
        security_guarantees_documented: bool,
        instruction_bound_access: bool,
    ) -> ComplianceResult:
        """
        Evaluate a processor's security posture for GDPR Art 32 compliance.

        Args:
            processor_id:                   Unique identifier for the processor.
            security_guarantees_documented: True if the processor has provided
                                            documented sufficient guarantees
                                            (e.g. certifications, contracts,
                                            audit reports) per Art 28(1).
            instruction_bound_access:       True if all persons acting under
                                            the processor's authority with
                                            access to personal data are
                                            contractually bound to process
                                            only on documented instruction
                                            per Art 32(4).

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions:
            - Empty or blank processor_id.
            - security_guarantees_documented is False.
            - instruction_bound_access is False.
        """
        if not processor_id or not processor_id.strip():
            result = ComplianceResult(
                compliant=False,
                reason="processor_id must not be empty",
            )
            self._emit_violation("unknown", result.reason)
            return result

        if not security_guarantees_documented:
            result = ComplianceResult(
                compliant=False,
                reason="processor has not documented sufficient security guarantees",
            )
            self._emit_violation(processor_id, result.reason)
            return result

        if not instruction_bound_access:
            result = ComplianceResult(
                compliant=False,
                reason="processor access to personal data is not instruction-bound",
            )
            self._emit_violation(processor_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
