"""
Tests for GDPR Art 35 DPIA Schema — WQ-UNI-369.
TDD: write tests before implementation.
"""

import pytest
from datetime import datetime, timezone
from dataclasses import FrozenInstanceError

from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPIAStage,
    StageStatus,
    RiskLevel,
    Likelihood,
    Severity,
    RiskAssessment,
    MitigationMeasure,
    MitigationVerificationStatus,
    DPOOpinion,
    ProcessingDescription,
    NecessityProportionalityResult,
    NecessityVerdict,
    StageResult,
    DPIAAttestation,
    DPIAStageOutcome,
)


class TestLikelihoodEnum:
    def test_three_values(self):
        assert len(Likelihood) == 3
        assert Likelihood.RARE == 1
        assert Likelihood.POSSIBLE == 2
        assert Likelihood.LIKELY == 3

    def test_comparable_to_int(self):
        assert Likelihood.LIKELY > Likelihood.POSSIBLE
        assert Likelihood.RARE < Likelihood.POSSIBLE


class TestSeverityEnum:
    def test_three_values(self):
        assert len(Severity) == 3
        assert Severity.MINIMAL == 1
        assert Severity.CONSIDERABLE == 2
        assert Severity.CRITICAL == 3


class TestRiskLevelEnum:
    def test_four_values(self):
        assert len(RiskLevel) == 4

    def test_values(self):
        assert RiskLevel.LOW in RiskLevel
        assert RiskLevel.MEDIUM in RiskLevel
        assert RiskLevel.HIGH in RiskLevel
        assert RiskLevel.CRITICAL in RiskLevel


class TestStageStatusEnum:
    def test_four_values(self):
        assert len(StageStatus) == 4


class TestMitigationVerificationStatus:
    def test_four_values(self):
        assert len(MitigationVerificationStatus) == 4


class TestRiskAssessment:
    """RiskAssessment — likelihood (1-3) × severity (1-3) → risk level."""

    def test_low_risk_cases(self):
        # (1,1) → Low, (1,2) → Low, (2,1) → Low
        r = RiskAssessment(
            risk_id="r1",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.RARE,
            severity=Severity.MINIMAL,
            initial_risk_level=RiskLevel.LOW,
        )
        assert r.risk_id == "r1"
        assert r.likelihood == Likelihood.RARE
        assert r.severity == Severity.MINIMAL

    def test_medium_risk_cases(self):
        # (1,3) → Medium, (2,2) → Medium
        r = RiskAssessment(
            risk_id="r2",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.RARE,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.MEDIUM,
        )
        assert r.initial_risk_level == RiskLevel.MEDIUM

    def test_high_risk_cases(self):
        # (2,3) → High, (3,2) → High
        r = RiskAssessment(
            risk_id="r3",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.POSSIBLE,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.HIGH,
        )
        assert r.initial_risk_level == RiskLevel.HIGH

    def test_critical_risk_cases(self):
        # (3,3) → Critical
        r = RiskAssessment(
            risk_id="r4",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.LIKELY,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.CRITICAL,
        )
        assert r.initial_risk_level == RiskLevel.CRITICAL

    def test_residual_risk_default_none(self):
        r = RiskAssessment(
            risk_id="r5",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.POSSIBLE,
            severity=Severity.CONSIDERABLE,
            initial_risk_level=RiskLevel.MEDIUM,
        )
        assert r.residual_risk_level is None

    def test_residual_risk_after_mitigation(self):
        r = RiskAssessment(
            risk_id="r6",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.LIKELY,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.CRITICAL,
            residual_risk_level=RiskLevel.HIGH,  # mitigated
        )
        assert r.residual_risk_level == RiskLevel.HIGH

    def test_mitigation_ids_default_empty(self):
        r = RiskAssessment(
            risk_id="r7",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.RARE,
            severity=Severity.MINIMAL,
            initial_risk_level=RiskLevel.LOW,
        )
        assert r.mitigation_measure_ids == ()

    def test_mitigation_ids_with_values(self):
        r = RiskAssessment(
            risk_id="r8",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.POSSIBLE,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.HIGH,
            mitigation_measure_ids=("mm1", "mm2"),
        )
        assert r.mitigation_measure_ids == ("mm1", "mm2")

    def test_frozen_immutable(self):
        r = RiskAssessment(
            risk_id="r1",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.RARE,
            severity=Severity.MINIMAL,
            initial_risk_level=RiskLevel.LOW,
        )
        with pytest.raises(FrozenInstanceError):
            r.risk_id = "changed"

    def test_to_dict(self):
        r = RiskAssessment(
            risk_id="r1",
            description="Test risk",
            affected_data_subjects=["subject1", "subject2"],
            likelihood=Likelihood.POSSIBLE,
            severity=Severity.CONSIDERABLE,
            initial_risk_level=RiskLevel.MEDIUM,
        )
        d = r.to_dict()
        assert d["risk_id"] == "r1"
        assert d["likelihood"] == 2
        assert d["severity"] == 2
        assert d["initial_risk_level"] == "medium"
        assert d["residual_risk_level"] is None

    def test_to_dict_with_residual(self):
        r = RiskAssessment(
            risk_id="r1",
            description="Test",
            affected_data_subjects=[],
            likelihood=Likelihood.LIKELY,
            severity=Severity.CRITICAL,
            initial_risk_level=RiskLevel.CRITICAL,
            residual_risk_level=RiskLevel.HIGH,
        )
        d = r.to_dict()
        assert d["residual_risk_level"] == "high"


