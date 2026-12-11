"""
WQ-UNI-443 — eIDAS 2.0 Qualified Signatures compliance engine.

Validates qualified electronic signatures against eIDAS 2.0 requirements.
Required fields checked per validation:
  - signature_type (str, must be "qualified")
  - certificate_valid_until (ISO date string, must be after reference_time)
  - signatory_id (str, non-empty)

All failures are collected before returning. Violations are emitted via an
optional ControlViolationWriter for each failure found.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, date
from typing import Optional, List
import uuid

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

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


@dataclass
class ValidationResult:
    """Result of a qualified signature validation."""

    valid: bool
    reasons: List[str] = field(default_factory=list)


class QualifiedSignatureEngine:
    """
    Validates eIDAS 2.0 qualified electronic signatures.

    Args:
        control_writer:  Optional ControlViolationWriter for emitting violations.
        reference_time:  Datetime used as "now" for expiry checks. Defaults to
                         datetime.now(timezone.utc) at call time when None.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        reference_time: Optional[datetime] = None,
    ) -> None:
        self._control_writer = control_writer
        self._reference_time = reference_time
        self._incident_engine = IncidentResponseEngine()

    def _now(self) -> datetime:
        if self._reference_time is not None:
            return self._reference_time
        return datetime.now(timezone.utc)

    def _emit_violation(
        self, signatory_id: str, violation_type: str, sequence: int
    ) -> None:
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return
        record = ControlViolationRecord(
            control_id="EIDAS-443",
            rule_id="eidas-qualified-signature-validation",
            actor_id=signatory_id,
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns eIDAS 2.0 qualified signature "
                "validation implementation; EIDAS-443 fires when signature fields "
                "fail eIDAS 2.0 qualified signature requirements"
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"eidas-443-violation-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=sequence,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def validate_signature(self, signature_data: dict) -> ValidationResult:
        """
        Validate a qualified electronic signature against eIDAS 2.0 requirements.

        Collects all failures before returning rather than short-circuiting on
        the first failure.

        Args:
            signature_data: Dict of signature fields to validate.

        Returns:
            ValidationResult with valid=True if all requirements met, or
            valid=False with all reasons listed.
        """
        reasons: list[str] = []
        # Determine actor for violation records; may not be present yet
        signatory_id = signature_data.get("signatory_id", "") or "unknown"
        seq = 0

        # signature_type must be "qualified"
        if "signature_type" not in signature_data:
            reasons.append("missing required field: signature_type")
            seq += 1
            self._emit_violation(signatory_id, "missing_signature_type", seq)
        elif signature_data["signature_type"] != "qualified":
            reasons.append(
                f"signature_type must be 'qualified', got: {signature_data['signature_type']!r}"
            )
            seq += 1
            self._emit_violation(signatory_id, "invalid_signature_type", seq)

        # certificate_valid_until must be present and after reference_time
        if "certificate_valid_until" not in signature_data:
            reasons.append("missing required field: certificate_valid_until")
            seq += 1
            self._emit_violation(signatory_id, "missing_certificate_valid_until", seq)
        else:
            raw = signature_data["certificate_valid_until"]
            try:
                # Accept ISO date (YYYY-MM-DD) or full ISO datetime
                if "T" in str(raw) or " " in str(raw):
                    cert_dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                    if cert_dt.tzinfo is None:
                        cert_dt = cert_dt.replace(tzinfo=timezone.utc)
                else:
                    parsed_date = date.fromisoformat(str(raw))
                    cert_dt = datetime(
                        parsed_date.year,
                        parsed_date.month,
                        parsed_date.day,
                        tzinfo=timezone.utc,
                    )
                now = self._now()
                if now.tzinfo is None:
                    now = now.replace(tzinfo=timezone.utc)
                if cert_dt <= now:
                    reasons.append(
                        f"certificate expired: certificate_valid_until={raw!r} "
                        f"is not after reference time"
                    )
                    seq += 1
                    self._emit_violation(signatory_id, "certificate_expired", seq)
            except ValueError:
                reasons.append(
                    f"certificate_valid_until is not a valid ISO date: {raw!r}"
                )
                seq += 1
                self._emit_violation(signatory_id, "invalid_certificate_valid_until", seq)

        # signatory_id must be present and non-empty
        if "signatory_id" not in signature_data:
            reasons.append("missing required field: signatory_id")
            seq += 1
            self._emit_violation("unknown", "missing_signatory_id", seq)
        elif not isinstance(signature_data["signatory_id"], str) or not signature_data["signatory_id"].strip():
            reasons.append("signatory_id must be a non-empty string")
            seq += 1
            self._emit_violation(signatory_id, "invalid_signatory_id", seq)

        return ValidationResult(valid=len(reasons) == 0, reasons=reasons)
