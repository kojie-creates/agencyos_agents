"""Tests for MatrixRenderer concrete implementation — WQ-UNI-500."""
from __future__ import annotations

from unittest.mock import ANY, patch

import pytest

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType
from src.protocols.runtime.reporting.evf_matrix._matrix import MatrixRenderer


class TestMatrixRenderer:
    """MatrixRenderer concrete implementation tests."""

    def setup_method(self):
        self.renderer = MatrixRenderer()
        self.renderer.DOC_TYPE = DocType.MATRIX

    def test_doc_type(self):
        assert MatrixRenderer.DOC_TYPE == DocType.MATRIX

    def test_build_table_data_returns_correct_count(self, sample_evf_result):
        """Each domain question becomes one row."""
        rows = self.renderer._build_table_data(sample_evf_result)
        # 2 + 1 + 1 = 4 questions across 3 domains
        assert len(rows) == 4

    def test_build_table_data_contains_domain_data(self, sample_evf_result):
        rows = self.renderer._build_table_data(sample_evf_result)
        articles = {r.article_ref for r in rows}
        assert "Art. 9" in articles
        assert "Art. 10" in articles
        assert "Art. 11" in articles

    def test_build_table_data_empty_domains(self):
        empty = EVFResult(
            session_id="empty",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
        )
        rows = self.renderer._build_table_data(empty)
        assert len(rows) == 0

    def test_build_table_data_truncates_long_evidence(self):
        """Evidence ref truncated to 80 chars."""
        long_result = EVFResult(
            session_id="long",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                type(
                    "DomainResult",
                    (),
                    {
                        "domain_id": 1,
                        "domain_key": "execution_boundary_ownership",
                        "domain_label": "Test",
                        "risk_signal": type("RS", (), {"value": "PASS"})(),
                        "confidence": "high",
                        "question_answers": {
                            "test_q": "A" * 200,
                        },
                        "session_notes": "",
                        "derived_indicators": {},
                    },
                )(),
            ),
        )
        rows = self.renderer._build_table_data(long_result)
        assert len(rows[0].evidence_ref) == 80

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, sample_evf_result, chrome_context):
        """render() passes HTML body through to build_pdf."""
        mock_build_pdf.return_value = b"%PDF-mock"
        result = self.renderer.render(sample_evf_result, chrome_context)
        assert result == b"%PDF-mock"
        mock_build_pdf.assert_called_once_with(
            chrome_context,
            body_html=ANY,
        )

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_html_contains_table(self, mock_build_pdf, sample_evf_result, chrome_context):
        """HTML body passed to build_pdf contains table tags."""
        captured = {}

        def _side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = _side_effect
        self.renderer.render(sample_evf_result, chrome_context)
        html = captured["html"]
        assert "<table" in html
        assert "</table>" in html
        assert "Article" in html
        assert "Status" in html

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_sorts_rows(self, mock_build_pdf, sample_evf_result, chrome_context):
        """Rows in rendered HTML are in correct sort order."""
        captured = {}

        def _side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = _side_effect

        # Create result with out-of-order articles
        from src.protocols.runtime.evf.engine._result import DomainResult, RiskSignal

        unsorted = EVFResult(
            session_id="unsorted",
            generated_at="2026-05-07T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=3,
                    domain_key="adoption_pathway",
                    domain_label="Adoption Pathway",
                    risk_signal=RiskSignal.PASS,
                    confidence="medium",
                    question_answers={"ap_test": "test"},
                    session_notes="",
                    derived_indicators={},
                ),
                DomainResult(
                    domain_id=1,
                    domain_key="execution_boundary_ownership",
                    domain_label="Execution Boundary Ownership",
                    risk_signal=RiskSignal.GAP,
                    confidence="high",
                    question_answers={"ebo_test": "test"},
                    session_notes="",
                    derived_indicators={},
                ),
            ),
        )

        self.renderer.render(unsorted, chrome_context)
        html = captured["html"]
        # Art. 9 should appear before Art. 11 in the rendered table
        art_9_pos = html.index("Art. 9")
        art_11_pos = html.index("Art. 11")
        assert art_9_pos < art_11_pos