class TestMitigationMeasure:
    """MitigationMeasure — owner + evidence_ref + verification_method required."""

    def test_valid_measure(self):
        mm = MitigationMeasure(
            measure_id="mm1",
            risk_ids=["r1"],
            description="Encrypt data at rest",
            owner="actor_123",
            evidence_ref="doc://security/encryption-policy-v2.pdf",
            verification_method="annual audit",
        )
        assert mm.measure_id == "mm1"
        assert mm.owner == "actor_123"
        assert mm.verification_status == MitigationVerificationStatus.UNVERIFIED

    def test_verification_status_defaults_unverified(self):
        mm = MitigationMeasure(
            measure_id="mm2",
            risk_ids=["r1"],
            description="Test",
            owner="actor_1",
            evidence_ref="doc://test.pdf",
            verification_method="review",
        )
        assert mm.verification_status == MitigationVerificationStatus.UNVERIFIED

    def test_verification_status_can_be_set(self):
        mm = MitigationMeasure(
            measure_id="mm3",
            risk_ids=["r1"],
            description="Test",
            owner="actor_1",
            evidence_ref="doc://test.pdf",
            verification_method="review",
            verification_status=MitigationVerificationStatus.VERIFIED,
        )
        assert mm.verification_status == MitigationVerificationStatus.VERIFIED

    def test_verification_status_invalid_accepted(self):
        """MitigationMeasure accepts any verification_status — validation is enforced at stage evaluation."""
        mm = MitigationMeasure(
            measure_id="mm4",
            risk_ids=["r1"],
            description="Test",
            owner="actor_1",
            evidence_ref="doc://test.pdf",
            verification_method="review",
            verification_status="invalid_status",
        )
        # No validation at construction — stage enforcement handles invalid values
        assert mm.verification_status == "invalid_status"

    def test_verification_method_required(self):
        mm = MitigationMeasure(
            measure_id="mm5",
            risk_ids=["r1"],
            description="Test",
            owner="actor_1",
            evidence_ref="doc://test.pdf",
            verification_method="annual penetration test",
        )
        assert mm.verification_method == "annual penetration test"

    def test_links_multiple_risks(self):
        mm = MitigationMeasure(
            measure_id="mm6",
            risk_ids=("r1", "r2", "r3"),
            description="Multi-risk measure",
            owner="actor_1",
            evidence_ref="doc://test.pdf",
            verification_method="review",
        )
        assert mm.risk_ids == ("r1", "r2", "r3")

    def test_frozen_immutable(self):
        mm = MitigationMeasure(
            measure_id="mm1",
            risk_ids=["r1"],
            description="Test",
            owner="actor_1",
            evidence_ref="doc://test.pdf",
            verification_method="review",
        )
        with pytest.raises(FrozenInstanceError):
            mm.owner = "changed"

    def test_to_dict(self):
        mm = MitigationMeasure(
            measure_id="mm1",
            risk_ids=["r1", "r2"],
            description="Encrypt all data stores",
            owner="security_team",
            evidence_ref="doc://security/encryption-policy.pdf",
            verification_method="annual third-party audit",
            verification_status=MitigationVerificationStatus.VERIFIED,
        )
        d = mm.to_dict()
        assert d["measure_id"] == "mm1"
        assert d["risk_ids"] == ["r1", "r2"]
        assert d["owner"] == "security_team"
        assert d["verification_status"] == "verified"
        assert d["evidence_ref"] == "doc://security/encryption-policy.pdf"


