"""Tests for AssessmentRenderer and _build_assessment_body (WQ-UNI-501)."""
from __future__ import annotations

from unittest.mock import ANY, patch

import pytest

from src.protocols.runtime.reporting.evf_assessment import AssessmentRenderer, _build_assessment_body
from src.protocols.runtime.reporting.chrome import DocType


class TestAssessmentRenderer:
    """AssessmentRenderer unit tests."""

    def test_doc_type(self):
        assert AssessmentRenderer.DOC_TYPE == DocType.ASSESSMENT

    @patch("runtime.reporting.evf_assessment.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, sample_evf_result, chrome_context):
        mock_build_pdf.return_value = b"%PDF-assessment"
        result = AssessmentRenderer().render(sample_evf_result, chrome_context)
        assert result == b"%PDF-assessment"
        mock_build_pdf.assert_called_once_with(chrome_context, body_html=ANY)

    @patch("runtime.reporting.evf_assessment.build_pdf")
    def test_render_html_contains_sections(self, mock_build_pdf, sample_evf_result, chrome_context):
        """HTML body contains all expected sections."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-assessment"

        mock_build_pdf.side_effect = side_effect
        AssessmentRenderer().render(sample_evf_result, chrome_context)

        html = captured["html"]
        assert "Domain Assessment Narrative" in html
        assert "Archetype Findings" in html
        assert "Composite Indicators" in html
        assert "Recommended Next Steps" in html
        assert "Execution Boundary Ownership" in html
        assert "Incentive Alignment" in html

    @patch("runtime.reporting.evf_assessment.build_pdf")
    def test_render_empty_result(self, mock_build_pdf, empty_evf_result, chrome_context):
        """Empty EVFResult renders gracefully."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-assessment"

        mock_build_pdf.side_effect = side_effect
        AssessmentRenderer().render(empty_evf_result, chrome_context)

        html = captured["html"]
        assert "Domain Assessment Narrative" in html
        assert "No archetype detection data" in html
        assert "No recommendations at this time" in html

    @patch("runtime.reporting.evf_assessment.build_pdf")
    def test_render_archetype_table(self, mock_build_pdf, sample_evf_result, chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-assessment"

        mock_build_pdf.side_effect = side_effect
        AssessmentRenderer().render(sample_evf_result, chrome_context)

        html = captured["html"]
        assert "curatorial_parasite" in html
        assert "incentive_inversion" in html

    @patch("runtime.reporting.evf_assessment.build_pdf")
    def test_render_next_steps_list(self, mock_build_pdf, sample_evf_result, chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-assessment"

        mock_build_pdf.side_effect = side_effect
        AssessmentRenderer().render(sample_evf_result, chrome_context)

        html = captured["html"]
        assert "Separate audit function from operations" in html
        assert "Implement incentive-neutral governance gates" in html

    @patch("runtime.reporting.evf_assessment.build_pdf")
    def test_html_escaping(self, mock_build_pdf, chrome_context):
        """Malicious input is HTML-escaped."""
        from src.protocols.runtime.evf.engine._result import (
            AISystem,
            ArchetypeHit,
            CompositeIndicators,
            DomainResult,
            EVFResult,
            RiskSignal,
        )

        evil = EVFResult(
            session_id="evil",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=1,
                    domain_key="test",
                    domain_label="<script>alert('xss')</script>",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q1": "<img src=x onerror=alert(1)>"},
                    session_notes="<script>bad</script>",
                    derived_indicators={},
                ),
            ),
            composite_indicators=CompositeIndicators(
                execution_boundary_owned_by_operator=False,
                incentive_inversion_present=False,
                mandate_applies=False,
                adversarial_robustness_demonstrated=False,
                drift_detection_active=False,
            ),
            archetype_hits=(
                ArchetypeHit(
                    archetype="<script>bad</script>",
                    detected=True,
                    confidence="high",
                    evidence=("<script>evil</script>",),
                ),
            ),
            practitioner_recommendations=("<script>rec</script>",),
        )

        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = side_effect
        AssessmentRenderer().render(evil, chrome_context)

        html = captured["html"]
        assert "<script>" not in html
        assert "&lt;script&gt;" in html or "&#x3C;script&#x3E;" in html


class TestBuildAssessmentBody:
    """_build_assessment_body helper tests."""

    def test_domain_narrative_section(self, sample_evf_result):
        html = _build_assessment_body(sample_evf_result)
        assert "Domain Assessment Narrative" in html
        assert "GAP" in html
        assert "CRITICAL" in html

    def test_archetype_section_with_data(self, sample_evf_result):
        html = _build_assessment_body(sample_evf_result)
        assert "Archetype Findings" in html
        assert "curatorial_parasite" in html
        assert "incentive_inversion" in html

    def test_composite_indicators_section(self, sample_evf_result):
        html = _build_assessment_body(sample_evf_result)
        assert "Composite Indicators" in html
        assert "Execution Boundary Owned By Operator" in html
        assert "Incentive Inversion Present" in html

    def test_next_steps_section(self, sample_evf_result):
        html = _build_assessment_body(sample_evf_result)
        assert "Recommended Next Steps" in html
        assert "Separate audit function" in html

    def test_empty_domains(self, empty_evf_result):
        html = _build_assessment_body(empty_evf_result)
        assert "No archetype detection data" in html
        assert "No recommendations at this time" in html
