# coding: utf-8
"""
WQ-BRA-003 — Algorithmic Impact Assessment Module Tests

Tests for the AIA schema and engine implementation for Brazil PL-2338/2023.

Covers:
    - AIA schema validation
    - Validation metrics aggregation
    - Human supervision log collection
    - AIA report generation
    - JSON/PDF export
    - Regulatory submission tracking
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.brazil.aia_engine import AIAEngine
from src.protocols.runtime.compliance.brazil.aia_schema import (
    AIAExportResult,
    AIAReport,
    AIAReportStatus,
    AIAReportType,
    AIASubmissionRecord,
    ExportFormat,
    HumanSupervisionLog,
    SupervisionSummary,
    SupervisionType,
    ValidationMetrics,
)
from src.protocols.runtime.compliance.brazil.schema import (
    BrazilClassificationResult,
    BrazilClassificationError,
    BrazilRiskLevel,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def high_risk_classification() -> BrazilClassificationResult:
    """Create a HIGH risk classification result for testing."""
    return BrazilClassificationResult(
        system_id="ai-hiring-system-001",
        risk_level=BrazilRiskLevel.HIGH,
        classification_basis="System performs automated employment decisions",
        triggering_factors=(
            "AI system used in hiring, firing, or employment decisions",
            "AI system operating with significant autonomy",
        ),
        aia_required=True,
        deployment_permitted=True,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        temporal_context="Classification valid for 12 months",
        cbom_ref="cbom-hiring-001",
    )


@pytest.fixture
def standard_risk_classification() -> BrazilClassificationResult:
    """Create a STANDARD risk classification result for testing."""
    return BrazilClassificationResult(
        system_id="ai-chatbot-001",
        risk_level=BrazilRiskLevel.STANDARD,
        classification_basis="Customer service chatbot with minimal risk",
        triggering_factors=(),
        aia_required=False,
        deployment_permitted=True,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        temporal_context="Classification valid for 12 months",
        cbom_ref="cbom-chatbot-001",
    )


@pytest.fixture
def temp_output_dir() -> str:
    """Create temporary output directory for AIA exports."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def engine_with_data(temp_output_dir: str) -> AIAEngine:
    """Create AIA engine with sample metrics and supervision data."""
    # Create temporary metrics file
    metrics_file = Path(temp_output_dir) / "validation_metrics.jsonl"
    metrics_data = [
        {
            "system_id": "ai-hiring-system-001",
            "timestamp": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
            "robustness_score": 0.92,
            "accuracy_score": 0.88,
            "reliability_score": 0.95,
            "coverage_score": 0.87,
            "fairness_score": 0.91,
            "adversarial_score": 0.85,
            "sample_size": 1000,
            "source_ref": "validation-run-001",
        },
        {
            "system_id": "ai-hiring-system-001",
            "timestamp": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(),
            "robustness_score": 0.94,
            "accuracy_score": 0.89,
            "reliability_score": 0.96,
            "coverage_score": 0.88,
            "fairness_score": 0.93,
            "adversarial_score": 0.87,
            "sample_size": 500,
            "source_ref": "validation-run-002",
        },
    ]

    with open(metrics_file, "w", encoding="utf-8") as f:
        for m in metrics_data:
            f.write(json.dumps(m) + "\n")

    # Create temporary supervision logs file
    supervision_file = Path(temp_output_dir) / "high_risk_logs.jsonl"
    supervision_data = [
        {
            "log_id": "sup-001",
            "system_id": "ai-hiring-system-001",
            "supervision_type": "pre_approval",
            "supervisor_id": "hr-manager-001",
            "decision_ref": "dec-12345",
            "action_taken": "approved candidate screening results",
            "rationale": "Reviewing batch of 50 candidate scores for fairness",
            "timestamp": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat(),
            "duration_seconds": 300,
            "outcome": "approved",
            "quality_flag": None,
        },
        {
            "log_id": "sup-002",
            "system_id": "ai-hiring-system-001",
            "supervision_type": "post_review",
            "supervisor_id": "hr-manager-001",
            "decision_ref": "dec-12346",
            "action_taken": "modified hiring recommendation",
            "rationale": "Adjusted score for candidate with non-traditional background",
            "timestamp": (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(),
            "duration_seconds": 180,
            "outcome": "modified",
            "quality_flag": None,
        },
        {
            "log_id": "sup-003",
            "system_id": "ai-hiring-system-001",
            "supervision_type": "intervention",
            "supervisor_id": "compliance-officer-001",
            "decision_ref": "dec-12347",
            "action_taken": "blocked batch processing",
            "rationale": "Potential bias detected in scoring algorithm for this batch",
            "timestamp": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            "duration_seconds": 600,
            "outcome": "rejected",
            "quality_flag": None,
        },
    ]

    with open(supervision_file, "w", encoding="utf-8") as f:
        for s in supervision_data:
            f.write(json.dumps(s) + "\n")

    return AIAEngine(
        output_dir=temp_output_dir,
        metrics_source=str(metrics_file),
        supervision_source=str(supervision_file),
    )


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------


class TestValidationMetrics:
    """Tests for ValidationMetrics schema."""

    def test_valid_metrics(self):
        """Test valid metrics creation."""
        metrics = ValidationMetrics(
            metric_id="met-001",
            system_id="sys-001",
            robustness_score=0.95,
            accuracy_score=0.88,
            reliability_score=0.92,
            coverage_score=0.87,
            fairness_score=0.91,
            adversarial_score=0.85,
            measurement_period_start="2026-01-01T00:00:00Z",
            measurement_period_end="2026-04-01T00:00:00Z",
            sample_size=1000,
            confidence_level=0.95,
            data_source_refs=("source-1", "source-2"),
        )

        assert metrics.robustness_score == 0.95
        assert metrics.composite_score > 0.85

    def test_invalid_score_range(self):
        """Test that scores outside [0, 1] raise error."""
        with pytest.raises(ValueError, match="robustness_score"):
            ValidationMetrics(
                metric_id="met-001",
                system_id="sys-001",
                robustness_score=1.5,  # Invalid
                accuracy_score=0.88,
                reliability_score=0.92,
                coverage_score=0.87,
                fairness_score=0.91,
                adversarial_score=0.85,
                measurement_period_start="2026-01-01T00:00:00Z",
                measurement_period_end="2026-04-01T00:00:00Z",
                sample_size=1000,
                confidence_level=0.95,
                data_source_refs=(),
            )

    def test_negative_sample_size(self):
        """Test that negative sample_size raises error."""
        with pytest.raises(ValueError, match="sample_size"):
            ValidationMetrics(
                metric_id="met-001",
                system_id="sys-001",
                robustness_score=0.95,
                accuracy_score=0.88,
                reliability_score=0.92,
                coverage_score=0.87,
                fairness_score=0.91,
                adversarial_score=0.85,
                measurement_period_start="2026-01-01T00:00:00Z",
                measurement_period_end="2026-04-01T00:00:00Z",
                sample_size=-100,  # Invalid
                confidence_level=0.95,
                data_source_refs=(),
            )

    def test_to_dict_serialization(self):
        """Test metrics serialization to dict."""
        metrics = ValidationMetrics(
            metric_id="met-001",
            system_id="sys-001",
            robustness_score=0.95,
            accuracy_score=0.88,
            reliability_score=0.92,
            coverage_score=0.87,
            fairness_score=0.91,
            adversarial_score=0.85,
            measurement_period_start="2026-01-01T00:00:00Z",
            measurement_period_end="2026-04-01T00:00:00Z",
            sample_size=1000,
            confidence_level=0.95,
            data_source_refs=("source-1",),
        )

        d = metrics.to_dict()
        assert d["metric_id"] == "met-001"
        assert d["robustness_score"] == 0.95
        assert "source-1" in d["data_source_refs"]


class TestHumanSupervisionLog:
    """Tests for HumanSupervisionLog schema."""

    def test_valid_log(self):
        """Test valid supervision log creation."""
        log = HumanSupervisionLog(
            log_id="sup-001",
            system_id="sys-001",
            supervision_type=SupervisionType.PRE_APPROVAL,
            supervisor_id="human-001",
            decision_ref="dec-12345",
            action_taken="approved",
            rationale="Reviewed and approved the decision",
            timestamp="2026-04-15T10:00:00Z",
            duration_seconds=120,
            outcome="approved",
            quality_flag=None,
        )

        assert log.supervision_type == SupervisionType.PRE_APPROVAL
        assert log.outcome == "approved"

    def test_invalid_outcome(self):
        """Test that invalid outcome raises error."""
        with pytest.raises(ValueError, match="outcome"):
            HumanSupervisionLog(
                log_id="sup-001",
                system_id="sys-001",
                supervision_type=SupervisionType.PRE_APPROVAL,
                supervisor_id="human-001",
                decision_ref="dec-12345",
                action_taken="approved",
                rationale="Reviewed",
                timestamp="2026-04-15T10:00:00Z",
                duration_seconds=120,
                outcome="invalid_outcome",  # Invalid
                quality_flag=None,
            )

    def test_all_supervision_types(self):
        """Test all supervision type enum values."""
        for stype in SupervisionType:
            log = HumanSupervisionLog(
                log_id=f"sup-{stype.value}",
                system_id="sys-001",
                supervision_type=stype,
                supervisor_id="human-001",
                decision_ref="dec-12345",
                action_taken="action",
                rationale="Rationale",
                timestamp="2026-04-15T10:00:00Z",
                duration_seconds=60,
                outcome="approved",
                quality_flag=None,
            )
            assert log.supervision_type == stype


class TestSupervisionSummary:
    """Tests for SupervisionSummary schema."""

    def test_summary_creation(self):
        """Test supervision summary creation."""
        summary = SupervisionSummary(
            total_supervision_events=100,
            by_type={"pre_approval": 50, "post_review": 50},
            by_outcome={"approved": 80, "rejected": 10, "modified": 10},
            average_duration=150.5,
            intervention_rate=0.20,
            rejection_rate=0.10,
            flagged_supervisors=[],
            period_start="2026-01-01T00:00:00Z",
            period_end="2026-04-01T00:00:00Z",
        )

        assert summary.total_supervision_events == 100
        assert summary.intervention_rate == 0.20

    def test_to_dict_serialization(self):
        """Test summary serialization."""
        summary = SupervisionSummary(
            total_supervision_events=50,
            by_type={"pre_approval": 30, "post_review": 20},
            by_outcome={"approved": 40, "rejected": 10},
            average_duration=100.0,
            intervention_rate=0.20,
            rejection_rate=0.20,
            flagged_supervisors=["supervisor-001"],
            period_start="2026-01-01T00:00:00Z",
            period_end="2026-04-01T00:00:00Z",
        )

        d = summary.to_dict()
        assert d["total_supervision_events"] == 50
        assert "supervisor-001" in d["flagged_supervisors"]


class TestAIAReport:
    """Tests for AIAReport schema."""

    def test_valid_report(self, high_risk_classification: BrazilClassificationResult):
        """Test valid AIA report creation."""
        metrics = ValidationMetrics(
            metric_id="met-001",
            system_id="sys-001",
            robustness_score=0.90,
            accuracy_score=0.85,
            reliability_score=0.92,
            coverage_score=0.88,
            fairness_score=0.91,
            adversarial_score=0.87,
            measurement_period_start="2026-01-01T00:00:00Z",
            measurement_period_end="2026-04-01T00:00:00Z",
            sample_size=1500,
            confidence_level=0.95,
            data_source_refs=("source-1",),
        )

        summary = SupervisionSummary(
            total_supervision_events=25,
            by_type={"pre_approval": 25},
            by_outcome={"approved": 20, "modified": 5},
            average_duration=180.0,
            intervention_rate=0.20,
            rejection_rate=0.0,
            flagged_supervisors=[],
            period_start="2026-01-01T00:00:00Z",
            period_end="2026-04-01T00:00:00Z",
        )

        report = AIAReport(
            report_id="aia-001",
            system_id="sys-001",
            system_name="Test AI System",
            system_description="A test system for AIA validation",
            report_type=AIAReportType.INITIAL,
            status=AIAReportStatus.DRAFT,
            risk_classification="high",
            classification_ref="cbom-001",
            validation_metrics=metrics,
            supervision_summary=summary,
            supervision_logs=(),
            rights_impact="No significant rights impact identified",
            affected_populations="General public",
            geographic_scope="Brazil",
            risk_mitigation_measures=("Human oversight", "Regular auditing"),
            residual_risks="Low residual risk after mitigation",
            transparency_measures=("Public documentation",),
            public_notice_url=None,
            assessment_period_start="2026-01-01T00:00:00Z",
            assessment_period_end="2026-04-01T00:00:00Z",
            assessed_at="2026-04-15T00:00:00Z",
            assessed_by="compliance-team",
            validity_until="2027-04-15T00:00:00Z",
            regulatory_framework="PL-2338/2023",
            submission_id=None,
            artifact_refs=(),
        )

        assert report.report_type == AIAReportType.INITIAL
        assert report.status == AIAReportStatus.DRAFT
        assert report.validation_metrics.composite_score > 0.85

    def test_non_high_risk_rejected(self, standard_risk_classification: BrazilClassificationResult):
        """Test that non-HIGH risk classification is rejected."""
        metrics = ValidationMetrics(
            metric_id="met-001",
            system_id="sys-001",
            robustness_score=0.90,
            accuracy_score=0.85,
            reliability_score=0.92,
            coverage_score=0.88,
            fairness_score=0.91,
            adversarial_score=0.87,
            measurement_period_start="2026-01-01T00:00:00Z",
            measurement_period_end="2026-04-01T00:00:00Z",
            sample_size=1000,
            confidence_level=0.95,
            data_source_refs=(),
        )

        summary = SupervisionSummary(
            total_supervision_events=0,
            by_type={},
            by_outcome={},
            average_duration=0.0,
            intervention_rate=0.0,
            rejection_rate=0.0,
            flagged_supervisors=[],
            period_start="2026-01-01T00:00:00Z",
            period_end="2026-04-01T00:00:00Z",
        )

        with pytest.raises(ValueError, match="HIGH risk"):
            AIAReport(
                report_id="aia-001",
                system_id="sys-001",
                system_name="Test AI System",
                system_description="A test system",
                report_type=AIAReportType.INITIAL,
                status=AIAReportStatus.DRAFT,
                risk_classification="standard",  # Invalid for AIA
                classification_ref="cbom-001",
                validation_metrics=metrics,
                supervision_summary=summary,
                supervision_logs=(),
                rights_impact="None",
                affected_populations="General",
                geographic_scope="Brazil",
                risk_mitigation_measures=(),
                residual_risks="None",
                transparency_measures=(),
                public_notice_url=None,
                assessment_period_start="2026-01-01T00:00:00Z",
                assessment_period_end="2026-04-01T00:00:00Z",
                assessed_at="2026-04-15T00:00:00Z",
                assessed_by="test",
                validity_until="2027-04-15T00:00:00Z",
                regulatory_framework="PL-2338/2023",
                submission_id=None,
                artifact_refs=(),
            )


# ---------------------------------------------------------------------------
# Engine Tests
# ---------------------------------------------------------------------------


class TestAIAEngine:
    """Tests for AIAEngine."""

    def test_generate_report_high_risk(
        self,
        engine_with_data: AIAEngine,
        high_risk_classification: BrazilClassificationResult,
    ):
        """Test AIA report generation for HIGH risk system."""
        report = engine_with_data.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=high_risk_classification,
            rights_impact="Potential impact on employment opportunities",
            affected_populations="Job applicants in Brazil",
            geographic_scope="National (Brazil)",
            risk_mitigation_measures=("Human review", "Bias monitoring"),
            residual_risks="Minimal residual risk with oversight",
            transparency_measures=("Public documentation", "Appeal process"),
            assessed_by="compliance-team",
        )

        assert report.report_id.startswith("aia-rpt-")
        assert report.status == AIAReportStatus.DRAFT
        assert report.risk_classification == "high"
        assert report.validation_metrics.sample_size > 0

    def test_generate_report_non_high_risk_rejected(
        self,
        engine_with_data: AIAEngine,
        standard_risk_classification: BrazilClassificationResult,
    ):
        """Test that AIA generation fails for non-HIGH risk."""
        with pytest.raises(ValueError, match="HIGH risk"):
            engine_with_data.generate_aia_report(
                system_id="ai-chatbot-001",
                system_name="Chatbot",
                system_description="Customer service chatbot",
                classification=standard_risk_classification,
                rights_impact="None",
                affected_populations="Customers",
                geographic_scope="Brazil",
            )

    def test_export_json(
        self,
        engine_with_data: AIAEngine,
        high_risk_classification: BrazilClassificationResult,
    ):
        """Test JSON export of AIA report."""
        report = engine_with_data.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=high_risk_classification,
            rights_impact="Employment impact",
            affected_populations="Job applicants",
            geographic_scope="Brazil",
        )

        export = engine_with_data.export_report(
            report_id=report.report_id,
            format=ExportFormat.JSON,
            exported_by="test-user",
        )

        assert export.format == ExportFormat.JSON
        assert export.file_path.endswith(".json")
        assert len(export.file_hash) == 64  # SHA256 hex length

        # Verify file exists and is valid JSON
        assert Path(export.file_path).exists()
        with open(export.file_path, "r") as f:
            data = json.load(f)
        assert data["report_id"] == report.report_id

    def test_export_pdf(
        self,
        engine_with_data: AIAEngine,
        high_risk_classification: BrazilClassificationResult,
    ):
        """Test PDF export of AIA report."""
        report = engine_with_data.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=high_risk_classification,
            rights_impact="Employment impact",
            affected_populations="Job applicants",
            geographic_scope="Brazil",
        )

        export = engine_with_data.export_report(
            report_id=report.report_id,
            format=ExportFormat.PDF,
            exported_by="test-user",
        )

        assert export.format == ExportFormat.PDF
        assert export.file_path.endswith(".pdf")
        assert Path(export.file_path).exists()

        # Verify PDF content contains key sections
        with open(export.file_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "ALGORITHMIC IMPACT ASSESSMENT" in content
        assert "VALIDATION METRICS" in content
        assert "HUMAN SUPERVISION" in content

    def test_submit_aia(
        self,
        engine_with_data: AIAEngine,
        high_risk_classification: BrazilClassificationResult,
    ):
        """Test AIA submission to regulator."""
        report = engine_with_data.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=high_risk_classification,
            rights_impact="Employment impact",
            affected_populations="Job applicants",
            geographic_scope="Brazil",
        )

        submission = engine_with_data.submit_aia(
            report_id=report.report_id,
            submitted_by="compliance-team",
            submission_channel="portal",
        )

        assert submission.submission_id.startswith("sub-")
        assert submission.report_id == report.report_id
        assert submission.regulatory_body == "ANPD"
        assert submission.review_status == "pending"

        # Verify report status updated
        updated_report = engine_with_data.get_report(report.report_id)
        assert updated_report.status == AIAReportStatus.UNDER_REVIEW

    def test_submit_non_draft_rejected(
        self,
        engine_with_data: AIAEngine,
        high_risk_classification: BrazilClassificationResult,
    ):
        """Test that submitting non-DRAFT report fails."""
        report = engine_with_data.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=high_risk_classification,
            rights_impact="Employment impact",
            affected_populations="Job applicants",
            geographic_scope="Brazil",
        )

        # First submission succeeds
        engine_with_data.submit_aia(
            report_id=report.report_id,
            submitted_by="compliance-team",
        )

        # Second submission fails
        with pytest.raises(ValueError, match="DRAFT"):
            engine_with_data.submit_aia(
                report_id=report.report_id,
                submitted_by="compliance-team",
            )

    def test_list_reports(
        self,
        engine_with_data: AIAEngine,
        high_risk_classification: BrazilClassificationResult,
    ):
        """Test listing reports with filters."""
        # Generate two reports
        report1 = engine_with_data.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=high_risk_classification,
            rights_impact="Employment impact",
            affected_populations="Job applicants",
            geographic_scope="Brazil",
        )

        report2 = engine_with_data.generate_aia_report(
            system_id="ai-fraud-system-001",
            system_name="Fraud Detection System",
            system_description="ML-based fraud detection",
            classification=high_risk_classification,
            rights_impact="Financial service access",
            affected_populations="Bank customers",
            geographic_scope="Brazil",
        )

        # List all
        all_reports = engine_with_data.list_reports()
        assert len(all_reports) == 2

        # Filter by system_id
        hiring_reports = engine_with_data.list_reports(system_id="ai-hiring-system-001")
        assert len(hiring_reports) == 1
        assert hiring_reports[0].system_id == "ai-hiring-system-001"

        # Filter by status
        draft_reports = engine_with_data.list_reports(status=AIAReportStatus.DRAFT)
        assert len(draft_reports) == 2

    def test_metrics_aggregation(
        self,
        engine_with_data: AIAEngine,
    ):
        """Test validation metrics aggregation from source data."""
        metrics = engine_with_data._aggregate_validation_metrics(
            system_id="ai-hiring-system-001",
            as_of=datetime.now(timezone.utc),
        )

        assert metrics.system_id == "ai-hiring-system-001"
        assert metrics.sample_size == 1500  # Sum of both metric entries
        assert len(metrics.data_source_refs) == 2  # Both source refs

        # Verify scores are averaged
        assert 0.90 < metrics.robustness_score < 0.95
        assert 0.85 < metrics.accuracy_score < 0.90

    def test_supervision_log_collection(
        self,
        engine_with_data: AIAEngine,
    ):
        """Test supervision log collection from source data."""
        logs = engine_with_data._collect_supervision_logs(
            system_id="ai-hiring-system-001",
            as_of=datetime.now(timezone.utc),
        )

        assert len(logs) == 3  # All three test logs

        # Verify logs are sorted by timestamp (descending)
        assert logs[0].log_id == "sup-003"  # Most recent
        assert logs[-1].log_id == "sup-001"  # Oldest

    def test_supervision_summary_computation(
        self,
        engine_with_data: AIAEngine,
    ):
        """Test supervision summary computation."""
        logs = engine_with_data._collect_supervision_logs(
            system_id="ai-hiring-system-001",
            as_of=datetime.now(timezone.utc),
        )

        summary = engine_with_data._compute_supervision_summary(
            logs=logs,
            as_of=datetime.now(timezone.utc),
        )

        assert summary.total_supervision_events == 3
        assert "pre_approval" in summary.by_type
        assert "approved" in summary.by_outcome
        assert summary.rejection_rate > 0  # One rejection out of three

    def test_report_not_found(self, engine_with_data: AIAEngine):
        """Test error when report not found."""
        with pytest.raises(ValueError, match="not found"):
            engine_with_data.get_report("non-existent-report")

    def test_submission_not_found(self, engine_with_data: AIAEngine):
        """Test error when submission not found."""
        with pytest.raises(ValueError, match="not found"):
            engine_with_data.get_submission("non-existent-submission")


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------