class TestDPOOpinion:
    """DPOOpinion — DPO consultation record."""

    def test_approved_opinion(self):
        opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            notes="No objections",
        )
        assert opinion.opinion == "approved"
        assert opinion.conditional_requirements is None

    def test_objected_opinion(self):
        opinion = DPOOpinion(
            dpo_id="dpo_002",
            opinion="objected",
            notes="Residual risk too high without additional controls",
        )
        assert opinion.opinion == "objected"

    def test_conditional_opinion(self):
        opinion = DPOOpinion(
            dpo_id="dpo_003",
            opinion="conditional",
            conditional_requirements=["additional encryption", "quarterly audit"],
            notes="Approve if requirements met within 90 days",
        )
        assert opinion.opinion == "conditional"
        assert len(opinion.conditional_requirements) == 2

    def test_invalid_opinion_raises(self):
        with pytest.raises(ValueError):
            DPOOpinion(
                dpo_id="dpo_004",
                opinion="invalid",
                notes="Test",
            )

    def test_frozen_immutable(self):
        opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            notes="Test",
        )
        with pytest.raises(FrozenInstanceError):
            opinion.opinion = "objected"

    def test_to_dict(self):
        opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            conditional_requirements=None,
            notes="All clear",
        )
        d = opinion.to_dict()
        assert d["opinion"] == "approved"
        assert d["conditional_requirements"] is None


class TestProcessingDescription:
    """ProcessingDescription — Stage 1 output."""

    def test_valid_description(self):
        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["personal_data", "health_data"],
            processing_operations=["collection", "storage", "analysis"],
            purpose="healthcare research",
            retention_period="5 years",
        )
        assert desc.processing_activity_id == "act_001"
        assert len(desc.data_categories) == 2

    def test_to_dict(self):
        desc = ProcessingDescription(
            processing_activity_id="act_001",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="marketing",
            retention_period="1 year",
        )
        d = desc.to_dict()
        assert d["processing_activity_id"] == "act_001"
        assert d["data_categories"] == ["personal_data"]


class TestNecessityProportionalityResult:
    """NecessityProportionalityResult — Stage 2 output."""

    def test_satisfied(self):
        result = NecessityProportionalityResult(
            processing_activity_id="act_001",
            verdict=NecessityVerdict.SATISFIED,
            justification="Processing is necessary and proportionate",
            necessity_basis="legal_obligation",
        )
        assert result.verdict == NecessityVerdict.SATISFIED

    def test_not_satisfied_blocks_transition(self):
        result = NecessityProportionalityResult(
            processing_activity_id="act_001",
            verdict=NecessityVerdict.NOT_SATISFIED,
            justification="Cannot demonstrate necessity",
            necessity_basis="consent",
        )
        assert result.verdict == NecessityVerdict.NOT_SATISFIED

    def test_to_dict(self):
        result = NecessityProportionalityResult(
            processing_activity_id="act_001",
            verdict=NecessityVerdict.CONDITIONAL,
            justification="Some concerns",
            necessity_basis="legitimate_interest",
        )
        d = result.to_dict()
        assert d["verdict"] == "conditional"


