"""
WQ-UNI-436 — NIST AI RMF Map Function.

Implements the Map function of NIST AI Risk Management Framework (AI RMF),
which covers context establishment, risk identification, and AI system
categorisation.

Trigger: AI system deployed without risk mapping.

UCL control: UCL-046
EVF instrument: nist-ai-rmf-map-v1
Regulatory basis: NIST AI RMF (2023), Map function
"""

from __future__ import annotations

import enum
import threading
import uuid
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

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


# ---------------------------------------------------------------------------
# Map Function — Required Element Enumeration
# ---------------------------------------------------------------------------

class MapElement(str, enum.Enum):
    """
    Required mapping elements under NIST AI RMF Map function (1.0).

    18 subcategories: M1.1..M1.6, M2.1..M2.3, M3.1..M3.5, M4.1..M4.2,
    M5.1..M5.2.
    """
    MAP_1_1 = "M1.1"
    MAP_1_2 = "M1.2"
    MAP_1_3 = "M1.3"
    MAP_1_4 = "M1.4"
    MAP_1_5 = "M1.5"
    MAP_1_6 = "M1.6"
    MAP_2_1 = "M2.1"
    MAP_2_2 = "M2.2"
    MAP_2_3 = "M2.3"
    MAP_3_1 = "M3.1"
    MAP_3_2 = "M3.2"
    MAP_3_3 = "M3.3"
    MAP_3_4 = "M3.4"
    MAP_3_5 = "M3.5"
    MAP_4_1 = "M4.1"
    MAP_4_2 = "M4.2"
    MAP_5_1 = "M5.1"
    MAP_5_2 = "M5.2"


_ALL_ELEMENTS: frozenset[MapElement] = frozenset(MapElement)


# ---------------------------------------------------------------------------
# WQ-UNI-3463 — Backward-compat legacy aliases (module scope, PEP 562)
# ---------------------------------------------------------------------------

_LEGACY_ALIASES: dict[str, MapElement] = {
    "CONTEXT_ESTABLISHMENT": MapElement.MAP_1_1,
    "RISK_IDENTIFICATION": MapElement.MAP_5_1,
    "AI_SYSTEM_CATEGORISATION": MapElement.MAP_1_2,
    "STAKEHOLDER_IDENTIFICATION": MapElement.MAP_1_6,
    "SYSTEM_BOUNDARY_DEFINITION": MapElement.MAP_4_1,
}


def __getattr__(name: str) -> MapElement:
    if name in _LEGACY_ALIASES:
        target = _LEGACY_ALIASES[name]
        warnings.warn(
            f"{name} is a deprecated alias; use MapElement.{target.name}",
            DeprecationWarning,
            stacklevel=2,
        )
        return target
    raise AttributeError(name)


def per_element_violation_type(element: MapElement) -> str:
    """Return per-subcategory violation_type string (not wired into emit path)."""
    func_token = element.name.split("_")[0].lower()
    id_token = element.value.lower().replace(".", "_")
    return f"nist_ai_rmf_{func_token}_{id_token}_violation"


PER_ELEMENT_VIOLATION_TYPES: dict[MapElement, str] = {
    e: per_element_violation_type(e) for e in MapElement
}


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class MapSchemaError(ValueError):
    """Raised when a MapCompliancePackage is missing required Map elements."""

    def __init__(self, missing_elements: list[MapElement]) -> None:
        if not missing_elements:
            raise AssertionError(
                "MapSchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"MapCompliancePackage is missing required NIST AI RMF Map elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MapRecord:
    """
    A single mapping record for one Map element.

    Fields:
        element:       The MapElement this record satisfies.
        description:   Non-empty text content describing the element.
        provided:      True if the information has been provided.
        article_ref:   NIST AI RMF Map sub-function reference.
    """
    element: MapElement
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
class MapCompliancePackage:
    """
    A fully-assembled Map compliance package for an AI system.

    Fields:
        system_id:     Unique identifier for the AI system this package covers.
        records:       Tuple of MapRecord — one per element.
        complete:      True only when all MapElement values have provided=True.
        generated_at:  ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    records: tuple[MapRecord, ...]
    complete: bool
    generated_at: str

    def get_record(self, element: MapElement) -> Optional[MapRecord]:
        """Return the MapRecord for the given element, or None."""
        for r in self.records:
            if r.element == element:
                return r
        return None

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "records": [r.to_dict() for r in self.records],
            "complete": self.complete,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class AIRMFSMapEngine:
    """
    Assembles and validates a MapCompliancePackage for an AI system under
    NIST AI Risk Management Framework Map function.

    Thread-safe. All state held in instance; no external persistence.

    Methods:
        add_record():        Register a MapRecord.
        generate_package():  Build a package for the given system_id.
        check_completeness(): Return True if all elements are provided.
        missing_elements():   Return list of elements not yet provided.
    """

    FRAMEWORK_ID = "NIST-AI-RMF"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._lock = threading.Lock()
        self._records: List[MapRecord] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[MapElement],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Map compliance gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-046",
            rule_id="nist-rmf-map-gap",
            actor_id=system_id,
            violation_type="nist_rmf_map_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Map engine emission",
        )
        trace_id = f"map-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def add_record(self, record: MapRecord) -> None:
        """
        Register a MapRecord.

        If a record for the same element already exists it is replaced.

        Args:
            record: The MapRecord to register.
        """
        with self._lock:
            self._records = [
                r for r in self._records if r.element != record.element
            ]
            self._records.append(record)

    def generate_package(self, system_id: str) -> MapCompliancePackage:
        """
        Build a MapCompliancePackage for the given system_id.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            A MapCompliancePackage (may be incomplete).
        """
        with self._lock:
            records = tuple(self._records)

        complete = _evaluate_completeness(records)
        generated_at = datetime.now(timezone.utc).isoformat()

        package = MapCompliancePackage(
            system_id=system_id,
            records=records,
            complete=complete,
            generated_at=generated_at,
        )

        if not complete and self._control_writer:
            missing = _find_missing(records)
            self._emit_violation(system_id, missing, generated_at)

        return package

    def check_completeness(self) -> bool:
        """Return True if all MapElement values are provided."""
        with self._lock:
            return _evaluate_completeness(tuple(self._records))

    def missing_elements(self) -> list[MapElement]:
        """Return MapElement values not yet provided."""
        with self._lock:
            return _find_missing(tuple(self._records))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_completeness(records: tuple[MapRecord, ...]) -> bool:
    provided: set[MapElement] = {r.element for r in records if r.provided}
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(records: tuple[MapRecord, ...]) -> list[MapElement]:
    provided: set[MapElement] = {r.element for r in records if r.provided}
    return [e for e in MapElement if e not in provided]
