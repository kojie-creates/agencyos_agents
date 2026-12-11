"""
WQ-UNI-449 — GDPR Art 32 Data Encryption At-Rest / In-Transit Enforcement Engine.

Art 32(1)(a) explicitly names pseudonymisation and encryption of personal data
as appropriate technical measures. This engine evaluates whether a system
satisfies encryption requirements for data at rest and in transit.

Delegates to runtime.compliance.crypto_compliance_binding for cryptographic
posture assessment where that module's API is available. This engine owns
the GDPR-specific gate logic — it does not duplicate crypto detection.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All outputs deterministic and reproducible under identical conditions.
  3. Empty system_id is always a violation.
  4. Encryption at rest absent — violation.
  5. Encryption in transit absent — violation.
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


class DataEncryptionEngine:
    """
    Evaluates encryption at-rest and in-transit requirements under GDPR Art 32(1)(a).

    Art 32(1)(a) names encryption of personal data as an appropriate measure.
    This engine gates on the presence and documentation of both at-rest and
    in-transit encryption controls.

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
            rule_id="gdpr-art32-encryption",
            actor_id=system_id,
            violation_type="encryption_control_absent",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "GDPR Art 32(1)(a): encryption of personal data is an explicitly "
                "named appropriate technical measure for security of processing."
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"gdpr-art32-enc-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def evaluate(
        self,
        system_id: str,
        encryption_at_rest: bool,
        encryption_in_transit: bool,
    ) -> ComplianceResult:
        """
        Evaluate encryption controls for a personal data processing system.

        Args:
            system_id:             Unique identifier for the processing system.
            encryption_at_rest:    True if personal data stored at rest is
                                   encrypted (e.g. AES-256).
            encryption_in_transit: True if personal data in transit is
                                   encrypted (e.g. TLS 1.2+).

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions:
            - Empty or blank system_id.
            - encryption_at_rest is False.
            - encryption_in_transit is False.
        """
        if not system_id or not system_id.strip():
            result = ComplianceResult(
                compliant=False,
                reason="system_id must not be empty",
            )
            self._emit_violation("unknown", result.reason)
            return result

        if not encryption_at_rest:
            result = ComplianceResult(
                compliant=False,
                reason="encryption at rest is not enabled",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if not encryption_in_transit:
            result = ComplianceResult(
                compliant=False,
                reason="encryption in transit is not enabled",
            )
            self._emit_violation(system_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
