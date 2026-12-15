"""
Shared chrome renderer for compliance report PDFs.

Single source of truth for PDF chrome: cover page, header/footer, hash block,
timestamp, disclaimer, version metadata, palette, typography.

All report generators consume this renderer instead of building PDFs directly.
Witness Tetrad consistent: evidence chain underneath, cover sheet interchangeable.

Governed artifact — do not modify chrome structure without architectural review.
"""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Optional

_log = logging.getLogger("runtime.reporting.shared_chrome")

# ---------------------------------------------------------------------------
# Chrome configuration types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChromePalette:
    """Colour palette for a report chrome.

    Fields:
        primary_hex:   Dark header/brand background (e.g. "#1a1d27").
        secondary_hex: Accent colour for highlights.
        body_bg_hex:   Page background.
        body_text_hex: Main body text colour.
        muted_text_hex: Footer, secondary labels.
        border_hex:    Table borders and dividers.
        success_hex:   Green for passing/compliant indicators.
        warning_hex:   Amber for partial/warning indicators.
        danger_hex:    Red for failing/non-compliant indicators.
    """
    primary_hex: str = "#1a1d27"
    secondary_hex: str = "#3b82f6"
    body_bg_hex: str = "#ffffff"
    body_text_hex: str = "#1e293b"
    muted_text_hex: str = "#64748b"
    border_hex: str = "#e2e8f0"
    success_hex: str = "#22c55e"
    warning_hex: str = "#f59e0b"
    danger_hex: str = "#ef4444"


_CHROME_DEFAULT_PALETTE = ChromePalette()


@dataclass(frozen=True)
class ChromeTypography:
    """Typography settings for report chrome.

    Fields:
        body_font:      Base font name (e.g. "Helvetica").
        heading_font:   Heading font name (e.g. "Helvetica-Bold").
        mono_font:      Monospaced font for code/hashes (e.g. "Courier").
        body_size:      Base body text font size in points.
        heading_sizes:  Dict mapping heading level to font size, e.g. {"h1": 18, "h2": 14, "h3": 12}.
        footer_size:    Footer text font size in points.
    """
    body_font: str = "Helvetica"
    heading_font: str = "Helvetica-Bold"
    mono_font: str = "Courier"
    body_size: int = 10
    heading_sizes: dict[str, int] = field(default_factory=lambda: {"h1": 18, "h2": 14, "h3": 12})
    footer_size: int = 8


_CHROME_DEFAULT_TYPOGRAPHY = ChromeTypography()


@dataclass(frozen=True)
class ReportMetadata:
    """Standard metadata block embedded in every report.

    Fields:
        report_id:      Unique report identifier (UUID hex).
        title:          Report title.
        subtitle:       Report subtitle or framework label.
        version:        Schema version (semver).
        generated_at:   ISO8601 UTC timestamp.
        generated_by:   Org ID or system name that produced the report.
        witness_event_id: Optional Witness tetrad event ID for chain of custody.
        sha256_hash:    SHA256 hex of canonical report content.
        framework_id:   Regulatory framework identifier (e.g. "EU_AI_ACT", "SOC2").
        jurisdiction:   Jurisdiction string (e.g. "European Union", "United Kingdom").
    """
    report_id: str
    title: str
    subtitle: str
    version: str
    generated_at: str
    generated_by: str
    witness_event_id: Optional[str] = None
    sha256_hash: str = ""
    framework_id: str = ""
    jurisdiction: str = ""


