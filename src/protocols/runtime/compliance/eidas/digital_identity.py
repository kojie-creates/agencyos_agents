"""
WQ-UNI-442 — eIDAS 2.0 Digital Identity Framework compliance engine.

Evaluates digital wallet compliance against eIDAS 2.0 identity requirements.
Required attributes checked per evaluation:
  - identity_verified (bool, must be True)
  - trust_service_provider (str, non-empty)
  - assurance_level (str, one of "low", "substantial", "high")

Violations are emitted via an optional ControlViolationWriter.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import uuid

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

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

_VALID_ASSURANCE_LEVELS = {"low", "substantial", "high"}


@dataclass
class ComplianceResult:
    """Result of a digital identity wallet compliance evaluation."""

    compliant: bool
    reason: str = ""


class DigitalIdentityEngine:
    """
    Evaluates eIDAS 2.0 digital wallet compliance.

    Args:
        control_writer: Optional ControlViolationWriter for emitting violations.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def _emit_violation(self, wallet_id: str, violation_type: str) -> None:
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return
        record = ControlViolationRecord(
            control_id="EIDAS-442",
            rule_id="eidas-digital-identity-compliance",
            actor_id=wallet_id,
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns eIDAS 2.0 digital identity "
                "compliance implementation; EIDAS-442 fires when wallet attributes "
                "fail eIDAS 2.0 identity requirements"
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"eidas-442-violation-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate_wallet_compliance(
        self, wallet_id: str, attributes: dict
    ) -> ComplianceResult:
        """
        Evaluate a digital wallet against eIDAS 2.0 identity requirements.

        Args:
            wallet_id:   Opaque identifier of the wallet under evaluation.
            attributes:  Dict of wallet attributes to validate.

        Returns:
            ComplianceResult with compliant=True if all requirements are met,
            or compliant=False with a reason describing the first failure.
        """
        # identity_verified must be present and True
        if "identity_verified" not in attributes:
            reason = "missing required attribute: identity_verified"
            self._emit_violation(wallet_id, "missing_identity_verified")
            return ComplianceResult(compliant=False, reason=reason)
        if attributes["identity_verified"] is not True:
            reason = "identity_verified must be True"
            self._emit_violation(wallet_id, "identity_not_verified")
            return ComplianceResult(compliant=False, reason=reason)

        # trust_service_provider must be present and non-empty string
        if "trust_service_provider" not in attributes:
            reason = "missing required attribute: trust_service_provider"
            self._emit_violation(wallet_id, "missing_trust_service_provider")
            return ComplianceResult(compliant=False, reason=reason)
        tsp = attributes["trust_service_provider"]
        if not isinstance(tsp, str) or not tsp.strip():
            reason = "trust_service_provider must be a non-empty string"
            self._emit_violation(wallet_id, "invalid_trust_service_provider")
            return ComplianceResult(compliant=False, reason=reason)

        # assurance_level must be present and one of the valid values
        if "assurance_level" not in attributes:
            reason = "missing required attribute: assurance_level"
            self._emit_violation(wallet_id, "missing_assurance_level")
            return ComplianceResult(compliant=False, reason=reason)
        al = attributes["assurance_level"]
        if al not in _VALID_ASSURANCE_LEVELS:
            reason = (
                f"assurance_level must be one of {sorted(_VALID_ASSURANCE_LEVELS)}, "
                f"got: {al!r}"
            )
            self._emit_violation(wallet_id, "invalid_assurance_level")
            return ComplianceResult(compliant=False, reason=reason)

        return ComplianceResult(compliant=True)
