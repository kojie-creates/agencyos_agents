"""
WQ-UNI-435 — NIST AI RMF Govern Function.

Implements the Govern function of NIST AI Risk Management Framework (AI RMF),
which covers AI governance — policies, roles, accountability structures, and
organizational culture of AI risk management.

Trigger: AI system deployed without a governing AI policy or accountability assignment.

UCL control: UCL-045
EVF instrument: nist-ai-rmf-govern-v1
Regulatory basis: NIST AI RMF (2023), Govern function

WQ-UNI-3463: GovernElement expanded from 5 collapsed values to 19 NIST AI RMF 1.0
subcategory members (G1.1 .. G6.2). Legacy collapsed names (AI_POLICY,
GOVERNANCE_ROLES, ACCOUNTABILITY_ASSIGNMENT, RISK_CULTURE, POLICY_REVIEW_CYCLE)
remain reachable at MODULE scope (not class scope) via PEP 562 ``__getattr__``
and emit ``DeprecationWarning`` on access.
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
# Govern Function — Required Element Enumeration
# ---------------------------------------------------------------------------

class GovernElement(str, enum.Enum):
    """
    Required governance elements under NIST AI RMF Govern function (1.0).

    19 subcategories: G1.1..G1.7, G2.1..G2.3, G3.1..G3.2, G4.1..G4.3,
    G5.1..G5.2, G6.1..G6.2.
    """
    GOVERN_1_1 = "G1.1"
    GOVERN_1_2 = "G1.2"
    GOVERN_1_3 = "G1.3"
    GOVERN_1_4 = "G1.4"
    GOVERN_1_5 = "G1.5"
    GOVERN_1_6 = "G1.6"
    GOVERN_1_7 = "G1.7"
    GOVERN_2_1 = "G2.1"
    GOVERN_2_2 = "G2.2"
    GOVERN_2_3 = "G2.3"
    GOVERN_3_1 = "G3.1"
    GOVERN_3_2 = "G3.2"
    GOVERN_4_1 = "G4.1"
    GOVERN_4_2 = "G4.2"
    GOVERN_4_3 = "G4.3"
    GOVERN_5_1 = "G5.1"
    GOVERN_5_2 = "G5.2"
    GOVERN_6_1 = "G6.1"
    GOVERN_6_2 = "G6.2"


_ALL_ELEMENTS: frozenset[GovernElement] = frozenset(GovernElement)


# ---------------------------------------------------------------------------
# WQ-UNI-3463 — Backward-compat legacy aliases (module scope, PEP 562)
# ---------------------------------------------------------------------------

_LEGACY_ALIASES: dict[str, GovernElement] = {
    "AI_POLICY": GovernElement.GOVERN_1_1,
    "GOVERNANCE_ROLES": GovernElement.GOVERN_2_1,
    "ACCOUNTABILITY_ASSIGNMENT": GovernElement.GOVERN_2_2,
    "RISK_CULTURE": GovernElement.GOVERN_4_1,
    "POLICY_REVIEW_CYCLE": GovernElement.GOVERN_1_2,
}


def __getattr__(name: str) -> GovernElement:
    if name in _LEGACY_ALIASES:
        target = _LEGACY_ALIASES[name]
        warnings.warn(
            f"{name} is a deprecated alias; use GovernElement.{target.name}",
            DeprecationWarning,
            stacklevel=2,
        )
        return target
    raise AttributeError(name)


def per_element_violation_type(element: GovernElement) -> str:
    """Return per-subcategory violation_type string (not wired into emit path)."""
    func_token = element.name.split("_")[0].lower()
    id_token = element.value.lower().replace(".", "_")
    return f"nist_ai_rmf_{func_token}_{id_token}_violation"


PER_ELEMENT_VIOLATION_TYPES: dict[GovernElement, str] = {
    e: per_element_violation_type(e) for e in GovernElement
}


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class GovernSchemaError(ValueError):
    """
    Raised when a GovernCompliancePackage is missing one or more required
    Govern elements, or when any required field is empty.
    """

    def __init__(self, missing_elements: list[GovernElement]) -> None:
        if not missing_elements:
            raise AssertionError(
                "GovernSchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"GovernCompliancePackage is missing required NIST AI RMF Govern elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GovernRecord:
    """
    A single governance record for one Govern element.

    Fields:
        element:       The GovernElement this record satisfies.
        description:    Non-empty text content describing the element.
        provided:       True if the information has been provided.
        article_ref:    NIST AI RMF Govern sub-function reference.
    """
    element: GovernElement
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
class GovernCompliancePackage:
    """
    A fully-assembled Govern compliance package for an AI system.

    Fields:
        system_id:     Unique identifier for the AI system this package covers.
        records:       Tuple of GovernRecord — one per element.
        complete:      True only when all GovernElement values have provided=True.
        generated_at:  ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    records: tuple[GovernRecord, ...]
    complete: bool
    generated_at: str

    def get_record(self, element: GovernElement) -> Optional[GovernRecord]:
        """Return the GovernRecord for the given element, or None."""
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

class AIRMFSGovernEngine:
    """
    Assembles and validates a GovernCompliancePackage for an AI system under
    NIST AI Risk Management Framework Govern function.

    Thread-safe. All state held in instance; no external persistence.

    Methods:
        add_record():        Register a GovernRecord.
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
        self._records: List[GovernRecord] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[GovernElement],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Govern compliance gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-045",
            rule_id="nist-rmf-govern-gap",
            actor_id=system_id,
            violation_type="nist_rmf_govern_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Govern engine emission",
        )
        trace_id = f"govern-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def add_record(self, record: GovernRecord) -> None:
        """
        Register a GovernRecord.

        If a record for the same element already exists it is replaced.

        Args:
            record: The GovernRecord to register.
        """
        with self._lock:
            self._records = [
                r for r in self._records if r.element != record.element
            ]
            self._records.append(record)

    def generate_package(self, system_id: str) -> GovernCompliancePackage:
        """
        Build a GovernCompliancePackage for the given system_id.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            A GovernCompliancePackage (may be incomplete).
        """
        with self._lock:
            records = tuple(self._records)

        complete = _evaluate_completeness(records)
        generated_at = datetime.now(timezone.utc).isoformat()

        package = GovernCompliancePackage(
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
        """Return True if all GovernElement values are provided."""
        with self._lock:
            return _evaluate_completeness(tuple(self._records))

    def missing_elements(self) -> list[GovernElement]:
        """Return GovernElement values not yet provided."""
        with self._lock:
            return _find_missing(tuple(self._records))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_completeness(records: tuple[GovernRecord, ...]) -> bool:
    provided: set[GovernElement] = {r.element for r in records if r.provided}
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(records: tuple[GovernRecord, ...]) -> list[GovernElement]:
    provided: set[GovernElement] = {r.element for r in records if r.provided}
    return [e for e in GovernElement if e not in provided]