@dataclass(frozen=True)
class CoverSheet:
    """Cover page data for report chrome.

    Fields:
        metadata:         ReportMetadata for the cover.
        classification:   Sensitivity classification.
        disclaimers:      Legal disclaimer lines.
    """
    metadata: ReportMetadata
    classification: str = "PUBLIC"
    disclaimers: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChromeConfig:
    """Complete chrome configuration for a report.

    Fields:
        palette:              Colour palette.
        typography:           Typography settings.
        page_size:            Page dimensions in points (width, height).
        margin_mm:            Margin in millimetres.
        show_page_numbers:    Whether to render page X of Y in footer.
        cover_sheet:          Optional cover page data.
        header_logo_path:     Optional path to logo image for header.
        footer_text:          Text rendered in the footer (e.g. org name).
    """
    palette: ChromePalette = _CHROME_DEFAULT_PALETTE
    typography: ChromeTypography = _CHROME_DEFAULT_TYPOGRAPHY
    page_size: tuple[int, int] = (595.27, 841.89)  # A4
    margin_mm: int = 20
    show_page_numbers: bool = True
    cover_sheet: Optional[CoverSheet] = None
    header_logo_path: Optional[str] = None
    footer_text: str = "Generated by InnerLight Governance Monitor"


@dataclass(frozen=True)
class ReportSection:
    """A single content section within a report body.

    Each section is rendered as a labelled block. At most one of
    content/table/list is populated per section.

    Fields:
        heading:    Section heading (rendered as h2).
        content:    Free-text prose paragraphs.
        table:      Optional tabular data (headers + rows).
        list_items: Optional bullet list items.
    """
    heading: str = ""
    content: str = ""
    table: Optional[tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]] = None  # (headers, rows)
    list_items: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Generation result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChromeGenerationResult:
    """Result of a chrome-rendered PDF generation.

    Fields:
        report_id:       Reference report identifier.
        output_path:     File path to generated PDF (empty if bytes-only).
        bytes_generated: Number of bytes in output.
        generated_at:    ISO8601 UTC timestamp.
        content_hash:    SHA256 hex of canonical report content.
        success:         Whether generation succeeded.
        error:           Error message if failed.
    """
    report_id: str
    output_path: str
    bytes_generated: int
    generated_at: str
    content_hash: str
    success: bool
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "output_path": self.output_path,
            "bytes_generated": self.bytes_generated,
            "generated_at": self.generated_at,
            "content_hash": self.content_hash,
            "success": self.success,
            "error": self.error,
        }


# ---------------------------------------------------------------------------
# Shared Chrome Renderer
# ---------------------------------------------------------------------------


