"""
Tests for Executive Summary Report Layer — WQ-UNI-224
=====================================================

Authority: WQ-UNI-224 §12 test acceptance shape
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.reporting.schemas import (
    CompliancePostureScheduledReport,
    ViolationSummaryScheduledReport,
    ExceptionActivityScheduledReport,
    OwnershipCoverageScheduledReport,
    ReportMetadata,
    ReportCadence,
    ReportDeliveryConfig,
    TenantReportScope,
    TopViolation,
    FlaggedViolation,
    RedactionMetadata,
)
from src.protocols.runtime.reporting.executive_summary import (
    ExecutiveSummaryReport,
    TopViolation as ExecTopViolation,
    ExecutiveSummaryGenerator,
    ExecutiveSummaryHTMLRenderer,
    ExecutiveSummaryPDFRenderer,
    ExecutiveSummaryError,
    ExecutiveSummaryGenerationError,
    ExecutiveSummaryNoDataError,
    ExecutiveSummaryRedactionError,
    ExecutiveSummaryRenderError,
    ExecutiveSummaryDeliveryError,
    _map_posture_score,
    _compute_risk_trend,
    _extract_top_violations,
    _compute_remediation_summary,
    _compute_remediation_summary_from_rows,
    _compute_regulatory_coverage,
    compute_content_hash,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def scope():
    """Tenant scope for testing."""
    return TenantReportScope(
        org_id="test-org-123",
        region="US",
        jurisdiction="US-CA",
    )


@pytest.fixture
def now_iso():
    """Current UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


@pytest.fixture
def mock_metadata(now_iso):
    """Common report metadata."""
    return ReportMetadata(
        report_type="compliance_posture",
        report_id=str(uuid.uuid4()),
        generated_at=now_iso,
        window_start="2026-03-01T00:00:00Z",
        window_end="2026-03-31T23:59:59Z",
        org_id="test-org-123",
        region="US",
        jurisdiction="US-CA",
    )


@pytest.fixture
def mock_cadence():
    """Monthly cadence for testing."""
    return ReportCadence(
        cadence_type="monthly",
        hour_utc=2,
        day_of_month=1,
        timezone="UTC",
    )


@pytest.fixture
def mock_delivery():
    """Email delivery config for testing."""
    return ReportDeliveryConfig(
        mechanism="email",
        transport_id="transport-123",
        endpoint="reports@example.com",
        include_attachment=True,
        retry_count=2,
        retry_interval_seconds=300,
    )


@pytest.fixture
def compliance_posture_compliant(mock_metadata, mock_cadence, mock_delivery):
    """COMPLIANT posture report."""
    return CompliancePostureScheduledReport(
        metadata=mock_metadata,
        cadence=mock_cadence,
        delivery=mock_delivery,
        summary={"total_workflows": 100, "allowed": 100, "blocked": 0, "overridden": 0},
        compliance_status="COMPLIANT",
        status_reason="No blocked or overridden workflows in reporting window",
        top_violations=(
            TopViolation(violation_id="v1", description="Access control gap", count=3, severity="HIGH"),
            TopViolation(violation_id="v2", description="Data handling deviation", count=1, severity="LOW"),
        ),
        rule_violations=(),
        data_integrity=MagicMock(snapshot_id=None, content_hash=None, record_count=50, first_trace_id=None, last_trace_id=None),
        redaction_metadata=RedactionMetadata(correlation_hash="", hashed_count=0, dropped_count=0, retained_count=0),
    )


@pytest.fixture
def violation_summary_simple(mock_metadata, mock_cadence, mock_delivery):
    """Simple violation summary."""
    return ViolationSummaryScheduledReport(
        metadata=mock_metadata,
        cadence=mock_cadence,
        delivery=mock_delivery,
        window_summary={"total_violations": 10, "ucl_violations": 8, "sod_violations": 2},
        violations_by_severity={"high": 3, "medium": 5, "low": 2},
        top_violations=(),
        repeat_violations=(),
        redaction_metadata=RedactionMetadata(correlation_hash="", hashed_count=0, dropped_count=0, retained_count=0),
    )


