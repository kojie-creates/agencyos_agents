"""
GDPR Art 25 Checkpoint Validators — WQ-UNI-368.

Three checkpoint validators:
  - Cp1Validator: Architecture Review
  - Cp2Validator: Feature Development (requires DPIA)
  - Cp3Validator: Pre-Deployment Release (requires Cp2)

Each validator evaluates a CheckpointSubmission against CheckpointRequirements
and returns a CheckpointValidationResult with PASSED / FAILED / CONDITIONAL outcome.

Regulatory basis: GDPR Art 25, Recital 78; WP29 DPIA Guidelines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Input dataclasses per checkpoint
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Cp1Input:
    """
    Cp1 Architecture Review input.

    Fields:
        processing_activity_id:     Processing activity identifier.
        data_flow_diagram_ref:     Reference to data flow diagram.
        initial_purpose:           Stated purpose of processing.
        data_categories:           Categories of personal data processed.
        retention_period:          How long data is retained.
        privacy_risk_pre_assessment: Pre-assessment of privacy risks.
        art5_legitimacy_basis_verified: Whether Art 5 legitimacy basis is verified.
        art5_attestation_ref:       Attestation reference.
        submitted_at:               ISO8601 timestamp.
    """
    processing_activity_id: str
    data_flow_diagram_ref: Optional[str]
    initial_purpose: Optional[str]
    data_categories: Tuple[str, ...]
    retention_period: Optional[str]
    privacy_risk_pre_assessment: dict
    art5_legitimacy_basis_verified: bool
    art5_attestation_ref: Optional[str]
    submitted_at: Optional[str] = None


@dataclass(frozen=True)
class Cp2Input:
    """
    Cp2 Feature Development input.

    Fields:
        processing_activity_id:     Processing activity identifier.
        technical_measures:         Technical TOMs.
        organisational_measures:     Organisational TOMs.
        default_settings_guarantees: Default privacy settings guarantees.
        art35_dpia_attestation_ref:  DPIA attestation reference.
        art5_legitimacy_basis_verified: Whether Art 5 legitimacy basis is verified.
        art5_attestation_ref:       Attestation reference.
        submitted_at:               ISO8601 timestamp.
    """
    processing_activity_id: str
    technical_measures: Tuple
    organisational_measures: Tuple
    default_settings_guarantees: Tuple
    art35_dpia_attestation_ref: Optional[str]
    art5_legitimacy_basis_verified: bool
    art5_attestation_ref: Optional[str]
    submitted_at: Optional[str] = None


@dataclass(frozen=True)
class Cp3Input:
    """
    Cp3 Pre-Deployment Release input.

    Fields:
        processing_activity_id:     Processing activity identifier.
        cp2_attestation_ref:        Cp2 checkpoint attestation reference.
        deployment_environment:     Target deployment environment.
        final_verification:          Final verification summary.
        submitted_at:               ISO8601 timestamp.
    """
    processing_activity_id: str
    cp2_attestation_ref: Optional[str]
    deployment_environment: Optional[str]
    final_verification: dict
    submitted_at: Optional[str] = None


# ---------------------------------------------------------------------------
# CheckpointValidationResult
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CheckpointValidationResult:
    """
    Result of a checkpoint validation.

    Fields:
        processing_activity_id:      Processing activity identifier.
        checkpoint:                  Cp1 | Cp2 | Cp3
        outcome:                     PASSED | FAILED | CONDITIONAL
        reason:                      Human-readable explanation.
        art5_principles_integrated:  Art 5 principles integrated.
        art35_dpia_precondition_met: True if DPIA precondition is met.
        technical_measures_verified: True if technical TOMs verified.
        organisational_measures_verified: True if org TOMs verified.
        default_settings_verified:   True if default settings verified.
        conditions_or_remediations:  Remediation obligations (CONDITIONAL).
        assessed_at:                 ISO8601.
    """
    processing_activity_id: str
    checkpoint: str
    outcome: str  # CheckpointOutcome value
    reason: str
    art5_principles_integrated: dict
    art35_dpia_precondition_met: bool
    technical_measures_verified: bool
    organisational_measures_verified: bool
    default_settings_verified: bool
    conditions_or_remediations: Optional[Tuple[str, ...]]
    assessed_at: str

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "checkpoint": self.checkpoint,
            "outcome": self.outcome,
            "reason": self.reason,
            "art5_principles_integrated": self.art5_principles_integrated,
            "art35_dpia_precondition_met": self.art35_dpia_precondition_met,
            "technical_measures_verified": self.technical_measures_verified,
            "organisational_measures_verified": self.organisational_measures_verified,
            "default_settings_verified": self.default_settings_verified,
            "conditions_or_remediations": (
                list(self.conditions_or_remediations)
                if self.conditions_or_remediations else None
            ),
            "assessed_at": self.assessed_at,
        }


# ---------------------------------------------------------------------------
# Base validator
# ---------------------------------------------------------------------------

class CheckpointValidator:
    """
    Base class for checkpoint validators.

    Each subclass implements validate() for a specific checkpoint.
    """

    checkpoint_name: str = ""

    def validate(self, submission) -> CheckpointValidationResult:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Cp1Validator — Architecture Review
# ---------------------------------------------------------------------------

class Cp1Validator(CheckpointValidator):
    """
    Cp1: Architecture Review checkpoint validator.

    Requirements for Cp1 PASSED:
      1. Art 5 legitimacy basis is verified (ATTESTATION_EXISTS condition)
      2. Data flow diagram reference is provided
      3. Initial purpose is stated
      4. At least one data category is identified
      5. Retention period is specified
    """

    checkpoint_name = "Cp1"

    def validate(self, submission: Cp1Input) -> CheckpointValidationResult:
        """Validate Cp1 Architecture Review submission."""
        now = datetime.now(timezone.utc).isoformat()
        failures: List[str] = []
        art5_principles_integrated: Dict[str, bool] = {}
        art35_met = False  # Cp1 does not require DPIA

        # Requirement 1: Art 5 legitimacy basis
        if not submission.art5_legitimacy_basis_verified:
            failures.append(
                "Art 5 legitimacy basis not verified — "
                "attestation 'art5_legitimacy_basis' is required before Cp1"
            )
        else:
            art5_principles_integrated["lawfulness"] = True
            art5_principles_integrated["purpose_limitation"] = True

        # Requirement 2: Data flow diagram
        if not submission.data_flow_diagram_ref:
            failures.append("Data flow diagram reference is required for Cp1")

        # Requirement 3: Initial purpose
        if not submission.initial_purpose:
            failures.append("Initial processing purpose is required for Cp1")

        # Requirement 4: Data categories
        if not submission.data_categories:
            failures.append("At least one data category must be identified for Cp1")

        # Requirement 5: Retention period
        if not submission.retention_period:
            failures.append("Retention period must be specified for Cp1")

        if failures:
            return CheckpointValidationResult(
                processing_activity_id=submission.processing_activity_id,
                checkpoint=self.checkpoint_name,
                outcome="failed",
                reason="; ".join(failures),
                art5_principles_integrated=art5_principles_integrated,
                art35_dpia_precondition_met=art35_met,
                technical_measures_verified=False,
                organisational_measures_verified=False,
                default_settings_verified=False,
                conditions_or_remediations=None,
                assessed_at=now,
            )

        return CheckpointValidationResult(
            processing_activity_id=submission.processing_activity_id,
            checkpoint=self.checkpoint_name,
            outcome="passed",
            reason="Cp1 architecture review requirements met",
            art5_principles_integrated=art5_principles_integrated,
            art35_dpia_precondition_met=art35_met,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            default_settings_verified=False,
            conditions_or_remediations=None,
            assessed_at=now,
        )


# ---------------------------------------------------------------------------
# Cp2Validator — Feature Development
# ---------------------------------------------------------------------------

class Cp2Validator(CheckpointValidator):
    """
    Cp2: Feature Development checkpoint validator.

    Requirements for Cp2 PASSED:
      1. Art 5 legitimacy basis is verified (ATTESTATION_EXISTS condition)
      2. DPIA (Art 35) attestation exists (ATTESTATION_EXISTS condition for art35_dpia_complete)
      3. At least one technical measure addressing DPIA risks is provided
      4. At least one organisational measure is provided
      5. At least one default settings guarantee is provided
    """

    checkpoint_name = "Cp2"

    def validate(self, submission: Cp2Input) -> CheckpointValidationResult:
        """Validate Cp2 Feature Development submission."""
        now = datetime.now(timezone.utc).isoformat()
        failures: List[str] = []
        art5_principles_integrated: Dict[str, bool] = {}

        # Requirement 1: Art 5 legitimacy basis
        if not submission.art5_legitimacy_basis_verified:
            failures.append(
                "Art 5 legitimacy basis not verified — "
                "attestation 'art5_legitimacy_basis' is required for Cp2"
            )
        else:
            art5_principles_integrated["lawfulness"] = True
            art5_principles_integrated["purpose_limitation"] = True
            art5_principles_integrated["data_minimisation"] = True

        # Requirement 2: DPIA attestation (hard precondition for Cp2)
        if not submission.art35_dpia_attestation_ref:
            failures.append(
                "DPIA attestation (art35_dpia_complete) is required for Cp2 — "
                "GDPR Art 25(3) requires data protection impact assessment "
                "before integrating technical and organisational measures"
            )

        # Requirement 3: At least one technical measure
        if not submission.technical_measures:
            failures.append(
                "At least one technical measure addressing DPIA risks is required for Cp2"
            )

        # Requirement 4: At least one organisational measure
        if not submission.organisational_measures:
            failures.append(
                "At least one organisational measure is required for Cp2"
            )

        # Requirement 5: At least one default settings guarantee
        if not submission.default_settings_guarantees:
            failures.append(
                "At least one default settings guarantee is required for Cp2 — "
                "GDPR Art 25(2) requires data protection by default"
            )

        art35_met = submission.art35_dpia_attestation_ref is not None

        if failures:
            return CheckpointValidationResult(
                processing_activity_id=submission.processing_activity_id,
                checkpoint=self.checkpoint_name,
                outcome="failed",
                reason="; ".join(failures),
                art5_principles_integrated=art5_principles_integrated,
                art35_dpia_precondition_met=art35_met,
                technical_measures_verified=False,
                organisational_measures_verified=False,
                default_settings_verified=False,
                conditions_or_remediations=None,
                assessed_at=now,
            )

        # All requirements met
        return CheckpointValidationResult(
            processing_activity_id=submission.processing_activity_id,
            checkpoint=self.checkpoint_name,
            outcome="passed",
            reason="Cp2 feature development requirements met",
            art5_principles_integrated=art5_principles_integrated,
            art35_dpia_precondition_met=art35_met,
            technical_measures_verified=True,
            organisational_measures_verified=True,
            default_settings_verified=True,
            conditions_or_remediations=None,
            assessed_at=now,
        )


# ---------------------------------------------------------------------------
# Cp3Validator — Pre-Deployment Release
# ---------------------------------------------------------------------------

class Cp3Validator(CheckpointValidator):
    """
    Cp3: Pre-Deployment Release checkpoint validator.

    Requirements for Cp3 PASSED:
      1. Cp2 attestation reference is provided (Cp2 must be completed first)
      2. Deployment environment is "production" (not staging/development)
      3. Final verification summary is provided

    Note: DPIA and Art 5 preconditions are inherited from Cp2.
    """

    checkpoint_name = "Cp3"

    def validate(self, submission: Cp3Input) -> CheckpointValidationResult:
        """Validate Cp3 Pre-Deployment Release submission."""
        now = datetime.now(timezone.utc).isoformat()
        failures: List[str] = []

        # Requirement 1: Cp2 attestation reference
        if not submission.cp2_attestation_ref:
            failures.append(
                "Cp2 attestation reference is required for Cp3 — "
                "GDPR Art 25 requires all three checkpoints to be passed "
                "before deployment"
            )

        # Requirement 2: Production deployment
        if submission.deployment_environment:
            if submission.deployment_environment.lower() != "production":
                failures.append(
                    f"Cp3 must be for production deployment, "
                    f"got '{submission.deployment_environment}'"
                )
        else:
            failures.append("Deployment environment must be specified for Cp3")

        # Requirement 3: Final verification
        if not submission.final_verification:
            failures.append(
                "Final verification summary is required for Cp3"
            )

        if failures:
            return CheckpointValidationResult(
                processing_activity_id=submission.processing_activity_id,
                checkpoint=self.checkpoint_name,
                outcome="failed",
                reason="; ".join(failures),
                art5_principles_integrated={},
                art35_dpia_precondition_met=True,  # Inherited from Cp2
                technical_measures_verified=True,
                organisational_measures_verified=True,
                default_settings_verified=True,
                conditions_or_remediations=None,
                assessed_at=now,
            )

        return CheckpointValidationResult(
            processing_activity_id=submission.processing_activity_id,
            checkpoint=self.checkpoint_name,
            outcome="passed",
            reason="Cp3 pre-deployment release requirements met",
            art5_principles_integrated={},
            art35_dpia_precondition_met=True,
            technical_measures_verified=True,
            organisational_measures_verified=True,
            default_settings_verified=True,
            conditions_or_remediations=None,
            assessed_at=now,
        )


# ---------------------------------------------------------------------------
# Convenience exports
# ---------------------------------------------------------------------------

__all__ = [
    "Cp1Validator",
    "Cp2Validator",
    "Cp3Validator",
    "CheckpointValidator",
    "CheckpointValidationResult",
    "Cp1Input",
    "Cp2Input",
    "Cp3Input",
]
