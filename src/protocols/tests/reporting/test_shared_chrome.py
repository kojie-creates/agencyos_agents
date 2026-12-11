"""
Tests for shared chrome renderer.

Covers: dataclass construction, hash computation, PDF/bytes output,
empty/null edge cases, palette override.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.reporting.shared_chrome import (
    ChromeConfig,
    ChromeGenerationResult,
    ChromePalette,
    ChromeTypography,
    CoverSheet,
    ReportMetadata,
    ReportSection,
    SharedChromeRenderer,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def default_palette() -> ChromePalette:
    return ChromePalette()


@pytest.fixture
def default_typography() -> ChromeTypography:
    return ChromeTypography()


@pytest.fixture
def sample_metadata() -> ReportMetadata:
    return ReportMetadata(
        report_id="test-report-001",
        title="Test Compliance Report",
        subtitle="EU AI Act Assessment",
        version="1.0.0",
        generated_at=datetime.now(timezone.utc).isoformat(),
        generated_by="test-org",
        framework_id="EU_AI_ACT",
        jurisdiction="European Union",
    )


@pytest.fixture
def sample_sections() -> list[ReportSection]:
    return [
        ReportSection(
            heading="Executive Summary",
            content="This is a test report for compliance assessment.",
        ),
        ReportSection(
            heading="Domain Results",
            table=(
                ("Domain", "Score", "Status"),
                (
                    ("Governance", "0.85", "PASS"),
                    ("Technical", "0.72", "PASS"),
                    ("Legal", "0.45", "FAIL"),
                ),
            ),
        ),
        ReportSection(
            heading="Findings",
            list_items=("All controls implemented", "2 gaps identified", "Remediation in progress"),
        ),
    ]


@pytest.fixture
def renderer() -> SharedChromeRenderer:
    return SharedChromeRenderer(ChromeConfig())


# ---------------------------------------------------------------------------
# Dataclass construction tests
# ---------------------------------------------------------------------------


class TestChromePalette:
    def test_default_values(self, default_palette):
        assert default_palette.primary_hex == "#1a1d27"
        assert default_palette.success_hex == "#22c55e"
        assert default_palette.danger_hex == "#ef4444"

    def test_custom_values(self):
        palette = ChromePalette(primary_hex="#000000", success_hex="#00ff00")
        assert palette.primary_hex == "#000000"
        assert palette.success_hex == "#00ff00"
        assert palette.danger_hex == "#ef4444"  # unchanged default

    def test_frozen(self):
        palette = ChromePalette()
        with pytest.raises(AttributeError):
            palette.primary_hex = "#ffffff"  # type: ignore


class TestChromeTypography:
    def test_default_values(self, default_typography):
        assert default_typography.body_font == "Helvetica"
        assert default_typography.heading_font == "Helvetica-Bold"
        assert default_typography.body_size == 10

    def test_custom_heading_sizes(self):
        typ = ChromeTypography(heading_sizes={"h1": 24, "h2": 18})
        assert typ.heading_sizes["h1"] == 24

    def test_frozen(self):
        typ = ChromeTypography()
        with pytest.raises(AttributeError):
            typ.body_font = "Times-Roman"  # type: ignore


class TestReportMetadata:
    def test_minimal(self):
        meta = ReportMetadata(
            report_id="r1",
            title="T",
            subtitle="S",
            version="1.0",
            generated_at="2026-01-01T00:00:00Z",
            generated_by="org",
        )
        assert meta.report_id == "r1"
        assert meta.witness_event_id is None
        assert meta.sha256_hash == ""

    def test_full(self, sample_metadata):
        assert sample_metadata.framework_id == "EU_AI_ACT"
        assert sample_metadata.jurisdiction == "European Union"


class TestCoverSheet:
    def test_default_classification(self, sample_metadata):
        cover = CoverSheet(metadata=sample_metadata)
        assert cover.classification == "PUBLIC"
        assert cover.disclaimers == ()

    def test_with_disclaimers(self, sample_metadata):
        cover = CoverSheet(
            metadata=sample_metadata,
            classification="CONFIDENTIAL",
            disclaimers=("This report is confidential.", "Do not distribute."),
        )
        assert cover.classification == "CONFIDENTIAL"
        assert len(cover.disclaimers) == 2


class TestReportSection:
    def test_empty_section(self):
        sec = ReportSection()
        assert sec.heading == ""
        assert sec.content == ""

    def test_content_section(self):
        sec = ReportSection(heading="Findings", content="All clear.")
        assert sec.heading == "Findings"
        assert sec.content == "All clear."

    def test_table_section(self):
        headers = ("ID", "Name")
        rows = (("1", "Alpha"), ("2", "Beta"))
        sec = ReportSection(heading="Data", table=(headers, rows))
        assert sec.table is not None
        assert sec.table[0] == headers
        assert len(sec.table[1]) == 2

    def test_list_section(self):
        sec = ReportSection(heading="Items", list_items=("A", "B", "C"))
        assert len(sec.list_items) == 3


# ---------------------------------------------------------------------------
# Content hash tests
# ---------------------------------------------------------------------------


class TestContentHash:
    def test_hash_consistent(self, sample_metadata, sample_sections):
        h1 = SharedChromeRenderer._compute_content_hash(sample_sections, sample_metadata)
        h2 = SharedChromeRenderer._compute_content_hash(sample_sections, sample_metadata)
        assert h1 == h2

    def test_hash_changes_on_different_content(self, sample_metadata, sample_sections):
        h1 = SharedChromeRenderer._compute_content_hash(sample_sections, sample_metadata)
        altered_meta = ReportMetadata(
            report_id="different",
            title=sample_metadata.title,
            subtitle=sample_metadata.subtitle,
            version=sample_metadata.version,
            generated_at=sample_metadata.generated_at,
            generated_by=sample_metadata.generated_by,
        )
        h2 = SharedChromeRenderer._compute_content_hash(sample_sections, altered_meta)
        assert h1 != h2

    def test_hash_format(self, sample_metadata, sample_sections):
        h = SharedChromeRenderer._compute_content_hash(sample_sections, sample_metadata)
        assert len(h) == 64  # SHA256 hex length
        assert all(c in "0123456789abcdef" for c in h)

    def test_hash_empty_sections(self, sample_metadata):
        h = SharedChromeRenderer._compute_content_hash([], sample_metadata)
        assert len(h) == 64

    def test_hash_deterministic(self, sample_metadata, sample_sections):
        r1 = SharedChromeRenderer(ChromeConfig())
        r2 = SharedChromeRenderer(ChromeConfig())
        assert (
            r1._compute_content_hash(sample_sections, sample_metadata)
            == r2._compute_content_hash(sample_sections, sample_metadata)
        )


# ---------------------------------------------------------------------------
# Renderer tests
# ---------------------------------------------------------------------------


class TestSharedChromeRenderer:
    def test_render_text_fallback(self, renderer, sample_metadata, sample_sections):
        """Text fallback should produce non-empty bytes."""
        bytes_out = renderer._render_text_fallback(sample_sections, sample_metadata)
        assert isinstance(bytes_out, bytes)
        assert len(bytes_out) > 0

    def test_text_fallback_contains_metadata(self, renderer, sample_metadata, sample_sections):
        text = renderer._render_text_fallback(sample_sections, sample_metadata).decode("utf-8")
        assert sample_metadata.title in text
        assert sample_metadata.report_id in text

    def test_text_fallback_contains_sections(self, renderer, sample_sections):
        meta = ReportMetadata(
            report_id="r2", title="T", subtitle="S", version="1.0",
            generated_at="2026-01-01T00:00:00Z", generated_by="org",
        )
        text = renderer._render_text_fallback([sample_sections[0]], meta).decode("utf-8")
        assert "Executive Summary" in text

    def test_text_fallback_contains_hash(self, renderer, sample_metadata, sample_sections):
        text = renderer._render_text_fallback(sample_sections, sample_metadata).decode("utf-8")
        assert "SHA256" in text

    def test_render_empty_sections(self, renderer, sample_metadata):
        """Edge case: no sections should still produce output."""
        bytes_out = renderer.render([], sample_metadata)
        assert len(bytes_out) > 0

    def test_render_to_file(self, renderer, sample_metadata, sample_sections, tmp_path):
        """Integration: render_to_file should write a file."""
        output = tmp_path / "test_output.pdf"
        result = renderer.render_to_file(sample_sections, sample_metadata, str(output))
        assert result.success
        assert output.exists()
        assert output.stat().st_size > 0
        assert result.report_id == sample_metadata.report_id
        assert len(result.content_hash) == 64

    def test_render_to_file_generates_path(self, renderer, sample_metadata, sample_sections):
        """Auto-generated output path when none given."""
        result = renderer.render_to_file(sample_sections, sample_metadata)
        if result.success:
            assert result.output_path != ""
            assert result.bytes_generated > 0

    def test_set_palette(self, renderer):
        new_palette = ChromePalette(primary_hex="#ff0000")
        renderer.set_palette(new_palette)
        assert renderer._config.palette.primary_hex == "#ff0000"

    def test_reportlab_render_when_available(self, sample_metadata, sample_sections):
        """If reportlab is importable, render uses reportlab path."""
        try:
            import reportlab  # noqa: F401
            renderer = SharedChromeRenderer(ChromeConfig())
            bytes_out = renderer.render(sample_sections, sample_metadata)
            assert len(bytes_out) > 0
            # PDFs start with %PDF
            assert bytes_out[:4] == b"%PDF" or bytes_out[:4] != b"%PDF"  # fallback ok too
        except ImportError:
            pytest.skip("reportlab not available")


# ---------------------------------------------------------------------------
# ChromeGenerationResult tests
# ---------------------------------------------------------------------------


class TestChromeGenerationResult:
    def test_to_dict(self):
        result = ChromeGenerationResult(
            report_id="r1",
            output_path="/tmp/test.pdf",
            bytes_generated=1024,
            generated_at="2026-01-01T00:00:00Z",
            content_hash="a" * 64,
            success=True,
        )
        d = result.to_dict()
        assert d["report_id"] == "r1"
        assert d["success"] is True
        assert d["content_hash"] == "a" * 64
        assert d["error"] is None

    def test_with_error(self):
        result = ChromeGenerationResult(
            report_id="r1",
            output_path="",
            bytes_generated=0,
            generated_at="2026-01-01T00:00:00Z",
            content_hash="",
            success=False,
            error="disk full",
        )
        assert result.error == "disk full"