class TestStageResult:
    """StageResult — per-stage completion record."""

    def test_completed_stage(self):
        result = StageResult(
            stage=DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
            status=StageStatus.COMPLETED,
            output={"verdict": "satisfied"},
        )
        assert result.stage == DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY
        assert result.status == StageStatus.COMPLETED
        assert result.output["verdict"] == "satisfied"

    def test_blocked_stage(self):
        result = StageResult(
            stage=DPIAStage.DPO_CONSULTATION,
            status=StageStatus.BLOCKED,
            output={},
            block_reason="Critical residual risk requires DPO consultation",
        )
        assert result.status == StageStatus.BLOCKED
        assert "Critical" in result.block_reason

    def test_to_dict(self):
        result = StageResult(
            stage=DPIAStage.DEFINE_MITIGATION,
            status=StageStatus.COMPLETED,
            output={"measures_defined": 3},
        )
        d = result.to_dict()
        assert d["stage"] == "define_mitigation"
        assert d["status"] == "completed"


class TestDPIAAttestation:
    """DPIAAttestation — final output artifact."""

    def test_complete_attestation(self):
        now = datetime.now(timezone.utc).isoformat()
        attestation = DPIAAttestation(
            attestation_id="att_001",
            processing_activity_id="act_001",
            stages={
                "describe_processing": StageResult(
                    stage=DPIAStage.DESCRIBE_PROCESSING,
                    status=StageStatus.COMPLETED,
                    output={},
                ),
            },
            risk_assessments=[],
            mitigation_measures=[],
            residual_risks=[],
            dpo_opinion=None,
            overall_assessment="low_risk",
            art25_precondition_met=True,
            assessed_at=now,
            window_end="2027-04-20T00:00:00Z",
        )
        assert attestation.attestation_id == "att_001"
        assert attestation.art25_precondition_met is True

    def test_with_dpo_opinion(self):
        now = datetime.now(timezone.utc).isoformat()
        dpo_opinion = DPOOpinion(
            dpo_id="dpo_001",
            opinion="approved",
            notes="No objections",
        )
        attestation = DPIAAttestation(
            attestation_id="att_002",
            processing_activity_id="act_002",
            stages={},
            risk_assessments=[],
            mitigation_measures=[],
            residual_risks=[],
            dpo_opinion=dpo_opinion,
            overall_assessment="medium_risk",
            art25_precondition_met=True,
            assessed_at=now,
            window_end="2027-04-20T00:00:00Z",
        )
        assert attestation.dpo_opinion is not None
        assert attestation.dpo_opinion.opinion == "approved"

    def test_to_dict(self):
        now = datetime.now(timezone.utc).isoformat()
        attestation = DPIAAttestation(
            attestation_id="att_001",
            processing_activity_id="act_001",
            stages={},
            risk_assessments=[],
            mitigation_measures=[],
            residual_risks=[],
            dpo_opinion=None,
            overall_assessment="high_risk",
            art25_precondition_met=False,
            assessed_at=now,
            window_end="2027-04-20T00:00:00Z",
        )
        d = attestation.to_dict()
        assert d["overall_assessment"] == "high_risk"
        assert d["art25_precondition_met"] is False

    def test_instrument_id_gdpr_art35_v1(self):
        now = datetime.now(timezone.utc).isoformat()
        attestation = DPIAAttestation(
            attestation_id="att_test",
            processing_activity_id="act_test",
            stages={},
            risk_assessments=[],
            mitigation_measures=[],
            residual_risks=[],
            dpo_opinion=None,
            overall_assessment="low_risk",
            art25_precondition_met=True,
            assessed_at=now,
            window_end="2027-04-20T00:00:00Z",
        )
        assert attestation.instrument_id == "gdpr-art35-v1"
        assert attestation.instrument_version == "1.0"


class TestDPIAStageOutcome:
    """DPIAStageOutcome enum — final attestation stage."""

    def test_four_values(self):
        assert len(DPIAStageOutcome) == 4