class TestAIAIntegration:
    """Integration tests for complete AIA workflow."""

    def test_full_aia_workflow(self, temp_output_dir: str):
        """Test complete AIA workflow from generation to export."""
        # Create metrics file for the test
        metrics_file = Path(temp_output_dir) / "validation_metrics.jsonl"
        metrics_data = [
            {
                "system_id": "ai-credit-system-001",
                "timestamp": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
                "robustness_score": 0.92,
                "accuracy_score": 0.88,
                "reliability_score": 0.95,
                "coverage_score": 0.87,
                "fairness_score": 0.91,
                "adversarial_score": 0.85,
                "sample_size": 1000,
                "source_ref": "validation-run-001",
            },
        ]
        with open(metrics_file, "w", encoding="utf-8") as f:
            for m in metrics_data:
                f.write(json.dumps(m) + "\n")

        # Create engine with metrics source
        engine = AIAEngine(
            output_dir=temp_output_dir,
            metrics_source=str(metrics_file),
            supervision_source=str(Path(temp_output_dir) / "high_risk_logs.jsonl"),
        )

        # Create HIGH risk classification
        classification = BrazilClassificationResult(
            system_id="ai-credit-system-001",
            risk_level=BrazilRiskLevel.HIGH,
            classification_basis="Credit scoring system",
            triggering_factors=("Financial eligibility decisions",),
            aia_required=True,
            deployment_permitted=True,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            temporal_context="12 months",
            cbom_ref="cbom-credit-001",
        )

        # Generate AIA report
        report = engine.generate_aia_report(
            system_id="ai-credit-system-001",
            system_name="AI Credit Scoring System",
            system_description="Automated creditworthiness assessment",
            classification=classification,
            rights_impact="Access to financial services",
            affected_populations="Credit applicants in Brazil",
            geographic_scope="National (Brazil)",
            risk_mitigation_measures=(
                "Human review for borderline cases",
                "Monthly bias audits",
                "Appeal process for denied applicants",
            ),
            residual_risks="Potential disparate impact on underbanked populations",
            transparency_measures=(
                "Public documentation of scoring factors",
                "Individual explanation on request",
            ),
            assessed_by="risk-compliance-team",
        )

        # Verify report structure
        assert report.status == AIAReportStatus.DRAFT
        assert report.report_type == AIAReportType.INITIAL
        assert report.regulatory_framework == "PL-2338/2023"
        assert "2027" in report.validity_until  # 1 year validity

        # Export to JSON
        json_export = engine.export_report(report.report_id, ExportFormat.JSON)
        assert json_export.format == ExportFormat.JSON
        assert Path(json_export.file_path).exists()

        # Export to PDF
        pdf_export = engine.export_report(report.report_id, ExportFormat.PDF)
        assert pdf_export.format == ExportFormat.PDF
        assert Path(pdf_export.file_path).exists()

        # Submit to regulator
        submission = engine.submit_aia(
            report_id=report.report_id,
            submitted_by="chief-compliance-officer",
            submission_channel="portal",
        )

        assert submission.review_status == "pending"

        # Verify report status updated
        updated = engine.get_report(report.report_id)
        assert updated.status == AIAReportStatus.UNDER_REVIEW

        # List reports
        reports = engine.list_reports(system_id="ai-credit-system-001")
        assert len(reports) == 1
        assert reports[0].status == AIAReportStatus.UNDER_REVIEW

    def test_multiple_systems_independent(self, temp_output_dir: str):
        """Test that multiple systems have independent AIA reports."""
        engine = AIAEngine(output_dir=temp_output_dir)

        classification = BrazilClassificationResult(
            system_id="sys-001",
            risk_level=BrazilRiskLevel.HIGH,
            classification_basis="High risk system",
            triggering_factors=("Test factor",),
            aia_required=True,
            deployment_permitted=True,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            temporal_context="12 months",
            cbom_ref="cbom-001",
        )

        # Generate reports for different systems
        report1 = engine.generate_aia_report(
            system_id="sys-001",
            system_name="System 1",
            system_description="Description 1",
            classification=classification,
            rights_impact="Impact 1",
            affected_populations="Population 1",
            geographic_scope="Brazil",
        )

        report2 = engine.generate_aia_report(
            system_id="sys-002",
            system_name="System 2",
            system_description="Description 2",
            classification=classification,
            rights_impact="Impact 2",
            affected_populations="Population 2",
            geographic_scope="Brazil",
        )

        # Verify reports are independent
        assert report1.report_id != report2.report_id
        assert report1.system_id != report2.system_id

        # List all reports
        all_reports = engine.list_reports()
        assert len(all_reports) == 2


# ---------------------------------------------------------------------------
# WQ-ATTEST-23: aia_engine 89% -> >=90% — _write_control_violation path.
# ---------------------------------------------------------------------------

class TestAIAControlViolation:
    def test_non_high_risk_emits_violation_and_raises(self, engine_with_data, standard_risk_classification):
        from unittest.mock import MagicMock
        writer = MagicMock()
        # rebuild engine with a control_writer, reusing the data sources
        engine = AIAEngine(
            output_dir=str(engine_with_data._output_dir),
            metrics_source=str(engine_with_data._metrics_source),
            supervision_source=str(engine_with_data._supervision_source),
            control_writer=writer,
        )
        with pytest.raises(ValueError):
            engine.generate_aia_report(
                system_id="ai-chatbot-001", system_name="Chatbot",
                system_description="low risk", classification=standard_risk_classification,
                rights_impact="minimal", affected_populations="users",
                geographic_scope="BR",
            )
        # _write_control_violation fired before the raise
        assert writer.write.called
        violation = writer.write.call_args.kwargs["violation"]
        assert violation.control_id == "UCL-015"
        assert violation.rule_id == "brazil-aia-non-high-risk"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
