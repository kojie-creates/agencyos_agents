"""Tests for ACRRenderer (WQ-UNI-509)."""
from __future__ import annotations

from unittest.mock import ANY, patch

from src.protocols.runtime.reporting.acr import ACRRenderer
from src.protocols.runtime.reporting.chrome import DocType


class TestACRRenderer:
    """ACRRenderer unit tests."""

    def test_doc_type(self):
        assert ACRRenderer.DOC_TYPE == DocType.ACR

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_calls_build_pdf(
        self, mock_build_pdf, acr_evf_result, acr_chrome_context
    ):
        mock_build_pdf.return_value = b"%PDF-acr"
        result = ACRRenderer().render(acr_evf_result, acr_chrome_context)
        assert result == b"%PDF-acr"
        mock_build_pdf.assert_called_once_with(acr_chrome_context, body_html=ANY)

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_contains_domain_data(
        self, mock_build_pdf, acr_evf_result, acr_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-acr"

        mock_build_pdf.side_effect = side_effect
        ACRRenderer().render(acr_evf_result, acr_chrome_context)

        html = captured["html"]
        assert "ebo_system_and_decision_type" in html
        assert "Internal loan approval system" in html
        assert "ia_operator_benefit_mechanism" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_article_references(
        self, mock_build_pdf, acr_evf_result, acr_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-acr"

        mock_build_pdf.side_effect = side_effect
        ACRRenderer().render(acr_evf_result, acr_chrome_context)

        html = captured["html"]
        assert "ACR §1" in html
        assert "ACR §2" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_unknown_domain_fallback(
        self, mock_build_pdf, acr_evf_result_unknown_domain, acr_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-acr"

        mock_build_pdf.side_effect = side_effect
        ACRRenderer().render(acr_evf_result_unknown_domain, acr_chrome_context)

        html = captured["html"]
        assert "ACR §99" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_empty_result(
        self, mock_build_pdf, empty_acr_evf_result, acr_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-acr"

        mock_build_pdf.side_effect = side_effect
        ACRRenderer().render(empty_acr_evf_result, acr_chrome_context)

        html = captured["html"]
        assert "<p>No matrix data available.</p>" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_empty_answer_yields_empty_evidence(
        self, mock_build_pdf, acr_evf_result_empty_answer, acr_chrome_context
    ):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-acr"

        mock_build_pdf.side_effect = side_effect
        result = ACRRenderer().render(acr_evf_result_empty_answer, acr_chrome_context)

        assert result == b"%PDF-acr"
        html = captured["html"]
        # Question id appears as obligation, evidence cell is empty.
        assert "ebo_q_blank" in html
        assert "<td></td>" in html
