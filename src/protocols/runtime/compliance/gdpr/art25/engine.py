"""
GDPR Art 25 Design Engine — WQ-UNI-368.

Orchestrates the three design checkpoints (Cp1/Cp2/Cp3) and produces:
  - Art25CheckpointAttestation per checkpoint
  - Art25DesignAttestation when all three checkpoints have passed

Design-time enforcement gate — not runtime.

Usage::

    engine = Art25DesignEngine(attestation_store_path="/path/to/store")
    result = engine.run_checkpoint("act_001", submission)
    design_att = engine.get_design_attestation("act_001")

Regulatory basis: GDPR Art 25; GDPR Recital 78.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

# WQ-UNI-425: Import control violation writer
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
except ImportError:
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.gdpr.art25.schema import (
    Art25CheckpointAttestation,
    Art25DesignAttestation,
    CheckpointOutcome,
    CheckpointSubmission,
    PrivacyByDesignCheckpoints,
    PrivacyByDesignSchema,
    TechnicalMeasure,
    OrganisationalMeasure,
    DefaultSettingsGuarantee,
)
from src.protocols.runtime.compliance.gdpr.art25.checkpoints import (
    Cp1Input,
    Cp2Input,
    Cp3Input,
    Cp1Validator,
    Cp2Validator,
    Cp3Validator,
    CheckpointValidationResult,
)
from src.protocols.runtime.compliance.gdpr.art25.default_settings import (
    DefaultSettingsVerifier,
    PrivacyByDesignSchedule,
)


_logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Assessment result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art25AssessmentResult:
    """
    Outcome of a single checkpoint assessment run.

    Fields:
        attestation:         Art25CheckpointAttestation produced.
        validation_details:  CheckpointValidationResult dict.
    """
    attestation: Art25CheckpointAttestation
    validation_details: dict


# ---------------------------------------------------------------------------
# Art25DesignEngine
# ---------------------------------------------------------------------------

class Art25DesignEngine:
    """
    GDPR Art 25 Privacy by Design enforcement engine.

    Orchestrates the three design checkpoints and produces attestations.
    This is a design-time gate — it does not enforce at runtime.

    Thread-safe: all internal state is instance-local.

    Parameters
    ----------
    attestation_store_path:
        Path to attestation store directory. If provided, attestations
        are written as JSON files.
    persist:
        If True (default), persist attestations to store_path.
    window_days:
        Number of days the attestation validity window spans. Defaults to 365.
    """

    def __init__(
        self,
        attestation_store_path: Optional[str] = None,
        persist: bool = True,
        window_days: int = 365,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._attestation_store_path = attestation_store_path
        self._persist = persist
        self._window_days = window_days
        self._validators = {
            "Cp1": Cp1Validator(),
            "Cp2": Cp2Validator(),
            "Cp3": Cp3Validator(),
        }
        # In-memory checkpoint attestation store per processing activity
        self._checkpoint_attestations: Dict[str, Dict[str, Art25CheckpointAttestation]] = {}
        # WQ-UNI-425: Control violation writer
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        processing_activity_id: str,
        checkpoint: str,
        outcome: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art 25 checkpoint failures."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-035",
            rule_id=f"art25-{checkpoint.lower()}-checkpoint",
            actor_id=processing_activity_id,
            violation_type="gdpr_art25_privacy_by_design_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 25 engine emission",
        )
        trace_id = f"art25-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def run_checkpoint(
        self,
        processing_activity_id: str,
        submission: CheckpointSubmission,
    ) -> Art25AssessmentResult:
        """
        Run a single design checkpoint assessment.

        Parameters
        ----------
        processing_activity_id:
            Processing activity identifier.
        submission:
            CheckpointSubmission with evidence for this checkpoint.

        Returns
        -------
        Art25AssessmentResult
            Contains the Art25CheckpointAttestation and validation details.
        """
        checkpoint = submission.checkpoint
        validator = self._validators.get(checkpoint)
        if validator is None:
            raise ValueError(f"Unknown checkpoint '{checkpoint}' — must be Cp1, Cp2, or Cp3")

        # Convert submission to checkpoint-specific input
        if checkpoint == "Cp1":
            input_data = self._to_cp1_input(submission)
            validation_result = validator.validate(input_data)
        elif checkpoint == "Cp2":
            input_data = self._to_cp2_input(submission)
            validation_result = validator.validate(input_data)
        elif checkpoint == "Cp3":
            input_data = self._to_cp3_input(submission)
            validation_result = validator.validate(input_data)
        else:
            raise ValueError(f"Unknown checkpoint '{checkpoint}'")

        # Build attestation
        now = datetime.now(timezone.utc)
        window_end = now + timedelta(days=self._window_days)

        outcome_map = {"passed": CheckpointOutcome.PASSED, "failed": CheckpointOutcome.FAILED, "conditional": CheckpointOutcome.CONDITIONAL}
        outcome = outcome_map.get(validation_result.outcome, CheckpointOutcome.FAILED)

        # Emit violation when checkpoint failed
        detected_at = datetime.now(timezone.utc).isoformat()
        if validation_result.outcome == "failed":
            self._emit_violation(
                processing_activity_id=processing_activity_id,
                checkpoint=checkpoint,
                outcome=validation_result.outcome,
                detected_at=detected_at,
            )

        attestation = Art25CheckpointAttestation(
            attestation_id=str(uuid.uuid4()),
            processing_activity_id=processing_activity_id,
            checkpoint=checkpoint,
            outcome=outcome,
            art5_principles_integrated=validation_result.art5_principles_integrated,
            art35_dpia_precondition_met=validation_result.art35_dpia_precondition_met,
            default_settings_verified=validation_result.default_settings_verified,
            default_settings_schedule_ref=None,
            technical_measures_verified=validation_result.technical_measures_verified,
            organisational_measures_verified=validation_result.organisational_measures_verified,
            conditions_or_remediations=validation_result.conditions_or_remediations,
            assessed_at=validation_result.assessed_at,
            window_end=window_end.isoformat(),
        )

        # Store in memory
        if processing_activity_id not in self._checkpoint_attestations:
            self._checkpoint_attestations[processing_activity_id] = {}
        self._checkpoint_attestations[processing_activity_id][checkpoint] = attestation

        # Persist if configured
        if self._persist and self._attestation_store_path is not None:
            self._persist_attestation(attestation)

        return Art25AssessmentResult(
            attestation=attestation,
            validation_details=validation_result.to_dict(),
        )

    def get_checkpoints_completed(self, processing_activity_id: str) -> List[str]:
        """Return list of checkpoint names that have been completed."""
        stored = self._checkpoint_attestations.get(processing_activity_id, {})
        return list(stored.keys())

    def get_checkpoint_attestation(
        self,
        processing_activity_id: str,
        checkpoint: str,
    ) -> Optional[Art25CheckpointAttestation]:
        """Get checkpoint attestation from in-memory store."""
        return self._checkpoint_attestations.get(processing_activity_id, {}).get(checkpoint)

    def get_design_attestation(
        self,
        processing_activity_id: str,
    ) -> Optional[Art25DesignAttestation]:
        """
        Get full design attestation if all three checkpoints have passed.

        Returns None if not all checkpoints have been completed and passed.
        """
        stored = self._checkpoint_attestations.get(processing_activity_id, {})

        cp1 = stored.get("Cp1")
        cp2 = stored.get("Cp2")
        cp3 = stored.get("Cp3")

        if cp1 is None or cp2 is None or cp3 is None:
            return None

        if not (cp1.outcome == CheckpointOutcome.PASSED
                and cp2.outcome == CheckpointOutcome.PASSED
                and cp3.outcome == CheckpointOutcome.PASSED):
            return None

        now = datetime.now(timezone.utc)
        window_end = now + timedelta(days=self._window_days)

        return Art25DesignAttestation(
            attestation_id=str(uuid.uuid4()),
            processing_activity_id=processing_activity_id,
            checkpoint_attestations=(cp1, cp2, cp3),
            all_checkpoints_passed=True,
            art35_dpia_precondition_met=cp2.art35_dpia_precondition_met,
            art5_principles_schema_verified=True,
            assessed_at=now.isoformat(),
            window_end=window_end.isoformat(),
        )

    def _to_cp1_input(self, submission: CheckpointSubmission) -> Cp1Input:
        """Convert CheckpointSubmission to Cp1Input."""
        return Cp1Input(
            processing_activity_id=submission.processing_activity_id,
            data_flow_diagram_ref=submission.data_flow_diagram_ref,
            initial_purpose=submission.initial_purpose,
            data_categories=submission.data_categories,
            retention_period=submission.retention_period,
            privacy_risk_pre_assessment=submission.privacy_risk_pre_assessment,
            art5_legitimacy_basis_verified=submission.art5_legitimacy_basis_verified,
            art5_attestation_ref=submission.art5_attestation_ref,
            submitted_at=submission.submitted_at,
        )

    def _to_cp2_input(self, submission: CheckpointSubmission) -> Cp2Input:
        """Convert CheckpointSubmission to Cp2Input."""
        return Cp2Input(
            processing_activity_id=submission.processing_activity_id,
            technical_measures=submission.technical_measures,
            organisational_measures=submission.organisational_measures,
            default_settings_guarantees=submission.default_settings_guarantees,
            art35_dpia_attestation_ref=submission.art35_dpia_attestation_ref,
            art5_legitimacy_basis_verified=submission.art5_legitimacy_basis_verified,
            art5_attestation_ref=submission.art5_attestation_ref,
            submitted_at=submission.submitted_at,
        )

    def _to_cp3_input(self, submission: CheckpointSubmission) -> Cp3Input:
        """Convert CheckpointSubmission to Cp3Input."""
        return Cp3Input(
            processing_activity_id=submission.processing_activity_id,
            cp2_attestation_ref=submission.cp2_attestation_ref,
            deployment_environment=submission.deployment_environment,
            final_verification=submission.final_verification,
            submitted_at=submission.submitted_at,
        )

    def _persist_attestation(self, attestation: Art25CheckpointAttestation) -> None:
        """
        Persist an Art25CheckpointAttestation to the configured store path.

        Filename pattern:
          attestation_art25_cp2_unblocked_{processing_activity_id}_{date}.json

        This follows the pattern used by ConditionEvaluator for ATTESTATION_EXISTS.
        """
        if self._attestation_store_path is None:
            return

        window_dt = None
        try:
            window_dt = datetime.fromisoformat(attestation.window_end)
        except Exception:
            pass

        date_suffix = window_dt.strftime("%Y%m%d") if window_dt else "unknown"

        filename = (
            f"attestation_art25_{attestation.checkpoint.lower()}_unblocked_"
            f"{attestation.processing_activity_id}_{date_suffix}.json"
        )
        filepath = os.path.join(self._attestation_store_path, filename)

        try:
            os.makedirs(self._attestation_store_path, exist_ok=True)
            with open(filepath, "w", encoding="utf-8") as fh:
                json.dump(attestation.to_dict(), fh, indent=2, default=str)
        except OSError as e:
            _logger.warning(
                "Failed to persist Art25CheckpointAttestation to %s: %s",
                filepath, e,
            )

    @property
    def instrument_id(self) -> str:
        """EVF instrument identifier."""
        return "gdpr-art25-v1"

    @property
    def instrument_version(self) -> str:
        """EVF instrument version."""
        return "1.0"


# ---------------------------------------------------------------------------
# GDPRArt25Engine — Privacy by Design dedicated compliance engine
# ---------------------------------------------------------------------------

@dataclass
class ComplianceResult:
    """Result of a single Art 25 sub-criteria evaluation."""

    compliant: bool
    reason: str = ""


@dataclass(frozen=True)
class Art25EvaluationRecord:
    """
    Immutable aggregate record of an Art 25 full evaluation.

    Fields
    ------
    system_id                  Identifier for the system being evaluated.
    design_measures_applied    Art 25(1) — appropriate technical/organisational
                               measures were implemented at design time.
    pseudonymisation_used      Art 25(1) — pseudonymisation applied as a measure.
    data_minimisation_applied  Art 25(1) — data minimisation applied at design time.
    default_privacy_configured Art 25(2) — privacy-preserving defaults are set.
    storage_minimised          Art 25(2) — storage period is minimised.
    access_minimised           Art 25(2) — access to personal data is minimised.
    overall_compliant          True when both Art 25(1) and Art 25(2) pass.
    evaluated_at               ISO 8601 UTC timestamp of evaluation.
    """

    system_id: str
    design_measures_applied: bool
    pseudonymisation_used: bool
    data_minimisation_applied: bool
    default_privacy_configured: bool
    storage_minimised: bool
    access_minimised: bool
    overall_compliant: bool
    evaluated_at: str  # ISO8601 UTC


class GDPRArt25Engine:
    """
    Dedicated GDPR Art 25 Privacy by Design and by Default engine.

    Art 25(1) — evaluate_privacy_by_design():
        Measures must be implemented at time of determining the means of
        processing AND at time of processing itself. Pseudonymisation and
        data minimisation are explicitly named measures.

    Art 25(2) — evaluate_privacy_by_default():
        Only personal data necessary for each specific purpose is processed.
        Minimisation criteria: amount collected, extent of processing,
        storage period, and accessibility.

    Args:
        control_writer: Optional ControlViolationWriter for emitting violation
                        events to the ImmutableEventLog.
    """

    CONTROL_ID = "GDPR-ART25"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(self, system_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer:
            return

        import uuid as _uuid
        from datetime import datetime as _dt, timezone as _tz

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="gdpr-art25-privacy-by-design",
            actor_id=system_id,
            violation_type="gdpr_art25_violation",
            detected_at=_dt.now(_tz.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns GDPR Art 25 compliance "
                "gate implementation; GDPR-ART25 fires when privacy-by-design "
                "or privacy-by-default requirements are not satisfied."
            ),
        )
        trace_id = f"gdpr-art25-violation-{_uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def evaluate_privacy_by_design(
        self,
        system_id: str,
        design_measures_applied: bool,
        pseudonymisation_used: bool,
        data_minimisation_applied: bool,
    ) -> ComplianceResult:
        """
        Art 25(1) — measures at design time.

        Violation conditions:
            - design_measures_applied is False.
            - pseudonymisation_used is False.
            - data_minimisation_applied is False.
        """
        if not design_measures_applied:
            result = ComplianceResult(
                compliant=False,
                reason="design_measures_applied must be True (Art 25(1))",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if not pseudonymisation_used:
            result = ComplianceResult(
                compliant=False,
                reason="pseudonymisation_used must be True (Art 25(1))",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if not data_minimisation_applied:
            result = ComplianceResult(
                compliant=False,
                reason="data_minimisation_applied must be True (Art 25(1))",
            )
            self._emit_violation(system_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")

    def evaluate_privacy_by_default(
        self,
        system_id: str,
        default_privacy_configured: bool,
        storage_minimised: bool,
        access_minimised: bool,
    ) -> ComplianceResult:
        """
        Art 25(2) — privacy-preserving defaults.

        Violation conditions:
            - default_privacy_configured is False.
            - storage_minimised is False.
            - access_minimised is False.
        """
        if not default_privacy_configured:
            result = ComplianceResult(
                compliant=False,
                reason="default_privacy_configured must be True (Art 25(2))",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if not storage_minimised:
            result = ComplianceResult(
                compliant=False,
                reason="storage_minimised must be True (Art 25(2))",
            )
            self._emit_violation(system_id, result.reason)
            return result

        if not access_minimised:
            result = ComplianceResult(
                compliant=False,
                reason="access_minimised must be True (Art 25(2))",
            )
            self._emit_violation(system_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")

    def evaluate(
        self,
        system_id: str,
        design_measures_applied: bool,
        pseudonymisation_used: bool,
        data_minimisation_applied: bool,
        default_privacy_configured: bool,
        storage_minimised: bool,
        access_minimised: bool,
    ) -> Art25EvaluationRecord:
        """
        Aggregate both Art 25(1) and Art 25(2) sub-criteria.

        Returns an immutable Art25EvaluationRecord. Violation records are
        emitted for each failing sub-criteria via the control_writer.
        """
        from datetime import datetime as _dt, timezone as _tz

        design_result = self.evaluate_privacy_by_design(
            system_id=system_id,
            design_measures_applied=design_measures_applied,
            pseudonymisation_used=pseudonymisation_used,
            data_minimisation_applied=data_minimisation_applied,
        )
        default_result = self.evaluate_privacy_by_default(
            system_id=system_id,
            default_privacy_configured=default_privacy_configured,
            storage_minimised=storage_minimised,
            access_minimised=access_minimised,
        )

        overall_compliant = design_result.compliant and default_result.compliant

        return Art25EvaluationRecord(
            system_id=system_id,
            design_measures_applied=design_measures_applied,
            pseudonymisation_used=pseudonymisation_used,
            data_minimisation_applied=data_minimisation_applied,
            default_privacy_configured=default_privacy_configured,
            storage_minimised=storage_minimised,
            access_minimised=access_minimised,
            overall_compliant=overall_compliant,
            evaluated_at=_dt.now(_tz.utc).isoformat(),
        )
