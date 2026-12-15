"""
WQ-UNI-088 — ART-13 Transparency & Instructions for Use (EU AI Act gap).

Implements EU AI Act Article 13 transparency and instructions-for-use
obligations for high-risk AI systems under Regulation (EU) 2024/1689.

Article 13 requires that high-risk AI systems be designed and developed in
such a way as to ensure that their operation is sufficiently transparent to
enable deployers to interpret the system's output and use it appropriately.
Providers must supply instructions for use covering capabilities, limitations,
human oversight requirements, and accuracy information.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All transparency elements must be explicitly provided before a package
     is considered complete — missing elements are reported, not inferred.
  5. All records carry generated_at ISO8601 UTC timestamp.
  6. A package is only marked complete when all TransparencyElement values
     are covered by a provided InstructionsForUseRecord (provided=True).
  7. No downstream system may rely on an ART13TransparencyPackage that is
     not complete without explicit handling of incomplete packages.

Article 13 Required Element Coverage:
  INTENDED_PURPOSE        — Intended purpose of the high-risk AI system
  CAPABILITIES            — Performance capabilities and technical specifications
  LIMITATIONS             — Known limitations, including accuracy constraints
  HUMAN_OVERSIGHT_MEASURES — Measures supporting human oversight (Art. 14)
  ACCURACY_LEVELS         — Relevant accuracy metrics and testing conditions
  KNOWN_RISKS             — Foreseeable risks to health, safety, or rights
  TECHNICAL_MEASURES      — Technical measures and characteristics for use

Integration:
  - UCL control abstraction: callers may supply ucl_control_id for traceability.
  - EU AI Act framework reference: framework_id="EU-AI-ACT" (WQ-UNI-011).
  - Downstream: ART13TransparencyPackage is available for audit and posture
    evaluation. References WQ-UNI-005 Decision Explanation Engine for
    explainability mechanism.
"""

# WQ-UNI-088

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

# Import control violation writer from WQ-UNI-169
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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Article 13 Required Element Registry
# ---------------------------------------------------------------------------

class TransparencyElement(str, enum.Enum):
    """
    Enumeration of required transparency elements under EU AI Act Article 13.

    Every ART13TransparencyPackage must carry an InstructionsForUseRecord with
    provided=True for each element to be considered complete.
    """
    INTENDED_PURPOSE = "intended_purpose"
    CAPABILITIES = "capabilities"
    LIMITATIONS = "limitations"
    HUMAN_OVERSIGHT_MEASURES = "human_oversight_measures"
    ACCURACY_LEVELS = "accuracy_levels"
    KNOWN_RISKS = "known_risks"
    TECHNICAL_MEASURES = "technical_measures"


