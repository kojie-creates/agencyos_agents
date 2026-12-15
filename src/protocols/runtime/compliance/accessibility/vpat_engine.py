"""
WQ-UNI-XXXX — VPAT 2.5 Accessibility Conformance Report engine.

Implements VPAT 2.5 standard sections (WCAG 2.2 A/AA/AAA, Section 508,
EN 301 549) as a frozen dataclass engine producing Bucket3FixedFormat.

Pattern matches Phase 3A Section3DescriptionEngine:
  - Frozen immutable state (set_conformance returns new instance)
  - JSON config loading with full criterion lists
  - evaluate_section() / evaluate_all() for conformance summaries
  - to_fixed_format() for Bucket3FixedFormat output

Phase 3C additions:
  - 5 VPAT sections × 4 conformance levels
  - Section-level conformance counting
  - Level-based criterion filtering (get_by_level)
  - Optional CVW injection for non-supporting criteria

Design constraints:
  - Constructor injection for config path. No module-level singletons.
  - All timestamps are ISO8601 UTC.
  - Try/except optional imports (bucket_registry, uuid, control_violation_writer).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

try:
    import uuid
    _UUID_AVAILABLE = True
except ImportError:  # pragma: no cover
    _UUID_AVAILABLE = False

try:
    from src.protocols.runtime.reporting.bucket_registry import Bucket3FixedFormat, FixedSection
    _BUCKET_AVAILABLE = True
except ImportError:
    _BUCKET_AVAILABLE = False
    Bucket3FixedFormat = None  # type: ignore
    FixedSection = None  # type: ignore

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    canonical_incident_emit = None  # type: ignore

_log = logging.getLogger("runtime.compliance.accessibility.vpat_engine")

# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

VALID_CONFORMANCE = frozenset({
    "Supports",
    "Partially Supports",
    "Does Not Support",
    "Not Applicable",
})


@dataclass(frozen=True)
class VpatCriterion:
    """Single VPAT criterion with conformance value.

    Fields:
        criterion_id: Criterion identifier (e.g. '1.1.1').
        title:        Human-readable title.
        level:        Conformance level ('A', 'AA', 'AAA', or 'N/A').
        conformance:  Conformance value from 4-value set.
        notes:        Optional free-text notes.
    """
    criterion_id: str
    title: str
    level: str = "N/A"
    conformance: str = ""
    notes: str = ""


@dataclass(frozen=True)
class VpatSection:
    """A VPAT section containing criteria.

    Fields:
        section_id:    Section identifier (e.g. 'wcag_2.2_a').
        section_title: Human-readable section title.
        level:         Default conformance level for criteria.
        criteria:      Criteria in this section.
    """
    section_id: str
    section_title: str
    level: str = "N/A"
    criteria: tuple[VpatCriterion, ...] = ()


@dataclass(frozen=True)
class VpatResult:
    """Section-level conformance summary.

    Fields:
        section:         Section identifier.
        section_title:   Human-readable title.
        total:           Total criteria in section.
        supports:        Count of 'Supports'.
        partial:         Count of 'Partially Supports'.
        does_not_support: Count of 'Does Not Support'.
        not_applicable:  Count of 'Not Applicable'.
    """
    section: str
    section_title: str
    total: int = 0
    supports: int = 0
    partial: int = 0
    does_not_support: int = 0
    not_applicable: int = 0


@dataclass(frozen=True)
class VpatMetaField:
    """VPAT metadata field (product info, vendor, etc.).

    Fields:
        field_id:    Machine-readable field identifier.
        label:       Human-readable label.
        required:    Whether this field is mandatory per VPAT 2.5 spec.
        description: Guidance on expected content.
    """
    field_id: str
    label: str
    required: bool = True
    description: str = ""


@dataclass(frozen=True)
class VpatMetaResult:
    """Result of VPAT metadata completeness validation.

    Fields:
        all_present:  True when all required fields are filled.
        missing:      List of missing required field IDs.
        total:        Total number of required fields.
        present_count: Number of required fields with values.
    """
    all_present: bool
    missing: tuple[str, ...]
    total: int
    present_count: int


@dataclass(frozen=True)
class VpatOverview:
    """Overall conformance summary across all VPAT sections.

    Fields:
        total_criteria:   Total criteria across all sections.
        supports:         Total 'Supports' count.
        partial:          Total 'Partially Supports' count.
        does_not_support: Total 'Does Not Support' count.
        not_applicable:   Total 'Not Applicable' count.
        overall_result:   'compliant' | 'partial' | 'non_compliant'.
    """
    total_criteria: int = 0
    supports: int = 0
    partial: int = 0
    does_not_support: int = 0
    not_applicable: int = 0
    overall_result: str = "non_compliant"


# Default VPAT metadata field definitions
_VPAT_META_FIELDS: tuple[VpatMetaField, ...] = (
    VpatMetaField("product_name", "Product Name", required=True, description="Name of the product being evaluated."),
    VpatMetaField("version", "Product Version", required=True, description="Product version or release identifier."),
    VpatMetaField("vendor_name", "Vendor Name", required=True, description="Organization producing the product."),
    VpatMetaField("evaluation_date", "Evaluation Date", required=True, description="Date of conformance evaluation."),
    VpatMetaField("contact_email", "Contact Email", required=False, description="Contact for accessibility inquiries."),
    VpatMetaField("vpat_url", "VPAT URL", required=False, description="URL to published VPAT/ACR document."),
    VpatMetaField("remarks", "Remarks", required=False, description="Additional notes or remarks."),
)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VpatEngine:
    """VPAT 2.5 Accessibility Conformance Report engine.

    Frozen dataclass. State mutation returns new instances.
    Loads template config from JSON on construction.

    Usage:
        engine = VpatEngine(config_path="path/to/template.json")
        engine = engine.set_conformance("1.1.1", "Supports", notes="")
        result = engine.evaluate_section("wcag_2.2_a")
        results = engine.evaluate_all()
        fixed = engine.to_fixed_format()
    """

    config_path: str = field(
        default_factory=lambda: os.path.join(
            os.path.dirname(__file__),  # runtime/compliance/accessibility/
            "..", "..", "..",
            "runtime", "reporting", "templates", "bucket3_vpat_template.json",
        )
    )
    format_id: str = field(default_factory=lambda: str(uuid.uuid4()) if _UUID_AVAILABLE else "")
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    control_writer: Any = field(default=None, compare=False)

    # Populated in __post_init__
    sections: tuple[VpatSection, ...] = field(default_factory=tuple, init=False)
    template_id: str = field(default="", init=False)
    framework_id: str = field(default="", init=False)
    template_version: str = field(default="", init=False)
    conformance_levels: tuple[str, ...] = field(default_factory=tuple, init=False)
    meta_fields: tuple[VpatMetaField, ...] = field(default_factory=tuple, init=False)
    metadata: dict[str, str] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        """Load config and populate sections."""
        sections, meta = self._load_config(self.config_path)
        object.__setattr__(self, "sections", sections)
        object.__setattr__(self, "template_id", meta.get("template_id", ""))
        object.__setattr__(self, "framework_id", meta.get("framework", "WCAG_VPAT"))
        object.__setattr__(self, "template_version", meta.get("version", ""))
        object.__setattr__(self, "conformance_levels", meta.get("conformance_levels", ()))
        object.__setattr__(self, "meta_fields", _VPAT_META_FIELDS)
        object.__setattr__(self, "metadata", {})

    # ------------------------------------------------------------------
    # Config loading
    # ------------------------------------------------------------------

    @staticmethod
    def _load_config(config_path: str) -> tuple[tuple[VpatSection, ...], dict[str, Any]]:
        """Load JSON template and convert to VpatSection list.

        Returns:
            Tuple of (sections, metadata_dict).
        """
        resolved = os.path.abspath(config_path)
        with open(resolved, "r", encoding="utf-8") as f:
            data = json.load(f)

        sections: list[VpatSection] = []
        for sec in data.get("sections", []):
            criteria: list[VpatCriterion] = []
            for cr in sec.get("criteria", []):
                criteria.append(VpatCriterion(
                    criterion_id=cr.get("criterion_id", ""),
                    title=cr.get("title", ""),
                    level=cr.get("level", sec.get("level", "N/A")),
                    conformance="",
                    notes="",
                ))
            sections.append(VpatSection(
                section_id=sec.get("section_id", ""),
                section_title=sec.get("section_title", ""),
                level=sec.get("level", "N/A"),
                criteria=tuple(criteria),
            ))

        meta = {
            "template_id": data.get("template_id", ""),
            "framework": data.get("framework", ""),
            "version": data.get("version", ""),
            "conformance_levels": tuple(data.get("conformance_levels", [])),
        }
        return tuple(sections), meta

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def get_criterion(self, criterion_id: str) -> Optional[VpatCriterion]:
        """Get criterion by ID across all sections. Returns None if not found."""
        for sec in self.sections:
            for cr in sec.criteria:
                if cr.criterion_id == criterion_id:
                    return cr
        return None

    def get_by_level(self, level: str) -> list[VpatCriterion]:
        """Get all criteria at given conformance level (A, AA, AAA)."""
        result: list[VpatCriterion] = []
        for sec in self.sections:
            for cr in sec.criteria:
                if cr.level == level:
                    result.append(cr)
        return result

    # ------------------------------------------------------------------
    # Mutation (immutable)
    # ------------------------------------------------------------------

    def set_conformance(
        self,
        criterion_id: str,
        conformance: str,
        notes: str = "",
    ) -> "VpatEngine":
        """Set criterion conformance value. Returns new engine instance.

        Args:
            criterion_id: Criterion identifier.
            conformance:  One of 'Supports', 'Partially Supports',
                          'Does Not Support', 'Not Applicable'.
            notes:        Optional notes.

        Returns:
            New VpatEngine with updated criterion.

        Raises:
            ValueError: If criterion_id unknown or conformance invalid.
        """
        if conformance and conformance not in VALID_CONFORMANCE:
            raise ValueError(
                f"Invalid conformance value: {conformance!r}. "
                f"Must be one of {sorted(VALID_CONFORMANCE)}"
            )

        found = False
        new_sections: list[VpatSection] = []
        for sec in self.sections:
            new_criteria: list[VpatCriterion] = []
            for cr in sec.criteria:
                if cr.criterion_id == criterion_id:
                    new_criteria.append(VpatCriterion(
                        criterion_id=cr.criterion_id,
                        title=cr.title,
                        level=cr.level,
                        conformance=conformance,
                        notes=notes,
                    ))
                    found = True
                else:
                    new_criteria.append(cr)
            new_sections.append(VpatSection(
                section_id=sec.section_id,
                section_title=sec.section_title,
                level=sec.level,
                criteria=tuple(new_criteria),
            ))

        if not found:
            raise ValueError(f"Unknown criterion_id: {criterion_id}")

        new_engine = VpatEngine.__new__(VpatEngine)
        object.__setattr__(new_engine, "config_path", self.config_path)
        object.__setattr__(new_engine, "format_id", self.format_id)
        object.__setattr__(new_engine, "generated_at", datetime.now(timezone.utc).isoformat())
        object.__setattr__(new_engine, "sections", tuple(new_sections))
        object.__setattr__(new_engine, "template_id", self.template_id)
        object.__setattr__(new_engine, "framework_id", self.framework_id)
        object.__setattr__(new_engine, "template_version", self.template_version)
        object.__setattr__(new_engine, "conformance_levels", self.conformance_levels)
        object.__setattr__(new_engine, "meta_fields", self.meta_fields)
        object.__setattr__(new_engine, "metadata", self.metadata)
        object.__setattr__(new_engine, "control_writer", self.control_writer)
        return new_engine

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------

    def evaluate_section(self, section_id: str) -> Optional[VpatResult]:
        """Get conformance summary for a section. Returns None if not found."""
        for sec in self.sections:
            if sec.section_id != section_id:
                continue

            total = len(sec.criteria)
            supports = 0
            partial = 0
            does_not_support = 0
            not_applicable = 0

            for cr in sec.criteria:
                if cr.conformance == "Supports":
                    supports += 1
                elif cr.conformance == "Partially Supports":
                    partial += 1
                elif cr.conformance == "Does Not Support":
                    does_not_support += 1
                elif cr.conformance == "Not Applicable":
                    not_applicable += 1

            # Emit CVW violations for non-supporting criteria
            if does_not_support > 0 and self.control_writer and _CONTROL_VIOLATION_AVAILABLE:
                for cr in sec.criteria:
                    if cr.conformance == "Does Not Support":
                        self._emit_violation(
                            rule_id=f"vpat_{cr.criterion_id}",
                            violation_type="accessibility_non_compliant",
                            reason=(
                                f"VPAT criterion '{cr.criterion_id}' "
                                f"({cr.title}) conformance: Does Not Support."
                            ),
                        )

            return VpatResult(
                section=sec.section_id,
                section_title=sec.section_title,
                total=total,
                supports=supports,
                partial=partial,
                does_not_support=does_not_support,
                not_applicable=not_applicable,
            )

        return None

    def evaluate_all(self) -> list[VpatResult]:
        """Get conformance summary for all VPAT sections."""
        results: list[VpatResult] = []
        for sec in self.sections:
            result = self.evaluate_section(sec.section_id)
            if result:
                results.append(result)
        return results

    # ------------------------------------------------------------------
    # Metadata mutation (immutable)
    # ------------------------------------------------------------------

    def set_metadata(self, field_id: str, value: str) -> "VpatEngine":
        """Set VPAT metadata field value. Returns new engine instance.

        Args:
            field_id: Metadata field identifier.
            value:    Field value.

        Returns:
            New VpatEngine with updated metadata.

        Raises:
            ValueError: If field_id unknown.
        """
        known = {f.field_id for f in self.meta_fields}
        if field_id not in known:
            raise ValueError(f"Unknown metadata field_id: {field_id}")

        new_metadata = dict(self.metadata)
        new_metadata[field_id] = value

        new_engine = VpatEngine.__new__(VpatEngine)
        object.__setattr__(new_engine, "config_path", self.config_path)
        object.__setattr__(new_engine, "format_id", self.format_id)
        object.__setattr__(new_engine, "generated_at", datetime.now(timezone.utc).isoformat())
        object.__setattr__(new_engine, "sections", self.sections)
        object.__setattr__(new_engine, "template_id", self.template_id)
        object.__setattr__(new_engine, "framework_id", self.framework_id)
        object.__setattr__(new_engine, "template_version", self.template_version)
        object.__setattr__(new_engine, "conformance_levels", self.conformance_levels)
        object.__setattr__(new_engine, "meta_fields", self.meta_fields)
        object.__setattr__(new_engine, "metadata", new_metadata)
        object.__setattr__(new_engine, "control_writer", self.control_writer)
        return new_engine

    # ------------------------------------------------------------------
    # Metadata validation
    # ------------------------------------------------------------------

    def validate_metadata(self) -> VpatMetaResult:
        """Validate that all required metadata fields are filled.

        Returns:
            VpatMetaResult with missing field IDs.
        """
        required = [f for f in self.meta_fields if f.required]
        missing: list[str] = []
        for field in required:
            val = self.metadata.get(field.field_id, "")
            if not val:
                missing.append(field.field_id)

        present_count = len(required) - len(missing)
        return VpatMetaResult(
            all_present=len(missing) == 0,
            missing=tuple(missing),
            total=len(required),
            present_count=present_count,
        )

    # ------------------------------------------------------------------
    # Overview
    # ------------------------------------------------------------------

    def get_overview(self) -> VpatOverview:
        """Get overall conformance summary across all sections.

        Returns:
            VpatOverview with aggregate counts and overall result.
        """
        results = self.evaluate_all()
        total = sum(r.total for r in results)
        supports = sum(r.supports for r in results)
        partial = sum(r.partial for r in results)
        does_not_support = sum(r.does_not_support for r in results)
        not_applicable = sum(r.not_applicable for r in results)

        # Only criteria with set conformance count toward compliance
        set_count = supports + partial + does_not_support + not_applicable
        if set_count == 0:
            overall = "non_compliant"
        elif does_not_support > 0:
            overall = "non_compliant"
        elif partial > 0:
            overall = "partial"
        else:
            overall = "compliant"

        return VpatOverview(
            total_criteria=total,
            supports=supports,
            partial=partial,
            does_not_support=does_not_support,
            not_applicable=not_applicable,
            overall_result=overall,
        )

    # ------------------------------------------------------------------
    # Violation emission
    # ------------------------------------------------------------------

    def _emit_violation(
        self,
        rule_id: str,
        violation_type: str,
        reason: str,
    ) -> None:
        """Emit ControlViolationRecord via injected writer."""
        if not self.control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return
        import uuid as _uuid
        record = ControlViolationRecord(
            control_id="VPAT-ACR",
            rule_id=rule_id,
            actor_id=self.framework_id or "WCAG_VPAT",
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns VPAT/ACR "
                "accessibility conformance gate; VPAT-ACR fires on "
                "'Does Not Support' criteria"
            ),
        )
        trace_id = f"vpat-acr-{_uuid.uuid4().hex[:8]}"
        self.control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )

    # ------------------------------------------------------------------
    # Conversion
    # ------------------------------------------------------------------

    def to_fixed_format(self) -> Any:
        """Convert engine state to Bucket3FixedFormat.

        Returns:
            Bucket3FixedFormat for rendering, or serializable dict fallback.

        Raises:
            RuntimeError: If bucket_registry unavailable.
        """
        if not _BUCKET_AVAILABLE:
            raise RuntimeError(
                "Cannot convert to Bucket3FixedFormat: bucket_registry unavailable"
            )

        fixed_sections_list: list[FixedSection] = []
        for sec in self.sections:
            body_lines: list[str] = []
            for cr in sec.criteria:
                conf = cr.conformance or "(not set)"
                line = f"[{cr.criterion_id}] {cr.title} — {conf}"
                if cr.notes:
                    line += f" ({cr.notes})"
                body_lines.append(line)

            fixed_sections_list.append(FixedSection(
                section_id=sec.section_id,
                title=sec.section_title,
                body="\n".join(body_lines),
            ))

        fixed_sections = tuple(fixed_sections_list)
        signed_content = Bucket3FixedFormat._assemble_signed_content(fixed_sections)
        sha256_hash = hashlib.sha256(signed_content.encode("utf-8")).hexdigest()

        return Bucket3FixedFormat(
            format_id=self.format_id,
            framework_id=self.framework_id,
            template_path=self.config_path,
            sections=fixed_sections,
            signed_content=signed_content,
            sha256_hash=sha256_hash,
            generated_at=self.generated_at,
        )
