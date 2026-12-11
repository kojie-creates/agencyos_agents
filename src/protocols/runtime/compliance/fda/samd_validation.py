"""
WQ-UNI-447 — FDA SaMD Validation Framework.

Implements lifecycle stage evidence validation for Software as a Medical Device
(SaMD) per FDA guidance on software validation and the 21 CFR Part 820 Quality
System Regulation. Each lifecycle stage requires a defined set of evidence
artefacts before progression.

Lifecycle stages and required evidence:
  design        — design_specification, risk_analysis
  verification  — test_protocol, test_results, traceability_matrix
  validation    — clinical_evaluation, usability_study, validation_report
  release       — 510k_clearance_or_de_novo, labeling_review, post_market_plan
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
import uuid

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

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


# ---------------------------------------------------------------------------
# Lifecycle stage registry
# ---------------------------------------------------------------------------

LIFECYCLE_STAGES: dict[str, list[str]] = {
    "design": [
        "design_specification",
        "risk_analysis",
    ],
    "verification": [
        "test_protocol",
        "test_results",
        "traceability_matrix",
    ],
    "validation": [
        "clinical_evaluation",
        "usability_study",
        "validation_report",
    ],
    "release": [
        "510k_clearance_or_de_novo",
        "labeling_review",
        "post_market_plan",
    ],
}


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    """
    Result of a SaMD lifecycle stage validation.

    Fields:
        valid:   True if all required evidence is present for the stage.
        reasons: List of human-readable explanations for each missing evidence
                 item. Empty when valid is True.
    """

    valid: bool
    reasons: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class SaMDValidationEngine:
    """
    Validates SaMD lifecycle stage evidence completeness per FDA guidance.

    For each lifecycle stage, the engine checks that all required evidence
    keys are present in the supplied evidence dict. Missing items are
    collected into ValidationResult.reasons and, when a ControlViolationWriter
    is available, each missing item emits a separate violation event.

    Args:
        control_writer: Optional ControlViolationWriter for emitting per-item
                        violation events. When None, missing items are reported
                        in ValidationResult but not written to any event log.
    """

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def validate_lifecycle_stage(
        self,
        device_id: str,
        stage: str,
        evidence: dict,
    ) -> ValidationResult:
        """
        Validate that all required evidence is present for the given stage.

        Args:
            device_id: Unique identifier for the SaMD device being validated.
            stage:     Lifecycle stage name. Must be one of: design,
                       verification, validation, release.
            evidence:  Mapping of evidence key to evidence value/artefact.
                       A key is considered present when it exists in the dict.

        Returns:
            ValidationResult. valid=True only when every required evidence key
            is present. reasons lists each missing item.
        """
        if stage not in LIFECYCLE_STAGES:
            return ValidationResult(
                valid=False,
                reasons=[f"unknown lifecycle stage: {stage}"],
            )

        required = LIFECYCLE_STAGES[stage]
        missing = [key for key in required if key not in evidence]

        if not missing:
            return ValidationResult(valid=True, reasons=[])

        reasons: list[str] = []
        for key in missing:
            reason = f"missing required evidence for stage '{stage}': {key}"
            reasons.append(reason)
            self._emit_violation(device_id=device_id, stage=stage, missing_key=key)

        return ValidationResult(valid=False, reasons=reasons)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_violation(self, device_id: str, stage: str, missing_key: str) -> None:
        """Emit a ControlViolationRecord for each missing evidence item."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        detected_at = datetime.now(timezone.utc).isoformat()
        record = ControlViolationRecord(
            control_id="FDA-SaMD",
            rule_id=f"samd-lifecycle-evidence-{stage}",
            actor_id=device_id,
            violation_type="missing_lifecycle_evidence",
            detected_at=detected_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SaMD validation framework "
                f"implementation; FDA-SaMD fires when required evidence '{missing_key}' "
                f"is absent from the '{stage}' lifecycle stage evidence package."
            ),
        )
        trace_id = f"samd-validation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)