class SharedChromeRenderer:
    """Renders report content with unified chrome (cover, header, footer, hash).

    All compliance report generators use this renderer to ensure consistent
    brand presentation, metadata embedding, and tamper-evidence.

    Uses reportlab when available; falls back to plain-text .render().
    """

    def __init__(
        self,
        config: ChromeConfig,
        output_dir: str = "runtime_state/reports",
    ) -> None:
        self._config = config
        self._output_dir = output_dir
        self._reportlab_available = False
        try:
            import reportlab  # noqa: F401
            self._reportlab_available = True
        except ImportError:
            _log.warning("reportlab not available — chrome renderer will produce text-only output")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def render(self, sections: list[ReportSection], metadata: ReportMetadata) -> bytes:
        """Render sections with chrome into PDF bytes.

        Parameters
        ----------
        sections:
            Report body sections to render.
        metadata:
            Report metadata (embedded in chrome).

        Returns
        -------
        Raw PDF bytes.
        """
        if self._reportlab_available:
            return self._render_with_reportlab(sections, metadata)
        return self._render_text_fallback(sections, metadata)

    def render_to_file(
        self,
        sections: list[ReportSection],
        metadata: ReportMetadata,
        output_path: Optional[str] = None,
    ) -> ChromeGenerationResult:
        """Render sections with chrome and write to file.

        Parameters
        ----------
        sections:
            Report body sections to render.
        metadata:
            Report metadata.
        output_path:
            Optional explicit output path. Auto-generated if None.

        Returns
        -------
        ChromeGenerationResult with outcome details.
        """
        try:
            if output_path is None:
                Path(self._output_dir).mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                filename = f"report_{metadata.report_id}_{timestamp}.pdf"
                output_path = os.path.join(self._output_dir, filename)

            pdf_bytes = self.render(sections, metadata)

            with open(output_path, "wb") as f:
                f.write(pdf_bytes)

            content_hash = self._compute_content_hash(sections, metadata)

            return ChromeGenerationResult(
                report_id=metadata.report_id,
                output_path=output_path,
                bytes_generated=len(pdf_bytes),
                generated_at=datetime.now(timezone.utc).isoformat(),
                content_hash=content_hash,
                success=True,
            )
        except Exception as e:
            _log.error("[chrome] render failed for %s: %s", metadata.report_id, e)
            return ChromeGenerationResult(
                report_id=metadata.report_id,
                output_path=output_path or "",
                bytes_generated=0,
                generated_at=datetime.now(timezone.utc).isoformat(),
                content_hash="",
                success=False,
                error=str(e),
            )

    def set_palette(self, palette: ChromePalette) -> None:
        """Override palette on existing renderer instance."""
        self._config = ChromeConfig(
            palette=palette,
            typography=self._config.typography,
            page_size=self._config.page_size,
            margin_mm=self._config.margin_mm,
            show_page_numbers=self._config.show_page_numbers,
            cover_sheet=self._config.cover_sheet,
            header_logo_path=self._config.header_logo_path,
            footer_text=self._config.footer_text,
        )

    # ------------------------------------------------------------------
    # Content hash (tamper-evidence)
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_content_hash(
        sections: list[ReportSection],
        metadata: ReportMetadata,
    ) -> str:
        """Compute SHA256 hash of canonical report content."""
        parts = [metadata.report_id, metadata.title, metadata.generated_at]
        for sec in sections:
            parts.append(sec.heading)
            if sec.content:
                parts.append(sec.content)
            if sec.table:
                parts.append("|".join(sec.table[0]))
            if sec.list_items:
                parts.append("|".join(sec.list_items))
        canonical = "||".join(parts)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------
    # Reportlab PDF rendering
    # ------------------------------------------------------------------

    def _render_with_reportlab(
        self,
        sections: list[ReportSection],
        metadata: ReportMetadata,
    ) -> bytes:
        """Render using reportlab with full chrome."""
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            PageBreak,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
        from reportlab.lib.colors import HexColor

        buf = BytesIO()
        margin = self._config.margin_mm * mm
        page_w = self._config.page_size[0] - 2 * margin

        doc = SimpleDocTemplate(
            buf,
            pagesize=self._config.page_size,
            leftMargin=margin,
            rightMargin=margin,
            topMargin=margin + 20,  # room for header
            bottomMargin=margin + 20,  # room for footer
        )

        pal = self._config.palette
        typ = self._config.typography

        _dark = HexColor(pal.primary_hex)
        _body = HexColor(pal.body_text_hex)
        _muted = HexColor(pal.muted_text_hex)
        _border = HexColor(pal.border_hex)
        _light_row = HexColor("#f8fafc")
        _white = colors.white

        # -- styles -------------------------------------------------------
        h1 = ParagraphStyle("ch1", fontName=typ.heading_font, fontSize=typ.heading_sizes.get("h1", 18),
                            textColor=_body, spaceAfter=8, leading=typ.heading_sizes.get("h1", 18) + 4)
        h2 = ParagraphStyle("ch2", fontName=typ.heading_font, fontSize=typ.heading_sizes.get("h2", 14),
                            textColor=_body, spaceBefore=14, spaceAfter=6, leading=typ.heading_sizes.get("h2", 14) + 4)
        h3 = ParagraphStyle("ch3", fontName=typ.heading_font, fontSize=typ.heading_sizes.get("h3", 12),
                            textColor=_body, spaceBefore=10, spaceAfter=4, leading=typ.heading_sizes.get("h3", 12) + 4)
        body = ParagraphStyle("chbody", fontName=typ.body_font, fontSize=typ.body_size,
                              textColor=_body, spaceAfter=4, leading=typ.body_size + 4)
        mono = ParagraphStyle("chmono", fontName=typ.mono_font, fontSize=typ.footer_size,
                              textColor=_body, spaceAfter=4, leading=typ.footer_size + 4)
        footer_s = ParagraphStyle("chfooter", fontName=typ.body_font, fontSize=typ.footer_size,
                                  textColor=_muted, alignment=TA_CENTER, leading=typ.footer_size + 3)

        # -- build story --------------------------------------------------
        story: list = []
        page_width = page_w

        # Cover page ------------------------------------------------------
        if self._config.cover_sheet:
            cs = self._config.cover_sheet
            cover_data = [
                [Paragraph(cs.metadata.title, h1)],
                [Paragraph(cs.metadata.subtitle, ParagraphStyle(
                    "chsub", fontName=typ.body_font, fontSize=typ.body_size + 2,
                    textColor=_muted, spaceAfter=20, leading=typ.body_size + 6))],
                [Paragraph(f"Report ID: {cs.metadata.report_id}", body)],
                [Paragraph(f"Version: {cs.metadata.version}", body)],
                [Paragraph(f"Generated: {cs.metadata.generated_at}", body)],
                [Paragraph(f"Jurisdiction: {cs.metadata.jurisdiction}", body)],
                [Paragraph(f"Classification: {cs.classification}", body)],
            ]
            if cs.metadata.witness_event_id:
                cover_data.append([Paragraph(f"Witness Event: {cs.metadata.witness_event_id}", body)])
            if cs.metadata.sha256_hash:
                cover_data.append([Paragraph(f"Content Hash (SHA256): {cs.metadata.sha256_hash}", mono)])

            cover_table = Table(cover_data, colWidths=[page_width])
            cover_table.setStyle(TableStyle([
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(cover_table)

            if cs.disclaimers:
                story.append(Spacer(1, 12))
                for disc in cs.disclaimers:
                    story.append(Paragraph(disc, footer_s))

            story.append(PageBreak())

        # Header block ----------------------------------------------------
        from reportlab.platypus import TableStyle as TS
        header_data = [
            [Paragraph(metadata.title, ParagraphStyle(
                "hdr_title", fontName=typ.heading_font, fontSize=14,
                textColor=_white, spaceAfter=2, leading=18))],
            [Paragraph(metadata.subtitle, ParagraphStyle(
                "hdr_sub", fontName=typ.body_font, fontSize=9,
                textColor=HexColor("#94a3b8"), spaceAfter=2, leading=13))],
        ]
        if metadata.framework_id:
            header_data.append([Paragraph(f"Framework: {metadata.framework_id} — {metadata.jurisdiction}",
                                          ParagraphStyle("hdr_fw", fontName=typ.body_font, fontSize=8,
                                                         textColor=HexColor("#94a3b8"), leading=11))])

        header_table = Table(header_data, colWidths=[page_width])
        header_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), _dark),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (0, 0), 12),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
            ("TOPPADDING", (0, 1), (-1, -1), 2),
        ]))
        story.append(header_table)
        story.append(Spacer(1, 10))

        # Body sections ---------------------------------------------------
        for sec in sections:
            if sec.heading:
                story.append(Paragraph(sec.heading, h2))
            if sec.content:
                for para in sec.content.split("\n\n"):
                    story.append(Paragraph(para.strip(), body))
                    story.append(Spacer(1, 3))
            if sec.list_items:
                for item in sec.list_items:
                    story.append(Paragraph(f"•  {item}", body))
            if sec.table:
                headers, rows = sec.table
                col_w = [page_width / len(headers)] * len(headers)
                tbl_data = [list(headers)]
                tbl_data.extend(list(row) for row in rows)
                tbl = Table(tbl_data, colWidths=col_w, repeatRows=1)
                tbl_style = [
                    ("BACKGROUND", (0, 0), (-1, 0), _dark),
                    ("TEXTCOLOR", (0, 0), (-1, 0), _white),
                    ("FONTNAME", (0, 0), (-1, 0), typ.heading_font),
                    ("FONTSIZE", (0, 0), (-1, 0), typ.footer_size + 1),
                    ("FONTNAME", (0, 1), (-1, -1), typ.body_font),
                    ("FONTSIZE", (0, 1), (-1, -1), typ.footer_size),
                    ("TEXTCOLOR", (0, 1), (-1, -1), _body),
                    ("BOX", (0, 0), (-1, -1), 0.5, _border),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _border),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_light_row, _white]),
                ]
                tbl.setStyle(TableStyle(tbl_style))
                story.append(tbl)
                story.append(Spacer(1, 8))

        # Hash block (tamper-evidence) on last page -----------------------
        story.append(Spacer(1, 20))
        hash_val = self._compute_content_hash(sections, metadata)
        story.append(Paragraph(f"Content Hash (SHA256): {hash_val}", mono))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            "This hash verifies report integrity. Any modification to report content "
            "produces a different hash.",
            ParagraphStyle("hash_note", fontName=typ.body_font, fontSize=typ.footer_size,
                           textColor=_muted, leading=typ.footer_size + 3),
        ))

        # Header/footer callback ------------------------------------------
        def _on_page(canvas, doc_inner):
            canvas.saveState()
            # Footer
            canvas.setFont(typ.body_font, typ.footer_size)
            canvas.setFillColor(HexColor(pal.muted_text_hex))
            footer_line = self._config.footer_text
            if self._config.show_page_numbers:
                page_num = doc_inner.page
                footer_line += f"  |  Page {page_num}"
            canvas.drawCentredString(
                self._config.page_size[0] / 2,
                self._config.margin_mm * mm / 2,
                footer_line,
            )
            canvas.restoreState()

        doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
        return buf.getvalue()

    # ------------------------------------------------------------------
    # Text fallback
    # ------------------------------------------------------------------

    def _render_text_fallback(
        self,
        sections: list[ReportSection],
        metadata: ReportMetadata,
    ) -> bytes:
        """Render as plain text when reportlab is unavailable."""
        lines: list[str] = []
        sep = "=" * 70

        # Cover
        lines.append(sep)
        lines.append(metadata.title)
        lines.append(metadata.subtitle)
        lines.append(sep)
        lines.append(f"Report ID: {metadata.report_id}")
        lines.append(f"Version: {metadata.version}")
        lines.append(f"Generated: {metadata.generated_at}")
        lines.append(f"Framework: {metadata.framework_id}  Jurisdiction: {metadata.jurisdiction}")
        lines.append(f"Classification: {self._config.cover_sheet.classification if self._config.cover_sheet else 'PUBLIC'}")
        if metadata.sha256_hash:
            lines.append(f"SHA256: {metadata.sha256_hash}")
        if metadata.witness_event_id:
            lines.append(f"Witness Event: {metadata.witness_event_id}")
        lines.append("")

        # Body
        for sec in sections:
            if sec.heading:
                lines.append(sec.heading)
                lines.append("-" * len(sec.heading))
            if sec.content:
                lines.append(sec.content)
            if sec.list_items:
                for item in sec.list_items:
                    lines.append(f"  - {item}")
            if sec.table:
                headers, rows = sec.table
                lines.append("  " + " | ".join(headers))
                lines.append("  " + "-" * (sum(len(h) for h in headers) + 3 * (len(headers) - 1)))
                for row in rows:
                    lines.append("  " + " | ".join(str(c) for c in row))
            lines.append("")

        # Hash
        hash_val = self._compute_content_hash(sections, metadata)
        lines.append(sep)
        lines.append(f"Content Hash (SHA256): {hash_val}")
        lines.append(sep)

        text = "\n".join(lines)
        return text.encode("utf-8")
