# coding: utf-8
"""
WQ-UNI-213 — LGPD RIPD Module Tests

Tests for the RIPD schema, workflow engine, and package builder
implementation for LGPD Art 38 + ANPD Res 19/2024.

Covers:
    - RIPD schema validation (LGPD article citations)
    - Risk assessment with residual risk computation
    - Mitigation legal basis validation
    - Data flow mapping with DataClass enum
    - DPO sign-off state machine transitions
    - RIPD package assembly (RIPD-only and RIPD+AIA co-containment)
    - JSON/PDF export

Regulatory basis:
    - LGPD Art 38 (RIPD mandatory)
    - ANPD Resolution 19/2024 (RIPD content and format)
    - LGPD Art 7 (legal basis), Art 20 (automated decisions)
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.brazil.ripd_schema import (
    RIPDReport,
    RIPDStatus,
    RIPDReportType,
    RIPDRiskAssessment,
    RIPDMitigationMeasure,
    RIPDDataFlowMapping,
    RIPDAutomatedDecisionImpact,
    RIPDRiskCategory,
    RIPDRiskLevel,
    MitigationStatus,
    RIPDPackage,
    RIPDSchemaValidator,
)
from src.protocols.runtime.compliance.brazil.ripd_engine import RIPDWorkflowEngine
from src.protocols.runtime.compliance.brazil.ripd_package_builder import RIPDPackageBuilder
from src.protocols.runtime.compliance.invariant.data_classification_registry import DataClass


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_mitigation() -> RIPDMitigationMeasure:
    """Create a sample mitigation measure for testing."""
    return RIPDMitigationMeasure(
        measure_id="mit-001",
        description="Implement encryption for all PII data at rest and in transit",
        measure_type="technical",
        status=MitigationStatus.OPERATIONAL,
        lgpd_legal_basis="LGPD Art. 46",
        security_control_ref="ctrl-enc-001",
        reduces_probability=True,
        reduces_impact=True,
        effectiveness_evidence="Security audit passed Q4 2025",
        implemented_at="2025-10-01T00:00:00Z",
        operational_at="2025-12-01T00:00:00Z",
    )


@pytest.fixture
def sample_risk_assessment(sample_mitigation: RIPDMitigationMeasure) -> RIPDRiskAssessment:
    """Create a sample risk assessment for testing."""
    return RIPDRiskAssessment(
        risk_id="risk-001",
        category=RIPDRiskCategory.DATA_BREACH,
        description="Unauthorized access to customer PII due to weak access controls",
        data_subject_categories=("customers", "employees"),
        affected_data_types=("pii_direct", "financial"),
        lgpd_articles_cited=("Art. 7", "Art. 11", "Art. 46"),
        inherent_risk_level=RIPDRiskLevel.HIGH,
        inherent_risk_probability=0.7,
        inherent_risk_impact=0.8,
        mitigations=(sample_mitigation,),
        residual_risk_level=RIPDRiskLevel.MEDIUM,
        residual_risk_probability=0.35,
        residual_risk_impact=0.4,
        related_aia_risk_ref=None,
        cbom_ref="cbom-001",
    )


@pytest.fixture
def sample_data_flow() -> RIPDDataFlowMapping:
    """Create a sample data flow mapping for testing."""
    return RIPDDataFlowMapping(
        operation_id="op-001",
        operation_description="Customer data collection for marketing",
        purpose="LGPD Art. 7 I - Consent obtained from data subject",
        input_data_categories=(DataClass.PII_DIRECT.value, DataClass.RAW_INPUT.value),
        output_data_categories=(DataClass.AUDIT_META.value,),
        data_subjects=("customers",),
        third_party_recipients=("marketing-partner-001",),
        transfer_lgpd_basis="LGPD Art. 26",
        retention_period="24 months",
        retention_lgpd_basis="LGPD Art. 7 VI",
        involves_automated_decision=False,
        adma_article_20_statement=None,
    )


@pytest.fixture
def sample_adm_impact() -> RIPDAutomatedDecisionImpact:
    """Create a sample automated decision impact for testing."""
    return RIPDAutomatedDecisionImpact(
        decision_operation_id="op-002",
        decision_logic_summary="Credit score calculated using ML model with demographic features",
        explains_decision=True,
        explains_in_plain_language=True,
        human_review_available=True,
        human_review_process="Customer can request human review via support portal",
        subject_can_contest=True,
        contest_process="Submit dispute via customer portal within 30 days",
        data_categories_used=(DataClass.PII_DIRECT.value, DataClass.RAW_INPUT.value),
        sensitive_data_in_decision=True,
        sensitive_data_categories=("financial",),
        discrimination_test_performed=True,
        discrimination_test_results="No statistically significant disparate impact detected",
        aia_report_ref="aia-credit-001",
    )


@pytest.fixture
def sample_ripd_report(
    sample_risk_assessment: RIPDRiskAssessment,
    sample_data_flow: RIPDDataFlowMapping,
    sample_adm_impact: RIPDAutomatedDecisionImpact,
    sample_mitigation: RIPDMitigationMeasure,
) -> RIPDReport:
    """Create a sample RIPD report for testing."""
    return RIPDReport(
        ripd_id="ripd-test-001",
        system_id="test-system-001",
        system_name="Test AI System",
        report_type=RIPDReportType.INITIAL,
        status=RIPDStatus.DRAFT,
        controller_name="Test Organization",
        controller_contact="contact@test.com",
        dpo_name="Maria Santos",
        dpo_contact="dpo@test.com",
        lgpd_articles_applicable=(
            "Art. 7", "Art. 9", "Art. 11", "Art. 15", "Art. 16", "Art. 17",
            "Art. 18", "Art. 19", "Art. 20", "Art. 21", "Art. 22",
            "Art. 38", "Art. 46", "Art. 48",
        ),
        data_flows=(sample_data_flow,),
        risks=(sample_risk_assessment,),
        standalone_measures=(sample_mitigation,),
        automated_decision_impacts=(sample_adm_impact,),
        dpo_reviewed_at=None,
        dpo_approved=False,
        dpo_statement=None,
        incident_response_plan_ref="irp-001",
        assessment_period_start="2026-01-01T00:00:00Z",
        assessment_period_end="2026-12-31T23:59:59Z",
        assessed_at="2026-04-16T00:00:00Z",
        assessed_by="system",
        validity_until="2027-04-16T00:00:00Z",
        regulatory_framework="LGPD",
        anpd_category="alto_risco",
        submission_id=None,
        aia_report_ref="aia-test-001",
        classification_ref="class-test-001",
        artifact_refs=("art-001",),
    )


# ---------------------------------------------------------------------------
# RIPD Schema Tests
# ---------------------------------------------------------------------------


class TestRIPDRiskAssessment:
    """Tests for RIPDRiskAssessment schema."""

    def test_valid_risk_assessment(self, sample_risk_assessment: RIPDRiskAssessment):
        """Test creating a valid risk assessment with LGPD citations."""
        assert sample_risk_assessment.risk_id == "risk-001"
        assert sample_risk_assessment.category == RIPDRiskCategory.DATA_BREACH
        assert "Art. 7" in sample_risk_assessment.lgpd_articles_cited
        assert sample_risk_assessment.inherent_risk_level == RIPDRiskLevel.HIGH
        assert len(sample_risk_assessment.mitigations) == 1

    def test_risk_assessment_to_dict(self, sample_risk_assessment: RIPDRiskAssessment):
        """Test serialization to dict."""
        d = sample_risk_assessment.to_dict()
        assert d["risk_id"] == "risk-001"
        assert d["category"] == "data_breach"
        assert "Art. 7" in d["lgpd_articles_cited"]
        assert d["inherent_risk_probability"] == 0.7

    def test_empty_lgpd_articles_rejected(self):
        """Test that empty LGPD articles citation is rejected."""
        with pytest.raises(ValueError, match="lgpd_articles_cited must contain"):
            RIPDRiskAssessment(
                risk_id="risk-invalid",
                category=RIPDRiskCategory.DATA_BREACH,
                description="Test risk",
                data_subject_categories=("customers",),
                affected_data_types=("pii_direct",),
                lgpd_articles_cited=(),  # Empty — should fail
                inherent_risk_level=RIPDRiskLevel.HIGH,
                inherent_risk_probability=0.5,
                inherent_risk_impact=0.5,
                mitigations=(),
                residual_risk_level=RIPDRiskLevel.MEDIUM,
                residual_risk_probability=0.25,
                residual_risk_impact=0.25,
                related_aia_risk_ref=None,
                cbom_ref=None,
            )

    def test_invalid_lgpd_article_rejected(self):
        """Test that invalid LGPD article citation is rejected."""
        with pytest.raises(ValueError, match="Invalid LGPD citation"):
            RIPDRiskAssessment(
                risk_id="risk-invalid",
                category=RIPDRiskCategory.DATA_BREACH,
                description="Test risk",
                data_subject_categories=("customers",),
                affected_data_types=("pii_direct",),
                lgpd_articles_cited=("Art. 99",),  # Invalid — should fail
                inherent_risk_level=RIPDRiskLevel.HIGH,
                inherent_risk_probability=0.5,
                inherent_risk_impact=0.5,
                mitigations=(),
                residual_risk_level=RIPDRiskLevel.MEDIUM,
                residual_risk_probability=0.25,
                residual_risk_impact=0.25,
                related_aia_risk_ref=None,
                cbom_ref=None,
            )

    def test_invalid_probability_rejected(self):
        """Test that probability outside [0,1] is rejected."""
        with pytest.raises(ValueError, match="inherent_risk_probability must be between"):
            RIPDRiskAssessment(
                risk_id="risk-invalid",
                category=RIPDRiskCategory.DATA_BREACH,
                description="Test risk",
                data_subject_categories=("customers",),
                affected_data_types=("pii_direct",),
                lgpd_articles_cited=("Art. 7",),
                inherent_risk_level=RIPDRiskLevel.HIGH,
                inherent_risk_probability=1.5,  # Out of range
                inherent_risk_impact=0.5,
                mitigations=(),
                residual_risk_level=RIPDRiskLevel.MEDIUM,
                residual_risk_probability=0.25,
                residual_risk_impact=0.25,
                related_aia_risk_ref=None,
                cbom_ref=None,
            )


class TestRIPDMitigationMeasure:
    """Tests for RIPDMitigationMeasure schema."""

    def test_valid_mitigation(self, sample_mitigation: RIPDMitigationMeasure):
        """Test creating a valid mitigation with LGPD Art. 46 legal basis."""
        assert sample_mitigation.measure_id == "mit-001"
        assert sample_mitigation.lgpd_legal_basis == "LGPD Art. 46"
        assert sample_mitigation.measure_type == "technical"
        assert sample_mitigation.status == MitigationStatus.OPERATIONAL

    def test_mitigation_to_dict(self, sample_mitigation: RIPDMitigationMeasure):
        """Test serialization to dict."""
        d = sample_mitigation.to_dict()
        assert d["measure_id"] == "mit-001"
        assert d["lgpd_legal_basis"] == "LGPD Art. 46"
        assert d["reduces_probability"] is True

    def test_empty_legal_basis_rejected(self):
        """Test that empty legal basis is rejected."""
        with pytest.raises(ValueError, match="lgpd_legal_basis is required"):
            RIPDMitigationMeasure(
                measure_id="mit-invalid",
                description="Test mitigation",
                measure_type="technical",
                status=MitigationStatus.PLANNED,
                lgpd_legal_basis="",  # Empty — should fail
                security_control_ref=None,
                reduces_probability=True,
                reduces_impact=False,
                effectiveness_evidence=None,
                implemented_at=None,
                operational_at=None,
            )

    def test_invalid_measure_type_rejected(self):
        """Test that invalid measure type is rejected."""
        with pytest.raises(ValueError, match="measure_type must be one of"):
            RIPDMitigationMeasure(
                measure_id="mit-invalid",
                description="Test mitigation",
                measure_type="invalid_type",  # Invalid
                status=MitigationStatus.PLANNED,
                lgpd_legal_basis="LGPD Art. 46",
                security_control_ref=None,
                reduces_probability=True,
                reduces_impact=False,
                effectiveness_evidence=None,
                implemented_at=None,
                operational_at=None,
            )


class TestRIPDDataFlowMapping:
    """Tests for RIPDDataFlowMapping schema."""

    def test_valid_data_flow(self, sample_data_flow: RIPDDataFlowMapping):
        """Test creating a valid data flow mapping with DataClass enum values."""
        assert sample_data_flow.operation_id == "op-001"
        assert DataClass.PII_DIRECT.value in sample_data_flow.input_data_categories
        assert sample_data_flow.involves_automated_decision is False

    def test_data_flow_to_dict(self, sample_data_flow: RIPDDataFlowMapping):
        """Test serialization to dict."""
        d = sample_data_flow.to_dict()
        assert d["operation_id"] == "op-001"
        assert "pii_direct" in d["input_data_categories"]
        assert d["transfer_lgpd_basis"] == "LGPD Art. 26"


class TestRIPDReport:
    """Tests for RIPDReport schema."""

    def test_valid_ripd_report(self, sample_ripd_report: RIPDReport):
        """Test creating a valid RIPD report."""
        assert sample_ripd_report.ripd_id == "ripd-test-001"
        assert sample_ripd_report.status == RIPDStatus.DRAFT
        assert len(sample_ripd_report.risks) == 1
        assert len(sample_ripd_report.data_flows) == 1

    def test_ripd_report_to_dict(self, sample_ripd_report: RIPDReport):
        """Test serialization to dict."""
        d = sample_ripd_report.to_dict()
        assert d["ripd_id"] == "ripd-test-001"
        assert d["status"] == "draft"
        assert len(d["risks"]) == 1
        assert len(d["data_flows"]) == 1

    def test_published_requires_dpo_approval(self):
        """Test that PUBLISHED status requires DPO approval."""
        with pytest.raises(ValueError, match="cannot transition to PUBLISHED without DPO approval"):
            RIPDReport(
                ripd_id="ripd-invalid",
                system_id="test-system",
                system_name="Test System",
                report_type=RIPDReportType.INITIAL,
                status=RIPDStatus.PUBLISHED,  # Requires DPO approval
                controller_name="Test Org",
                controller_contact="contact@test.com",
                dpo_name="Maria Santos",
                dpo_contact="dpo@test.com",
                lgpd_articles_applicable=("Art. 7", "Art. 38"),
                data_flows=(),
                risks=(),
                standalone_measures=(),
                automated_decision_impacts=(),
                dpo_reviewed_at=None,  # Missing
                dpo_approved=False,   # Not approved
                dpo_statement=None,
                incident_response_plan_ref=None,
                assessment_period_start="2026-01-01T00:00:00Z",
                assessment_period_end="2026-12-31T23:59:59Z",
                assessed_at="2026-04-16T00:00:00Z",
                assessed_by="system",
                validity_until="2027-04-16T00:00:00Z",
                regulatory_framework="LGPD",
                anpd_category="alto_risco",
                submission_id=None,
                aia_report_ref=None,
                classification_ref=None,
                artifact_refs=(),
            )


class TestRIPDSchemaValidator:
    """Tests for RIPDSchemaValidator."""

    def test_validate_risk_lgpd_citations(self, sample_risk_assessment: RIPDRiskAssessment):
        """Test validating LGPD citations on risk assessment."""
        errors = RIPDSchemaValidator.validate_risk_lgpd_citations(sample_risk_assessment)
        assert len(errors) == 0  # Valid risk has citations

    def test_validate_empty_risk_citations_via_schema(self):
        """Test that schema rejects empty LGPD citations at construction."""
        # Schema validation raises at construction time
        with pytest.raises(ValueError, match="lgpd_articles_cited must contain"):
            RIPDRiskAssessment(
                risk_id="risk-empty",
                category=RIPDRiskCategory.DATA_BREACH,
                description="Test",
                data_subject_categories=(),
                affected_data_types=(),
                lgpd_articles_cited=(),  # Empty - schema rejects
                inherent_risk_level=RIPDRiskLevel.HIGH,
                inherent_risk_probability=0.5,
                inherent_risk_impact=0.5,
                mitigations=(),
                residual_risk_level=RIPDRiskLevel.MEDIUM,
                residual_risk_probability=0.25,
                residual_risk_impact=0.25,
                related_aia_risk_ref=None,
                cbom_ref=None,
            )

    def test_validate_invalid_lgpd_citation_via_validator(self):
        """Test validator detects invalid LGPD article citation."""
        # Create a risk with a valid structure but invalid citation
        with pytest.raises(ValueError, match="Invalid LGPD citation"):
            RIPDRiskAssessment(
                risk_id="risk-invalid",
                category=RIPDRiskCategory.DATA_BREACH,
                description="Test",
                data_subject_categories=(),
                affected_data_types=(),
                lgpd_articles_cited=("Art. 99",),  # Invalid article
                inherent_risk_level=RIPDRiskLevel.HIGH,
                inherent_risk_probability=0.5,
                inherent_risk_impact=0.5,
                mitigations=(),
                residual_risk_level=RIPDRiskLevel.MEDIUM,
                residual_risk_probability=0.25,
                residual_risk_impact=0.25,
                related_aia_risk_ref=None,
                cbom_ref=None,
            )

    def test_validate_mitigation_legal_basis(self, sample_mitigation: RIPDMitigationMeasure):
        """Test validating legal basis on mitigation."""
        errors = RIPDSchemaValidator.validate_mitigation_legal_basis(sample_mitigation)
        assert len(errors) == 0  # Valid mitigation has legal basis

    def test_validate_dpo_signoff_for_published(
        self, sample_ripd_report: RIPDReport
    ):
        """Test DPO sign-off validation for PUBLISHED status."""
        # Create a PUBLISHED report without DPO sign-off
        from copy import deepcopy
        report_dict = sample_ripd_report.to_dict()
        report_dict["status"] = "published"
        report_dict["dpo_reviewed_at"] = None
        report_dict["dpo_approved"] = False

        # Can't directly create from dict easily, test validator instead
        # Create a mock-like object for testing
        from dataclasses import dataclass
        @dataclass
        class MockReport:
            status: RIPDStatus
            dpo_approved: bool
            dpo_reviewed_at: Optional[str]

        mock = MockReport(status=RIPDStatus.PUBLISHED, dpo_approved=False, dpo_reviewed_at=None)
        errors = RIPDSchemaValidator.validate_dpo_signoff(mock)
        assert len(errors) > 0


# ---------------------------------------------------------------------------
# RIPD Workflow Engine Tests
# ---------------------------------------------------------------------------


class TestRIPDWorkflowEngine:
    """Tests for RIPDWorkflowEngine."""

    def test_engine_initiation(self):
        """Test initiating a new RIPD workflow."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        assert engine.status == RIPDStatus.DRAFT
        assert engine.system_id == "test-system-001"
        assert engine.ripd_id.startswith("ripd-")

    def test_add_data_flow(self, sample_data_flow: RIPDDataFlowMapping):
        """Test adding data flow to workflow."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        engine.add_data_flow(sample_data_flow)
        assert len(engine.data_flows) == 1

    def test_assess_risk(self, sample_risk_assessment: RIPDRiskAssessment):
        """Test adding risk assessment to workflow."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        engine.assess_risk(sample_risk_assessment)
        assert len(engine.risks) == 1

    def test_submit_for_dpo_review(
        self,
        sample_data_flow: RIPDDataFlowMapping,
        sample_risk_assessment: RIPDRiskAssessment,
    ):
        """Test submitting RIPD for DPO review."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        engine.add_data_flow(sample_data_flow)
        engine.assess_risk(sample_risk_assessment)
        engine.submit_for_dpo_review()
        assert engine.status == RIPDStatus.DPO_REVIEW

    def test_dpo_approval_flow(
        self,
        sample_data_flow: RIPDDataFlowMapping,
        sample_risk_assessment: RIPDRiskAssessment,
    ):
        """Test DPO approval flow transitions."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        engine.add_data_flow(sample_data_flow)
        engine.assess_risk(sample_risk_assessment)
        engine.submit_for_dpo_review()
        assert engine.status == RIPDStatus.DPO_REVIEW

        engine.dpo_approve(dpo_reviewed_at="2026-04-16T10:00:00Z")
        assert engine.status == RIPDStatus.PUBLISHED

        report = engine.get_report()
        assert report.dpo_approved is True
        assert report.dpo_reviewed_at == "2026-04-16T10:00:00Z"

    def test_dpo_rejection_flow(
        self,
        sample_data_flow: RIPDDataFlowMapping,
        sample_risk_assessment: RIPDRiskAssessment,
    ):
        """Test DPO rejection flow."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        engine.add_data_flow(sample_data_flow)
        engine.assess_risk(sample_risk_assessment)
        engine.submit_for_dpo_review()

        engine.dpo_reject(reason="Missing data flow for third-party transfer")
        assert engine.status == RIPDStatus.DPO_REVIEW  # Remains in review

        report = engine.get_report()
        assert report.dpo_statement == "Missing data flow for third-party transfer"

    def test_compute_residual_risk(
        self,
        sample_risk_assessment: RIPDRiskAssessment,
        sample_mitigation: RIPDMitigationMeasure,
    ):
        """Test residual risk computation from mitigations."""
        # Create a risk with OPERATIONAL mitigation
        operational_mitigation = RIPDMitigationMeasure(
            measure_id="mit-002",
            description="Encryption implemented",
            measure_type="technical",
            status=MitigationStatus.OPERATIONAL,
            lgpd_legal_basis="LGPD Art. 46",
            security_control_ref="ctrl-enc-001",
            reduces_probability=True,
            reduces_impact=True,
            effectiveness_evidence=None,
            implemented_at="2025-10-01T00:00:00Z",
            operational_at="2025-12-01T00:00:00Z",
        )

        risk = RIPDRiskAssessment(
            risk_id="risk-residual-test",
            category=RIPDRiskCategory.DATA_BREACH,
            description="Test risk",
            data_subject_categories=("customers",),
            affected_data_types=("pii_direct",),
            lgpd_articles_cited=("Art. 7",),
            inherent_risk_level=RIPDRiskLevel.HIGH,
            inherent_risk_probability=0.8,
            inherent_risk_impact=0.9,
            mitigations=(operational_mitigation,),
            residual_risk_level=RIPDRiskLevel.HIGH,
            residual_risk_probability=0.4,
            residual_risk_impact=0.45,
            related_aia_risk_ref=None,
            cbom_ref=None,
        )

        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )

        updated_risk = engine.compute_residual_risk(risk)
        assert updated_risk.residual_risk_level in RIPDRiskLevel
        assert updated_risk.residual_risk_probability < risk.inherent_risk_probability

    def test_is_complete(self, sample_data_flow: RIPDDataFlowMapping):
        """Test workflow completeness check."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        assert not engine.is_complete()  # No data flows

        engine.add_data_flow(sample_data_flow)
        assert engine.is_complete()  # Has data flow

    def test_get_report(
        self,
        sample_data_flow: RIPDDataFlowMapping,
        sample_risk_assessment: RIPDRiskAssessment,
    ):
        """Test generating RIPD report from workflow."""
        engine = RIPDWorkflowEngine(
            system_id="test-system-001",
            system_name="Test System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@test.com",
        )
        engine.add_data_flow(sample_data_flow)
        engine.assess_risk(sample_risk_assessment)

        report = engine.get_report()
        assert isinstance(report, RIPDReport)
        assert report.system_id == "test-system-001"
        assert len(report.data_flows) == 1
        assert len(report.risks) == 1


