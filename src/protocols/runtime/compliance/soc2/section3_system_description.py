"""
WQ-UNI-XXXX — SOC 2 Section III System Description Engine.

Implements AICPA TSP 100 Description Criteria (§1.20-.26) as a frozen
dataclass engine producing Bucket3FixedFormat for PDF rendering.

Pattern matches Phase 2 FriaQuestionnaireEngine:
  - Frozen immutable state (set_element returns new instance)
  - JSON config loading
  - evaluate() / get_unanswered() completeness checks
  - to_fixed_format() for Bucket3FixedFormat output

Phase 3B additions:
  - AICPA disclosure field validation via validate_disclosures()
  - Optional ControlViolationWriter injection for completeness violations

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

_log = logging.getLogger("runtime.compliance.soc2.section3_system_description")


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Section3Element:
    """A single Section III element.

    Fields:
        section_id:    Element identifier (e.g. 'org_description').
        title:         Human-readable title.
        body:          Element body content (free text).
        sub_elements:  Sub-element guidance labels.
    """
    section_id: str
    title: str
    body: str = ""
    sub_elements: tuple[str, ...] = ()


@dataclass(frozen=True)
class Section3DescriptionResult:
    """Result metadata from evaluation.

    Fields:
        overall_result:  'compliant', 'partial', or 'non_compliant'.
        filled_count:    Number of elements with content.
        total_count:     Total number of required elements.
        unanswered_ids:  Element IDs with no content.
    """
    overall_result: str
    filled_count: int
    total_count: int
    unanswered_ids: tuple[str, ...]


@dataclass(frozen=True)
class Section3DisclosureField:
    """AICPA-mandated or recommended disclosure field.

    Fields:
        field_id:     Machine-readable field identifier.
        label:        Human-readable label.
        required:     Whether this field is mandatory per AICPA.
        description:  Guidance on expected content.
    """
    field_id: str
    label: str
    required: bool = True
    description: str = ""


@dataclass(frozen=True)
class Section3DisclosureResult:
    """Result of AICPA disclosure field validation.

    Fields:
        all_present:   True when all required fields are filled.
        missing:       List of missing required field IDs.
        total:         Total number of required fields.
        present_count: Number of required fields with values.
    """
    all_present: bool
    missing: tuple[str, ...]
    total: int
    present_count: int


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Section3DescriptionEngine:
    """SOC 2 Section III System Description engine.

    Frozen dataclass. State mutation returns new instances.
    Loads template config from JSON on construction.

    Phase 3B: supports optional ControlViolationWriter injection and
    AICPA disclosure field validation.

    Usage:
        engine = Section3DescriptionEngine(config_path="path/to/template.json")
        engine = engine.set_element("org_description", "Our system...")
        result = engine.evaluate()
        fixed = engine.to_fixed_format()
    """

    config_path: str = field(
        default_factory=lambda: os.path.join(
            os.path.dirname(__file__),  # runtime/compliance/soc2/
            "..", "..", "..",
            "runtime", "reporting", "templates", "bucket3_soc2_section3.json",
        )
    )
    format_id: str = field(default_factory=lambda: str(uuid.uuid4()) if _UUID_AVAILABLE else "")
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    control_writer: Any = field(default=None, compare=False)

    # Populated in __post_init__
    elements: tuple[Section3Element, ...] = field(default_factory=tuple, init=False)
    template_id: str = field(default="", init=False)
    framework_id: str = field(default="", init=False)
    template_version: str = field(default="", init=False)
    disclosure_fields: tuple[Section3DisclosureField, ...] = field(default_factory=tuple, init=False)
    disclosures: dict[str, str] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        """Load config and populate elements."""
        elements, meta = self._load_config(self.config_path)
        object.__setattr__(self, "elements", elements)
        object.__setattr__(self, "template_id", meta.get("template_id", ""))
        object.__setattr__(self, "framework_id", meta.get("framework", "SOC2"))
        object.__setattr__(self, "template_version", meta.get("version", ""))
        object.__setattr__(self, "disclosure_fields", meta.get("disclosure_fields", ()))
        object.__setattr__(self, "disclosures", meta.get("disclosures", {}))

    @staticmethod
    def _load_config(config_path: str) -> tuple[tuple[Section3Element, ...], dict[str, Any]]:
        """Load JSON template and convert to Section3Element list.

        Returns:
            Tuple of (elements, metadata_dict) where metadata includes
            template metadata and AICPA disclosure field definitions.
        """
        resolved = os.path.abspath(config_path)
        with open(resolved, "r", encoding="utf-8") as f:
            data = json.load(f)

        elements: list[Section3Element] = []
        for el in data.get("required_elements", []):
            elements.append(Section3Element(
                section_id=el.get("section_id", ""),
                title=el.get("title", ""),
                body="",
                sub_elements=tuple(el.get("sub_elements", [])),
            ))

        disclosure_fields: list[Section3DisclosureField] = []
        for df in data.get("aicpa_disclosure_fields", []):
            disclosure_fields.append(Section3DisclosureField(
                field_id=df.get("field_id", ""),
                label=df.get("label", ""),
                required=df.get("required", True),
                description=df.get("description", ""),
            ))

        meta = {
            "template_id": data.get("template_id", ""),
            "framework": data.get("framework", ""),
            "version": data.get("version", ""),
            "disclosure_fields": tuple(disclosure_fields),
            "disclosures": {},
        }
        return tuple(elements), meta

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def get_element(self, section_id: str) -> Optional[Section3Element]:
        """Get element by section_id. Returns None if not found."""
        for el in self.elements:
            if el.section_id == section_id:
                return el
        return None

    def get_unanswered(self) -> list[Section3Element]:
        """Get elements with empty body content."""
        return [el for el in self.elements if not el.body]

    # ------------------------------------------------------------------
    # Mutation (immutable)
    # ------------------------------------------------------------------

    def set_element(self, section_id: str, body: str) -> Section3DescriptionEngine:
        """Set element body content. Returns new engine instance.

        Args:
            section_id: Element identifier.
            body:       Element body content.

        Returns:
            New Section3DescriptionEngine with updated element.

        Raises:
            ValueError: If section_id unknown.
        """
        found = False
        new_elements: list[Section3Element] = []
        for el in self.elements:
            if el.section_id == section_id:
                new_elements.append(Section3Element(
                    section_id=el.section_id,
                    title=el.title,
                    body=body,
                    sub_elements=el.sub_elements,
                ))
                found = True
            else:
                new_elements.append(el)

        if not found:
            raise ValueError(f"Unknown element section_id: {section_id}")

        # Create new instance with updated state
        new_engine = Section3DescriptionEngine.__new__(Section3DescriptionEngine)
        object.__setattr__(new_engine, "config_path", self.config_path)
        object.__setattr__(new_engine, "format_id", self.format_id)
        object.__setattr__(new_engine, "generated_at", datetime.now(timezone.utc).isoformat())
        object.__setattr__(new_engine, "elements", tuple(new_elements))
        object.__setattr__(new_engine, "template_id", self.template_id)
        object.__setattr__(new_engine, "framework_id", self.framework_id)
        object.__setattr__(new_engine, "template_version", self.template_version)
        object.__setattr__(new_engine, "disclosure_fields", self.disclosure_fields)
        object.__setattr__(new_engine, "disclosures", self.disclosures)
        object.__setattr__(new_engine, "control_writer", self.control_writer)
        return new_engine

    # ------------------------------------------------------------------
    # Disclosure mutation (immutable)
    # ------------------------------------------------------------------

    def set_disclosure(self, field_id: str, value: str) -> Section3DescriptionEngine:
        """Set AICPA disclosure field value. Returns new engine instance.

        Args:
            field_id: Disclosure field identifier.
            value:    Field value.

        Returns:
            New Section3DescriptionEngine with updated disclosure.

        Raises:
            ValueError: If field_id unknown.
        """
        known = {f.field_id for f in self.disclosure_fields}
        if field_id not in known:
            raise ValueError(f"Unknown disclosure field_id: {field_id}")

        new_disclosures = dict(self.disclosures)
        new_disclosures[field_id] = value

        new_engine = Section3DescriptionEngine.__new__(Section3DescriptionEngine)
        object.__setattr__(new_engine, "config_path", self.config_path)
        object.__setattr__(new_engine, "format_id", self.format_id)
        object.__setattr__(new_engine, "generated_at", datetime.now(timezone.utc).isoformat())
        object.__setattr__(new_engine, "elements", self.elements)
        object.__setattr__(new_engine, "template_id", self.template_id)
        object.__setattr__(new_engine, "framework_id", self.framework_id)
        object.__setattr__(new_engine, "template_version", self.template_version)
        object.__setattr__(new_engine, "disclosure_fields", self.disclosure_fields)
        object.__setattr__(new_engine, "disclosures", new_disclosures)
        object.__setattr__(new_engine, "control_writer", self.control_writer)
        return new_engine

    # ------------------------------------------------------------------
    # Disclosure validation
    # ------------------------------------------------------------------

    def validate_disclosures(self) -> Section3DisclosureResult:
        """Validate that all required AICPA disclosure fields are filled.

        Returns:
            Section3DisclosureResult with missing field IDs.
        """
        required = [f for f in self.disclosure_fields if f.required]
        missing: list[str] = []
        for field in required:
            val = self.disclosures.get(field.field_id, "")
            if not val:
                missing.append(field.field_id)

        present_count = len(required) - len(missing)
        return Section3DisclosureResult(
            all_present=len(missing) == 0,
            missing=tuple(missing),
            total=len(required),
            present_count=present_count,
        )

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------

    def evaluate(self) -> str:
        """Evaluate completeness of system description.

        When control_writer is set, emits ControlViolationRecord for
        each unanswered element.

        Returns:
            'compliant':     All 5 elements have content.
            'partial':       Some (but not all) elements have content.
            'non_compliant': No elements have content.
        """
        unanswered = self.get_unanswered()
        total = len(self.elements)
        filled = total - len(unanswered)

        # Emit CVW violations for each unanswered element
        if unanswered and self.control_writer and _CONTROL_VIOLATION_AVAILABLE:
            for el in unanswered:
                self._emit_violation(
                    rule_id=f"section3_{el.section_id}",
                    violation_type="incomplete_description",
                    reason=f"SOC 2 Section III element '{el.section_id}' ({el.title}) has no content.",
                )

        if filled == 0:
            return "non_compliant"
        if filled < total:
            return "partial"
        return "compliant"

    def evaluate_full(self) -> Section3DescriptionResult:
        """Evaluate with detailed result metadata."""
        unanswered = self.get_unanswered()
        total = len(self.elements)
        filled = total - len(unanswered)

        # Emit CVW violations for each unanswered element
        if unanswered and self.control_writer and _CONTROL_VIOLATION_AVAILABLE:
            for el in unanswered:
                self._emit_violation(
                    rule_id=f"section3_{el.section_id}",
                    violation_type="incomplete_description",
                    reason=f"SOC 2 Section III element '{el.section_id}' ({el.title}) has no content.",
                )

        if filled == 0:
            result = "non_compliant"
        elif filled < total:
            result = "partial"
        else:
            result = "compliant"

        return Section3DescriptionResult(
            overall_result=result,
            filled_count=filled,
            total_count=total,
            unanswered_ids=tuple(el.section_id for el in unanswered),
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
            control_id="SOC2-SECTION3",
            rule_id=rule_id,
            actor_id=self.framework_id or "SOC2",
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SOC 2 Section III "
                "description completeness gate; SOC2-SECTION3 fires on "
                "missing or incomplete element descriptions"
            ),
        )
        trace_id = f"soc2-section3-{_uuid.uuid4().hex[:8]}"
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

        sections: list[FixedSection] = []
        for el in self.elements:
            sections.append(FixedSection(
                section_id=el.section_id,
                title=el.title,
                body=el.body,
            ))

        fixed_sections = tuple(sections)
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
