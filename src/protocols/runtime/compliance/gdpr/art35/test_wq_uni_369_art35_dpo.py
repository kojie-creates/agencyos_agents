"""
Tests for GDPR Art 35 DPIA DPO Consultation — WQ-UNI-369.
TDD: write tests before implementation.

DPO consultation rules:
  - Advisory for non-Critical residual risks
  - Blocking for Critical residual risks
"""

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.compliance.gdpr.art35.dpo import (
    DPOOpinion,
    DPOConsultationRequest,
    DPOConsultationResult,
    OverrideDPOObjection,
    determine_consultation_requirement,
    request_dpo_consultation,
    evaluate_dpo_consultation_outcome,
    DPO_CONSULTATION_ADVISORY,
    DPO_CONSULTATION_BLOCKING,
    ConsultationRequirement,
)


class TestDPOOpinion:
    """DPOOpinion is already tested in schema tests — additional DPO-specific tests."""

    def test_approved_allows_advancement(self):
        opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            notes="All residual risks acceptable with proposed measures",
        )
        assert opinion.opinion == "approved"

    def test_objected_blocks_for_critical(self):
        opinion = DPOOpinion(
            dpo_id="dpo_002",
            opinion="objected",
            notes="Residual risk remains critical without additional measures",
        )
        assert opinion.opinion == "objected"

    def test_conditional_requires_requirements_met(self):
        opinion = DPOOpinion(
            dpo_id="dpo_003",
            opinion="conditional",
            conditional_requirements=[
                "Implement additional access controls within 30 days",
                "Quarterly DPO review of access logs",
            ],
            notes="Approve if conditions met",
        )
        assert len(opinion.conditional_requirements) == 2


class TestDPOConsultationRequest:
    """DPOConsultationRequest — formal request to DPO."""

    def test_request_creation(self):
        request = DPOConsultationRequest(
            consultation_id="dpo_req_001",
            processing_activity_id="act_001",
            dpo_id="dpo_001",
            residual_risks_summary={"critical": 1, "high": 2, "medium": 3},
            mitigation_summary="Encryption, access controls, monitoring",
            requested_at="2026-04-20T10:00:00Z",
        )
        assert request.consultation_id == "dpo_req_001"
        assert request.residual_risks_summary["critical"] == 1

    def test_consultation_requirement_advisory(self):
        """Non-critical residual risks → advisory consultation."""
        req = ConsultationRequirement(
            processing_activity_id="act_001",
            has_critical_residual_risk=False,
            has_high_residual_risk=True,
        )
        assert req.requirement_type == DPO_CONSULTATION_ADVISORY
        assert req.blocks_attestation is False

    def test_consultation_requirement_blocking(self):
        """Critical residual risk → blocking consultation."""
        req = ConsultationRequirement(
            processing_activity_id="act_002",
            has_critical_residual_risk=True,
            has_high_residual_risk=False,
        )
        assert req.requirement_type == DPO_CONSULTATION_BLOCKING
        assert req.blocks_attestation is True

    def test_advisory_opinion_does_not_block_attestation(self):
        """DPO approved with advisory consultation → attestation allowed."""
        opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            notes="All risks acceptable",
        )
        consultation_result = evaluate_dpo_consultation_outcome(
            opinion=opinion,
            consultation_requirement=ConsultationRequirement(
                processing_activity_id="act_001",
                has_critical_residual_risk=False,
                has_high_residual_risk=True,
            ),
        )
        assert consultation_result.blocked is False
        assert consultation_result.proceed is True

    def test_blocking_objection_blocks_attestation(self):
        """DPO objected with critical residual risk → attestation blocked."""
        opinion = DPOOpinion(
            dpo_id="dpo_002",
            opinion="objected",
            notes="Critical residual risk unmitigated",
        )
        consultation_result = evaluate_dpo_consultation_outcome(
            opinion=opinion,
            consultation_requirement=ConsultationRequirement(
                processing_activity_id="act_001",
                has_critical_residual_risk=True,
                has_high_residual_risk=False,
            ),
        )
        assert consultation_result.blocked is True

    def test_advisory_objection_noted_but_allows_attestation(self):
        """DPO objected on advisory (non-critical) → noted but attestation allowed."""
        opinion = DPOOpinion(
            dpo_id="dpo_003",
            opinion="objected",
            notes="Consider additional safeguards for high-risk processing",
        )
        consultation_result = evaluate_dpo_consultation_outcome(
            opinion=opinion,
            consultation_requirement=ConsultationRequirement(
                processing_activity_id="act_003",
                has_critical_residual_risk=False,
                has_high_residual_risk=True,
            ),
        )
        # Advisory objection is noted but does not block
        assert consultation_result.blocked is False

    def test_conditional_approval_with_requirements_blocks_until_met(self):
        """DPO conditional — blocked until requirements are met."""
        opinion = DPOOpinion(
            dpo_id="dpo_004",
            opinion="conditional",
            conditional_requirements=["monthly audit", "quarterly review"],
            notes="Subject to ongoing monitoring",
        )
        consultation_result = evaluate_dpo_consultation_outcome(
            opinion=opinion,
            consultation_requirement=ConsultationRequirement(
                processing_activity_id="act_004",
                has_critical_residual_risk=False,
                has_high_residual_risk=True,
            ),
        )
        # Conditional with unmet requirements → blocked until requirements satisfied
        assert consultation_result.blocked is True
        assert len(consultation_result.unmet_requirements) == 2


