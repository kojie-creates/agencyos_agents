"""Tests for EuAiActMappingRenderer — WQ-UNI-506."""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from src.protocols.runtime.evf.engine._result import (
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType, compute_html_hash
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._eu_ai_act_articles import EU_AI_ACT_ARTICLES
from src.protocols.runtime.reporting.evf_matrix._eu_ai_act_mapping import EuAiActMappingRenderer


@pytest.fixture
def empty_evf_result() -> EVFResult:
    return EVFResult(
        session_id="evf-test-506-empty",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def two_domain_same_article_result() -> EVFResult:
    """Two domains both map to Art. 9 (one via map, one via fallback domain_id=9)."""
    return EVFResult(
        session_id="evf-test-506-dup",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
        domain_results=(
            DomainResult(
                domain_id=1,
                domain_key="execution_boundary_ownership",
                domain_label="Execution Boundary Ownership",
                risk_signal=RiskSignal.GAP,
                confidence="high",
                question_answers={},
                session_notes="",
                derived_indicators={},
            ),
            DomainResult(
                domain_id=9,
                domain_key="custom_domain_no_map",
                domain_label="Custom",
                risk_signal=RiskSignal.PASS,
                confidence="medium",
                question_answers={},
                session_notes="",
                derived_indicators={},
            ),
        ),
    )


@pytest.fixture
def eu_chrome_context() -> ChromeContext:
    return ChromeContext(
        doc_type=DocType.EU_AI_ACT_MAPPING,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="EUAI-506-TEST",
        date="2026-05-08",
        title="EU AI Act Article Mapping",
        subtitle="WQ-UNI-506",
        disclaimer_text="Confidential test document",
    )


class TestEuAiActMappingRenderer:
    """Renderer contract tests."""

    def setup_method(self):
        self.renderer = EuAiActMappingRenderer()

    def test_doc_type(self):
        assert EuAiActMappingRenderer.DOC_TYPE is DocType.EU_AI_ACT_MAPPING

    def test_inherits_matrix_base(self):
        assert issubclass(EuAiActMappingRenderer, MatrixRendererBase)

    def test_build_table_data_includes_all_registry_articles(self, sample_evf_result):
        rows = self.renderer._build_table_data(sample_evf_result)
        seen = {r.article_ref for r in rows}
        assert set(EU_AI_ACT_ARTICLES.keys()) <= seen

    def test_mapped_article_uses_risk_signal_status(self, sample_evf_result):
        rows = self.renderer._build_table_data(sample_evf_result)
        # Art. 9 maps to execution_boundary_ownership (RiskSignal.GAP in fixture)
        art9_rows = [r for r in rows if r.article_ref == "Art. 9"]
        assert len(art9_rows) == 1
        assert art9_rows[0].status == RiskSignal.GAP.value
        assert art9_rows[0].evidence_ref == "execution_boundary_ownership"

    def test_unmapped_article_uses_not_mapped_status(self, sample_evf_result):
        rows = self.renderer._build_table_data(sample_evf_result)
        # Art. 6 is in-scope-uncovered, no domain matches
        art6_rows = [r for r in rows if r.article_ref == "Art. 6"]
        assert len(art6_rows) == 1
        assert art6_rows[0].status == "NOT_MAPPED"
        assert art6_rows[0].evidence_ref == ""

    def test_multiple_domains_same_article(self, two_domain_same_article_result):
        rows = self.renderer._build_table_data(two_domain_same_article_result)
        art9_rows = [r for r in rows if r.article_ref == "Art. 9"]
        assert len(art9_rows) == 2
        evidence_refs = {r.evidence_ref for r in art9_rows}
        assert evidence_refs == {"execution_boundary_ownership", "custom_domain_no_map"}

    def test_empty_evf_result_emits_all_not_mapped(self, empty_evf_result):
        rows = self.renderer._build_table_data(empty_evf_result)
        assert len(rows) == len(EU_AI_ACT_ARTICLES)
        assert all(r.status == "NOT_MAPPED" for r in rows)
        assert all(r.evidence_ref == "" for r in rows)

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_render_calls_build_pdf_via_base(
        self, mock_build_pdf, sample_evf_result, eu_chrome_context
    ):
        mock_build_pdf.return_value = b"%PDF-mock"
        result = self.renderer.render(sample_evf_result, eu_chrome_context)
        assert result == b"%PDF-mock"
        mock_build_pdf.assert_called_once()
        args, _kwargs = mock_build_pdf.call_args
        assert args[0].doc_type == DocType.EU_AI_ACT_MAPPING

    @patch("runtime.reporting.evf_matrix._base.build_pdf")
    def test_sort_order_natural_then_system_index(
        self, mock_build_pdf, sample_evf_result, eu_chrome_context
    ):
        captured = {}

        def _side_effect(ctx, body_html=""):
            captured["html"] = body_html
            return b"%PDF-mock"

        mock_build_pdf.side_effect = _side_effect
        self.renderer.render(sample_evf_result, eu_chrome_context)
        html = captured["html"]
        # Natural sort: Art. 9 before Art. 10
        assert html.index("Art. 9") < html.index("Art. 10")

    def test_render_pdfshift_backend(self, sample_evf_result, eu_chrome_context, monkeypatch):
        monkeypatch.delenv("PDF_BACKEND", raising=False)
        with patch(
            "runtime.reporting.chrome._render_to_pdfshift",
            return_value=b"%PDF-pdfshift",
        ) as mock_pdfshift:
            result = self.renderer.render(sample_evf_result, eu_chrome_context)
            assert result == b"%PDF-pdfshift"
            mock_pdfshift.assert_called_once()
            sealed_html = mock_pdfshift.call_args[0][0]
            # SHA-256 hash should appear in the sealed HTML
            assert len(sealed_html) > 0

    def test_render_gotenberg_backend(self, sample_evf_result, eu_chrome_context, monkeypatch):
        monkeypatch.setenv("PDF_BACKEND", "gotenberg")
        with patch(
            "runtime.reporting.chrome._render_to_gotenberg",
            return_value=b"%PDF-gotenberg",
        ) as mock_gotenberg:
            result = self.renderer.render(sample_evf_result, eu_chrome_context)
            assert result == b"%PDF-gotenberg"
            mock_gotenberg.assert_called_once()

    def test_seal_roundtrip(self, sample_evf_result, eu_chrome_context, monkeypatch):
        """Sealed HTML carries SHA-256 of pre-hash canonical HTML."""
        monkeypatch.delenv("PDF_BACKEND", raising=False)
        captured = {}

        def _capture(html_arg, _cfg):
            captured["html"] = html_arg
            return b"%PDF-mock"

        with patch(
            "runtime.reporting.chrome._render_to_pdfshift",
            side_effect=_capture,
        ):
            self.renderer.render(sample_evf_result, eu_chrome_context)

        sealed_html = captured["html"]
        # Reproduce pre-hash assembly to compute expected hash
        import dataclasses

        from src.protocols.runtime.reporting.chrome._assembler import assemble_html

        rows = self.renderer._build_table_data(sample_evf_result)
        sorted_rows = self.renderer._sort_rows(rows)
        body_html = self.renderer._assemble_table_html(sorted_rows)
        prehash_ctx = dataclasses.replace(eu_chrome_context, sha256_hash="")
        prehash_html = assemble_html(prehash_ctx, body_html=body_html)
        expected_hash = compute_html_hash(prehash_html)
        assert expected_hash in sealed_html
