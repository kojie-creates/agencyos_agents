"""
GDPR Art 35 DPIA Schema — WQ-UNI-369.

Data structures for GDPR Article 35 Data Protection Impact Assessment workflow.

Source: GDPR Art 35 (EU) 2016/679
Reference: WP29 Guidelines on DPIA (WP248rev1)
Instrument: gdpr-art35-v1
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Stage enumeration
# ---------------------------------------------------------------------------

class DPIAStage(str, Enum):
    """Seven-stage DPIA workflow plus ATTEST."""
    DESCRIBE_PROCESSING = "describe_processing"
    ASSESS_NECESSITY_PROPORTIONALITY = "assess_necessity_proportionality"
    IDENTIFY_RISKS = "identify_risks"
    EVALUATE_RISKS = "evaluate_risks"
    DEFINE_MITIGATION = "define_mitigation"
    RE_EVALUATE_RESIDUAL_RISK = "re_evaluate_residual_risk"
    DPO_CONSULTATION = "dpo_consultation"
    ATTEST = "attest"

    @property
    def stage_index(self) -> int:
        """0-based index for sequencing."""
        return list(DPIAStage).index(self)


class DPIAStageOutcome(str, Enum):
    """Outcome of the DPIA attestation stage."""
    COMPLETED = "completed"
    EXEMPT = "exempt"
    NOT_REQUIRED = "not_required"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Stage status
# ---------------------------------------------------------------------------

class StageStatus(str, Enum):
    """Status of a DPIA workflow stage."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    BLOCKED = "blocked"


# ---------------------------------------------------------------------------
# Risk assessment enums
# ---------------------------------------------------------------------------

class Likelihood(int, Enum):
    """3-value likelihood scale (ICO/CNIL aligned)."""
    RARE = 1      # May only occur in exceptional circumstances
    POSSIBLE = 2  # Might occur at some point
    LIKELY = 3    # Will probably occur


class Severity(int, Enum):
    """3-value severity scale (ICO/CNIL aligned)."""
    MINIMAL = 1      # Limited inconvenience, easily resolved
    CONSIDERABLE = 2 # Significant impact, remediable with effort
    CRITICAL = 3      # Severe harm, not easily remediable


