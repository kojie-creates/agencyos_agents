"""
WQ-UNI-437 — NIST AI RMF Measure Function.

Implements the Measure function of NIST AI Risk Management Framework (AI RMF),
which covers risk analysis, impact assessment, and ongoing monitoring metrics.

Trigger: required measurement not performed.

UCL control: UCL-047
EVF instrument: nist-ai-rmf-measure-v1
Regulatory basis: NIST AI RMF (2023), Measure function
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
# Measure Function — Required Element Enumeration
# ---------------------------------------------------------------------------

class MeasureElement(str, enum.Enum):
    """
    Required measurement elements under NIST AI RMF Measure function (1.0).

    22 subcategories: Me1.1..Me1.3, Me2.1..Me2.13, Me3.1..Me3.3, Me4.1..Me4.3.
    """
    MEASURE_1_1 = "Me1.1"
    MEASURE_1_2 = "Me1.2"
    MEASURE_1_3 = "Me1.3"
    MEASURE_2_1 = "Me2.1"
    MEASURE_2_2 = "Me2.2"
    MEASURE_2_3 = "Me2.3"
    MEASURE_2_4 = "Me2.4"
    MEASURE_2_5 = "Me2.5"
    MEASURE_2_6 = "Me2.6"
    MEASURE_2_7 = "Me2.7"
    MEASURE_2_8 = "Me2.8"
    MEASURE_2_9 = "Me2.9"
    MEASURE_2_10 = "Me2.10"
    MEASURE_2_11 = "Me2.11"
    MEASURE_2_12 = "Me2.12"
    MEASURE_2_13 = "Me2.13"
    MEASURE_3_1 = "Me3.1"
    MEASURE_3_2 = "Me3.2"
    MEASURE_3_3 = "Me3.3"
    MEASURE_4_1 = "Me4.1"
    MEASURE_4_2 = "Me4.2"
    MEASURE_4_3 = "Me4.3"


_ALL_ELEMENTS: frozenset[MeasureElement] = frozenset(MeasureElement)


# ---------------------------------------------------------------------------
# WQ-UNI-3463 — Backward-compat legacy aliases (module scope, PEP 562)
# ---------------------------------------------------------------------------

_LEGACY_ALIASES: dict[str, MeasureElement] = {
    "RISK_ANALYSIS": MeasureElement.MEASURE_2_1,
    "IMPACT_ASSESSMENT": MeasureElement.MEASURE_3_1,
    "ONGOING_MONITORING": MeasureElement.MEASURE_4_1,
    "METRIC_DEFINITIONS": MeasureElement.MEASURE_1_1,
    "BASELINE_ESTABLISHMENT": MeasureElement.MEASURE_1_2,
}


def __getattr__(name: str) -> MeasureElement:
    if name in _LEGACY_ALIASES:
        target = _LEGACY_ALIASES[name]
        warnings.warn(
            f"{name} is a deprecated alias; use MeasureElement.{target.name}",
            DeprecationWarning,
            stacklevel=2,
        )
        return target
    raise AttributeError(name)


def per_element_violation_type(element: MeasureElement) -> str:
    """Return per-subcategory violation_type string (not wired into emit path)."""
    func_token = element.name.split("_")[0].lower()
    id_token = element.value.lower().replace(".", "_")
    return f"nist_ai_rmf_{func_token}_{id_token}_violation"


PER_ELEMENT_VIOLATION_TYPES: dict[MeasureElement, str] = {
    e: per_element_violation_type(e) for e in MeasureElement
}


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class MeasureSchemaError(ValueError):
    """Raised when a MeasureCompliancePackage is missing required Measure elements."""

    def __init__(self, missing_elements: list[MeasureElement]) -> None:
        if not missing_elements:
            raise AssertionError(
                "MeasureSchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"MeasureCompliancePackage is missing required NIST AI RMF Measure elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MeasureRecord:
    """
    A single measurement record for one Measure element.

    Fields:
        element:       The MeasureElement this record satisfies.
        description:   Non-empty text content describing the element.
        provided:      True if the information has been provided.
        article_ref:   NIST AI RMF Measure sub-function reference.
    """
    element: MeasureElement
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
class MeasureCompliancePackage:
    """
    A fully-assembled Measure compliance package for an AI system.

    Fields:
        system_id:     Unique identifier for the AI system this package covers.
        records:       Tuple of MeasureRecord — one per element.
        complete:      True only when all MeasureElement values have provided=True.
        generated_at:  ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    records: tuple[MeasureRecord, ...]
    complete: bool
    generated_at: str

    def get_record(self, element: MeasureElement) -> Optional[MeasureRecord]:
        """Return the MeasureRecord for the given element, or None."""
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

class AIRMFSMeasureEngine:
    """
    Assembles and validates a MeasureCompliancePackage for an AI system under
    NIST AI Risk Management Framework Measure function.

    Thread-safe. All state held in instance; no external persistence.

    Methods:
        add_record():        Register a MeasureRecord.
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
        self._records: List[MeasureRecord] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[MeasureElement],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Measure compliance gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-047",
            rule_id="nist-rmf-measure-gap",
            actor_id=system_id,
            violation_type="nist_rmf_measure_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Measure engine emission",
        )
        trace_id = f"measure-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def add_record(self, record: MeasureRecord) -> None:
        """
        Register a MeasureRecord.

        If a record for the same element already exists it is replaced.

        Args:
            record: The MeasureRecord to register.
        """
        with self._lock:
            self._records = [
                r for r in self._records if r.element != record.element
            ]
            self._records.append(record)

    def generate_package(self, system_id: str) -> MeasureCompliancePackage:
        """
        Build a MeasureCompliancePackage for the given system_id.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            A MeasureCompliancePackage (may be incomplete).
        """
        with self._lock:
            records = tuple(self._records)

        complete = _evaluate_completeness(records)
        generated_at = datetime.now(timezone.utc).isoformat()

        package = MeasureCompliancePackage(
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
        """Return True if all MeasureElement values are provided."""
        with self._lock:
            return _evaluate_completeness(tuple(self._records))

    def missing_elements(self) -> list[MeasureElement]:
        """Return MeasureElement values not yet provided."""
        with self._lock:
            return _find_missing(tuple(self._records))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_completeness(records: tuple[MeasureRecord, ...]) -> bool:
    provided: set[MeasureElement] = {r.element for r in records if r.provided}
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(records: tuple[MeasureRecord, ...]) -> list[MeasureElement]:
    provided: set[MeasureElement] = {r.element for r in records if r.provided}
    return [e for e in MeasureElement if e not in provided]
