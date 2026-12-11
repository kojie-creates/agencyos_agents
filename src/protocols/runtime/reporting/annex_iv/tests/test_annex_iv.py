"""Tests for AnnexIVRenderer (WQ-UNI-505)."""
from __future__ import annotations

from unittest.mock import ANY, patch

import pytest

from src.protocols.runtime.reporting.annex_iv import AnnexIVRenderer
from src.protocols.runtime.reporting.chrome import DocType


class TestAnnexIVRenderer:
    """AnnexIVRenderer unit tests."""

    def test_doc_type(self):
        assert AnnexIVRenderer.DOC_TYPE == DocType.ANNEX_IV

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, annex_iv_evf_result, annex_iv_chrome_context):
        mock_build_pdf.return_value = b"%PDF-annex-iv"
        result = AnnexIVRenderer().render(annex_iv_evf_result, annex_iv_chrome_context)
        assert result == b"%PDF-annex-iv"
        mock_build_pdf.assert_called_once_with(annex_iv_chrome_context, body_html=ANY)

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_contains_domain_data(self, mock_build_pdf, annex_iv_evf_result, annex_iv_chrome_context):
        """Domain question answers appear in rendered HTML."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-annex-iv"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(annex_iv_evf_result, annex_iv_chrome_context)

        html = captured["html"]
        assert "ebo_system_and_decision_type" in html
        assert "Internal loan approval system" in html
        assert "ia_operator_benefit_mechanism" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_article_references(self, mock_build_pdf, annex_iv_evf_result, annex_iv_chrome_context):
        """Article references from _DOMAIN_ARTICLE_MAP appear in table."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-annex-iv"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(annex_iv_evf_result, annex_iv_chrome_context)

        html = captured["html"]
        assert "Art. 9" in html
        assert "Art. 10" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_empty_result(self, mock_build_pdf, empty_annex_iv_evf_result, annex_iv_chrome_context):
        """Empty EVFResult renders no-matrix-data placeholder."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-annex-iv"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(empty_annex_iv_evf_result, annex_iv_chrome_context)

        html = captured["html"]
        assert "No matrix data available" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_risk_signal_in_status(self, mock_build_pdf, annex_iv_evf_result, annex_iv_chrome_context):
        """Risk signal values appear as status in table."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-annex-iv"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(annex_iv_evf_result, annex_iv_chrome_context)

        html = captured["html"]
        assert "GAP" in html
        assert "CRITICAL" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_table_columns(self, mock_build_pdf, annex_iv_evf_result, annex_iv_chrome_context):
        """Table has expected column headers."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-annex-iv"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(annex_iv_evf_result, annex_iv_chrome_context)

        html = captured["html"]
        assert "Article</th>" in html
        assert "Obligation</th>" in html
        assert "Status</th>" in html
        assert "Evidence Reference</th>" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_html_escaping(self, mock_build_pdf, annex_iv_chrome_context):
        """XSS vectors in input are HTML-escaped."""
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
                    domain_id=1,
                    domain_key="execution_boundary_ownership",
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
        )

        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(evil, annex_iv_chrome_context)

        html = captured["html"]
        # article_title with <script> not rendered (field not in _assemble_table_html)
        # evidence_ref <img> MUST be HTML-escaped
        assert "&lt;img src=x onerror=alert(1)&gt;" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_evidence_truncated(self, mock_build_pdf, annex_iv_chrome_context):
        """Evidence ref truncated at 80 chars."""
        from src.protocols.runtime.evf.engine._result import (
            DomainResult,
            EVFResult,
            RiskSignal,
            CompositeIndicators,
        )

        long_answer = "X" * 200
        result = EVFResult(
            session_id="long",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=1,
                    domain_key="execution_boundary_ownership",
                    domain_label="Test",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q1": long_answer},
                    session_notes="",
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
        )

        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(result, annex_iv_chrome_context)

        html = captured["html"]
        assert "X" * 80 in html
        assert "X" * 81 not in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_article_sort_order(self, mock_build_pdf, annex_iv_chrome_context):
        """Rows sorted by article_ref with natural sort."""
        from src.protocols.runtime.evf.engine._result import (
            DomainResult,
            EVFResult,
            RiskSignal,
            CompositeIndicators,
        )

        result = EVFResult(
            session_id="sort-test",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=2,
                    domain_key="incentive_alignment",
                    domain_label="Incentive Alignment",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"ia_q1": "test"},
                    session_notes="",
                    derived_indicators={},
                ),
                DomainResult(
                    domain_id=1,
                    domain_key="execution_boundary_ownership",
                    domain_label="Execution Boundary Ownership",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"ebo_q1": "test"},
                    session_notes="",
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
        )

        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = side_effect
        AnnexIVRenderer().render(result, annex_iv_chrome_context)

        html = captured["html"]
        art9_pos = html.index("Art. 9")
        art10_pos = html.index("Art. 10")
        assert art9_pos < art10_pos
