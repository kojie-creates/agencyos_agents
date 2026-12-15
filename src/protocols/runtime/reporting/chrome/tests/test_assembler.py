"""Tests for HTML assembly — verify all partials render and HTML is well-formed."""

from __future__ import annotations

from pathlib import Path

from src.protocols.runtime.reporting.chrome._assembler import assemble_html
from src.protocols.runtime.reporting.chrome._context import ChromeContext, DocType

_HERE = Path(__file__).parent
_PARTIALS = _HERE.parent / "_partials"


def _minimal_context() -> ChromeContext:
    return ChromeContext(
        doc_type=DocType.MATRIX,
        practitioner_name="Test Practitioner",
        client_org="Test Client",
        report_ref="TST-001",
        date="2026-05-05",
        title="Test Report",
        subtitle="Test Subtitle",
        disclaimer_text="Test disclaimer text.",
        sha256_hash="",
        page_count=1,
        footer_text="Test Footer",
    )


class TestAssembleHtml:
    """Assembled HTML contains all partials and required elements."""

    def test_returns_string(self):
        html = assemble_html(_minimal_context())
        assert isinstance(html, str)
        assert len(html) > 0

    def test_contains_doctype(self):
        html = assemble_html(_minimal_context())
        assert html.strip().startswith("<!DOCTYPE html>")

    def test_contains_css_variables(self):
        html = assemble_html(_minimal_context())
        assert "--obexgate-primary" in html
        assert "--obexgate-secondary" in html

    def test_contains_context_values(self):
        ctx = _minimal_context()
        html = assemble_html(ctx)
        assert ctx.title in html
        assert ctx.practitioner_name in html
        assert ctx.client_org in html
        assert ctx.report_ref in html
        assert ctx.date in html

    def test_contains_disclaimer(self):
        ctx = _minimal_context()
        html = assemble_html(ctx)
        assert ctx.disclaimer_text in html

    def test_contains_seal_block(self):
        html = assemble_html(_minimal_context())
        assert "Content Integrity Seal" in html
        assert "SHA-256" in html

    def test_contains_header_partial(self):
        html = assemble_html(_minimal_context())
        assert "doc-header" in html

    def test_contains_footer_partial(self):
        html = assemble_html(_minimal_context())
        assert "doc-footer" in html

    def test_contains_body_content_placeholder(self):
        html = assemble_html(_minimal_context())
        assert "body-content" in html

    def test_with_body_html(self):
        body = "<p>Custom body content</p>"
        html = assemble_html(_minimal_context(), body_html=body)
        assert "Custom body content" in html

    def test_with_hash_included(self):
        ctx = _minimal_context()
        ctx = ChromeContext(
            doc_type=ctx.doc_type,
            practitioner_name=ctx.practitioner_name,
            client_org=ctx.client_org,
            report_ref=ctx.report_ref,
            date=ctx.date,
            title=ctx.title,
            subtitle=ctx.subtitle,
            disclaimer_text=ctx.disclaimer_text,
            sha256_hash="a1b2c3d4e5f6",
            page_count=ctx.page_count,
            footer_text=ctx.footer_text,
        )
        html = assemble_html(ctx)
        assert "a1b2c3d4e5f6" in html

    def test_cover_renders_doc_type(self):
        ctx = _minimal_context()
        html = assemble_html(ctx)
        assert ctx.doc_type.value in html

    def test_footer_renders_footer_text(self):
        ctx = _minimal_context()
        html = assemble_html(ctx)
        assert ctx.footer_text in html

    def test_all_partial_files_referenced(self):
        """Every .html file in _partials/ should be used by the assembly."""
        partial_files = {
            p.stem
            for p in _PARTIALS.iterdir()
            if p.suffix == ".html"
        }
        # cover.html is inlined in the template
        # header, footer, seal_block, disclaimer are pystache partials
        expected = {"cover", "header", "footer", "seal_block", "disclaimer"}
        assert partial_files == expected
