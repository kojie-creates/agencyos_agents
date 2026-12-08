"""
GDPR Art 25 Privacy by Design Schema — WQ-UNI-368.

Core data structures for GDPR Article 25 data protection by design and by default.

Design-time enforcement contract: architecture review (Cp1), feature development (Cp2),
pre-deployment release (Cp3).

Regulatory basis:
  - GDPR Art 25 — data protection by design and by default
  - GDPR Art 25(2) — default settings as contractual guarantee
  - GDPR Art 25(3) — integrated into processing activities
  - GDPR Recital 78 — technical and organisational measures
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Checkpoint enumeration
# ---------------------------------------------------------------------------

class PrivacyByDesignCheckpoints(str, enum.Enum):
    """Three mandatory design checkpoints before deployment."""
    CP1 = "Cp1"   # Architecture Review
    CP2 = "Cp2"   # Feature Development
    CP3 = "Cp3"   # Pre-Deployment Release


class CheckpointOutcome(str, enum.Enum):
    """
    Three-tier checkpoint outcome.

    PASSED:     All requirements satisfied; checkpoint complete.
    FAILED:     Requirements not met; blocking.
    CONDITIONAL: Requirements partially met; remediation obligations
                 documented; may proceed with conditions.
    """
    PASSED = "passed"
    FAILED = "failed"
    CONDITIONAL = "conditional"


# ---------------------------------------------------------------------------
# CheckpointResult
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CheckpointResult:
    """
    Result of a single checkpoint validation.

    Fields:
        processing_activity_id: Processing activity under assessment.
        checkpoint:             Cp1 | Cp2 | Cp3
        outcome:                PASSED | FAILED | CONDITIONAL
        reason:                 Human-readable explanation.
        conditions_or_remediations: List of remediation obligations (CONDITIONAL only).
    """
    processing_activity_id: str
    checkpoint: str
    outcome: CheckpointOutcome
    reason: str
    conditions_or_remediations: Optional[Tuple[str, ...]] = None

    @classmethod
    def passed(cls, processing_activity_id: str, checkpoint: str, reason: str) -> "CheckpointResult":
        return cls(
            processing_activity_id=processing_activity_id,
            checkpoint=checkpoint,
            outcome=CheckpointOutcome.PASSED,
            reason=reason,
            conditions_or_remediations=None,
        )

    @classmethod
    def failed(cls, processing_activity_id: str, checkpoint: str, reason: str) -> "CheckpointResult":
        return cls(
            processing_activity_id=processing_activity_id,
            checkpoint=checkpoint,
            outcome=CheckpointOutcome.FAILED,
            reason=reason,
            conditions_or_remediations=None,
        )

    @classmethod
    def conditional(
        cls,
        processing_activity_id: str,
        checkpoint: str,
        conditions_or_remediations: List[str],
    ) -> "CheckpointResult":
        return cls(
            processing_activity_id=processing_activity_id,
            checkpoint=checkpoint,
            outcome=CheckpointOutcome.CONDITIONAL,
            reason=f"Conditional: {len(conditions_or_remediations)} remediation(s) documented",
            conditions_or_remediations=tuple(conditions_or_remediations),
        )

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "checkpoint": self.checkpoint,
            "outcome": self.outcome.value,
            "reason": self.reason,
            "conditions_or_remediations": (
                list(self.conditions_or_remediations)
                if self.conditions_or_remediations else None
            ),
        }


# ---------------------------------------------------------------------------
# Default Settings
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DefaultSettingsGuarantee:
    """
    A default privacy setting enforced as a contractual guarantee.

    Fields:
        setting_name:       Identifier (e.g. "data_retention_period").
        contractual_value:  Value required by Privacy-by-Design Schedule.
        implemented_value:  Actual value implemented in the system.
        verified:           True if verified against schedule.
    """
    setting_name: str
    contractual_value: str
    implemented_value: str
    verified: bool = False

    def is_compliant(self) -> bool:
        return self.verified and self.contractual_value == self.implemented_value

    def to_dict(self) -> dict:
        return {
            "setting_name": self.setting_name,
            "contractual_value": self.contractual_value,
            "implemented_value": self.implemented_value,
            "verified": self.verified,
        }


# ---------------------------------------------------------------------------
# Technical and Organisational Measures (TOMs)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TechnicalMeasure:
    """
    A technical measure addressing one or more DPIA-identified risks.

    Fields:
        measure_id:         Unique identifier.
        risk_ids:           DPIA risk IDs this measure addresses.
        description:        What the measure does.
        owner:              Actor responsible for implementation.
        evidence_ref:       Reference to evidence (URL, path, hash).
        verification_method: How OBEXGATE verifies implementation.
    """
    measure_id: str
    risk_ids: Tuple[str, ...]
    description: str
    owner: str
    evidence_ref: str
    verification_method: str

    def to_dict(self) -> dict:
        return {
            "measure_id": self.measure_id,
            "risk_ids": list(self.risk_ids),
            "description": self.description,
            "owner": self.owner,
            "evidence_ref": self.evidence_ref,
            "verification_method": self.verification_method,
        }


@dataclass(frozen=True)
class OrganisationalMeasure:
    """
    An organisational measure supporting privacy by design.

    Fields:
        measure_id:         Unique identifier.
        description:        What the measure does.
        owner:              Actor responsible for implementation.
        evidence_ref:       Reference to evidence.
        verification_method: How OBEXGATE verifies implementation.
    """
    measure_id: str
    description: str
    owner: str
    evidence_ref: str
    verification_method: str

    def to_dict(self) -> dict:
        return {
            "measure_id": self.measure_id,
            "description": self.description,
            "owner": self.owner,
            "evidence_ref": self.evidence_ref,
            "verification_method": self.verification_method,
        }


# ---------------------------------------------------------------------------
# TOM Verification Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TOMVerificationResult:
    """
    Result of verifying a single Technical or Organisational Measure.

    Fields:
        measure_id:         Which measure was verified.
        measure_type:       "technical" | "organisational"
        passed:             True if verified against DPIA risks.
        addressed_risk_ids:  DPIA risk IDs this measure addresses.
        reason:              Human-readable explanation.
    """
    measure_id: str
    measure_type: str  # "technical" | "organisational"
    passed: bool
    addressed_risk_ids: Tuple[str, ...]
    reason: str

    def to_dict(self) -> dict:
        return {
            "measure_id": self.measure_id,
            "measure_type": self.measure_type,
            "passed": self.passed,
            "addressed_risk_ids": list(self.addressed_risk_ids),
            "reason": self.reason,
        }


# ---------------------------------------------------------------------------
# Checkpoint Requirements
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CheckpointRequirements:
    """
    Defined requirements for each checkpoint.

    Cp1: Data flow diagram, purpose, data categories, retention, Art 5 legitimacy.
    Cp2: DPIA attestation, Art 5 legitimacy, TOMs verified, default settings verified.
    Cp3: Cp2 attestation, production deployment, final verification.
    """
    checkpoint: str
    requires_art5_legitimacy_basis: bool
    requires_art35_dpia: bool
    requires_default_settings: bool
    requires_technical_measures: bool
    requires_organisational_measures: bool
    requires_cp2_attestation: bool = False

    def to_dict(self) -> dict:
        return {
            "checkpoint": self.checkpoint,
            "requires_art5_legitimacy_basis": self.requires_art5_legitimacy_basis,
            "requires_art35_dpia": self.requires_art35_dpia,
            "requires_default_settings": self.requires_default_settings,
            "requires_technical_measures": self.requires_technical_measures,
            "requires_organisational_measures": self.requires_organisational_measures,
            "requires_cp2_attestation": self.requires_cp2_attestation,
        }


# ---------------------------------------------------------------------------
# Checkpoint Submission
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CheckpointSubmission:
    """
    Evidence submission for a checkpoint.

    Fields:
        processing_activity_id:     Processing activity identifier.
        checkpoint:                 Cp1 | Cp2 | Cp3
        data_flow_diagram_ref:      Reference to data flow diagram (Cp1 only).
        initial_purpose:           Stated purpose of processing (Cp1 only).
        data_categories:           Categories of data processed (Cp1 only).
        retention_period:          How long data is retained (Cp1 only).
        privacy_risk_pre_assessment: Pre-assessment of privacy risks (Cp1 only).
        technical_measures:        Technical measures (Cp2 only).
        organisational_measures:   Organisational measures (Cp2 only).
        default_settings_guarantees: Default settings guarantees (Cp2 only).
        art35_dpia_attestation_ref: DPIA attestation reference (Cp2/Cp3).
        art5_legitimacy_basis_verified: Whether Art 5 legitimacy basis is verified.
        art5_attestation_ref:       Art 5 legitimacy basis attestation reference.
        cp2_attestation_ref:        Cp2 attestation reference (Cp3 only).
        deployment_environment:     Target deployment environment (Cp3 only).
        final_verification:         Final verification summary (Cp3 only).
        submitted_at:               ISO8601 submission timestamp.
    """
    processing_activity_id: str
    checkpoint: str
    # Cp1 fields
    data_flow_diagram_ref: Optional[str] = None
    initial_purpose: Optional[str] = None
    data_categories: Tuple[str, ...] = field(default_factory=tuple)
    retention_period: Optional[str] = None
    privacy_risk_pre_assessment: dict = field(default_factory=dict)
    # Cp2 fields
    technical_measures: Tuple[TechnicalMeasure, ...] = field(default_factory=tuple)
    organisational_measures: Tuple[OrganisationalMeasure, ...] = field(default_factory=tuple)
    default_settings_guarantees: Tuple[DefaultSettingsGuarantee, ...] = field(default_factory=tuple)
    # Cp3 fields
    cp2_attestation_ref: Optional[str] = None
    deployment_environment: Optional[str] = None
    final_verification: dict = field(default_factory=dict)
    # Shared
    art35_dpia_attestation_ref: Optional[str] = None
    art5_legitimacy_basis_verified: bool = False
    art5_attestation_ref: Optional[str] = None
    submitted_at: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "checkpoint": self.checkpoint,
            "data_flow_diagram_ref": self.data_flow_diagram_ref,
            "initial_purpose": self.initial_purpose,
            "data_categories": list(self.data_categories),
            "retention_period": self.retention_period,
            "privacy_risk_pre_assessment": self.privacy_risk_pre_assessment,
            "technical_measures": [tm.to_dict() for tm in self.technical_measures],
            "organisational_measures": [om.to_dict() for om in self.organisational_measures],
            "default_settings_guarantees": [ds.to_dict() for ds in self.default_settings_guarantees],
            "art35_dpia_attestation_ref": self.art35_dpia_attestation_ref,
            "art5_legitimacy_basis_verified": self.art5_legitimacy_basis_verified,
            "art5_attestation_ref": self.art5_attestation_ref,
            "cp2_attestation_ref": self.cp2_attestation_ref,
            "deployment_environment": self.deployment_environment,
            "final_verification": self.final_verification,
            "submitted_at": self.submitted_at,
        }


# ---------------------------------------------------------------------------
# Art25CheckpointAttestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art25CheckpointAttestation:
    """
    Attestation produced by a single checkpoint (Cp1/Cp2/Cp3).

    Fields:
        attestation_id:               UUID, unique per checkpoint.
        processing_activity_id:       Processing activity identifier.
        checkpoint:                   Cp1 | Cp2 | Cp3
        outcome:                      PASSED | FAILED | CONDITIONAL
        art5_principles_integrated:   dict[principle_id -> integrated]
        art35_dpia_precondition_met:  True if DPIA (Art 35) precondition is met.
        default_settings_verified:    True if default settings were verified.
        default_settings_schedule_ref: Reference to Privacy-by-Design Schedule.
        technical_measures_verified: True if technical TOMs were verified.
        organisational_measures_verified: True if organisational TOMs verified.
        conditions_or_remediations:   Remediation obligations (CONDITIONAL only).
        assessed_at:                  ISO8601 assessment timestamp.
        window_end:                   ISO8601 validity end.
    """
    attestation_id: str
    processing_activity_id: str
    checkpoint: str
    outcome: CheckpointOutcome
    art5_principles_integrated: dict
    art35_dpia_precondition_met: bool
    default_settings_verified: bool
    default_settings_schedule_ref: Optional[str]
    technical_measures_verified: bool
    organisational_measures_verified: bool
    conditions_or_remediations: Optional[Tuple[str, ...]]
    assessed_at: str
    window_end: str

    # ---- EVF condition store interface ----

    @property
    def control_id(self) -> str:
        """control_id used in ATTESTATION_EXISTS condition lookups."""
        return f"art25_{self.checkpoint.lower()}_unblocked"

    @property
    def system_id(self) -> str:
        """system_id matching the processing_activity_id."""
        return self.processing_activity_id

    # ---- Serialization ----

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "processing_activity_id": self.processing_activity_id,
            "checkpoint": self.checkpoint,
            "outcome": self.outcome.value,
            "control_id": self.control_id,
            "system_id": self.system_id,
            "art5_principles_integrated": self.art5_principles_integrated,
            "art35_dpia_precondition_met": self.art35_dpia_precondition_met,
            "default_settings_verified": self.default_settings_verified,
            "default_settings_schedule_ref": self.default_settings_schedule_ref,
            "technical_measures_verified": self.technical_measures_verified,
            "organisational_measures_verified": self.organisational_measures_verified,
            "conditions_or_remediations": (
                list(self.conditions_or_remediations)
                if self.conditions_or_remediations else None
            ),
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "instrument_id": self.instrument_id,
            "instrument_version": self.instrument_version,
        }

    @property
    def instrument_id(self) -> str:
        return "gdpr-art25-v1"

    @property
    def instrument_version(self) -> str:
        return "1.0"


# ---------------------------------------------------------------------------
# Art25DesignAttestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art25DesignAttestation:
    """
    Full design-time attestation covering all three checkpoints.

    Produced when all three checkpoints have passed. This is the primary
    artifact consumed by the deployment gate.

    Fields:
        attestation_id:               UUID.
        processing_activity_id:        Processing activity identifier.
        checkpoint_attestations:        List of checkpoint attestations (in order).
        all_checkpoints_passed:         True only when all three passed.
        art35_dpia_precondition_met:    True if DPIA precondition was met at Cp2/Cp3.
        art5_principles_schema_verified: True if Art 5 schema was verified.
        assessed_at:                    ISO8601.
        window_end:                     ISO8601 validity end.
    """
    attestation_id: str
    processing_activity_id: str
    checkpoint_attestations: Tuple[Art25CheckpointAttestation, ...]
    all_checkpoints_passed: bool
    art35_dpia_precondition_met: bool
    art5_principles_schema_verified: bool
    assessed_at: str
    window_end: str

    # ---- EVF condition store interface ----

    @property
    def control_id(self) -> str:
        return "art25_design_gate"

    @property
    def system_id(self) -> str:
        return self.processing_activity_id

    @property
    def instrument_id(self) -> str:
        return "gdpr-art25-v1"

    @property
    def instrument_version(self) -> str:
        return "1.0"

    # ---- Serialization ----

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "processing_activity_id": self.processing_activity_id,
            "checkpoint_attestations": [
                att.to_dict() for att in self.checkpoint_attestations
            ],
            "all_checkpoints_passed": self.all_checkpoints_passed,
            "art35_dpia_precondition_met": self.art35_dpia_precondition_met,
            "art5_principles_schema_verified": self.art5_principles_schema_verified,
            "control_id": self.control_id,
            "system_id": self.system_id,
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "instrument_id": self.instrument_id,
            "instrument_version": self.instrument_version,
        }


# ---------------------------------------------------------------------------
# PrivacyByDesignSchema — EVF v2 10-domain mapping
# ---------------------------------------------------------------------------

class PrivacyByDesignSchema:
    """
    EVF-compatible schema wrapper for Art 25 Privacy by Design.

    Art 25 integrates Art 5 principles and maps all 10 EVF v2 domains:

      Lawfulness                  -> legal_and_liability_exposure
      Purpose Limitation          -> execution_boundary_ownership
      Data Minimisation           -> system_complexity
      Storage Limitation          -> drift_and_continuous_validity
      Accuracy                    -> evidence_quality
      Integrity and Confidentiality -> adversarial_robustness
      Accountability              -> gate_integrity_under_pressure

    Plus three additional domains specific to Art 25's design-time enforcement:

      Default Privacy Settings    -> default_settings_compliance
      TOM Integration             -> technical_measures_integration
      Design-Time Attestation     -> design_attestation_coverage
    """

    SCHEMA_ID = "gdpr-art25-v1"
    VERSION = "1.0.0"

    # Art 5 principle to EVF domain mapping
    PRINCIPLE_EVF_DOMAIN_MAP: Dict[str, str] = {
        "lawfulness":           "legal_and_liability_exposure",
        "purpose_limitation":   "execution_boundary_ownership",
        "data_minimisation":    "system_complexity",
        "storage_limitation":   "drift_and_continuous_validity",
        "accuracy":             "evidence_quality",
        "integrity":            "adversarial_robustness",
        "accountability":       "gate_integrity_under_pressure",
    }

    # Art 25 specific domain mappings
    DESIGN_DOMAIN_MAP: Dict[str, str] = {
        "default_settings":      "default_settings_compliance",
        "technical_measures":    "technical_measures_integration",
        "design_attestation":    "design_attestation_coverage",
    }

    @classmethod
    def get_evf_domains(cls) -> List[str]:
        """All 10 EVF v2 domains covered by Art 25."""
        return list(cls.PRINCIPLE_EVF_DOMAIN_MAP.values()) + list(cls.DESIGN_DOMAIN_MAP.values())

    @classmethod
    def get_principle_domains(cls) -> List[str]:
        """Art 5 principle domains."""
        return list(cls.PRINCIPLE_EVF_DOMAIN_MAP.values())
