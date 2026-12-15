"""Tests for FRIARenderer and _build_fria_body (WQ-UNI-503)."""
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
from src.protocols.runtime.reporting.fria import (
    FRIARenderer,
    _FRIA_FIELD_IDS,
    _build_fria_body,
)


# Art 27 section headings (from architect design REQ table).
_ART27_HEADINGS = (
    "FRIA Overview",
    "Intended Purpose and Process",
    "Period and Frequency of Use",
    "Affected Natural Persons",
    "Specific Risks of Harm",
    "Human Oversight Measures",
    "Mitigation and Escalation",
    "Applicability and Status",
    "Embedded DPIA (Art 27(4))",
    "Practitioner Notes",
)


def _capture_html(mock_build_pdf):
    """Configure mock_build_pdf to capture body_html and return stub bytes."""
    captured: dict[str, str] = {}

    def side_effect(ctx, body_html=""):
        captured["html"] = body_html
        return b"%PDF-fria"

    mock_build_pdf.side_effect = side_effect
    return captured


class TestFRIARenderer:
    """FRIARenderer unit tests."""

    # 1
    def test_doc_type(self):
        assert FRIARenderer.DOC_TYPE == DocType.FRIA

    # 2
    @patch("runtime.reporting.fria.build_pdf")
    def test_render_calls_build_pdf(self, mock_build_pdf, fria_evf_result, fria_chrome_context):
        mock_build_pdf.return_value = b"%PDF-fria"
        result = FRIARenderer().render(fria_evf_result, fria_chrome_context)
        assert result == b"%PDF-fria"
        mock_build_pdf.assert_called_once_with(fria_chrome_context, body_html=ANY)

    # 3
    @patch("runtime.reporting.fria.build_pdf")
    def test_render_html_contains_art27_sections(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        for heading in _ART27_HEADINGS:
            assert heading in html, f"missing Art 27 heading: {heading}"

    # 4
    @patch("runtime.reporting.fria.build_pdf")
    def test_render_shows_question_answers(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        # Pick representative answer values from fully-populated fixture.
        assert "Loan-decisioning system" in html
        assert "Chief Risk Officer" in html
        assert "FRA national contact point" in html

    # 5
    @patch("runtime.reporting.fria.build_pdf")
    def test_render_shows_risk_signal_and_applicability(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        assert "HARD-BLOCK" in html
        assert "risk-hard_block" in html  # underscored class name
        # applicability + status appear in overview block
        assert "Applicability:" in html
        assert "Status:" in html

    # 6
    @patch("runtime.reporting.fria.build_pdf")
    def test_dpia_embed_present(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        assert '<div class="fria-section fria-dpia-embed">' in html
        assert "<h2>Embedded DPIA (Art 27(4))</h2>" in html

    # 7
    @patch("runtime.reporting.fria.build_pdf")
    @patch("runtime.reporting.fria.DPIARenderer")
    def test_dpia_embed_verbatim(
        self, mock_dpia_cls, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        sentinel = '<div class="dpia-section">SENTINEL_DPIA_42</div>'
        mock_dpia_cls.return_value.build_body.return_value = sentinel
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        assert sentinel in html  # unescaped, verbatim

    # 8
    @patch("runtime.reporting.fria.build_pdf")
    @patch("runtime.reporting.fria.DPIARenderer")
    def test_dpia_embed_called_once(
        self, mock_dpia_cls, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        mock_dpia_cls.return_value.build_body.return_value = "<div>x</div>"
        mock_build_pdf.return_value = b"%PDF-fria"
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        assert mock_dpia_cls.return_value.build_body.call_count == 1

    # 9
    @patch("runtime.reporting.fria.build_pdf")
    def test_empty_fria_result(
        self, mock_build_pdf, empty_fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(empty_fria_evf_result, fria_chrome_context)
        html = captured["html"]
        # All 9 native section placeholders rendered
        assert html.count("No FRIA data available") >= 9
        # DPIA embed still appears
        assert "Embedded DPIA (Art 27(4))" in html

    # 10
    @patch("runtime.reporting.fria.build_pdf")
    def test_empty_fria_empty_dpia(
        self, mock_build_pdf, empty_fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(empty_fria_evf_result, fria_chrome_context)
        html = captured["html"]
        # 9 FRIA placeholders
        assert html.count("No FRIA data available") >= 9
        # DPIA's own placeholder (5 sections) still present via embed
        assert "No DPIA domain data available" in html
        assert "DPIA Overview" in html

    # 11
    @patch("runtime.reporting.fria.build_pdf")
    def test_html_escaping(self, mock_build_pdf, fria_chrome_context):
        evil = EVFResult(
            session_id="evil-fria",
            generated_at="2026-05-08T12:00:00+00:00",
            schema_version="2.1.0",
            domain_results=(
                DomainResult(
                    domain_id=17,
                    domain_key="fria",
                    domain_label="<script>alert('x')</script>",
                    risk_signal=RiskSignal.PASS,
                    confidence="high",
                    question_answers={
                        "fria_decision_role": "<img src=x onerror=alert(1)>",
                        "fria_assessment_conducted": "<b>bold</b> & ampersand",
                    },
                    session_notes="<script>bad</script>",
                    derived_indicators={"flag": True},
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
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(evil, fria_chrome_context)
        html = captured["html"]
        # Raw <script> from FRIA fields must not appear unescaped.
        assert "<script>bad</script>" not in html
        assert "<img src=x onerror=alert(1)>" not in html
        assert "&lt;script&gt;bad&lt;/script&gt;" in html or "&#x3C;script&#x3E;" in html

    # 12 — field-coverage attestation
    @patch("runtime.reporting.fria.build_pdf")
    def test_all_fria_fields_referenced(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        for field_id in _FRIA_FIELD_IDS:
            assert field_id in html, f"FRIA field not referenced in body: {field_id}"
        assert len(_FRIA_FIELD_IDS) == 9

    # 13 — section ordering
    @patch("runtime.reporting.fria.build_pdf")
    def test_section_order(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        idx_overview = html.index("FRIA Overview")
        idx_purpose = html.index("Intended Purpose and Process")
        idx_app_status = html.index("Applicability and Status")
        idx_dpia = html.index("Embedded DPIA (Art 27(4))")
        idx_notes = html.index("Practitioner Notes")
        assert idx_overview < idx_purpose < idx_app_status < idx_dpia < idx_notes

    # 14
    @patch("runtime.reporting.fria.build_pdf")
    def test_risk_badge_class_naming(
        self, mock_build_pdf, fria_evf_result, fria_chrome_context
    ):
        captured = _capture_html(mock_build_pdf)
        FRIARenderer().render(fria_evf_result, fria_chrome_context)
        html = captured["html"]
        # HARD-BLOCK -> hard_block (lowered + dashes to underscores)
        assert 'class="risk-badge risk-hard_block"' in html


class TestFRIAGoldenPDF:
    """Integration tests covering both PDF backends."""

    # 15
    @patch("runtime.reporting.chrome._render_to_pdfshift")
    def test_golden_pdf_pdfshift(
        self, mock_pdfshift, monkeypatch, fria_evf_result, fria_chrome_context
    ):
        monkeypatch.setenv("PDF_BACKEND", "pdfshift")
        mock_pdfshift.return_value = b"%PDF-pdfshift-stub"
        out = FRIARenderer().render(fria_evf_result, fria_chrome_context)
        assert out == b"%PDF-pdfshift-stub"
        assert mock_pdfshift.call_count == 1

    # 16
    @patch("runtime.reporting.chrome._render_to_gotenberg")
    def test_golden_pdf_gotenberg(
        self, mock_gotenberg, monkeypatch, fria_evf_result, fria_chrome_context
    ):
        monkeypatch.setenv("PDF_BACKEND", "gotenberg")
        mock_gotenberg.return_value = b"%PDF-gotenberg-stub"
        out = FRIARenderer().render(fria_evf_result, fria_chrome_context)
        assert out == b"%PDF-gotenberg-stub"
        assert mock_gotenberg.call_count == 1

    # 17
    @patch("runtime.reporting.chrome._render_to_pdfshift")
    def test_sealed_html_round_trip(
        self, mock_pdfshift, monkeypatch, fria_evf_result, fria_chrome_context
    ):
        """Sealed HTML embeds a SHA-256 hash equal to hash of the empty-seal canonical HTML."""
        monkeypatch.setenv("PDF_BACKEND", "pdfshift")
        captured: dict[str, str] = {}

        def side_effect(sealed_html, cfg):
            captured["sealed"] = sealed_html
            return b"%PDF-roundtrip"

        mock_pdfshift.side_effect = side_effect
        FRIARenderer().render(fria_evf_result, fria_chrome_context)

        sealed_html = captured["sealed"]
        # Re-derive: assemble canonical HTML with empty seal, hash, compare.
        import dataclasses
        from src.protocols.runtime.reporting.chrome import compute_html_hash
        from src.protocols.runtime.reporting.chrome._assembler import assemble_html

        body_html = FRIARenderer().build_body(fria_evf_result)
        prehash_ctx = dataclasses.replace(fria_chrome_context, sha256_hash="")
        canonical = assemble_html(prehash_ctx, body_html=body_html)
        expected_hash = compute_html_hash(canonical)
        assert expected_hash in sealed_html


class TestBuildFriaBody:
    """_build_fria_body helper tests."""

    def test_dpia_only_fixture_renders_placeholders(
        self, fria_evf_result_with_dpia_only
    ):
        """No fria domain → 9 placeholders; DPIA embed is non-placeholder."""
        html = _build_fria_body(fria_evf_result_with_dpia_only)
        assert html.count("No FRIA data available") >= 9
        # DPIA embed should NOT be a DPIA placeholder (DPIA is populated).
        assert "No DPIA domain data available" not in html
        assert "Loan approval system" in html

    def test_empty_fields_fixture(self, fria_evf_result_empty_fields):
        """FRIA row present but empty fields → fallback placeholders."""
        html = _build_fria_body(fria_evf_result_empty_fields)
        # All non-overview sections fall back to "No FRIA data available"
        assert html.count("No FRIA data available") >= 7

    def test_full_fixture_includes_indicators(self, fria_evf_result):
        html = _build_fria_body(fria_evf_result)
        assert "Art27 Applicability Confirmed" in html
        assert "Human Oversight Designated" in html

    def test_session_notes_rendered(self, fria_evf_result):
        html = _build_fria_body(fria_evf_result)
        assert "fria_session_notes" in html
        assert "residual risk reviewed quarterly" in html