# ---------------------------------------------------------------------------
# RIPD Package Builder Tests
# ---------------------------------------------------------------------------


class TestRIPDPackageBuilder:
    """Tests for RIPDPackageBuilder."""

    def test_assemble_ripd_package(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test assembling RIPD into ANPD package."""
        builder = RIPDPackageBuilder()
        package = builder.assemble(sample_ripd_report, assembled_by="test")

        assert package.package_id.startswith("ripd-pkg-")
        assert package.ripd_id == sample_ripd_report.ripd_id
        assert package.system_id == sample_ripd_report.system_id
        assert package.regulatory_framework == "LGPD"
        assert package.lgpd_compliance is True
        assert len(package.evidence_items) >= 4  # ripd_report, risk_register, data_flow, dpo_signoff
        assert isinstance(package.manifest, dict)
        assert "manifest_id" in package.manifest
        assert isinstance(package.integrity_record, dict)
        assert "verification_id" in package.integrity_record

    def test_assemble_with_aia_reference(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test assembling RIPD with AIA co-packaging reference."""
        builder = RIPDPackageBuilder()
        package = builder.assemble(
            sample_ripd_report,
            aia_report_ref="aia-test-001",
            assembled_by="test",
        )

        assert package.aia_report_ref == "aia-test-001"
        # AIA evidence item should be present in co-packaging scenario
        # (Note: actual co-packaging requires AIA report content)

    def test_package_to_dict(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test package serialization to dict."""
        builder = RIPDPackageBuilder()
        package = builder.assemble(sample_ripd_report)

        d = package.to_dict()
        assert d["package_id"] == package.package_id
        assert d["ripd_id"] == package.ripd_id
        assert d["regulatory_framework"] == "LGPD"

    def test_export_json(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test JSON export."""
        with tempfile.TemporaryDirectory() as tmpdir:
            builder = RIPDPackageBuilder(output_dir=tmpdir)
            file_path = builder.export_json(sample_ripd_report, tmpdir)

            assert file_path.endswith(".json")
            assert os.path.exists(file_path)

            with open(file_path, "r") as f:
                data = json.load(f)
                assert "ripd_report" in data
                assert data["ripd_report"]["ripd_id"] == sample_ripd_report.ripd_id

    def test_export_pdf(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test PDF export."""
        with tempfile.TemporaryDirectory() as tmpdir:
            builder = RIPDPackageBuilder(output_dir=tmpdir)
            file_path = builder.export_pdf(sample_ripd_report, tmpdir)

            assert file_path.endswith(".pdf")
            assert os.path.exists(file_path)

            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                # Check for key content markers (ASCII-safe portions)
                assert "RELATORIO DE IMPACTO" in content or "RELAT" in content
                assert sample_ripd_report.system_name in content

    def test_list_packages(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test listing packages."""
        builder = RIPDPackageBuilder()
        builder.assemble(sample_ripd_report)

        packages = builder.list_packages(system_id=sample_ripd_report.system_id)
        assert len(packages) >= 1

        packages = builder.list_packages(system_id="nonexistent-system")
        assert len(packages) == 0

    def test_risk_classification_summary(
        self,
        sample_ripd_report: RIPDReport,
    ):
        """Test risk classification summary in package."""
        builder = RIPDPackageBuilder()
        package = builder.assemble(sample_ripd_report)

        assert "overall_risk_level" in package.risk_classification
        assert "total_risks" in package.risk_classification
        assert "by_level" in package.risk_classification


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------


class TestRIPDIntegration:
    """Integration tests for full RIPD workflow."""

    def test_full_ripd_workflow(
        self,
        sample_data_flow: RIPDDataFlowMapping,
        sample_risk_assessment: RIPDRiskAssessment,
        sample_mitigation: RIPDMitigationMeasure,
        sample_adm_impact: RIPDAutomatedDecisionImpact,
    ):
        """Test complete RIPD workflow from initiation to package assembly."""
        # 1. Initiate workflow
        engine = RIPDWorkflowEngine(
            system_id="hr-system-001",
            system_name="HR Analytics System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@company.com",
            controller_name="HR Corp",
            controller_contact="hr@company.com",
        )

        # 2. Add data flows
        engine.add_data_flow(sample_data_flow)

        # 3. Add risk assessments
        engine.assess_risk(sample_risk_assessment)

        # 4. Add standalone mitigation
        engine.add_mitigation(sample_mitigation)

        # 5. Add automated decision impacts
        engine.add_automated_decision_impact(sample_adm_impact)

        # 6. Set cross-references
        engine.set_aia_report_ref("aia-hr-system-001-2026")

        # 7. Submit for DPO review
        engine.submit_for_dpo_review()
        assert engine.status == RIPDStatus.DPO_REVIEW

        # 8. DPO approves
        engine.dpo_approve(
            dpo_reviewed_at="2026-04-16T10:00:00Z",
            dpo_statement="RIPD adequately addresses LGPD Art. 38 requirements.",
        )

        # 9. Get final report
        report = engine.get_report()
        assert report.status == RIPDStatus.PUBLISHED
        assert report.dpo_approved is True

        # 10. Assemble package
        builder = RIPDPackageBuilder()
        package = builder.assemble(
            report,
            aia_report_ref="aia-hr-system-001-2026",
        )

        assert package.status == "ready_for_submit"
        assert package.aia_report_ref == "aia-hr-system-001-2026"

    def test_ripd_package_with_dataclass_enum_values(
        self,
        sample_data_flow: RIPDDataFlowMapping,
        sample_risk_assessment: RIPDRiskAssessment,
    ):
        """Test RIPD package generation using DataClass enum values for data categories."""
        # Create data flow using actual DataClass enum values
        flow = RIPDDataFlowMapping(
            operation_id="op-enum-test",
            operation_description="Payment processing",
            purpose="LGPD Art. 7 II - Contract performance",
            input_data_categories=(
                DataClass.PII_DIRECT.value,
                DataClass.SECRET.value,
                DataClass.RAW_INPUT.value,
            ),
            output_data_categories=(DataClass.AUDIT_META.value,),
            data_subjects=("customers",),
            third_party_recipients=("payment-processor-001",),
            transfer_lgpd_basis="LGPD Art. 26",
            retention_period="7 years",
            retention_lgpd_basis="LGPD Art. 7 VI",
            involves_automated_decision=True,
            adma_article_20_statement="Credit decisions can be explained on request",
        )

        engine = RIPDWorkflowEngine(
            system_id="payment-system-001",
            system_name="Payment Processing System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@company.com",
        )
        engine.add_data_flow(flow)
        engine.assess_risk(sample_risk_assessment)
        engine.submit_for_dpo_review()
        engine.dpo_approve(dpo_reviewed_at="2026-04-16T10:00:00Z")

        report = engine.get_report()
        builder = RIPDPackageBuilder()
        package = builder.assemble(report)

        assert len(package.evidence_items) >= 3
        # Verify DataClass values are preserved in exported data
        json_path = builder.export_json(report)
        with open(json_path, "r") as f:
            data = json.load(f)
            flows = data["ripd_report"]["data_flows"]
            assert "pii_direct" in flows[0]["input_data_categories"]


# ---------------------------------------------------------------------------
# Run tests
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    pytest.main([__file__, "-v"])