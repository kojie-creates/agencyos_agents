"""Tests for UkRegulatoryPackRenderer (WQ-UNI-507)."""
from __future__ import annotations

from unittest.mock import ANY, patch

import pytest

from src.protocols.runtime.evf.engine._result import (
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.uk_regulatory_pack import UkRegulatoryPackRenderer


class TestUkRegulatoryPackRenderer:
    """UkRegulatoryPackRenderer unit tests."""

    def test_doc_type(self):
        assert UkRegulatoryPackRenderer.DOC_TYPE == DocType.UK_REGULATORY_PACK

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, uk_evf_result, uk_chrome_context):
        mock_build_pdf.return_value = b"%PDF-uk-pack"
        result = UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)
        assert result == b"%PDF-uk-pack"
        mock_build_pdf.assert_called_once_with(uk_chrome_context, body_html=ANY)

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_contains_domain_data(self, mock_build_pdf, uk_evf_result, uk_chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)

        html = captured["html"]
        assert "ebo_system_and_decision_type" in html
        assert "Internal loan approval system" in html
        assert "ail_adm_decision_type" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_clause_references(self, mock_build_pdf, uk_evf_result, uk_chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)

        html = captured["html"]
        assert "SMCR SMF 1" in html
        assert "UK GDPR Art 22" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_empty_result(self, mock_build_pdf, empty_uk_evf_result, uk_chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(empty_uk_evf_result, uk_chrome_context)

        assert "No matrix data available" in captured["html"]

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_risk_signal_in_status(self, mock_build_pdf, uk_evf_result, uk_chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)

        html = captured["html"]
        assert "GAP" in html
        assert "CRITICAL" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_table_columns(self, mock_build_pdf, uk_evf_result, uk_chrome_context):
        captured = {}

        def side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)

        html = captured["html"]
        assert "Article</th>" in html
        assert "Obligation</th>" in html
        assert "Status</th>" in html
        assert "Evidence Reference</th>" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_html_escaping(self, mock_build_pdf, uk_chrome_context):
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
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(evil, uk_chrome_context)

        assert "&lt;img src=x onerror=alert(1)&gt;" in captured["html"]

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_evidence_truncated(self, mock_build_pdf, uk_chrome_context):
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
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(result, uk_chrome_context)

        html = captured["html"]
        assert "X" * 80 in html
        assert "X" * 81 not in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_clause_sort_order(self, mock_build_pdf, uk_chrome_context):
        """Natural sort: FCA SYSC 4 must precede FCA SYSC 10."""
        result = EVFResult(
            session_id="sort-test",
            generated_at="2026-05-08T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=8,
                    domain_key="gate_integrity_under_pressure",
                    domain_label="Gate Integrity",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"gip_q1": "test"},
                    session_notes="",
                    derived_indicators={},
                ),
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
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(result, uk_chrome_context)

        html = captured["html"]
        sysc4_pos = html.index("FCA SYSC 4")
        sysc10_pos = html.index("FCA SYSC 10")
        assert sysc4_pos < sysc10_pos

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_unknown_domain_fallback(self, mock_build_pdf, uk_chrome_context):
        """domain_key absent from map → 'UK §<domain_id>' fallback."""
        result = EVFResult(
            session_id="fallback",
            generated_at="2026-05-08T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=99,
                    domain_key="not_in_map_xyz",
                    domain_label="Unknown",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={"q1": "ans"},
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
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect
        UkRegulatoryPackRenderer().render(result, uk_chrome_context)

        assert "UK §99" in captured["html"]

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_backend_dispatch_smoke(
        self, mock_build_pdf, uk_evf_result, uk_chrome_context, monkeypatch
    ):
        """Renderer is backend-agnostic: same call regardless of PDF_BACKEND."""
        mock_build_pdf.return_value = b"%PDF"

        captured_args = []

        def side_effect(ctx, body_html=""):
            captured_args.append((ctx, body_html))
            return b"%PDF"

        mock_build_pdf.side_effect = side_effect

        monkeypatch.setenv("PDF_BACKEND", "pdfshift")
        UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)
        monkeypatch.setenv("PDF_BACKEND", "gotenberg")
        UkRegulatoryPackRenderer().render(uk_evf_result, uk_chrome_context)

        assert len(captured_args) == 2
        assert captured_args[0][0] is uk_chrome_context
        assert captured_args[1][0] is uk_chrome_context
        assert captured_args[0][1] == captured_args[1][1]
