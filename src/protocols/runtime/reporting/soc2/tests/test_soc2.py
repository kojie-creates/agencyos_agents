"""Tests for SOC2Renderer (WQ-UNI-508)."""
from __future__ import annotations

from unittest.mock import ANY, patch

from src.protocols.runtime.evf.engine._result import (
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.soc2 import SOC2Renderer


class TestSOC2Renderer:
    """SOC2Renderer unit tests."""

    def test_doc_type(self):
        assert SOC2Renderer.DOC_TYPE == DocType.SOC2

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, soc2_evf_result, soc2_chrome_context):
        mock_build_pdf.return_value = b"%PDF-soc2"
        result = SOC2Renderer().render(soc2_evf_result, soc2_chrome_context)
        assert result == b"%PDF-soc2"
        mock_build_pdf.assert_called_once_with(soc2_chrome_context, body_html=ANY)

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_contains_domain_data(self, mock_build_pdf, soc2_evf_result, soc2_chrome_context):
        """Domain question answers appear in rendered HTML."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-soc2"

        mock_build_pdf.side_effect = side_effect
        SOC2Renderer().render(soc2_evf_result, soc2_chrome_context)

        html = captured["html"]
        assert "ebo_system_and_decision_type" in html
        assert "Internal loan approval system" in html
        assert "ia_operator_benefit_mechanism" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_tsc_references(self, mock_build_pdf, soc2_chrome_context):
        """TSC criterion references from _DOMAIN_TSC_MAP appear in table."""
        result = EVFResult(
            session_id="tsc-refs",
            generated_at="2026-05-08T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=1,
                    domain_key="execution_boundary_ownership",
                    domain_label="EBO",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q_ebo": "answer"},
                    session_notes="",
                    derived_indicators={},
                ),
                DomainResult(
                    domain_id=11,
                    domain_key="tdg",
                    domain_label="TDG",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q_tdg": "answer"},
                    session_notes="",
                    derived_indicators={},
                ),
                DomainResult(
                    domain_id=15,
                    domain_key="trc",
                    domain_label="TRC",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q_trc": "answer"},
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
            return b"%PDF-soc2"

        mock_build_pdf.side_effect = side_effect
        SOC2Renderer().render(result, soc2_chrome_context)

        html = captured["html"]
        assert "CC1.1" in html
        assert "PI1.1" in html
        assert "C1.1" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_empty_result(self, mock_build_pdf, empty_soc2_evf_result, soc2_chrome_context):
        """Empty EVFResult renders no-matrix-data placeholder."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-soc2"

        mock_build_pdf.side_effect = side_effect
        SOC2Renderer().render(empty_soc2_evf_result, soc2_chrome_context)

        html = captured["html"]
        assert "No matrix data available" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_risk_signal_in_status(self, mock_build_pdf, soc2_evf_result, soc2_chrome_context):
        """Risk signal values appear as status in table."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-soc2"

        mock_build_pdf.side_effect = side_effect
        SOC2Renderer().render(soc2_evf_result, soc2_chrome_context)

        html = captured["html"]
        assert "GAP" in html
        assert "CRITICAL" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_table_columns(self, mock_build_pdf, soc2_evf_result, soc2_chrome_context):
        """Table has expected column headers (inherited from base)."""
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-soc2"

        mock_build_pdf.side_effect = side_effect
        SOC2Renderer().render(soc2_evf_result, soc2_chrome_context)

        html = captured["html"]
        assert "Article</th>" in html
        assert "Obligation</th>" in html
        assert "Status</th>" in html
        assert "Evidence Reference</th>" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_html_escaping(self, mock_build_pdf, soc2_chrome_context):
        """XSS vectors in input are HTML-escaped."""
        evil = EVFResult(
            session_id="evil",
            generated_at="2026-05-08T12:00:00+00:00",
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
        SOC2Renderer().render(evil, soc2_chrome_context)

        html = captured["html"]
        assert "&lt;img src=x onerror=alert(1)&gt;" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_evidence_truncated(self, mock_build_pdf, soc2_chrome_context):
        """Evidence ref truncated at 80 chars."""
        long_answer = "X" * 200
        result = EVFResult(
            session_id="long",
            generated_at="2026-05-08T12:00:00+00:00",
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
        SOC2Renderer().render(result, soc2_chrome_context)

        html = captured["html"]
        assert "X" * 80 in html
        assert "X" * 81 not in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_unknown_domain_fallback(self, mock_build_pdf, soc2_chrome_context):
        """Unknown domain_key yields f'TSC-{domain_id}' fallback."""
        result = EVFResult(
            session_id="unknown-domain",
            generated_at="2026-05-08T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=99,
                    domain_key="not_in_map",
                    domain_label="Unknown",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q_unk": "answer text"},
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
        SOC2Renderer().render(result, soc2_chrome_context)

        html = captured["html"]
        assert "TSC-99" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_tsc_sort_order(self, mock_build_pdf, soc2_chrome_context):
        """Rows sorted by article_ref with natural sort.

        Uses two domains whose mapped TSC strings have embedded digits
        to demonstrate natural sort behaviour. Inserts in reverse-mapped
        order; expects CC1.1 to precede CC2.1 in HTML.
        """
        result = EVFResult(
            session_id="sort-test",
            generated_at="2026-05-08T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                # adoption_pathway -> CC2.1 (inserted first)
                DomainResult(
                    domain_id=3,
                    domain_key="adoption_pathway",
                    domain_label="Adoption Pathway",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"ap_q1": "test"},
                    session_notes="",
                    derived_indicators={},
                ),
                # execution_boundary_ownership -> CC1.1 (inserted second)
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
        SOC2Renderer().render(result, soc2_chrome_context)

        html = captured["html"]
        cc11_pos = html.index("CC1.1")
        cc21_pos = html.index("CC2.1")
        assert cc11_pos < cc21_pos