@pytest.fixture
def exception_activity_simple(mock_metadata, mock_cadence, mock_delivery):
    """Simple exception activity report."""
    return ExceptionActivityScheduledReport(
        metadata=mock_metadata,
        cadence=mock_cadence,
        delivery=mock_delivery,
        summary={"total_exceptions": 5, "active_exceptions": 2, "expired_exceptions": 1, "resolved_violations": 2},
        health_status="healthy",
        flagged_violations=(
            FlaggedViolation(
                violation_id="v1",
                control_id="c1",
                flags=("repeat",),
                exception_count=3,
                escalation_state="ELEVATED",
                authorizers=("auth1",),
                latest_exception_at="2026-03-15T10:00:00Z",
            ),
        ),
        repeat_authorizers=(),
        redaction_metadata=RedactionMetadata(correlation_hash="", hashed_count=0, dropped_count=0, retained_count=0),
    )


@pytest.fixture
def ownership_coverage_simple(mock_metadata, mock_cadence, mock_delivery):
    """Simple ownership coverage report."""
    return OwnershipCoverageScheduledReport(
        metadata=mock_metadata,
        cadence=mock_cadence,
        delivery=mock_delivery,
        summary={"total_controls": 50, "owned_controls": 47, "unmanaged_controls": 3, "coverage_ratio": 0.94},
        owned_controls=(),
        unmanaged_controls=(),
        exception_coverage=MagicMock(total_exceptions=5, covered_controls=3),
        redaction_metadata=RedactionMetadata(correlation_hash="", hashed_count=0, dropped_count=0, retained_count=0),
    )


# ---------------------------------------------------------------------------
# Posture score mapping tests
# ---------------------------------------------------------------------------

class TestPostureScoreMapping:
    """Test posture score mapping (WQ-UNI-224 §2.1)."""

    def test_compliant_maps_to_A(self):
        grade, label, explanation = _map_posture_score("COMPLIANT")
        assert grade == "A"
        assert label == "Compliant"
        assert "acceptable parameters" in explanation

    def test_under_review_maps_to_C(self):
        grade, label, explanation = _map_posture_score("UNDER_REVIEW")
        assert grade == "C"
        assert label == "Under Review"
        assert "manual review" in explanation.lower() or "review" in explanation.lower()

    def test_non_compliant_maps_to_F(self):
        grade, label, explanation = _map_posture_score("NON_COMPLIANT")
        assert grade == "F"
        assert label == "Non-Compliant"
        assert "outside acceptable parameters" in explanation.lower()

    def test_unknown_defaults_to_F(self):
        grade, label, explanation = _map_posture_score("UNKNOWN")
        assert grade == "F"
        assert label == "Non-Compliant"


# ---------------------------------------------------------------------------
# Risk trend computation tests
# ---------------------------------------------------------------------------

class TestRiskTrendComputation:
    """Test risk trend computation (WQ-UNI-224 §2.2)."""

    def test_improving_when_violations_decrease(self):
        direction, narrative = _compute_risk_trend(
            current_violations=8,
            prior_violations=10,
            current_repeat_violations=1,
            prior_repeat_violations=2,
            elevated_count=0,
            exhausted_count=0,
        )
        assert direction == "Improving"
        assert "decreased" in narrative.lower()

    def test_degrading_when_violations_increase(self):
        direction, narrative = _compute_risk_trend(
            current_violations=12,
            prior_violations=10,
            current_repeat_violations=2,
            prior_repeat_violations=1,
            elevated_count=0,
            exhausted_count=0,
        )
        assert direction == "Degrading"
        assert "increased" in narrative.lower()

    def test_stable_when_violations_equal(self):
        direction, narrative = _compute_risk_trend(
            current_violations=10,
            prior_violations=10,
            current_repeat_violations=1,
            prior_repeat_violations=1,
            elevated_count=0,
            exhausted_count=0,
        )
        assert direction == "Stable"

    def test_exhausted_tracks_mentioned(self):
        direction, narrative = _compute_risk_trend(
            current_violations=5,
            prior_violations=5,
            current_repeat_violations=0,
            prior_repeat_violations=0,
            elevated_count=0,
            exhausted_count=2,
        )
        assert "deadline" in narrative.lower()
        assert "exceeded" in narrative.lower() or "action required" in narrative.lower()