class RiskLevel(str, Enum):
    """4-value risk level from 3×3 matrix."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MitigationVerificationStatus(str, Enum):
    """Status of mitigation measure verification."""
    UNVERIFIED = "unverified"
    IN_PROGRESS = "in_progress"
    VERIFIED = "verified"
    FAILED = "failed"


class NecessityVerdict(str, Enum):
    """Stage 2 verdict on necessity and proportionality."""
    SATISFIED = "satisfied"
    NOT_SATISFIED = "not_satisfied"
    CONDITIONAL = "conditional"


# ---------------------------------------------------------------------------
# Processing Description (Stage 1 output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProcessingDescription:
    """
    Stage 1 output — systematic description of processing.

    Fields:
        processing_activity_id: Unique identifier for this processing activity.
        data_categories: Categories of data processed (e.g. personal_data, health_data).
        processing_operations: Operations performed (collection, storage, analysis, etc.).
        purpose: Stated purpose of processing.
        retention_period: How long data is retained.
        recipients: Who receives the data (optional).
        cross_border_transfer: Whether data crosses borders (optional).
    """
    processing_activity_id: str
    data_categories: Tuple[str, ...]
    processing_operations: Tuple[str, ...]
    purpose: str
    retention_period: str
    recipients: Optional[Tuple[str, ...]] = None
    cross_border_transfer: bool = False

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "data_categories": list(self.data_categories),
            "processing_operations": list(self.processing_operations),
            "purpose": self.purpose,
            "retention_period": self.retention_period,
            "recipients": list(self.recipients) if self.recipients else None,
            "cross_border_transfer": self.cross_border_transfer,
        }


# ---------------------------------------------------------------------------
# Necessity Proportionality Result (Stage 2 output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NecessityProportionalityResult:
    """
    Stage 2 output — assessment of necessity and proportionality.

    Fields:
        processing_activity_id: Reference to processing activity.
        verdict: SATISFIED | NOT_SATISFIED | CONDITIONAL
        justification: Argument for the verdict.
        necessity_basis: Legal basis cited (consent, legal_obligation, legitimate_interest, etc.)
    """
    processing_activity_id: str
    verdict: NecessityVerdict
    justification: str
    necessity_basis: str

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "verdict": self.verdict.value,
            "justification": self.justification,
            "necessity_basis": self.necessity_basis,
        }


# ---------------------------------------------------------------------------
# Risk (Stage 3 output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Risk:
    """
    Identified risk in Stage 3.

    Fields:
        risk_id: Unique identifier for this risk.
        description: Human-readable description of the risk.
        affected_data_subjects: Categories of data subjects who may be harmed.
        likelihood: Optional pre-assessed likelihood (can be assigned in Stage 4).
        severity: Optional pre-assessed severity (can be assigned in Stage 4).
    """
    risk_id: str
    description: str
    affected_data_subjects: Tuple[str, ...]
    likelihood: Optional[Likelihood] = None
    severity: Optional[Severity] = None

    def to_dict(self) -> dict:
        return {
            "risk_id": self.risk_id,
            "description": self.description,
            "affected_data_subjects": list(self.affected_data_subjects),
            "likelihood": self.likelihood.value if self.likelihood else None,
            "severity": self.severity.value if self.severity else None,
        }


# ---------------------------------------------------------------------------
# Risk Assessment (Stage 4 output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskAssessment:
    """
    Stage 4 output — risk evaluated with likelihood × severity.

    Fields:
        risk_id: Reference to the identified risk.
        description: Risk description.
        affected_data_subjects: Affected data subject categories.
        likelihood: 1-3 likelihood score.
        severity: 1-3 severity score.
        initial_risk_level: Computed from likelihood × severity matrix.
        residual_risk_level: Updated after mitigation (optional).
        mitigation_measure_ids: IDs of mitigation measures applied.
    """
    risk_id: str
    description: str
    affected_data_subjects: Tuple[str, ...]
    likelihood: Likelihood
    severity: Severity
    initial_risk_level: RiskLevel
    residual_risk_level: Optional[RiskLevel] = None
    mitigation_measure_ids: Tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "risk_id": self.risk_id,
            "description": self.description,
            "affected_data_subjects": list(self.affected_data_subjects),
            "likelihood": self.likelihood.value,
            "severity": self.severity.value,
            "initial_risk_level": self.initial_risk_level.value,
            "residual_risk_level": self.residual_risk_level.value if self.residual_risk_level else None,
            "mitigation_measure_ids": list(self.mitigation_measure_ids),
        }


# ---------------------------------------------------------------------------
# Mitigation Measure (Stage 5 output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MitigationMeasure:
    """
    Stage 5 output — defined mitigation measure.

    A mitigation measure is valid only if it has:
    - owner (actor_id responsible for implementation)
    - evidence_ref (document/link demonstrating implementation)
    - verification_method (how OBEXGATE will verify implementation)

    Fields:
        measure_id: Unique identifier.
        risk_ids: Risks this measure addresses.
        description: What the measure does.
        owner: Actor responsible for implementation.
        evidence_ref: Reference to evidence (URL, path, hash).
        verification_method: How verification occurs.
        verification_status: UNVERIFIED | IN_PROGRESS | VERIFIED | FAILED.
        verified_at: ISO8601 when verified (optional).
        verified_by: Actor who verified (optional).
    """
    measure_id: str
    risk_ids: Tuple[str, ...]
    description: str
    owner: str
    evidence_ref: str
    verification_method: str
    verification_status: MitigationVerificationStatus = MitigationVerificationStatus.UNVERIFIED
    verified_at: Optional[str] = None
    verified_by: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "measure_id": self.measure_id,
            "risk_ids": list(self.risk_ids),
            "description": self.description,
            "owner": self.owner,
            "evidence_ref": self.evidence_ref,
            "verification_method": self.verification_method,
            "verification_status": self.verification_status.value,
            "verified_at": self.verified_at,
            "verified_by": self.verified_by,
        }


# ---------------------------------------------------------------------------
# DPO Opinion (Stage 7 output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DPOOpinion:
    """
    Stage 7 output — DPO consultation opinion.

    Fields:
        dpo_id: Identifier of the DPO giving the opinion.
        opinion: approved | objected | conditional
        conditional_requirements: List of requirements for conditional approval (optional).
        notes: DPO's notes/reasoning.
        opinion_given_at: ISO8601 timestamp.
    """
    dpo_id: str
    opinion: str  # "approved" | "objected" | "conditional"
    conditional_requirements: Optional[Tuple[str, ...]] = None
    notes: str = ""

    def __post_init__(self) -> None:
        valid = frozenset({"approved", "objected", "conditional"})
        if self.opinion not in valid:
            raise ValueError(f"opinion must be one of {valid}, got '{self.opinion}'")

    def to_dict(self) -> dict:
        return {
            "dpo_id": self.dpo_id,
            "opinion": self.opinion,
            "conditional_requirements": list(self.conditional_requirements) if self.conditional_requirements else None,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Stage Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StageResult:
    """
    Per-stage completion record.

    Fields:
        stage: Which DPIA stage this result is for.
        status: PENDING | IN_PROGRESS | COMPLETED | BLOCKED
        output: Stage-specific output dict.
        block_reason: Reason for BLOCKED status (optional).
    """
    stage: DPIAStage
    status: StageStatus
    output: dict = field(default_factory=dict)
    block_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "stage": self.stage.value,
            "status": self.status.value,
            "output": self.output,
            "block_reason": self.block_reason,
        }


# ---------------------------------------------------------------------------
# DPIA Attestation (final output)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DPIAAttestation:
    """
    Final DPIA output artifact.

    Feeds Art 25 (Privacy by Design) enforcement as a hard precondition.

    Fields:
        attestation_id: Unique identifier.
        processing_activity_id: Reference to processing activity.
        stages: Map of stage_name → StageResult.
        risk_assessments: All risk assessments (initial).
        mitigation_measures: All defined mitigation measures.
        residual_risks: Risk assessments after mitigation.
        dpo_opinion: DPO consultation opinion (if required/applicable).
        overall_assessment: low_risk | medium_risk | high_risk
        art25_precondition_met: True only when all gates passed.
        assessed_at: ISO8601.
        window_end: ISO8601 — attestation validity end.
        instrument_id: Always "gdpr-art35-v1".
        instrument_version: Always "1.0".
    """
    attestation_id: str
    processing_activity_id: str
    stages: Dict[str, StageResult]
    risk_assessments: Tuple[RiskAssessment, ...]
    mitigation_measures: Tuple[MitigationMeasure, ...]
    residual_risks: Tuple[RiskAssessment, ...]
    dpo_opinion: Optional[DPOOpinion]
    overall_assessment: str  # "low_risk" | "medium_risk" | "high_risk"
    art25_precondition_met: bool
    assessed_at: str
    window_end: str
    instrument_id: str = "gdpr-art35-v1"
    instrument_version: str = "1.0"

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "processing_activity_id": self.processing_activity_id,
            "stages": {k: v.to_dict() for k, v in self.stages.items()},
            "risk_assessments": [ra.to_dict() for ra in self.risk_assessments],
            "mitigation_measures": [mm.to_dict() for mm in self.mitigation_measures],
            "residual_risks": [rr.to_dict() for rr in self.residual_risks],
            "dpo_opinion": self.dpo_opinion.to_dict() if self.dpo_opinion else None,
            "overall_assessment": self.overall_assessment,
            "art25_precondition_met": self.art25_precondition_met,
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "instrument_id": self.instrument_id,
            "instrument_version": self.instrument_version,
        }