_ALL_ELEMENTS: frozenset[TransparencyElement] = frozenset(TransparencyElement)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ART13SchemaError(ValueError):
    """
    Raised when an ART13TransparencyPackage is missing one or more required
    Article 13 elements, or when any required field is empty.

    Attributes:
        missing_elements: Non-empty list of TransparencyElement values that
            are absent or not provided. All violations reported together.
    """

    def __init__(self, missing_elements: list[TransparencyElement]) -> None:
        if not missing_elements:
            raise AssertionError(
                "ART13SchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"ART13TransparencyPackage is missing required Art. 13 elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InstructionsForUseRecord:
    """
    A single instructions-for-use entry for one Article 13 transparency element.

    Fields:
        element:     The TransparencyElement this record satisfies.
        description: Non-empty text content describing the element.
        provided:    True if the information has been provided; False if
                     acknowledged as a gap that is not yet filled.
        article_ref: The specific Art. 13 sub-clause this record satisfies
                     (e.g. "Art. 13(3)(b)(i)").
    """
    element: TransparencyElement
    description: str
    provided: bool
    article_ref: str

    def to_dict(self) -> dict:
        return {
            "element": self.element.value,
            "description": self.description,
            "provided": self.provided,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class ART13TransparencyPackage:
    """
    A fully-assembled transparency and instructions-for-use package for a
    high-risk AI system under EU AI Act Article 13.

    Fields:
        system_id:    Unique identifier for the AI system this package covers.
        instructions: Tuple of InstructionsForUseRecord — one per element.
        complete:     True only when all TransparencyElement values are covered
                      by a record with provided=True.
        generated_at: ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    instructions: tuple[InstructionsForUseRecord, ...]
    complete: bool
    generated_at: str

    def get_record(
        self, element: TransparencyElement
    ) -> InstructionsForUseRecord | None:
        """Return the InstructionsForUseRecord for the given element, or None."""
        for r in self.instructions:
            if r.element == element:
                return r
        return None

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "instructions": [r.to_dict() for r in self.instructions],
            "complete": self.complete,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART13TransparencyEngine:
    """
    Assembles and validates an ART13TransparencyPackage for a high-risk AI
    system under EU AI Act Article 13.

    Responsibilities:
      - add_instruction(): Register an InstructionsForUseRecord.
      - generate_package(): Build a package for the given system_id.
      - check_completeness(): Return True if all elements are provided.
      - missing_elements(): Return the list of elements not yet provided.

    Thread-safe. All state is held in the instance; no external persistence.

    UCL control traceability:
      Callers are responsible for linking packages to UCL controls at the
      posture evaluation layer (WQ-UNI-002). The engine does not manage
      UCL control IDs directly.

    References:
      - WQ-UNI-005: Decision Explanation Engine (explainability mechanism).
      - WQ-UNI-011: EU AI Act compliance layer.
    """

    FRAMEWORK_ID = "EU-AI-ACT"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._records: List[InstructionsForUseRecord] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[TransparencyElement],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for ART-13 transparency gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-017",
            rule_id="art13-transparency-gap",
            actor_id=system_id,
            violation_type="art13_transparency_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-13 engine emission",
        )
        trace_id = f"art13-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def add_instruction(self, record: InstructionsForUseRecord) -> None:
        """
        Register an InstructionsForUseRecord.

        If a record for the same element already exists it is replaced, so
        that the latest value for each element is always authoritative.

        Args:
            record: The InstructionsForUseRecord to register.
        """
        with self._lock:
            # Replace any existing record for this element
            self._records = [
                r for r in self._records if r.element != record.element
            ]
            self._records.append(record)

    def generate_package(self, system_id: str) -> ART13TransparencyPackage:
        """
        Build an ART13TransparencyPackage for the given system_id.

        The package's complete flag reflects whether all TransparencyElement
        values are covered by a record with provided=True at generation time.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            An ART13TransparencyPackage (may be incomplete).
        """
        with self._lock:
            instructions = tuple(self._records)

        complete = _evaluate_completeness(instructions)
        generated_at = datetime.now(timezone.utc).isoformat()

        package = ART13TransparencyPackage(
            system_id=system_id,
            instructions=instructions,
            complete=complete,
            generated_at=generated_at,
        )

        # Emit control violation when package is incomplete
        if not complete and self._control_writer:
            missing = _find_missing(instructions)
            self._emit_violation(system_id, missing, generated_at)

        return package

    def check_completeness(self) -> bool:
        """
        Return True if all TransparencyElement values are covered by a
        registered record with provided=True.
        """
        with self._lock:
            return _evaluate_completeness(tuple(self._records))

    def missing_elements(self) -> list[TransparencyElement]:
        """
        Return the list of TransparencyElement values that are not yet covered
        by a registered record with provided=True.

        Returns an empty list when the engine is complete.
        """
        with self._lock:
            return _find_missing(tuple(self._records))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_completeness(
    instructions: tuple[InstructionsForUseRecord, ...]
) -> bool:
    """Return True only if every TransparencyElement has provided=True."""
    provided: set[TransparencyElement] = {
        r.element for r in instructions if r.provided
    }
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(
    instructions: tuple[InstructionsForUseRecord, ...]
) -> list[TransparencyElement]:
    """Return all TransparencyElement values not covered by provided=True."""
    provided: set[TransparencyElement] = {
        r.element for r in instructions if r.provided
    }
    return [e for e in TransparencyElement if e not in provided]
