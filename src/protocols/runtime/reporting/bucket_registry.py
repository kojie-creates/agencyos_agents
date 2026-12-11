"""
Bucket registry — template architecture for compliance report output.

Three bucket types replace ad-hoc per-framework output generation:
  Bucket 1 (Matrix):   Tabular scorecard, same body, different article lists.
  Bucket 2 (Assessment): Structured questionnaire shell, section headings from JSON config.
  Bucket 3 (Fixed):     Fixed-format regulatory form (SOC 2, VPAT, Annex IV).

Each new compliance artifact maps to exactly one bucket.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

_log = logging.getLogger("runtime.reporting.bucket_registry")

# ---------------------------------------------------------------------------
# Bucket 1 — Compliance Matrix (tabular scorecard)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Bucket1Matrix:
    """Compliance matrix / scorecard in tabular form.

    Used for: UK pack, EU AI Act article-level mapping, framework scorecards.

    Fields:
        matrix_id:     Unique identifier.
        framework_id:  Regulatory framework (e.g. "EU_AI_ACT", "SOC2").
        columns:       Column headers.
        rows:          Data rows, each a dict keyed by column name.
        legend:        Status legend mapping values to display colours.
        generated_at:  ISO8601 UTC timestamp.
    """
    matrix_id: str
    framework_id: str
    columns: tuple[str, ...]
    rows: tuple[dict[str, str], ...]
    legend: dict[str, str] = field(default_factory=dict)
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "matrix_id": self.matrix_id,
            "framework_id": self.framework_id,
            "columns": list(self.columns),
            "rows": list(self.rows),
            "legend": self.legend,
            "generated_at": self.generated_at,
        }

    def to_sections(self) -> list:
        """Convert to ReportSection list for chrome renderer."""
        from src.protocols.runtime.reporting.shared_chrome import ReportSection

        headers = self.columns
        rows_data = tuple(
            tuple(row.get(col, "") for col in self.columns)
            for row in self.rows
        )
        return [
            ReportSection(
                heading=f"Compliance Matrix — {self.framework_id}",
                content=f"Framework: {self.framework_id} | Generated: {self.generated_at}",
                table=(headers, rows_data),
            )
        ]


# ---------------------------------------------------------------------------
# Bucket 2 — Structured Assessment (questionnaire shell)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssessmentQuestion:
    """A single question within a structured assessment.

    Fields:
        question_id:   Unique question identifier.
        question_text: The question prompt.
        answer:        Answer text.
        evidence_ref:  Optional reference to supporting evidence.
        compliant:     Whether this question passes compliance.
    """
    question_id: str
    question_text: str
    answer: str = ""
    evidence_ref: Optional[str] = None
    compliant: bool = False


@dataclass(frozen=True)
class AssessmentSection:
    """A section within a structured assessment.

    Fields:
        section_id: Section identifier.
        heading:    Section display heading.
        questions:  Questions in this section.
    """
    section_id: str
    heading: str
    questions: tuple[AssessmentQuestion, ...] = ()


@dataclass(frozen=True)
class Bucket2Assessment:
    """Structured assessment shell driven by a JSON question config.

    Used for: FRIA (Art 27), DPIA (Art 35), Annex IV (Art 11).

    Fields:
        assessment_id:  Unique identifier.
        framework_id:   Regulatory framework.
        config_path:    Path to JSON/YAML question configuration.
        sections:       Assessment sections.
        overall_result: "compliant" | "partial" | "non_compliant".
        generated_at:   ISO8601 UTC timestamp.
    """
    assessment_id: str
    framework_id: str
    config_path: str = ""
    sections: tuple[AssessmentSection, ...] = ()
    overall_result: str = "non_compliant"
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "assessment_id": self.assessment_id,
            "framework_id": self.framework_id,
            "config_path": self.config_path,
            "sections": [
                {
                    "section_id": s.section_id,
                    "heading": s.heading,
                    "questions": [
                        {
                            "question_id": q.question_id,
                            "question_text": q.question_text,
                            "answer": q.answer,
                            "evidence_ref": q.evidence_ref,
                            "compliant": q.compliant,
                        }
                        for q in s.questions
                    ],
                }
                for s in self.sections
            ],
            "overall_result": self.overall_result,
            "generated_at": self.generated_at,
        }

    def to_sections(self) -> list:
        """Convert to ReportSection list for chrome renderer."""
        from src.protocols.runtime.reporting.shared_chrome import ReportSection

        result: list[ReportSection] = [
            ReportSection(
                heading=f"Structured Assessment — {self.framework_id}",
                content=f"Overall Result: {self.overall_result.upper()}\nGenerated: {self.generated_at}",
            )
        ]

        for sec in self.sections:
            if not sec.questions:
                result.append(ReportSection(heading=sec.heading, content="No questions in this section."))
                continue

            headers = ("Question", "Answer", "Compliant", "Evidence Ref")
            rows: list[tuple[str, ...]] = []
            for q in sec.questions:
                rows.append((
                    q.question_text[:80] + "..." if len(q.question_text) > 80 else q.question_text,
                    q.answer[:60] + "..." if len(q.answer) > 60 else q.answer,
                    "PASS" if q.compliant else "FAIL",
                    q.evidence_ref or "—",
                ))

            result.append(ReportSection(
                heading=sec.heading,
                table=(headers, tuple(rows)),
            ))

        return result


# ---------------------------------------------------------------------------
# Bucket 3 — Fixed-Format Report (regulatory form)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FixedSection:
    """A section within a fixed-format report.

    Fields:
        section_id: Section identifier.
        title:      Section title.
        body:       Section body content (plain text or simple markup).
    """
    section_id: str
    title: str
    body: str = ""


@dataclass(frozen=True)
class Bucket3FixedFormat:
    """Fixed-format report binding to an external regulatory template.

    Used for: SOC 2 Section III (TSP 100), VPAT 2.5 / ACR, SME Annex IV.

    Fields:
        format_id:     Unique identifier.
        framework_id:  Regulatory framework.
        template_path: Path to template structure config.
        sections:      Fixed-format sections.
        signed_content: Canonical content string for Ed25519 signing.
        sha256_hash:   SHA256 hex of canonical content.
        generated_at:  ISO8601 UTC timestamp.
    """
    format_id: str
    framework_id: str
    template_path: str = ""
    sections: tuple[FixedSection, ...] = ()
    signed_content: str = ""
    sha256_hash: str = ""
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_id": self.format_id,
            "framework_id": self.framework_id,
            "template_path": self.template_path,
            "sections": [
                {"section_id": s.section_id, "title": s.title, "body": s.body}
                for s in self.sections
            ],
            "sha256_hash": self.sha256_hash,
            "generated_at": self.generated_at,
        }

    @staticmethod
    def _assemble_signed_content(sections: tuple[FixedSection, ...]) -> str:
        """Assemble canonical content string for signing."""
        return "|".join(f"{s.section_id}:{s.body}" for s in sections)

    def to_sections(self) -> list:
        """Convert to ReportSection list for chrome renderer."""
        from src.protocols.runtime.reporting.shared_chrome import ReportSection

        result: list[ReportSection] = []
        for sec in self.sections:
            result.append(ReportSection(
                heading=sec.title,
                content=sec.body,
            ))
        return result


# ---------------------------------------------------------------------------
# Bucket Registry
# ---------------------------------------------------------------------------


class BucketRegistry:
    """Maps framework IDs to bucket type, config path, and chrome config.

    Each framework registered here defines:
      - bucket_type: "matrix", "assessment", or "fixed"
      - config_path: Path to question/template config JSON
      - chrome_profile: Named palette/typography profile
    """

    def __init__(self, config_dir: str = "runtime/reporting/templates"):
        self._config_dir = Path(config_dir)
        self._config_dir.mkdir(parents=True, exist_ok=True)
        self._registrations: dict[str, dict[str, str]] = {}

    def register(
        self,
        framework_id: str,
        bucket_type: str,
        config_path: str = "",
        chrome_profile: str = "default",
    ) -> None:
        """Register a framework in the bucket system.

        Parameters
        ----------
        framework_id:
            Regulatory framework identifier (e.g. "EU_AI_ACT", "SOC2").
        bucket_type:
            One of "matrix", "assessment", "fixed".
        config_path:
            Path to question/template JSON config, relative to config_dir.
        chrome_profile:
            Named chrome profile (palette + typography variant).
        """
        valid_types = {"matrix", "assessment", "fixed"}
        if bucket_type not in valid_types:
            raise ValueError(f"bucket_type must be one of {valid_types}, got {bucket_type!r}")
        self._registrations[framework_id] = {
            "bucket_type": bucket_type,
            "config_path": config_path,
            "chrome_profile": chrome_profile,
        }

    def lookup(self, framework_id: str) -> Optional[dict[str, str]]:
        """Look up a framework's bucket registration."""
        return self._registrations.get(framework_id)

    def bucket_type(self, framework_id: str) -> Optional[str]:
        """Get bucket type for a framework."""
        reg = self.lookup(framework_id)
        return reg["bucket_type"] if reg else None

    def list_registrations(self) -> dict[str, dict[str, str]]:
        """Return all registered frameworks (deep copy for isolation)."""
        return copy.deepcopy(self._registrations)

    def load_config(self, config_path: str) -> Optional[dict[str, Any]]:
        """Load a JSON config file from the template directory."""
        full_path = self._config_dir / config_path
        if not full_path.exists():
            _log.warning("config not found: %s", full_path)
            return None
        with open(full_path, encoding="utf-8") as f:
            return json.load(f)

    def save_config(self, config_path: str, data: dict[str, Any]) -> None:
        """Save a JSON config file to the template directory."""
        full_path = self._config_dir / config_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Default registry — populated on import
# ---------------------------------------------------------------------------

_default_registry = BucketRegistry()


def default_registry() -> BucketRegistry:
    """Get or create the default bucket registry instance."""
    return _default_registry


# Register known frameworks
_default_registry.register("EU_AI_ACT", "assessment", "bucket2_fria_questions.json")
_default_registry.register("GDPR_DPIA", "assessment")
_default_registry.register("SOC2", "fixed", "bucket3_soc2_section3.json")
_default_registry.register("SOC3", "matrix")
_default_registry.register("WCAG_VPAT", "fixed", "bucket3_vpat_template.json")
_default_registry.register("UK_FCA", "matrix")
_default_registry.register("PRA_SS1_23", "matrix")
_default_registry.register("EU_AI_ACT_SME", "fixed", "annex_iv_sme_config.json")
