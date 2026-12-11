"""
SOC 2 Section III report generator — produces PDF/text from Bucket3FixedFormat.

Consumes SharedChromeRenderer for unified chrome (cover, header, footer, hash)
and Bucket3FixedFormat for structured TSP 100 Description Criteria content.

Phase 3B: optional AttestationEngine integration for HMAC-signed attestations.

Bridge between compliance engine and reporting layer.
Matches Phase 2 FriaReportBuilder pattern.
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
    from src.protocols.runtime.reporting.bucket_registry import Bucket3FixedFormat
    _BUCKET_AVAILABLE = True
except ImportError:
    _BUCKET_AVAILABLE = False
    Bucket3FixedFormat = None  # type: ignore

try:
    from src.protocols.runtime.compliance.attestation import AttestationEngine
    _ATTESTATION_AVAILABLE = True
except ImportError:
    _ATTESTATION_AVAILABLE = False
    AttestationEngine = None  # type: ignore

try:
    from src.protocols.runtime.reporting.remediation.remediation_section_builder import (
        build_remediation_sections,
    )
    _REMEDIATION_AVAILABLE = True
except ImportError:
    _REMEDIATION_AVAILABLE = False
    build_remediation_sections = None  # type: ignore

_log = logging.getLogger("runtime.reporting.section3_report_generator")


@dataclass(frozen=True)
class Section3ReportConfig:
    """Configuration for SOC 2 Section III report generation.

    Fields:
        chrome_config:      Chrome configuration (palette, typography, page).
        output_dir:         Directory for generated reports.
        show_cover:         Whether to render cover page.
        classification:     Sensitivity classification label.
        disclaimers:        Additional disclaimer lines.
        attestation_engine: Optional AttestationEngine for signed attestations.
    """
    chrome_config: Any = field(default_factory=lambda: ChromeConfig() if _CHROME_AVAILABLE else {})
    output_dir: str = "runtime_state/reports"
    show_cover: bool = True
    classification: str = "PUBLIC"
    disclaimers: tuple[str, ...] = ()
    attestation_engine: Any = None


class Section3ReportBuilder:
    """Builds SOC 2 Section III reports using shared chrome infrastructure.

    Takes a Bucket3FixedFormat (produced by Section3DescriptionEngine) and renders
    it as a PDF (or text fallback) with full chrome treatment.
    """

    def __init__(
        self,
        config: Optional[Any] = None,
    ) -> None:
        self._config = config or Section3ReportConfig()

    def build_report(
        self,
        fixed_format: Any,
        metadata: Optional[Any] = None,
        remediation_rows: Optional[list] = None,
    ) -> bytes:
        """Render SOC 2 Section III as PDF/text bytes.

        Args:
            fixed_format: Bucket3FixedFormat with section data.
            metadata:     Optional ReportMetadata override. Auto-built if None.
            remediation_rows: Optional RemediationRow list for remediation section.

        Returns:
            PDF bytes (or text bytes if reportlab unavailable).
        """
        if not _CHROME_AVAILABLE:
            return self._render_standalone_text(fixed_format, remediation_rows)

        sections = self._fixed_format_to_sections(fixed_format)
        if remediation_rows is not None and _REMEDIATION_AVAILABLE:
            sections.extend(build_remediation_sections(remediation_rows))
        report_metadata = metadata or self._build_metadata(fixed_format)
        chrome = self._build_chrome_config(report_metadata)
        renderer = SharedChromeRenderer(chrome, output_dir=self._config.output_dir)
        return renderer.render(sections, report_metadata)

    def build_report_to_file(
        self,
        fixed_format: Any,
        metadata: Optional[Any] = None,
        output_path: Optional[str] = None,
        remediation_rows: Optional[list] = None,
    ) -> Any:
        """Render SOC 2 Section III and write to file.

        Args:
            fixed_format: Bucket3FixedFormat with section data.
            metadata:     Optional ReportMetadata override.
            output_path:  Optional explicit output path.
            remediation_rows: Optional RemediationRow list for remediation section.

        Returns:
            ChromeGenerationResult (or dict fallback).
        """
        if not _CHROME_AVAILABLE:
            pdf_bytes = self._render_standalone_text(fixed_format, remediation_rows)
            if output_path is None:
                import os
                from pathlib import Path
                Path(self._config.output_dir).mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                fid = getattr(fixed_format, "format_id", "unknown")
                output_path = os.path.join(self._config.output_dir, f"soc2_s3_{fid}_{timestamp}.txt")
            with open(output_path, "wb") as f:
                f.write(pdf_bytes)
            return {
                "report_id": getattr(fixed_format, "format_id", ""),
                "output_path": output_path,
                "bytes_generated": len(pdf_bytes),
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "content_hash": getattr(fixed_format, "sha256_hash", ""),
                "success": True,
            }

        sections = self._fixed_format_to_sections(fixed_format)
        if remediation_rows is not None and _REMEDIATION_AVAILABLE:
            sections.extend(build_remediation_sections(remediation_rows))
        report_metadata = metadata or self._build_metadata(fixed_format)
        chrome = self._build_chrome_config(report_metadata)
        renderer = SharedChromeRenderer(chrome, output_dir=self._config.output_dir)
        return renderer.render_to_file(sections, report_metadata, output_path)

    def build_report_with_attestation(
        self,
        fixed_format: Any,
        metadata: Optional[Any] = None,
        output_path: Optional[str] = None,
        window_start: Optional[str] = None,
        window_end: Optional[str] = None,
        remediation_rows: Optional[list] = None,
    ) -> dict[str, Any]:
        """Build report and generate HMAC-signed attestation.

        Generates report via build_report_to_file, then creates, signs, and
        stores an attestation linked to the report artifact.

        Args:
            fixed_format: Bucket3FixedFormat with section data.
            metadata:     Optional ReportMetadata override.
            output_path:  Optional explicit output path.
            window_start: Attestation window start (ISO8601).
            window_end:   Attestation window end (ISO8601).
            remediation_rows: Optional RemediationRow list for remediation section.

        Returns:
            Dict with 'report_result' and 'attestation' keys.
        """
        engine = self._config.attestation_engine
        if not engine or not _ATTESTATION_AVAILABLE:
            report_result = self.build_report_to_file(
                fixed_format, metadata, output_path, remediation_rows
            )
            return {"report_result": report_result, "attestation": None}

        report_result = self.build_report_to_file(
            fixed_format, metadata, output_path, remediation_rows
        )
        report_id = getattr(fixed_format, "format_id", "")

        # Build attestation over the report window
        now = datetime.now(timezone.utc).isoformat()
        attestation = engine.generate_attestation(
            window_start=window_start or now,
            window_end=window_end or now,
        )
        engine.link_artifacts(attestation, [report_id])
        engine.sign_attestation(attestation)
        engine.store_attestation(attestation)

        return {"report_result": report_result, "attestation": attestation}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_metadata(self, fixed_format: Any) -> Any:
        """Build ReportMetadata from a Bucket3FixedFormat."""
        from src.protocols.runtime.reporting.shared_chrome import ReportMetadata

        return ReportMetadata(
            report_id=getattr(fixed_format, "format_id", ""),
            title="SOC 2 Section III — System Description",
            subtitle=f"AICPA TSP 100 Description Criteria — {getattr(fixed_format, 'framework_id', 'SOC2')}",
            version="1.0",
            generated_at=getattr(fixed_format, "generated_at", datetime.now(timezone.utc).isoformat()),
            generated_by="InnerLight Governance Monitor",
            framework_id=getattr(fixed_format, "framework_id", "SOC2"),
            jurisdiction="United States",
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
                footer_text="Generated by InnerLight Governance Monitor — SOC 2 Section III Report",
            )
        return cfg

    def _fixed_format_to_sections(self, fixed_format: Any) -> list:
        """Convert Bucket3FixedFormat to ReportSection list.

        Uses Bucket3FixedFormat.to_sections() when available, else manual build.
        """
        if hasattr(fixed_format, "to_sections"):
            return list(fixed_format.to_sections())

        from src.protocols.runtime.reporting.shared_chrome import ReportSection

        sections: list[ReportSection] = []
        sections.append(ReportSection(
            heading="SOC 2 Section III — System Description",
            content=f"Framework: {fixed_format.get('framework_id', 'SOC2')}\n"
                    f"Format ID: {fixed_format.get('format_id', 'N/A')}",
        ))

        for sec in fixed_format.get("sections", []):
            sections.append(ReportSection(
                heading=sec.get("title", ""),
                content=sec.get("body", ""),
            ))

        return sections

    def _render_standalone_text(
        self,
        fixed_format: Any,
        remediation_rows: Optional[list] = None,
    ) -> bytes:
        """Render plain text when chrome infrastructure unavailable."""
        lines: list[str] = []
        sep = "=" * 70
        lines.append(sep)
        lines.append("SOC 2 SECTION III — SYSTEM DESCRIPTION")
        lines.append("AICPA TSP 100 Description Criteria")
        lines.append(sep)
        lines.append(f"Format ID: {getattr(fixed_format, 'format_id', 'N/A')}")
        lines.append(f"Framework: {getattr(fixed_format, 'framework_id', 'SOC2')}")
        lines.append(f"Generated: {getattr(fixed_format, 'generated_at', 'N/A')}")
        lines.append(f"SHA256: {getattr(fixed_format, 'sha256_hash', 'N/A')}")
        lines.append(f"Classification: {self._config.classification}")
        lines.append("")

        if hasattr(fixed_format, "sections"):
            for sec in fixed_format.sections:
                lines.append(f"\n--- {sec.title} ---")
                if sec.body:
                    lines.append(sec.body)
                else:
                    lines.append("  (no content)")
        elif isinstance(fixed_format, dict):
            for sec in fixed_format.get("sections", []):
                lines.append(f"\n--- {sec.get('title', '')} ---")
                lines.append(sec.get("body", "(no content)"))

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
