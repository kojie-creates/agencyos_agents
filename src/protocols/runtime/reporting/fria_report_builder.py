"""
FRIA report builder — produces PDF/text reports from Bucket2Assessment data.

Consumes SharedChromeRenderer for unified chrome (cover, header, footer, hash)
and Bucket2Assessment for structured Art 27 questionnaire content.

Bridge between compliance questionnaire engine and reporting layer.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

try:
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
    _CHROME_AVAILABLE = True
except ImportError:
    _CHROME_AVAILABLE = False
    SharedChromeRenderer = None  # type: ignore
    ChromeConfig = None  # type: ignore
    ChromeGenerationResult = None  # type: ignore

try:
    from src.protocols.runtime.reporting.bucket_registry import Bucket2Assessment
    _BUCKET_AVAILABLE = True
except ImportError:
    _BUCKET_AVAILABLE = False
    Bucket2Assessment = None  # type: ignore

try:
    from src.protocols.runtime.reporting.remediation.remediation_section_builder import (
        build_remediation_sections,
    )
    _REMEDIATION_AVAILABLE = True
except ImportError:
    _REMEDIATION_AVAILABLE = False
    build_remediation_sections = None  # type: ignore

_log = logging.getLogger("runtime.reporting.fria_report_builder")


@dataclass(frozen=True)
class FriaReportConfig:
    """Configuration for FRIA report generation.

    Fields:
        chrome_config:    Chrome configuration (palette, typography, page).
        output_dir:       Directory for generated reports.
        show_cover:       Whether to render cover page.
        classification:   Sensitivity classification label.
        disclaimers:      Additional disclaimer lines.
    """
    chrome_config: Any = field(default_factory=lambda: ChromeConfig() if _CHROME_AVAILABLE else {})
    output_dir: str = "runtime_state/reports"
    show_cover: bool = True
    classification: str = "PUBLIC"
    disclaimers: tuple[str, ...] = ()


class FriaReportBuilder:
    """Builds FRIA assessment reports using shared chrome infrastructure.

    Takes a Bucket2Assessment (produced by FriaOrchestrator) and renders
    it as a PDF (or text fallback) with full chrome treatment.
    """

    def __init__(
        self,
        config: Optional[Any] = None,
    ) -> None:
        self._config = config or FriaReportConfig()

    def build_report(
        self,
        assessment: Any,
        metadata: Optional[Any] = None,
        remediation_rows: Optional[list] = None,
    ) -> bytes:
        """Render FRIA assessment as PDF/text bytes.

        Args:
            assessment: Bucket2Assessment with questionnaire data.
            metadata:   Optional ReportMetadata override. Auto-built if None.
            remediation_rows: Optional RemediationRow list for remediation section.

        Returns:
            PDF bytes (or text bytes if reportlab unavailable).
        """
        if not _CHROME_AVAILABLE:
            return self._render_standalone_text(assessment, remediation_rows)

        # Convert assessment to sections
        sections = self._assessment_to_sections(assessment)
        if remediation_rows is not None and _REMEDIATION_AVAILABLE:
            sections.extend(build_remediation_sections(remediation_rows))

        # Build metadata
        report_metadata = metadata or self._build_metadata(assessment)

        # Build chrome config with cover sheet
        chrome = self._build_chrome_config(report_metadata)

        # Render
        renderer = SharedChromeRenderer(chrome, output_dir=self._config.output_dir)
        return renderer.render(sections, report_metadata)

    def build_report_to_file(
        self,
        assessment: Any,
        metadata: Optional[Any] = None,
        output_path: Optional[str] = None,
        remediation_rows: Optional[list] = None,
    ) -> Any:
        """Render FRIA assessment and write to file.

        Args:
            assessment: Bucket2Assessment with questionnaire data.
            metadata:   Optional ReportMetadata override.
            output_path: Optional explicit output path.
            remediation_rows: Optional RemediationRow list for remediation section.

        Returns:
            ChromeGenerationResult (or dict fallback).
        """
        if not _CHROME_AVAILABLE:
            pdf_bytes = self._render_standalone_text(assessment, remediation_rows)
            if output_path is None:
                import os
                from pathlib import Path
                Path(self._config.output_dir).mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                aid = getattr(assessment, "assessment_id", "unknown")
                output_path = os.path.join(self._config.output_dir, f"fria_{aid}_{timestamp}.txt")
            with open(output_path, "wb") as f:
                f.write(pdf_bytes)
            return {
                "report_id": getattr(assessment, "assessment_id", ""),
                "output_path": output_path,
                "bytes_generated": len(pdf_bytes),
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "content_hash": "",
                "success": True,
            }

        sections = self._assessment_to_sections(assessment)
        if remediation_rows is not None and _REMEDIATION_AVAILABLE:
            sections.extend(build_remediation_sections(remediation_rows))
        report_metadata = metadata or self._build_metadata(assessment)
        chrome = self._build_chrome_config(report_metadata)
        renderer = SharedChromeRenderer(chrome, output_dir=self._config.output_dir)
        return renderer.render_to_file(sections, report_metadata, output_path)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_metadata(self, assessment: Any) -> Any:
        """Build ReportMetadata from a Bucket2Assessment."""
        from src.protocols.runtime.reporting.shared_chrome import ReportMetadata

        return ReportMetadata(
            report_id=getattr(assessment, "assessment_id", ""),
            title="Fundamental Rights Impact Assessment",
            subtitle=f"EU AI Act Article 27 — {getattr(assessment, 'framework_id', 'EU_AI_ACT')}",
            version="1.0",
            generated_at=getattr(assessment, "generated_at", datetime.now(timezone.utc).isoformat()),
            generated_by="InnerLight Governance Monitor",
            framework_id=getattr(assessment, "framework_id", "EU_AI_ACT"),
            jurisdiction="European Union",
        )

    def _build_chrome_config(self, metadata: Any) -> Any:
        """Build ChromeConfig with cover sheet."""
        from src.protocols.runtime.reporting.shared_chrome import ChromeConfig, CoverSheet

        cfg = self._config.chrome_config
        if self._config.show_cover:
            cover = CoverSheet(
                metadata=metadata,
                classification=self._config.classification,
                disclaimers=self._config.disclaimers,
            )
            return ChromeConfig(
                palette=getattr(cfg, "palette", ChromePalette()),
                typography=getattr(cfg, "typography", ChromeTypography()),
                page_size=getattr(cfg, "page_size", (595.27, 841.89)),
                margin_mm=getattr(cfg, "margin_mm", 20),
                show_page_numbers=True,
                cover_sheet=cover,
                footer_text="Generated by InnerLight Governance Monitor — FRIA Report",
            )
        return cfg

    def _assessment_to_sections(self, assessment: Any) -> list:
        """Convert Bucket2Assessment to ReportSection list.

        Uses Bucket2Assessment.to_sections() when available, else manual build.
        """
        if hasattr(assessment, "to_sections"):
            return list(assessment.to_sections())

        # Manual conversion for plain dict assessments
        from src.protocols.runtime.reporting.shared_chrome import ReportSection

        sections: list[ReportSection] = []
        sections.append(ReportSection(
            heading="FRIA Questionnaire Report",
            content=f"Framework: {assessment.get('framework_id', 'EU_AI_ACT')}\n"
                    f"Overall Result: {assessment.get('overall_result', 'not_assessed').upper()}",
        ))

        for answer in assessment.get("answers", []):
            sections.append(ReportSection(
                heading=f"Question: {answer.get('question_id', '')}",
                content=f"Answer: {answer.get('answer', '')}\n"
                        f"Compliant: {'PASS' if answer.get('compliant', False) else 'FAIL'}",
            ))

        return sections

    def _render_standalone_text(
        self,
        assessment: Any,
        remediation_rows: Optional[list] = None,
    ) -> bytes:
        """Render plain text when chrome infrastructure unavailable."""
        lines: list[str] = []
        sep = "=" * 70
        lines.append(sep)
        lines.append("FUNDAMENTAL RIGHTS IMPACT ASSESSMENT")
        lines.append("EU AI Act Article 27")
        lines.append(sep)
        lines.append(f"Assessment ID: {getattr(assessment, 'assessment_id', 'N/A')}")
        lines.append(f"Result: {getattr(assessment, 'overall_result', 'not_assessed').upper()}")
        lines.append(f"Generated: {getattr(assessment, 'generated_at', 'N/A')}")
        lines.append("")

        if hasattr(assessment, "sections"):
            for sec in assessment.sections:
                lines.append(f"\n--- {sec.heading} ---")
                for q in getattr(sec, "questions", []):
                    status = "PASS" if q.compliant else "FAIL"
                    lines.append(f"  [{status}] {q.question_id}: {q.answer or '(no answer)'}")
        elif isinstance(assessment, dict):
            for answer in assessment.get("answers", []):
                status = "PASS" if answer.get("compliant") else "FAIL"
                lines.append(f"  [{status}] {answer.get('question_id', '')}: {answer.get('answer', '')}")

        # Append remediation rows in text fallback
        if remediation_rows is not None and _REMEDIATION_AVAILABLE:
            lines.append(f"\n{sep}")
            lines.append("REMEDIATION")
            lines.append(sep)
            for row in remediation_rows:
                status = row.compute_status()
                lines.append(f"\nViolation: {row.violation_id} ({status})")
                lines.append(f"  Article: {row.article_ref} — {row.obligation_summary}")
                if row.containment_action is not None:
                    lines.append(f"  Containment: {row.containment_action.action_taken}")
                if row.corrective_action is not None:
                    lines.append(f"  Corrective: {row.corrective_action.description}")
                if row.verification is not None:
                    lines.append(f"  Verification: {row.verification.method} — {row.verification.result}")

        lines.append(f"\n{sep}")
        return "\n".join(lines).encode("utf-8")
