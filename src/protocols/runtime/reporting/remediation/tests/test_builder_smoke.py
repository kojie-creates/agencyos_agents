"""Smoke tests for remediation_rows parameter on report builders (WQ-VIO-101 Phase 2).

Tests verify the optional remediation_rows parameter is accepted and doesn't
break existing functionality. Uses _render_standalone_text path to avoid
chrome/PDF dependencies.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.protocols.runtime.reporting.remediation.remediation_row import (
    AffectedScope,
    RemediationRow,
)
from src.protocols.runtime.reporting.fria_report_builder import FriaReportBuilder
from src.protocols.runtime.reporting.acr_report_generator import AcrReportBuilder, AcrReportConfig
from src.protocols.runtime.reporting.section3_report_generator import Section3ReportBuilder, Section3ReportConfig


@pytest.fixture
def remediation_rows():
    """Minimal list of RemediationRow objects for smoke testing."""
    return [
        RemediationRow(
            violation_id="vio_smoke_001",
            article_ref="EU AI Act Art. 14",
            obligation_summary="Human oversight failure",
            breach_description="No human oversight configured.",
            detected_at="2026-05-14T08:00:00Z",
            detected_by="drift_detection",
            severity="HIGH",
            affected_scope=AffectedScope(
                workflow_ids=["wf_001"],
                user_count=10,
                data_subjects=0,
            ),
            root_cause_category="config",
        ),
    ]


class TestFriaBuilder:
    """FriaReportBuilder accepts remediation_rows."""

    def test_build_report_accepts_remediation_rows(self, remediation_rows) -> None:
        builder = FriaReportBuilder()
        assessment = {"framework_id": "EU_AI_ACT", "overall_result": "pass", "answers": []}
        result = builder.build_report(assessment, remediation_rows=remediation_rows)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_build_report_empty_list(self) -> None:
        builder = FriaReportBuilder()
        assessment = {"framework_id": "EU_AI_ACT", "overall_result": "pass", "answers": []}
        result = builder.build_report(assessment, remediation_rows=[])
        assert isinstance(result, bytes)

    def test_build_report_none_default(self) -> None:
        builder = FriaReportBuilder()
        assessment = {"framework_id": "EU_AI_ACT", "overall_result": "pass", "answers": []}
        # No remediation_rows param should work as before
        result = builder.build_report(assessment)
        assert isinstance(result, bytes)


class TestAcrBuilder:
    """AcrReportBuilder accepts remediation_rows."""

    def test_build_report_accepts_remediation_rows(self, remediation_rows) -> None:
        builder = AcrReportBuilder()
        fixed_format = {"framework_id": "WCAG_VPAT", "format_id": "test", "sections": []}
        result = builder.build_report(fixed_format, remediation_rows=remediation_rows)
        assert isinstance(result, bytes)

    def test_build_report_empty_list(self) -> None:
        builder = AcrReportBuilder()
        fixed_format = {"framework_id": "WCAG_VPAT", "format_id": "test", "sections": []}
        result = builder.build_report(fixed_format, remediation_rows=[])
        assert isinstance(result, bytes)

    def test_build_report_none_default(self) -> None:
        builder = AcrReportBuilder()
        fixed_format = {"framework_id": "WCAG_VPAT", "format_id": "test", "sections": []}
        result = builder.build_report(fixed_format)
        assert isinstance(result, bytes)

    def test_build_report_to_file_accepts_remediation_rows(self, remediation_rows, tmp_path) -> None:
        out = tmp_path / "test.txt"
        config = AcrReportConfig(output_dir=str(tmp_path))
        builder = AcrReportBuilder(config)
        fixed_format = {"framework_id": "WCAG_VPAT", "format_id": "test", "sections": []}
        result = builder.build_report_to_file(
            fixed_format, output_path=str(out), remediation_rows=remediation_rows
        )
        # Should have written the file
        assert out.exists()
        assert out.stat().st_size > 0
        # Result should be truthy (ChromeGenerationResult or dict)
        assert result


class TestSection3Builder:
    """Section3ReportBuilder accepts remediation_rows."""

    def test_build_report_accepts_remediation_rows(self, remediation_rows) -> None:
        builder = Section3ReportBuilder()
        fixed_format = {"framework_id": "SOC2", "format_id": "test", "sections": []}
        result = builder.build_report(fixed_format, remediation_rows=remediation_rows)
        assert isinstance(result, bytes)

    def test_build_report_empty_list(self) -> None:
        builder = Section3ReportBuilder()
        fixed_format = {"framework_id": "SOC2", "format_id": "test", "sections": []}
        result = builder.build_report(fixed_format, remediation_rows=[])
        assert isinstance(result, bytes)

    def test_build_report_none_default(self) -> None:
        builder = Section3ReportBuilder()
        fixed_format = {"framework_id": "SOC2", "format_id": "test", "sections": []}
        result = builder.build_report(fixed_format)
        assert isinstance(result, bytes)
