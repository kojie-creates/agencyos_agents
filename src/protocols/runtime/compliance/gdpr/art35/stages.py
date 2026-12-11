"""
GDPR Art 35 DPIA Stages — WQ-UNI-369.

Seven-stage linear workflow implementation.

Stage 1: DESCRIBE_PROCESSING
Stage 2: ASSESS_NECESSITY_PROPORTIONALITY
Stage 3: IDENTIFY_RISKS
Stage 4: EVALUATE_RISKS
Stage 5: DEFINE_MITIGATION_MEASURES
Stage 6: RE_EVALUATE_RESIDUAL_RISK
Stage 7: DPO_CONSULTATION (implemented in dpo.py)
Stage 8: ATTEST

Each stage function:
  - Takes stage-specific input dataclass
  - Returns StageResult (COMPLETED or BLOCKED)
  - BLOCKED results include block_reason
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPIAStage,
    StageStatus,
    StageResult,
    Risk,
    RiskAssessment,
    MitigationMeasure,
    MitigationVerificationStatus,
    ProcessingDescription,
    NecessityProportionalityResult,
    NecessityVerdict,
    DPIAAttestation,
    DPOOpinion,
    Likelihood,
    Severity,
    RiskLevel,
)


# ---------------------------------------------------------------------------
# Stage 1 Input — DESCRIBE_PROCESSING
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage1Input:
    """Stage 1 input: systematic description of processing."""
    processing_activity_id: str
    data_categories: list[str]
    processing_operations: list[str]
    purpose: str
    retention_period: str
    recipients: Optional[list[str]] = None
    cross_border_transfer: bool = False


def describe_processing(input_data: Stage1Input) -> StageResult:
    """
    Stage 1: DESCRIBE_PROCESSING.

    Gate: all required fields present (data_categories non-empty, retention_period non-blank).

    Returns COMPLETED with ProcessingDescription output, or BLOCKED with reason.
    """
    # Gate check — required fields
    if not input_data.data_categories:
        return StageResult(
            stage=DPIAStage.DESCRIBE_PROCESSING,
            status=StageStatus.BLOCKED,
            block_reason="data_categories cannot be empty — at least one category required",
        )

    if not input_data.retention_period.strip():
        return StageResult(
            stage=DPIAStage.DESCRIBE_PROCESSING,
            status=StageStatus.BLOCKED,
            block_reason="retention_period is required and cannot be blank",
        )

    desc = ProcessingDescription(
        processing_activity_id=input_data.processing_activity_id,
        data_categories=tuple(input_data.data_categories),
        processing_operations=tuple(input_data.processing_operations),
        purpose=input_data.purpose,
        retention_period=input_data.retention_period,
        recipients=tuple(input_data.recipients) if input_data.recipients else None,
        cross_border_transfer=input_data.cross_border_transfer,
    )

    return StageResult(
        stage=DPIAStage.DESCRIBE_PROCESSING,
        status=StageStatus.COMPLETED,
        output={"processing_description": desc},
    )


# ---------------------------------------------------------------------------
# Stage 2 Input — ASSESS_NECESSITY_PROPORTIONALITY
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage2Input:
    """Stage 2 input: necessity and proportionality assessment."""
    processing_description: ProcessingDescription
    justification: str
    necessity_basis: str  # consent | legal_obligation | legitimate_interest | vital_interest | public_task


def assess_necessity_proportionality(input_data: Stage2Input) -> StageResult:
    """
    Stage 2: ASSESS_NECESSITY_PROPORTIONALITY.

    Gate: verdict is not "not_satisfied". "conditional" is allowed to proceed.

    Returns COMPLETED with NecessityProportionalityResult output, or BLOCKED.
    """
    justification = input_data.justification.strip()
    necessity_basis = input_data.necessity_basis.strip()

    if not justification:
        return StageResult(
            stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
            status=StageStatus.BLOCKED,
            block_reason="justification is required — cannot assess necessity without stated purpose",
        )

    if not necessity_basis:
        return StageResult(
            stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
            status=StageStatus.BLOCKED,
            block_reason="necessity_basis is required — legal basis must be stated",
        )

    # Evaluate necessity and proportionality
    # In a real implementation, this would apply the full GDPR necessity test
    # Here we apply a simplified heuristic:
    # - vital_interest → SATISFIED
    # - legal_obligation → SATISFIED
    # - consent for high-risk → conditional/not_satisfied
    # - legitimate_interest → conditional (balance test needed)
    valid_bases = frozenset({
        "consent", "legal_obligation", "legitimate_interest",
        "vital_interest", "public_task",
    })
    if necessity_basis not in valid_bases:
        return StageResult(
            stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
            status=StageStatus.BLOCKED,
            block_reason=f"necessity_basis must be one of {sorted(valid_bases)}, got '{necessity_basis}'",
        )

    # Compute verdict
    if necessity_basis in ("vital_interest", "legal_obligation"):
        verdict = NecessityVerdict.SATISFIED
    elif necessity_basis == "consent":
        # Consent is generally insufficient for high-risk special category processing
        if "health_data" in input_data.processing_description.data_categories or \
           "biometric_data" in input_data.processing_description.data_categories:
            verdict = NecessityVerdict.NOT_SATISFIED
        else:
            verdict = NecessityVerdict.SATISFIED
    elif necessity_basis == "legitimate_interest":
        # Legitimate interest requires balancing test — conditional by default
        verdict = NecessityVerdict.CONDITIONAL
    else:
        verdict = NecessityVerdict.SATISFIED

    result = NecessityProportionalityResult(
        processing_activity_id=input_data.processing_description.processing_activity_id,
        verdict=verdict,
        justification=justification,
        necessity_basis=necessity_basis,
    )

    if verdict == NecessityVerdict.NOT_SATISFIED:
        return StageResult(
            stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
            status=StageStatus.BLOCKED,
            output={"verdict": verdict.value, "necessity_result": result},
            block_reason=f"Necessity not satisfied — {justification[:100]}",
        )

    return StageResult(
        stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
        status=StageStatus.COMPLETED,
        output={"verdict": verdict.value, "necessity_result": result},
    )


# ---------------------------------------------------------------------------
# Stage 3 Input — IDENTIFY_RISKS
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage3Input:
    """Stage 3 input: risk identification."""
    processing_description: ProcessingDescription
    additional_risk_factors: Optional[list[str]] = None
    formal_no_risk_determination: bool = False
    formal_no_risk_justification: Optional[str] = None


def identify_risks(input_data: Stage3Input) -> StageResult:
    """
    Stage 3: IDENTIFY_RISKS.

    Gate: at least one risk identified OR formal "no risk" determination with justification.

    Returns COMPLETED with list of Risk output, or BLOCKED.
    """
    if input_data.formal_no_risk_determination:
        if not input_data.formal_no_risk_justification:
            return StageResult(
                stage=DPIAStage.IDENTIFY_RISKS,
                status=StageStatus.BLOCKED,
                block_reason="formal_no_risk_determination requires formal_no_risk_justification",
            )
        # Formal no-risk determination is valid
        return StageResult(
            stage=DPIAStage.IDENTIFY_RISKS,
            status=StageStatus.COMPLETED,
            output={
                "risks": [],
                "formal_no_risk": True,
                "formal_no_risk_justification": input_data.formal_no_risk_justification,
            },
        )

    # Auto-generate risks based on processing characteristics
    risks: list[Risk] = []
    data_cats = set(input_data.processing_description.data_categories)
    ops = set(input_data.processing_description.processing_operations)

    # Risk: unauthorized access
    if ops & {"storage", "collection", "analysis"}:
        risks.append(Risk(
            risk_id=f"{input_data.processing_description.processing_activity_id}_r_unauthorized_access",
            description="Unauthorized access to processed data",
            affected_data_subjects=["data_subjects"],
        ))

    # Risk: data breach
    if ops & {"storage", "transfer"}:
        risks.append(Risk(
            risk_id=f"{input_data.processing_description.processing_activity_id}_r_data_breach",
            description="Data breach exposing personal information",
            affected_data_subjects=["data_subjects"],
        ))

    # Risk: purpose creep
    if ops & {"storage", "analysis"}:
        risks.append(Risk(
            risk_id=f"{input_data.processing_description.processing_activity_id}_r_purpose_creep",
            description="Processing used for purposes beyond original stated purpose",
            affected_data_subjects=["data_subjects"],
        ))

    # Risk: special category sensitivity
    special_cats = data_cats & {
        "health_data", "genetic_data", "biometric_data",
        "racial_ethnic_origin", "political_opinion",
    }
    if special_cats:
        risks.append(Risk(
            risk_id=f"{input_data.processing_description.processing_activity_id}_r_special_category",
            description=f"Processing of special category data: {', '.join(special_cats)}",
            affected_data_subjects=["data_subjects"],
        ))

    # Risk: cross-border transfer
    if input_data.processing_description.cross_border_transfer:
        risks.append(Risk(
            risk_id=f"{input_data.processing_description.processing_activity_id}_r_cross_border",
            description="Cross-border data transfer with inadequate protection",
            affected_data_subjects=["data_subjects"],
        ))

    # Additional risk factors
    if input_data.additional_risk_factors:
        for i, factor in enumerate(input_data.additional_risk_factors):
            risks.append(Risk(
                risk_id=f"{input_data.processing_description.processing_activity_id}_r_factor_{i}",
                description=f"Additional risk factor: {factor}",
                affected_data_subjects=["data_subjects"],
            ))

    if not risks:
        return StageResult(
            stage=DPIAStage.IDENTIFY_RISKS,
            status=StageStatus.BLOCKED,
            block_reason="no risks identified and no formal no-risk determination — at least one risk or formal determination required",
        )

    return StageResult(
        stage=DPIAStage.IDENTIFY_RISKS,
        status=StageStatus.COMPLETED,
        output={"risks": risks},
    )


# ---------------------------------------------------------------------------
# Stage 4 Input — EVALUATE_RISKS
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage4Input:
    """Stage 4 input: risk evaluation."""
    processing_description: ProcessingDescription
    risks: list[Risk]


def evaluate_risks(input_data: Stage4Input) -> StageResult:
    """
    Stage 4: EVALUATE_RISKS.

    Assigns likelihood and severity (1-3) to each risk and computes initial_risk_level.

    Gate: all risks have likelihood and severity assigned (no incomplete assessments).

    Returns COMPLETED with list of RiskAssessment output, or BLOCKED.
    """
    from src.protocols.runtime.compliance.gdpr.art35.risk_matrix import RiskAssessmentEngine

    if not input_data.risks:
        return StageResult(
            stage=DPIAStage.EVALUATE_RISKS,
            status=StageStatus.BLOCKED,
            block_reason="no risks provided to evaluate",
        )

    engine = RiskAssessmentEngine()
    assessments = engine.assess_initial(input_data.risks)

    # Check all risks have likelihood and severity assigned
    for a in assessments:
        if a.likelihood is None or a.severity is None:
            return StageResult(
                stage=DPIAStage.EVALUATE_RISKS,
                status=StageStatus.BLOCKED,
                block_reason=f"risk '{a.risk_id}' missing likelihood or severity assignment",
            )

    return StageResult(
        stage=DPIAStage.EVALUATE_RISKS,
        status=StageStatus.COMPLETED,
        output={"risk_assessments": assessments},
    )


# ---------------------------------------------------------------------------
# Stage 5 Input — DEFINE_MITIGATION
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage5Input:
    """Stage 5 input: define mitigation measures."""
    processing_description: ProcessingDescription
    risk_assessments: list[RiskAssessment]
    proposed_mitigations: list[MitigationMeasure]


def define_mitigation_measures(input_data: Stage5Input) -> StageResult:
    """
    Stage 5: DEFINE_MITIGATION_MEASURES.

    Gate: all non-low risks have at least one mitigation measure with owner, evidence_ref, and verification_method.

    Returns COMPLETED with list of MitigationMeasure output, or BLOCKED.
    """
    measures = input_data.proposed_mitigations

    # Check validity of each measure
    invalid_measures = []
    for mm in measures:
        if not mm.owner.strip():
            invalid_measures.append((mm.measure_id, "owner is required"))
        if not mm.evidence_ref.strip():
            invalid_measures.append((mm.measure_id, "evidence_ref is required"))
        if not mm.verification_method.strip():
            invalid_measures.append((mm.measure_id, "verification_method is required"))

    if invalid_measures:
        reasons = "; ".join(f"{mid}: {reason}" for mid, reason in invalid_measures)
        return StageResult(
            stage=DPIAStage.DEFINE_MITIGATION,
            status=StageStatus.BLOCKED,
            block_reason=f"invalid mitigation measures: {reasons}",
        )

    # Check all non-low risks are covered
    non_low_risks = {
        a.risk_id for a in input_data.risk_assessments
        if a.initial_risk_level not in (RiskLevel.LOW, None)
    }

    mitigated_risks: set[str] = set()
    for mm in measures:
        for rid in mm.risk_ids:
            if rid in non_low_risks:
                mitigated_risks.add(rid)

    uncovered = non_low_risks - mitigated_risks
    if uncovered:
        return StageResult(
            stage=DPIAStage.DEFINE_MITIGATION,
            status=StageStatus.BLOCKED,
            block_reason=f"non-low risk(s) without mitigation: {', '.join(sorted(uncovered))}",
        )

    return StageResult(
        stage=DPIAStage.DEFINE_MITIGATION,
        status=StageStatus.COMPLETED,
        output={"mitigation_measures": measures},
    )


# ---------------------------------------------------------------------------
# Stage 6 Input — RE_EVALUATE_RESIDUAL_RISK
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage6Input:
    """Stage 6 input: re-evaluate residual risk after mitigation."""
    processing_description: ProcessingDescription
    risk_assessments: list[RiskAssessment]
    mitigation_measures: list[MitigationMeasure]


def re_evaluate_residual_risk(input_data: Stage6Input) -> StageResult:
    """
    Stage 6: RE_EVALUATE_RESIDUAL_RISK.

    Computes residual risk level for each risk after applying mitigation measures.

    If any residual_risk_level == CRITICAL, DPO consultation is mandatory (blocking).

    Returns COMPLETED with list of updated RiskAssessment (residual) output.
    """
    from src.protocols.runtime.compliance.gdpr.art35.risk_matrix import RiskAssessmentEngine

    engine = RiskAssessmentEngine()
    residual = engine.assess_residual(
        input_data.risk_assessments,
        input_data.mitigation_measures,
    )

    # Check if DPO consultation is required (any residual critical)
    dpo_required = any(
        r.residual_risk_level == RiskLevel.CRITICAL
        for r in residual
    )

    output = {
        "residual_risk_assessments": residual,
        "dpo_consultation_required": dpo_required,
    }

    return StageResult(
        stage=DPIAStage.RE_EVALUATE_RESIDUAL_RISK,
        status=StageStatus.COMPLETED,
        output=output,
    )


# ---------------------------------------------------------------------------
# Stage 8 Input — ATTEST
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage8Input:
    """Stage 8 input: attestation."""
    processing_activity_id: str
    stage_results: dict  # stage_name (str) → StageResult
    risk_assessments: list[RiskAssessment]
    mitigation_measures: list[MitigationMeasure]
    residual_risks: list[RiskAssessment]
    dpo_opinion: Optional[DPOOpinion]
    overall_assessment: str  # "low_risk" | "medium_risk" | "high_risk"


def attest(input_data: Stage8Input) -> StageResult:
    """
    Stage 8: ATTEST — produce DPIAAttestation artifact.

    Gate: all prior stages COMPLETED and valid.

    Produces the DPIAAttestation artifact which feeds Art 25 as ATTESTATION_EXISTS precondition.

    Returns COMPLETED with DPIAAttestation output, or BLOCKED.
    """
    from datetime import datetime, timezone, timedelta

    # Required stage order for attestation
    required_stages = [
        DPIAStage.DESCRIBE_PROCESSING,
        DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
        DPIAStage.IDENTIFY_RISKS,
        DPIAStage.EVALUATE_RISKS,
        DPIAStage.DEFINE_MITIGATION,
        DPIAStage.RE_EVALUATE_RESIDUAL_RISK,
    ]

    # Check all prior stages completed
    for stage in required_stages:
        result = input_data.stage_results.get(stage.value)
        if result is None:
            return StageResult(
                stage=DPIAStage.ATTEST,
                status=StageStatus.BLOCKED,
                block_reason=f"Stage '{stage.value}' result missing — cannot attest",
            )
        if result.status != StageStatus.COMPLETED:
            return StageResult(
                stage=DPIAStage.ATTEST,
                status=StageStatus.BLOCKED,
                block_reason=f"Stage '{stage.value}' not completed (status={result.status.value})",
            )

    # Verify DPO consultation for critical residual risks
    critical_residual = any(
        r.residual_risk_level == RiskLevel.CRITICAL
        for r in input_data.residual_risks
    )
    if critical_residual:
        if input_data.dpo_opinion is None:
            return StageResult(
                stage=DPIAStage.ATTEST,
                status=StageStatus.BLOCKED,
                block_reason="Critical residual risk requires DPO consultation before attestation",
            )
        if input_data.dpo_opinion.opinion == "objected":
            return StageResult(
                stage=DPIAStage.ATTEST,
                status=StageStatus.BLOCKED,
                block_reason="DPO objection on critical residual risk blocks attestation",
            )

    # All gates passed — produce attestation
    now = datetime.now(timezone.utc)
    window_end = (now + timedelta(days=365)).isoformat()

    attestation = DPIAAttestation(
        attestation_id=f"att_dpia_{input_data.processing_activity_id}_{now.strftime('%Y%m%d%H%M%S')}",
        processing_activity_id=input_data.processing_activity_id,
        stages=input_data.stage_results,
        risk_assessments=tuple(input_data.risk_assessments),
        mitigation_measures=tuple(input_data.mitigation_measures),
        residual_risks=tuple(input_data.residual_risks),
        dpo_opinion=input_data.dpo_opinion,
        overall_assessment=input_data.overall_assessment,
        art25_precondition_met=True,  # Only set True when attestation completes
        assessed_at=now.isoformat(),
        window_end=window_end,
    )

    return StageResult(
        stage=DPIAStage.ATTEST,
        status=StageStatus.COMPLETED,
        output={"attestation": attestation},
    )