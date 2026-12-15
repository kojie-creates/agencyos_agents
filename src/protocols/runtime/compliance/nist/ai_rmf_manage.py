"""
WQ-UNI-438 — NIST AI RMF Manage Function.

Implements the Manage function of NIST AI Risk Management Framework (AI RMF),
which covers risk response, treatment, mitigation, and residual risk acceptance.

Trigger: identified risk not actioned within policy window.

UCL control: UCL-048
EVF instrument: nist-ai-rmf-manage-v1
Regulatory basis: NIST AI RMF (2023), Manage function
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
# Manage Function — Required Element Enumeration
# ---------------------------------------------------------------------------

class ManageElement(str, enum.Enum):
    """
    Required management elements under NIST AI RMF Manage function (1.0).

    13 subcategories: Mn1.1..Mn1.4, Mn2.1..Mn2.4, Mn3.1..Mn3.2, Mn4.1..Mn4.3.
    """
    MANAGE_1_1 = "Mn1.1"
    MANAGE_1_2 = "Mn1.2"
    MANAGE_1_3 = "Mn1.3"
    MANAGE_1_4 = "Mn1.4"
    MANAGE_2_1 = "Mn2.1"
    MANAGE_2_2 = "Mn2.2"
    MANAGE_2_3 = "Mn2.3"
    MANAGE_2_4 = "Mn2.4"
    MANAGE_3_1 = "Mn3.1"
    MANAGE_3_2 = "Mn3.2"
    MANAGE_4_1 = "Mn4.1"
    MANAGE_4_2 = "Mn4.2"
    MANAGE_4_3 = "Mn4.3"


_ALL_ELEMENTS: frozenset[ManageElement] = frozenset(ManageElement)


# ---------------------------------------------------------------------------
# WQ-UNI-3463 — Backward-compat legacy aliases (module scope, PEP 562)
# ---------------------------------------------------------------------------

_LEGACY_ALIASES: dict[str, ManageElement] = {
    "RISK_RESPONSE": ManageElement.MANAGE_1_3,
    "TREATMENT_PLAN": ManageElement.MANAGE_2_1,
    "MITIGATION_ACTIONS": ManageElement.MANAGE_2_2,
    "RESIDUAL_RISK_ACCEPTANCE": ManageElement.MANAGE_2_3,
    "RESPONSE_TIMELINESS": ManageElement.MANAGE_4_1,
}


def __getattr__(name: str) -> ManageElement:
    if name in _LEGACY_ALIASES:
        target = _LEGACY_ALIASES[name]
        warnings.warn(
            f"{name} is a deprecated alias; use ManageElement.{target.name}",
            DeprecationWarning,
            stacklevel=2,
        )
        return target
    raise AttributeError(name)


def per_element_violation_type(element: ManageElement) -> str:
    """Return per-subcategory violation_type string (not wired into emit path)."""
    func_token = element.name.split("_")[0].lower()
    id_token = element.value.lower().replace(".", "_")
    return f"nist_ai_rmf_{func_token}_{id_token}_violation"


PER_ELEMENT_VIOLATION_TYPES: dict[ManageElement, str] = {
    e: per_element_violation_type(e) for e in ManageElement
}


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ManageSchemaError(ValueError):
    """Raised when a ManageCompliancePackage is missing required Manage elements."""

    def __init__(self, missing_elements: list[ManageElement]) -> None:
        if not missing_elements:
            raise AssertionError(
                "ManageSchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"ManageCompliancePackage is missing required NIST AI RMF Manage elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ManageRecord:
    """
    A single management record for one Manage element.

    Fields:
        element:       The ManageElement this record satisfies.
        description:   Non-empty text content describing the element.
        provided:      True if the information has been provided.
        article_ref:   NIST AI RMF Manage sub-function reference.
    """
    element: ManageElement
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
class ManageCompliancePackage:
    """
    A fully-assembled Manage compliance package for an AI system.

    Fields:
        system_id:     Unique identifier for the AI system this package covers.
        records:       Tuple of ManageRecord — one per element.
        complete:      True only when all ManageElement values have provided=True.
        generated_at:  ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    records: tuple[ManageRecord, ...]
    complete: bool
    generated_at: str

    def get_record(self, element: ManageElement) -> Optional[ManageRecord]:
        """Return the ManageRecord for the given element, or None."""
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

class AIRMFSManageEngine:
    """
    Assembles and validates a ManageCompliancePackage for an AI system under
    NIST AI Risk Management Framework Manage function.

    Thread-safe. All state held in instance; no external persistence.

    Methods:
        add_record():        Register a ManageRecord.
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
        self._records: List[ManageRecord] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[ManageElement],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Manage compliance gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-048",
            rule_id="nist-rmf-manage-gap",
            actor_id=system_id,
            violation_type="nist_rmf_manage_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Manage engine emission",
        )
        trace_id = f"manage-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def add_record(self, record: ManageRecord) -> None:
        """
        Register a ManageRecord.

        If a record for the same element already exists it is replaced.

        Args:
            record: The ManageRecord to register.
        """
        with self._lock:
            self._records = [
                r for r in self._records if r.element != record.element
            ]
            self._records.append(record)

    def generate_package(self, system_id: str) -> ManageCompliancePackage:
        """
        Build a ManageCompliancePackage for the given system_id.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            A ManageCompliancePackage (may be incomplete).
        """
        with self._lock:
            records = tuple(self._records)

        complete = _evaluate_completeness(records)
        generated_at = datetime.now(timezone.utc).isoformat()

        package = ManageCompliancePackage(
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
        """Return True if all ManageElement values are provided."""
        with self._lock:
            return _evaluate_completeness(tuple(self._records))

    def missing_elements(self) -> list[ManageElement]:
        """Return ManageElement values not yet provided."""
        with self._lock:
            return _find_missing(tuple(self._records))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_completeness(records: tuple[ManageRecord, ...]) -> bool:
    provided: set[ManageElement] = {r.element for r in records if r.provided}
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(records: tuple[ManageRecord, ...]) -> list[ManageElement]:
    provided: set[ManageElement] = {r.element for r in records if r.provided}
    return [e for e in ManageElement if e not in provided]
