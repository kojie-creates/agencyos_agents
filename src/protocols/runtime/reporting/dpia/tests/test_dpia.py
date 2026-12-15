"""Tests for DPIARenderer and _build_dpia_body (WQ-UNI-504)."""
from __future__ import annotations

from unittest.mock import ANY, patch

import pytest

from src.protocols.runtime.reporting.dpia import DPIARenderer, _build_dpia_body
from src.protocols.runtime.reporting.chrome import DocType


class TestDPIARenderer:
    """DPIARenderer unit tests."""

    def test_doc_type(self):
        assert DPIARenderer.DOC_TYPE == DocType.DPIA

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, dpia_evf_result, dpia_chrome_context):
        mock_build_pdf.return_value = b"%PDF-dpia"
        result = DPIARenderer().render(dpia_evf_result, dpia_chrome_context)
        assert result == b"%PDF-dpia"
        mock_build_pdf.assert_called_once_with(dpia_chrome_context, body_html=ANY)

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_html_contains_gdpr_sections(
        self, mock_build_pdf, dpia_evf_result, dpia_chrome_context
    ):
        """HTML body contains all 5 GDPR Art 35(7) section headers."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "DPIA Overview" in html
        assert "Systematic Description of Processing Operations and Purposes" in html
        assert "Assessment of Necessity and Proportionality" in html
        assert "Assessment of Risks to Rights and Freedoms" in html
        assert "Measures Envisaged to Address Risks" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_shows_question_answers(
        self, mock_build_pdf, dpia_evf_result, dpia_chrome_context
    ):
        """Question-answer pairs appear in HTML body."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "dpia_processing_description" in html
        assert "Loan approval system" in html
        assert "dpia_data_categories" in html
        assert "dpia_risk_identification" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_empty_result(
        self, mock_build_pdf, empty_dpia_evf_result, dpia_chrome_context
    ):
        """Empty EVFResult (no dpia domain data) renders gracefully."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(empty_dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "DPIA Overview" in html
        assert "No DPIA domain data available" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_multi_domain_results(
        self, mock_build_pdf, multi_dpia_evf_result, dpia_chrome_context
    ):
        """Multiple dpia domain results render without error."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(multi_dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "DPIA Overview" in html
        assert "Loan Engine" in html or "Fraud Detection" in html
        assert "Systematic Description" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_shows_risk_signal(
        self, mock_build_pdf, dpia_evf_result, dpia_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "GAP" in html
        assert "high" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_html_escaping(self, mock_build_pdf, dpia_chrome_context):
        """Malicious input is HTML-escaped."""
        from src.protocols.runtime.evf.engine._result import (
            DomainResult,
            EVFResult,
            RiskSignal,
            CompositeIndicators,
        )

        evil = EVFResult(
            session_id="evil",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=19,
                    domain_key="dpia",
                    domain_label="<script>alert('xss')</script>",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q1": "<img src=x onerror=alert(1)>"},
                    session_notes="<script>bad</script>",
                    derived_indicators={"malicious": True},
                ),
            ),
            composite_indicators=CompositeIndicators(
                execution_boundary_owned_by_operator=False,
                incentive_inversion_present=False,
                mandate_applies=False,
                adversarial_robustness_demonstrated=False,
                drift_detection_active=False,
            ),
        )

        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(evil, dpia_chrome_context)

        html = captured["html"]
        assert "<script>" not in html
        assert "&lt;script&gt;" in html or "&#x3C;script&#x3E;" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_shows_derived_indicators(
        self, mock_build_pdf, dpia_evf_result, dpia_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "Automated Decision Making" in html or "automated_decision_making" in html
        assert "High Risk Processing" in html or "high_risk_processing" in html

    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_shows_session_notes(
        self, mock_build_pdf, dpia_evf_result, dpia_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(dpia_evf_result, dpia_chrome_context)

        html = captured["html"]
        assert "human review" in html.lower()


    @patch("runtime.reporting.dpia.build_pdf")
    def test_render_empty_fields_fallback(
        self, mock_build_pdf, dpia_evf_result_empty_fields, dpia_chrome_context
    ):
        """Question_answers and session_notes fallback paths covered."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-dpia"

        mock_build_pdf.side_effect = side_effect
        DPIARenderer().render(dpia_evf_result_empty_fields, dpia_chrome_context)

        html = captured["html"]
        assert "No processing description data available" in html
        assert "No mitigation measures documented" in html


class TestBuildDpiaBody:
    """_build_dpia_body helper tests (also verifies FRIA reuse contract)."""

    def test_gdpr_section_headers(self, dpia_evf_result):
        """All 5 GDPR Art 35(7) section headers present."""
        html = _build_dpia_body(dpia_evf_result)
        assert "DPIA Overview" in html
        assert "Systematic Description of Processing Operations and Purposes" in html
        assert "Assessment of Necessity and Proportionality" in html
        assert "Assessment of Risks to Rights and Freedoms" in html
        assert "Measures Envisaged to Address Risks" in html

    def test_dpia_section_css_classes(self, dpia_evf_result):
        """HTML uses stable CSS class names per reuse contract."""
        html = _build_dpia_body(dpia_evf_result)
        assert 'class="dpia-section' in html
        assert 'class="dpia-overview"' in html or "dpia-overview" in html
        assert 'class="dpia-questions"' in html or "dpia-questions" in html
        assert 'class="dpia-notes"' in html or "dpia-notes" in html

    def test_question_answers_displayed(self, dpia_evf_result):
        html = _build_dpia_body(dpia_evf_result)
        assert "dpia_processing_description" in html
        assert "dpia_mitigation" in html
        assert "Loan approval system" in html

    def test_risk_signal_displayed(self, dpia_evf_result):
        html = _build_dpia_body(dpia_evf_result)
        assert "GAP" in html
        assert "high" in html

    def test_empty_result(self, empty_dpia_evf_result):
        html = _build_dpia_body(empty_dpia_evf_result)
        assert "No DPIA domain data available" in html
        assert "DPIA Overview" in html

    def test_empty_fields_fallback(self, dpia_evf_result_empty_fields):
        """Empty question_answers and session_notes hit fallback paths."""
        html = _build_dpia_body(dpia_evf_result_empty_fields)
        assert "No processing description data available" in html
        assert "No mitigation measures documented" in html

    def test_reuse_contract_callable(self, dpia_evf_result):
        """build_body is accessible for FRIA to call per reuse contract."""
        renderer = DPIARenderer()
        body = renderer.build_body(dpia_evf_result)
        assert isinstance(body, str)
        assert len(body) > 100
        assert "DPIA Overview" in body

    def test_reuse_contract_returns_same_as_internal(self, dpia_evf_result):
        """build_body returns same HTML as _build_dpia_body."""
        renderer = DPIARenderer()
        body = renderer.build_body(dpia_evf_result)
        internal = _build_dpia_body(dpia_evf_result)
        assert body == internal
