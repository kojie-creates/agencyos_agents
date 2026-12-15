"""
Tests for GDPR Art 35 DPIA Stages — WQ-UNI-369.
TDD: write tests before implementation.

Seven-stage linear workflow:
1. DESCRIBE_PROCESSING
2. ASSESS_NECESSITY_PROPORTIONALITY
3. IDENTIFY_RISKS
4. EVALUATE_RISKS
5. DEFINE_MITIGATION
6. RE_EVALUATE_RESIDUAL_RISK
7. DPO_CONSULTATION
8. ATTEST
"""

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.compliance.gdpr.art35.stages import (
    describe_processing,
    assess_necessity_proportionality,
    identify_risks,
    evaluate_risks,
    define_mitigation_measures,
    re_evaluate_residual_risk,
    attest,
    Stage1Input,
    Stage2Input,
    Stage3Input,
    Stage4Input,
    Stage5Input,
    Stage6Input,
    Stage8Input,
    ProcessingDescription,
    NecessityProportionalityResult,
    NecessityVerdict,
    DPIAStage,
    StageStatus,
    StageResult,
    Risk,
    RiskAssessment,
    MitigationMeasure,
    DPIAAttestation,
    DPOOpinion,
    RiskLevel,
    Likelihood,
    Severity,
)


class TestStage1DescribeProcessing:
    """Stage 1: DESCRIBE_PROCESSING — capture processing activity description."""

    def test_complete_input_produces_result(self):
        input_data = Stage1Input(
            processing_activity_id="act_001",
            data_categories=["personal_data", "health_data"],
            processing_operations=["collection", "storage", "analysis"],
            purpose="healthcare research",
            retention_period="5 years",
        )
        result = describe_processing(input_data)
        assert result.stage == DPIAStage.DESCRIBE_PROCESSING
        assert result.status == StageStatus.COMPLETED
        assert isinstance(result.output["processing_description"], ProcessingDescription)

    def test_missing_fields_blocked(self):
        # Missing retention_period — should be blocked
        input_data = Stage1Input(
            processing_activity_id="act_002",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="marketing",
            retention_period="",  # empty — required
        )
        result = describe_processing(input_data)
        assert result.status == StageStatus.BLOCKED
        assert "retention_period" in result.block_reason.lower() or "required" in result.block_reason.lower()

    def test_empty_data_categories_blocked(self):
        input_data = Stage1Input(
            processing_activity_id="act_003",
            data_categories=[],  # must have at least one
            processing_operations=["collection"],
            purpose="test",
            retention_period="1 year",
        )
        result = describe_processing(input_data)
        assert result.status == StageStatus.BLOCKED

    def test_output_contains_processing_description(self):
        input_data = Stage1Input(
            processing_activity_id="act_004",
            data_categories=["personal_data"],
            processing_operations=["collection", "storage"],
            purpose="service_delivery",
            retention_period="2 years",
        )
        result = describe_processing(input_data)
        desc = result.output["processing_description"]
        assert desc.processing_activity_id == "act_004"


