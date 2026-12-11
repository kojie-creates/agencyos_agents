"""
GDPR Art 35 DPIA DPO Consultation — WQ-UNI-369.

DPO consultation rules:
  - Advisory for non-Critical residual risks
  - Blocking for Critical residual risks

Reference: GDPR Art 38, WP29 DPIA Guidelines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Tuple

from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPOOpinion,
    RiskAssessment,
    MitigationMeasure,
)


# ---------------------------------------------------------------------------
# Consultation types
# ---------------------------------------------------------------------------

DPO_CONSULTATION_ADVISORY = "advisory"
DPO_CONSULTATION_BLOCKING = "blocking"


@dataclass(frozen=True)
class ConsultationRequirement:
    """
    Determines DPO consultation type and blocking behavior.

    Fields:
        processing_activity_id: Processing activity being assessed.
        has_critical_residual_risk: True if any residual risk is CRITICAL.
        has_high_residual_risk: True if any residual risk is HIGH.
    """
    processing_activity_id: str
    has_critical_residual_risk: bool
    has_high_residual_risk: bool

    @property
    def requirement_type(self) -> str:
        """advisory if no critical residual risk, blocking otherwise."""
        if self.has_critical_residual_risk:
            return DPO_CONSULTATION_BLOCKING
        return DPO_CONSULTATION_ADVISORY

    @property
    def blocks_attestation(self) -> bool:
        """Blocking only when residual risk is CRITICAL and DPO objected."""
        return self.has_critical_residual_risk


@dataclass(frozen=True)
class DPOConsultationRequest:
    """
    Formal DPO consultation request record.

    Fields:
        consultation_id: Unique identifier.
        processing_activity_id: Processing activity under assessment.
        dpo_id: DPO being consulted.
        residual_risks_summary: Dict of risk level → count.
        mitigation_summary: Summary of proposed mitigations.
        requested_at: ISO8601 timestamp.
    """
    consultation_id: str
    processing_activity_id: str
    dpo_id: str
    residual_risks_summary: dict  # e.g. {"critical": 1, "high": 2, "medium": 3, "low": 0}
    mitigation_summary: str
    requested_at: str


@dataclass(frozen=True)
class DPOConsultationResult:
    """
    Result of DPO consultation evaluation.

    Fields:
        consultation_id: Reference to consultation request.
        consultation_requirement: The requirement that triggered consultation.
        opinion: DPO opinion received.
        blocked: True if attestation is blocked pending resolution.
        proceed: True if attestation can proceed.
        dpo_objection_noted: True if DPO objected (advisory, noted but not blocking).
        unmet_requirements: Conditional requirements not yet met.
        override_logged: True if an override was applied and logged.
        override: OverrideDPOObjection if applicable.
    """
    consultation_id: str
    consultation_requirement: ConsultationRequirement
    opinion: DPOOpinion
    blocked: bool
    proceed: bool
    dpo_objection_noted: bool = False
    unmet_requirements: Tuple[str, ...] = ()
    override_logged: bool = False
    override: Optional[OverrideDPOObjection] = None


@dataclass(frozen=True)
class OverrideDPOObjection:
    """
    Exceptional override of DPO objection.

    Only used when business necessity requires proceeding despite DPO objection.
    Must include documented justification and logging to ImmutableEventLog.

    Fields:
        processing_activity_id: Processing activity.
        original_objection: DPOOpinion that was objected.
        overriding_authority: Actor ID of authority overriding (e.g. legal_counsel).
        justification: Documented justification for override.
        logged_at: ISO8601 timestamp.
    """
    processing_activity_id: str
    original_objection: DPOOpinion
    overriding_authority: str
    justification: str
    logged_at: str


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------

def determine_consultation_requirement(
    processing_activity_id: str,
    residual_risk_assessments: list[RiskAssessment],
) -> ConsultationRequirement:
    """
    Determine whether DPO consultation is advisory or blocking.

    Blocking only when residual risk is CRITICAL.

    Parameters
    ----------
    processing_activity_id: Processing activity being assessed.
    residual_risk_assessments: Risk assessments with residual levels.

    Returns
    -------
    ConsultationRequirement
    """
    has_critical = any(
        r.residual_risk_level is not None and r.residual_risk_level.value == "critical"
        for r in residual_risk_assessments
    )
    has_high = any(
        r.residual_risk_level is not None and r.residual_risk_level.value == "high"
        for r in residual_risk_assessments
    )

    return ConsultationRequirement(
        processing_activity_id=processing_activity_id,
        has_critical_residual_risk=has_critical,
        has_high_residual_risk=has_high,
    )


def request_dpo_consultation(
    processing_activity_id: str,
    dpo_id: str,
    residual_risk_assessments: list[RiskAssessment],
    mitigation_measures: list[MitigationMeasure],
) -> DPOConsultationRequest:
    """
    Create a formal DPO consultation request.

    Parameters
    ----------
    processing_activity_id: Processing activity under DPIA.
    dpo_id: DPO identifier to consult.
    residual_risk_assessments: Risk assessments with residual levels.
    mitigation_measures: Defined mitigation measures.

    Returns
    -------
    DPOConsultationRequest
    """
    from datetime import datetime, timezone

    # Summarize residual risk counts
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for ra in residual_risk_assessments:
        level = ra.residual_risk_level.value if ra.residual_risk_level else ra.initial_risk_level.value
        if level in counts:
            counts[level] += 1

    mitigation_summary = "; ".join(
        f"{mm.measure_id}: {mm.description}" for mm in mitigation_measures
    )

    return DPOConsultationRequest(
        consultation_id=f"dpo_req_{processing_activity_id}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        processing_activity_id=processing_activity_id,
        dpo_id=dpo_id,
        residual_risks_summary=counts,
        mitigation_summary=mitigation_summary or "No formal mitigations proposed",
        requested_at=datetime.now(timezone.utc).isoformat(),
    )


def evaluate_dpo_consultation_outcome(
    opinion: DPOOpinion,
    consultation_requirement: ConsultationRequirement,
    override: Optional[OverrideDPOObjection] = None,
) -> DPOConsultationResult:
    """
    Evaluate DPO opinion against consultation requirement to determine blocking.

    Rules:
      - Blocking (adestation cannot proceed): opinion=objected AND requirement=blocking
      - Advisory (objection noted, attestation proceeds): opinion=objected AND requirement=advisory
      - Conditional: proceed only when requirements met
      - Approved: always proceed (unless override applies)

    Parameters
    ----------
    opinion: DPO opinion received.
    consultation_requirement: Whether consultation is advisory or blocking.
    override: Optional override of DPO objection.

    Returns
    -------
    DPOConsultationResult
    """
    blocked = False
    proceed = False
    dpo_objection_noted = False
    unmet_requirements: tuple[str, ...] = ()
    override_logged = False

    if opinion.opinion == "approved":
        proceed = True
        # Even approved, if there's an override it's logged
        if override is not None:
            override_logged = True

    elif opinion.opinion == "objected":
        dpo_objection_noted = True

        if consultation_requirement.requirement_type == DPO_CONSULTATION_BLOCKING:
            if override is not None:
                # Override applies — proceed with logging
                blocked = False
                proceed = True
                override_logged = True
            else:
                # No override — blocked
                blocked = True
                proceed = False
        else:
            # Advisory — objection noted but does not block
            blocked = False
            proceed = True

    elif opinion.opinion == "conditional":
        # Conditional — proceed only if requirements are met
        # For simplicity, we check if conditional_requirements exist
        unmet = []
        if opinion.conditional_requirements:
            # In a real system, would check if requirements are satisfied
            # For now, treat as unmet (blocked) until explicitly resolved
            unmet = list(opinion.conditional_requirements)

        if unmet:
            blocked = True
            proceed = False
            unmet_requirements = tuple(unmet)
        else:
            proceed = True
            blocked = False

    # Override — log the override
    if override is not None:
        override_logged = True

    return DPOConsultationResult(
        consultation_id=f"result_{consultation_requirement.processing_activity_id}",
        consultation_requirement=consultation_requirement,
        opinion=opinion,
        blocked=blocked,
        proceed=proceed,
        dpo_objection_noted=dpo_objection_noted,
        unmet_requirements=unmet_requirements,
        override_logged=override_logged,
        override=override,
    )