class TestRequestDPOConsultation:
    """request_dpo_consultation() function."""

    def test_creates_consultation_request(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import RiskAssessment, RiskLevel, Likelihood, Severity

        assessments = [
            RiskAssessment(
                risk_id="r1",
                description="Critical risk",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.LIKELY,
                severity=Severity.CRITICAL,
                initial_risk_level=RiskLevel.CRITICAL,
                residual_risk_level=RiskLevel.HIGH,
            ),
            RiskAssessment(
                risk_id="r2",
                description="Low risk",
                affected_data_subjects=["users"],
                likelihood=Likelihood.RARE,
                severity=Severity.MINIMAL,
                initial_risk_level=RiskLevel.LOW,
                residual_risk_level=RiskLevel.LOW,
            ),
        ]

        from src.protocols.runtime.compliance.gdpr.art35.schema import MitigationMeasure

        mitigations = [
            MitigationMeasure(
                measure_id="mm1",
                risk_ids=["r1"],
                description="Encryption",
                owner="security_team",
                evidence_ref="doc://policy.pdf",
                verification_method="audit",
            ),
        ]

        request = request_dpo_consultation(
            processing_activity_id="act_001",
            dpo_id="dpo_001",
            residual_risk_assessments=assessments,
            mitigation_measures=mitigations,
        )

        assert request.processing_activity_id == "act_001"
        assert request.dpo_id == "dpo_001"
        # Critical initial risk → high residual (mitigation applied)
        assert request.residual_risks_summary["high"] == 1
        assert request.residual_risks_summary["low"] == 1


class TestEvaluateDPOConsultationOutcome:
    """evaluate_dpo_consultation_outcome() function."""

    def test_approved_allows_proceed(self):
        opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            notes="",
        )
        req = ConsultationRequirement(
            processing_activity_id="act_001",
            has_critical_residual_risk=False,
            has_high_residual_risk=False,
        )
        result = evaluate_dpo_consultation_outcome(opinion, req)
        assert result.proceed is True
        assert result.blocked is False

    def test_objected_blocks_critical(self):
        opinion = DPOOpinion(
            dpo_id="dpo_002",
            opinion="objected",
            notes="",
        )
        req = ConsultationRequirement(
            processing_activity_id="act_001",
            has_critical_residual_risk=True,
            has_high_residual_risk=False,
        )
        result = evaluate_dpo_consultation_outcome(opinion, req)
        assert result.blocked is True

    def test_objected_does_not_block_non_critical(self):
        opinion = DPOOpinion(
            dpo_id="dpo_003",
            opinion="objected",
            notes="Recommendation to add monitoring",
        )
        req = ConsultationRequirement(
            processing_activity_id="act_001",
            has_critical_residual_risk=False,
            has_high_residual_risk=True,
        )
        result = evaluate_dpo_consultation_outcome(opinion, req)
        assert result.blocked is False
        assert result.dpo_objection_noted is True

    def test_conditional_with_unmet_blocks(self):
        opinion = DPOOpinion(
            dpo_id="dpo_004",
            opinion="conditional",
            conditional_requirements=["measure_x", "measure_y"],
            notes="",
        )
        req = ConsultationRequirement(
            processing_activity_id="act_001",
            has_critical_residual_risk=True,
            has_high_residual_risk=False,
        )
        result = evaluate_dpo_consultation_outcome(opinion, req)
        # Conditional with critical residual → blocked until requirements met
        assert result.blocked is True
        assert len(result.unmet_requirements) == 2


class TestDPOOverride:
    """DPO objection override — exceptional path."""

    def test_override_requires_documented_justification(self):
        """Override of DPO objection requires documented justification and logging."""
        from src.protocols.runtime.compliance.gdpr.art35.dpo import OverrideDPOObjection

        override = OverrideDPOObjection(
            processing_activity_id="act_001",
            original_objection=DPOOpinion(
                dpo_id="dpo_001",
                opinion="objected",
                notes="Critical residual risk unacceptable",
            ),
            overriding_authority="legal_counsel_001",
            justification="Business necessity overrides — documented in legal file XYZ",
            logged_at="2026-04-20T12:00:00Z",
        )

        assert override.processing_activity_id == "act_001"
        assert override.overriding_authority == "legal_counsel_001"
        assert len(override.justification) > 10  # must be substantive

    def test_override_logged_to_immutable_record(self):
        """Override must be logged — this is enforced by DPOConsultationResult."""
        override = OverrideDPOObjection(
            processing_activity_id="act_001",
            original_objection=DPOOpinion(
                dpo_id="dpo_001",
                opinion="objected",
                notes="",
            ),
            overriding_authority="legal_counsel_001",
            justification="Override with documented justification",
            logged_at="2026-04-20T12:00:00Z",
        )

        result = evaluate_dpo_consultation_outcome(
            opinion=override.original_objection,
            consultation_requirement=ConsultationRequirement(
                processing_activity_id="act_001",
                has_critical_residual_risk=True,
                has_high_residual_risk=False,
            ),
            override=override,
        )
        # With override, blocked may be False but override is logged
        assert result.override_logged is True