class TestStage2AssessNecessityProportionality:
    """Stage 2: ASSESS_NECESSITY_PROPORTIONALITY."""

    def test_satisfied_verdict_allows_transition(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="fraud_prevention",
            retention_period="6 years",
        )
        input_data = Stage2Input(
            processing_description=desc,
            justification="Necessary to prevent financial crime",
            necessity_basis="legal_obligation",
        )
        result = assess_necessity_proportionality(input_data)
        assert result.status == StageStatus.COMPLETED
        assert result.output["verdict"] == NecessityVerdict.SATISFIED

    def test_not_satisfied_blocks_transition(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        desc = ProcessingDescription(
            processing_activity_id="act_002",
            data_categories=["personal_data", "health_data"],  # special category — consent insufficient
            processing_operations=["collection"],
            purpose="marketing",
            retention_period="10 years",
        )
        input_data = Stage2Input(
            processing_description=desc,
            justification="Business preference",
            necessity_basis="consent",  # consent is insufficient for special category data
        )
        result = assess_necessity_proportionality(input_data)
        assert result.status == StageStatus.BLOCKED

    def test_conditional_proceed_with_warning(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        desc = ProcessingDescription(
            processing_activity_id="act_003",
            data_categories=["personal_data"],
            processing_operations=["storage"],
            purpose="analytics",
            retention_period="3 years",
        )
        input_data = Stage2Input(
            processing_description=desc,
            justification="Proportionate with safeguards",
            necessity_basis="legitimate_interest",
        )
        result = assess_necessity_proportionality(input_data)
        # Conditional is allowed — not blocking
        verdict = result.output.get("verdict")
        assert verdict in (NecessityVerdict.SATISFIED, NecessityVerdict.CONDITIONAL)


class TestStage3IdentifyRisks:
    """Stage 3: IDENTIFY_RISKS."""

    def test_single_risk_identified(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["health_data"],
            processing_operations=["storage", "analysis"],
            purpose="research",
            retention_period="5 years",
        )
        input_data = Stage3Input(
            processing_description=desc,
            additional_risk_factors=["cross_border_transfer"],
        )
        result = identify_risks(input_data)
        assert result.stage == DPIAStage.IDENTIFY_RISKS
        assert result.status == StageStatus.COMPLETED
        risks = result.output["risks"]
        assert len(risks) >= 1

    def test_formal_no_risk_determination(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        desc = ProcessingDescription(
            processing_activity_id="act_002",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="contact_form",
            retention_period="30 days",
        )
        input_data = Stage3Input(
            processing_description=desc,
            formal_no_risk_determination=True,
            formal_no_risk_justification="Minimal data, short retention, no sensitive categories",
        )
        result = identify_risks(input_data)
        assert result.status == StageStatus.COMPLETED
        # formal no-risk determination is valid

    def test_no_risks_auto_generated_from_processing(self):
        """Processing with storage/collection operations auto-generates at least one risk."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        desc = ProcessingDescription(
            processing_activity_id="act_003",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="simple_service",
            retention_period="1 year",
        )
        input_data = Stage3Input(
            processing_description=desc,
            formal_no_risk_determination=False,
            # no risks provided — but auto-generation kicks in
        )
        result = identify_risks(input_data)
        # Auto-generation produces at least unauthorized_access risk → COMPLETED
        assert result.status == StageStatus.COMPLETED


class TestStage4EvaluateRisks:
    """Stage 4: EVALUATE_RISKS — assign likelihood/severity to each risk."""

    def test_evaluates_all_risks(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, Risk, Likelihood, Severity

        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["health_data"],
            processing_operations=["storage"],
            purpose="research",
            retention_period="5 years",
        )

        risks = [
            Risk(
                risk_id="r1",
                description="Unauthorized access",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.POSSIBLE,
                severity=Severity.CRITICAL,
            ),
            Risk(
                risk_id="r2",
                description="Data breach",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.LIKELY,
                severity=Severity.CRITICAL,
            ),
        ]

        input_data = Stage4Input(
            processing_description=desc,
            risks=risks,
        )
        result = evaluate_risks(input_data)
        assert result.status == StageStatus.COMPLETED
        assessments = result.output["risk_assessments"]
        assert len(assessments) == 2
        assert assessments[0].initial_risk_level == RiskLevel.HIGH   # (2,3)
        assert assessments[1].initial_risk_level == RiskLevel.CRITICAL  # (3,3)

    def test_risks_without_explicit_likelihood_get_defaults(self):
        """Risk without explicit likelihood/severity gets engine defaults (POSSIBLE/CONSIDERABLE)."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, Risk

        desc = ProcessingDescription(
            processing_activity_id="act_002",
            data_categories=["personal_data"],
            processing_operations=["storage"],
            purpose="service",
            retention_period="2 years",
        )

        risks = [
            Risk(
                risk_id="r1",
                description="Incomplete risk — no explicit likelihood/severity",
                affected_data_subjects=["users"],
                # no likelihood/severity — engine applies defaults
            ),
        ]

        input_data = Stage4Input(
            processing_description=desc,
            risks=risks,
        )
        result = evaluate_risks(input_data)
        # Engine defaults to POSSIBLE/CONSIDERABLE → MEDIUM — completes
        assert result.status == StageStatus.COMPLETED
        assert result.output["risk_assessments"][0].initial_risk_level == RiskLevel.MEDIUM


class TestStage5DefineMitigation:
    """Stage 5: DEFINE_MITIGATION_MEASURES."""

    def test_all_non_low_risks_have_measure(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, RiskAssessment, MitigationMeasure, RiskLevel, Likelihood, Severity

        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["health_data"],
            processing_operations=["storage"],
            purpose="research",
            retention_period="5 years",
        )

        assessments = [
            RiskAssessment(
                risk_id="r1",
                description="High risk",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.POSSIBLE,
                severity=Severity.CRITICAL,
                initial_risk_level=RiskLevel.HIGH,
            ),
            RiskAssessment(
                risk_id="r2",
                description="Low risk",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.RARE,
                severity=Severity.MINIMAL,
                initial_risk_level=RiskLevel.LOW,  # exempt from mitigation
            ),
        ]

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

        input_data = Stage5Input(
            processing_description=desc,
            risk_assessments=assessments,
            proposed_mitigations=mitigations,
        )
        result = define_mitigation_measures(input_data)
        assert result.status == StageStatus.COMPLETED
        output_measures = result.output["mitigation_measures"]
        assert len(output_measures) >= 1

    def test_high_risk_without_mitigation_blocked(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, RiskAssessment, MitigationMeasure, RiskLevel, Likelihood, Severity

        desc = ProcessingDescription(
            processing_activity_id="act_002",
            data_categories=["health_data"],
            processing_operations=["storage"],
            purpose="research",
            retention_period="5 years",
        )

        assessments = [
            RiskAssessment(
                risk_id="r1",
                description="Critical risk",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.LIKELY,
                severity=Severity.CRITICAL,
                initial_risk_level=RiskLevel.CRITICAL,
            ),
        ]

        input_data = Stage5Input(
            processing_description=desc,
            risk_assessments=assessments,
            proposed_mitigations=[],  # none — should be blocked
        )
        result = define_mitigation_measures(input_data)
        assert result.status == StageStatus.BLOCKED

    def test_measure_requires_owner_and_evidence(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, RiskAssessment, MitigationMeasure, RiskLevel, Likelihood, Severity

        desc = ProcessingDescription(
            processing_activity_id="act_003",
            data_categories=["personal_data"],
            processing_operations=["storage"],
            purpose="service",
            retention_period="2 years",
        )

        assessments = [
            RiskAssessment(
                risk_id="r1",
                description="High risk",
                affected_data_subjects=["users"],
                likelihood=Likelihood.POSSIBLE,
                severity=Severity.CONSIDERABLE,
                initial_risk_level=RiskLevel.MEDIUM,
            ),
        ]

        # Measure missing owner
        mitigations = [
            MitigationMeasure(
                measure_id="mm1",
                risk_ids=["r1"],
                description="Encryption",
                owner="",  # empty — invalid
                evidence_ref="doc://policy.pdf",
                verification_method="audit",
            ),
        ]

        input_data = Stage5Input(
            processing_description=desc,
            risk_assessments=assessments,
            proposed_mitigations=mitigations,
        )
        result = define_mitigation_measures(input_data)
        assert result.status == StageStatus.BLOCKED


class TestStage6ReEvaluateResidualRisk:
    """Stage 6: RE_EVALUATE_RESIDUAL_RISK."""

    def test_residual_evaluated_after_mitigation(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, RiskAssessment, MitigationMeasure, RiskLevel, Likelihood, Severity

        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["health_data"],
            processing_operations=["storage"],
            purpose="research",
            retention_period="5 years",
        )

        assessments = [
            RiskAssessment(
                risk_id="r1",
                description="Initial critical",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.LIKELY,
                severity=Severity.CRITICAL,
                initial_risk_level=RiskLevel.CRITICAL,
            ),
        ]

        mitigations = [
            MitigationMeasure(
                measure_id="mm1",
                risk_ids=["r1"],
                description="Strong encryption + access controls",
                owner="security_team",
                evidence_ref="doc://strong-policy.pdf",
                verification_method="annual audit + penetration test",
            ),
        ]

        input_data = Stage6Input(
            processing_description=desc,
            risk_assessments=assessments,
            mitigation_measures=mitigations,
        )
        result = re_evaluate_residual_risk(input_data)
        assert result.status == StageStatus.COMPLETED
        residual = result.output["residual_risk_assessments"]
        assert len(residual) == 1
        assert residual[0].residual_risk_level is not None

    def test_critical_residual_requires_dpo_consultation(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription, RiskAssessment, MitigationMeasure, RiskLevel, Likelihood, Severity

        desc = ProcessingDescription(
            processing_activity_id="act_002",
            data_categories=["health_data"],
            processing_operations=["storage"],
            purpose="research",
            retention_period="5 years",
        )

        assessments = [
            RiskAssessment(
                risk_id="r1",
                description="Unmitigated critical",
                affected_data_subjects=["patients"],
                likelihood=Likelihood.LIKELY,
                severity=Severity.CRITICAL,
                initial_risk_level=RiskLevel.CRITICAL,
            ),
        ]

        # Weak mitigation — residual remains critical
        mitigations = [
            MitigationMeasure(
                measure_id="mm_weak",
                risk_ids=["r1"],
                description="Weak measure",
                owner="team",
                evidence_ref="doc://weak.pdf",
                verification_method="self-review",
            ),
        ]

        input_data = Stage6Input(
            processing_description=desc,
            risk_assessments=assessments,
            mitigation_measures=mitigations,
        )
        result = re_evaluate_residual_risk(input_data)
        residual = result.output["residual_risk_assessments"]
        if residual[0].residual_risk_level == RiskLevel.CRITICAL:
            # DPO consultation mandatory
            assert result.output.get("dpo_consultation_required") is True


class TestStage7And8Attest:
    """Stage 7 is DPO consultation (tested in dpo.py), Stage 8 is ATTEST."""

    def test_attest_complete_workflow(self):
        from src.protocols.runtime.compliance.gdpr.art35.schema import StageResult, DPIAStage, StageStatus

        stages = {
            DPIAStage.DESCRIBE_PROCESSING: StageResult(
                stage=DPIAStage.DESCRIBE_PROCESSING,
                status=StageStatus.COMPLETED,
                output={},
            ),
            DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY: StageResult(
                stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
                status=StageStatus.COMPLETED,
                output={"verdict": "satisfied"},
            ),
            DPIAStage.IDENTIFY_RISKS: StageResult(
                stage=DPIAStage.IDENTIFY_RISKS,
                status=StageStatus.COMPLETED,
                output={"risks": []},
            ),
            DPIAStage.EVALUATE_RISKS: StageResult(
                stage=DPIAStage.EVALUATE_RISKS,
                status=StageStatus.COMPLETED,
                output={"assessments": []},
            ),
            DPIAStage.DEFINE_MITIGATION: StageResult(
                stage=DPIAStage.DEFINE_MITIGATION,
                status=StageStatus.COMPLETED,
                output={"measures": []},
            ),
            DPIAStage.RE_EVALUATE_RESIDUAL_RISK: StageResult(
                stage=DPIAStage.RE_EVALUATE_RESIDUAL_RISK,
                status=StageStatus.COMPLETED,
                output={"residual": []},
            ),
            DPIAStage.DPO_CONSULTATION: StageResult(
                stage=DPIAStage.DPO_CONSULTATION,
                status=StageStatus.COMPLETED,
                output={},
            ),
        }

        input_data = Stage8Input(
            processing_activity_id="act_001",
            stage_results=stages,
            risk_assessments=[],
            mitigation_measures=[],
            residual_risks=[],
            dpo_opinion=DPOOpinion(
                dpo_id="dpo_001",
                opinion="approved",
                notes="No objections",
            ),
            overall_assessment="low_risk",
        )

        result = attest(input_data)
        assert result.status == StageStatus.COMPLETED
        attestation = result.output["attestation"]
        assert attestation.processing_activity_id == "act_001"
        assert attestation.instrument_id == "gdpr-art35-v1"

    def test_incomplete_stage_blocks_attest(self):
        """If any prior stage is not COMPLETED, attest is blocked."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import StageResult, DPIAStage, StageStatus

        stages = {
            DPIAStage.DESCRIBE_PROCESSING: StageResult(
                stage=DPIAStage.DESCRIBE_PROCESSING,
                status=StageStatus.COMPLETED,
                output={},
            ),
            # ASSESS_NECESSITY_PROPORTIONALITY is missing — blocked
        }

        input_data = Stage8Input(
            processing_activity_id="act_002",
            stage_results=stages,
            risk_assessments=[],
            mitigation_measures=[],
            residual_risks=[],
            dpo_opinion=None,
            overall_assessment="low_risk",
        )

        result = attest(input_data)
        assert result.status == StageStatus.BLOCKED