# ---------------------------------------------------------------------------
# Top violations extraction tests
# ---------------------------------------------------------------------------

class TestTopViolationsExtraction:
    """Test top violations extraction (WQ-UNI-224 §2.3)."""

    def test_extracts_plain_language_descriptions(self):
        source = [
            TopViolation(violation_id="v1", description="Access control gap", count=3, severity="HIGH"),
            TopViolation(violation_id="v2", description="Data handling deviation", count=1, severity="LOW"),
        ]
        violations = _extract_top_violations(source, max_items=5)

        assert len(violations) == 2
        assert all(isinstance(v, ExecTopViolation) for v in violations)
        assert violations[0].description == "Access control gap"
        assert violations[0].count == 3
        assert violations[0].severity == "HIGH"

    def test_strips_internal_ids(self):
        # violation_id should not appear in description
        source = [
            TopViolation(violation_id="viol-uuid-12345", description="Access control gap", count=3, severity="HIGH"),
        ]
        violations = _extract_top_violations(source, max_items=5)

        assert "viol-uuid" not in violations[0].description
        assert "uuid" not in violations[0].description.lower()

    def test_truncates_to_max_items(self):
        source = [
            TopViolation(violation_id=f"v{i}", description=f"Violation {i}", count=10 - i, severity="MEDIUM")
            for i in range(1, 11)
        ]
        violations = _extract_top_violations(source, max_items=5)

        assert len(violations) == 5


# ---------------------------------------------------------------------------
# Remediation summary tests
# ---------------------------------------------------------------------------

class TestRemediationSummary:
    """Test remediation summary computation (WQ-UNI-224 §2.4)."""

    def test_no_tracks_when_empty(self):
        summary = _compute_remediation_summary([])
        assert "No open" in summary

    def test_single_track_on_track(self):
        flagged = [
            MagicMock(escalation_state="NOMINAL"),
        ]
        summary = _compute_remediation_summary(flagged)
        assert "1 open remediation track" in summary
        assert "on track" in summary.lower()

    def test_approaching_deadline(self):
        flagged = [
            MagicMock(escalation_state="ELEVATED"),
        ]
        summary = _compute_remediation_summary(flagged)
        assert "approaching deadline" in summary.lower()

    def test_deadline_exceeded(self):
        flagged = [
            MagicMock(escalation_state="EXHAUSTED"),
        ]
        summary = _compute_remediation_summary(flagged)
        assert "exceeding deadline" in summary.lower() or "deadline exceeded" in summary.lower()
        assert "action required" in summary.lower()


# ---------------------------------------------------------------------------
# Regulatory coverage tests
# ---------------------------------------------------------------------------

class TestRegulatoryCoverage:
    """Test regulatory coverage computation (WQ-UNI-224 §2.5)."""

    def test_full_coverage(self):
        percent, narrative = _compute_regulatory_coverage(1.0)
        assert percent == 100
        assert "all" in narrative.lower()
        assert "full" in narrative.lower()

    def test_high_coverage(self):
        percent, narrative = _compute_regulatory_coverage(0.94)
        assert percent == 94
        assert "94%" in narrative
        assert "minor" in narrative.lower() or "attention" in narrative.lower()

    def test_low_coverage(self):
        percent, narrative = _compute_regulatory_coverage(0.65)
        assert percent == 65
        assert "significant" in narrative.lower()


# ---------------------------------------------------------------------------
# ExecutiveSummaryGenerator tests
# ---------------------------------------------------------------------------

class TestExecutiveSummaryGenerator:
    """Test ExecutiveSummaryGenerator (WQ-UNI-224 §6.2)."""

    def test_generates_all_five_content_blocks(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        assert isinstance(report, ExecutiveSummaryReport)
        assert report.posture_score == "A"
        assert report.posture_label == "Compliant"
        assert report.risk_trend in ("Improving", "Stable", "Degrading")
        assert len(report.top_violations) <= 5
        assert report.remediation_summary
        assert 0 <= report.regulatory_coverage_percent <= 100

    def test_no_internal_identifiers_in_output(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        report_str = str(asdict(report))
        # Should not contain internal identifiers
        assert "uuid" not in report_str.lower() or "UUID" not in report_str
        assert "trace_id" not in report_str.lower()
        assert "rule_id" not in report_str.lower()
        assert "violation_id" not in report_str.lower()

    def test_tenant_isolation(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        assert report.org_id == scope.org_id
        assert report.region == scope.region
        assert report.jurisdiction == scope.jurisdiction


# ---------------------------------------------------------------------------
# ExecutiveSummaryHTMLRenderer tests
# ---------------------------------------------------------------------------

class TestExecutiveSummaryHTMLRenderer:
    """Test ExecutiveSummaryHTMLRenderer (WQ-UNI-224 §3.2)."""

    def test_renders_html_with_all_content_blocks(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        renderer = ExecutiveSummaryHTMLRenderer()
        html = renderer.render(report)

        assert "<!DOCTYPE html>" in html
        assert "Executive Compliance Summary" in html
        assert report.posture_score in html
        assert report.posture_label in html
        assert "Risk Trend" in html
        assert "Top Violations" in html
        assert "Remediation Status" in html
        assert "Regulatory Coverage" in html

    def test_html_contains_no_internal_identifiers(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        renderer = ExecutiveSummaryHTMLRenderer()
        html = renderer.render(report)

        # Check for absence of internal identifiers
        html_lower = html.lower()
        assert "trace_id" not in html_lower
        assert "rule_id" not in html_lower
        assert "violation_id" not in html_lower
        assert "control_id" not in html_lower
        assert "uuid" not in html_lower


# ---------------------------------------------------------------------------
# ExecutiveSummaryPDFRenderer tests
# ---------------------------------------------------------------------------

class TestExecutiveSummaryPDFRenderer:
    """Test ExecutiveSummaryPDFRenderer (WQ-UNI-224 §3.3)."""

    def test_pdf_fallback_returns_html(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        renderer = ExecutiveSummaryPDFRenderer()
        content, html_fallback = renderer.render(report)

        # Should return HTML fallback since PDF rendering is not available
        assert html_fallback is True
        assert b"<!DOCTYPE html>" in content or b"Executive Compliance Summary" in content


# ---------------------------------------------------------------------------
# Content hash tests
# ---------------------------------------------------------------------------

class TestContentHash:
    """Test content hash computation (WQ-UNI-224 §8)."""

    def test_same_content_same_hash(self, scope):
        mock_metadata = ReportMetadata(
            report_type="compliance_posture",
            report_id="test-id",
            generated_at="2026-03-31T23:59:59Z",
            window_start="2026-03-01T00:00:00Z",
            window_end="2026-03-31T23:59:59Z",
            org_id=scope.org_id,
            region=scope.region,
            jurisdiction=scope.jurisdiction,
        )
        mock_cadence = ReportCadence(cadence_type="monthly", hour_utc=2, day_of_month=1)
        mock_delivery = ReportDeliveryConfig(mechanism="email", transport_id="t1", endpoint="a@b.com")

        # Use actual TopViolation class from schemas
        from src.protocols.runtime.reporting.schemas import TopViolation as SchemaTopViolation

        compliance_posture = MagicMock(
            metadata=mock_metadata,
            compliance_status="COMPLIANT",
            top_violations=[SchemaTopViolation(violation_id="v1", description="Test", count=1, severity="LOW")],
        )
        violation_summary = MagicMock(
            metadata=mock_metadata,
            window_summary={"total_violations": 1},
            repeat_violations=[],
        )
        exception_activity = MagicMock(
            metadata=mock_metadata,
            flagged_violations=[],
        )
        ownership_coverage = MagicMock(
            metadata=mock_metadata,
            summary={"coverage_ratio": 0.95},
        )

        generator = ExecutiveSummaryGenerator(scope=scope, report_id="test-id")
        report1 = generator.format_report(
            compliance_posture=compliance_posture,
            violation_summary=violation_summary,
            exception_activity=exception_activity,
            ownership_coverage=ownership_coverage,
        )

        hash1 = compute_content_hash(report1)
        hash2 = compute_content_hash(report1)

        assert hash1 == hash2
        assert len(hash1) == 64  # SHA-256 hex length


# ---------------------------------------------------------------------------
# Exception hierarchy tests
# ---------------------------------------------------------------------------

class TestExceptionHierarchy:
    """Test typed failure exceptions (WQ-UNI-224 §7)."""

    def test_exception_inheritance(self):
        assert issubclass(ExecutiveSummaryGenerationError, ExecutiveSummaryError)
        assert issubclass(ExecutiveSummaryNoDataError, ExecutiveSummaryError)
        assert issubclass(ExecutiveSummaryRedactionError, ExecutiveSummaryError)
        assert issubclass(ExecutiveSummaryRenderError, ExecutiveSummaryError)
        assert issubclass(ExecutiveSummaryDeliveryError, ExecutiveSummaryError)

    def test_can_raise_and_catch(self):
        with pytest.raises(ExecutiveSummaryGenerationError):
            raise ExecutiveSummaryGenerationError("test error")


# ---------------------------------------------------------------------------
# Integration test: full pipeline
# ---------------------------------------------------------------------------

class TestFullPipeline:
    """Integration test for full executive summary pipeline."""

    def test_end_to_end(
        self,
        scope,
        compliance_posture_compliant,
        violation_summary_simple,
        exception_activity_simple,
        ownership_coverage_simple,
    ):
        # Generate
        generator = ExecutiveSummaryGenerator(scope=scope)
        report = generator.format_report(
            compliance_posture=compliance_posture_compliant,
            violation_summary=violation_summary_simple,
            exception_activity=exception_activity_simple,
            ownership_coverage=ownership_coverage_simple,
        )

        # Render HTML
        html_renderer = ExecutiveSummaryHTMLRenderer()
        html = html_renderer.render(report)

        # Render PDF (fallback)
        pdf_renderer = ExecutiveSummaryPDFRenderer(html_renderer=html_renderer)
        content, html_fallback = pdf_renderer.render(report)

        # Verify all content blocks present
        assert "A" in html  # Posture score
        assert "Compliant" in html  # Posture label
        assert "Improving" in html or "Stable" in html or "Degrading" in html  # Risk trend
        assert "Top Violations" in html
        assert "Remediation Status" in html
        assert "94%" in html or "Regulatory Coverage" in html  # Coverage


# ---------------------------------------------------------------------------
# Remediation summary from RemediationRow objects
# ---------------------------------------------------------------------------


class TestRemediationSummaryFromRows:
    """_compute_remediation_summary_from_rows with RemediationRow objects."""

    def test_empty_list(self) -> None:
        result = _compute_remediation_summary_from_rows([])
        assert result == "No open remediation tracks this period."

    def test_all_closed(self) -> None:
        from src.protocols.runtime.reporting.remediation.remediation_row import (
            AffectedScope,
            ClosureSignoff,
            RemediationRow,
        )

        row = RemediationRow(
            violation_id="vio_closed",
            article_ref="EU AI Act Art. 14",
            obligation_summary="test",
            breach_description="test",
            detected_at="2026-05-14T08:00:00Z",
            detected_by="drift_detection",
            severity="HIGH",
            affected_scope=AffectedScope(),
            root_cause_category="config",
            closure_signoff=ClosureSignoff(
                signed_by="ciso",
                signed_at="2026-05-14T16:00:00Z",
                signature_ref="sig_ed25519_test",
            ),
        )
        result = _compute_remediation_summary_from_rows([row])
        assert result == "All remediation tracks have been closed this period."

    def test_single_open(self) -> None:
        from src.protocols.runtime.reporting.remediation.remediation_row import (
            AffectedScope,
            RemediationRow,
        )

        row = RemediationRow(
            violation_id="vio_open",
            article_ref="EU AI Act Art. 14",
            obligation_summary="test",
            breach_description="test",
            detected_at="2026-05-14T08:00:00Z",
            detected_by="drift_detection",
            severity="HIGH",
            affected_scope=AffectedScope(),
            root_cause_category="config",
        )
        result = _compute_remediation_summary_from_rows([row])
        assert "1 open remediation track" in result
        assert "approaching deadline" in result

    def test_mixed_statuses(self) -> None:
        from src.protocols.runtime.reporting.remediation.remediation_row import (
            AffectedScope,
            CorrectiveAction,
            RemediationRow,
            Verification,
        )
        from dataclasses import replace

        base = RemediationRow(
            violation_id="vio_base",
            article_ref="EU AI Act Art. 14",
            obligation_summary="test",
            breach_description="test",
            detected_at="2026-05-14T08:00:00Z",
            detected_by="drift_detection",
            severity="HIGH",
            affected_scope=AffectedScope(),
            root_cause_category="config",
        )

        # open
        open_row = replace(base, violation_id="vio_open")
        # corrected
        corrected_row = replace(
            base,
            violation_id="vio_corrected",
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="fix",
                action_owner="eng_lead",
                due_by="2026-06-13T00:00:00Z",
                started_at="2026-05-14T10:00:00Z",
                completed_at="2026-05-14T14:00:00Z",
            ),
        )
        # verified
        verified_row = replace(
            base,
            violation_id="vio_verified",
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="fix",
                action_owner="eng_lead",
                due_by="2026-06-13T00:00:00Z",
                started_at="2026-05-14T10:00:00Z",
                completed_at="2026-05-14T14:00:00Z",
            ),
            verification=Verification(
                method="test_run",
                performed_by="qa_auditor",
                performed_at="2026-05-14T15:00:00Z",
                result="pass",
            ),
        )

        result = _compute_remediation_summary_from_rows([open_row, corrected_row, verified_row])
        assert "3 open remediation tracks" in result
        # One elevated (open) means we show counts, not "all on track"
        assert "approaching deadline" in result

    def test_format_report_accepts_remediation_rows(self, scope) -> None:
        """Verify format_report() accepts remediation_rows and uses them."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.reporting.remediation.remediation_row import (
            AffectedScope,
            RemediationRow,
        )

        from src.protocols.runtime.reporting.schemas import (
            CompliancePostureScheduledReport,
            ViolationSummaryScheduledReport,
            ExceptionActivityScheduledReport,
            OwnershipCoverageScheduledReport,
            ReportMetadata,
            ReportCadence,
            ReportDeliveryConfig,
            TopViolation,
            FlaggedViolation,
        )

        mock_metadata = ReportMetadata(
            report_type="compliance_posture",
            report_id="test-remediation-rows",
            generated_at="2026-05-14T12:00:00Z",
            window_start="2026-04-01T00:00:00Z",
            window_end="2026-04-30T23:59:59Z",
            org_id=scope.org_id,
            region=scope.region,
            jurisdiction=scope.jurisdiction,
        )

        compliance_posture = MagicMock(
            metadata=mock_metadata,
            compliance_status="COMPLIANT",
            top_violations=[TopViolation(violation_id="v1", description="Test", count=1, severity="LOW")],
        )
        violation_summary = MagicMock(
            metadata=mock_metadata,
            window_summary={"total_violations": 1},
            repeat_violations=[],
        )
        exception_activity = MagicMock(
            metadata=mock_metadata,
            flagged_violations=[],
        )
        ownership_coverage = MagicMock(
            metadata=mock_metadata,
            summary={"coverage_ratio": 0.95},
        )

        row = RemediationRow(
            violation_id="vio_test",
            article_ref="EU AI Act Art. 14",
            obligation_summary="test",
            breach_description="test",
            detected_at="2026-05-14T08:00:00Z",
            detected_by="drift_detection",
            severity="HIGH",
            affected_scope=AffectedScope(),
            root_cause_category="config",
        )

        generator = ExecutiveSummaryGenerator(scope=scope, report_id="test")
        report = generator.format_report(
            compliance_posture=compliance_posture,
            violation_summary=violation_summary,
            exception_activity=exception_activity,
            ownership_coverage=ownership_coverage,
            remediation_rows=[row],
        )

        assert "1 open remediation track" in report.remediation_summary
        assert "approaching deadline" in report.remediation_summary