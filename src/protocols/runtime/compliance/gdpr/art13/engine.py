"""
WQ-UNI-439 — GDPR Art 13 Transparency Disclosure.

Implements GDPR Article 13 transparency obligations — information to be provided
where data is collected directly from the data subject.

Fields that must be disclosed: identity of controller, purposes of processing,
legal basis, retention period, data subject rights, automated decision-making
information, and any intended third-party transfers.

Trigger: required transparency disclosure is missing or incomplete.

NOTE: This is GDPR Article 13, NOT EU AI Act Article 13 (which is already
      implemented in runtime/compliance/eu_ai_act/art13_transparency.py).

UCL control: UCL-049
EVF instrument: gdpr-art13-transparency-v1
Regulatory basis: GDPR Regulation (EU) 2016/679, Art 13
"""

from __future__ import annotations

import enum
import threading
import uuid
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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Art 13 — Required Disclosure Element Enumeration
# ---------------------------------------------------------------------------

class Art13Element(str, enum.Enum):
    """
    Required disclosure elements under GDPR Article 13.

    When data is collected directly from the data subject, these elements
    must be provided at the time of collection.
    """
    IDENTITY_OF_CONTROLLER = "identity_of_controller"
    PURPOSES_OF_PROCESSING = "purposes_of_processing"
    LEGAL_BASIS = "legal_basis"
    RETENTION_PERIOD = "retention_period"
    DATA_SUBJECT_RIGHTS = "data_subject_rights"
    AUTOMATED_DECISION_MAKING = "automated_decision_making"
    INTENDED_THIRD_PARTY_TRANSFERS = "intended_third_party_transfers"
    CONTACT_DPO = "contact_dpo"
    SOURCE_OF_DATA = "source_of_data"


_ALL_ELEMENTS: frozenset[Art13Element] = frozenset(Art13Element)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class Art13SchemaError(ValueError):
    """Raised when an Art13TransparencyPackage is missing required elements."""

    def __init__(self, missing_elements: list[Art13Element]) -> None:
        if not missing_elements:
            raise AssertionError(
                "Art13SchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"Art13TransparencyPackage is missing required GDPR Art 13 elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art13Record:
    """
    A single disclosure record for one Art 13 element.

    Fields:
        element:      The Art13Element this record satisfies.
        description:  Non-empty text content describing the element.
        provided:     True if the information has been provided.
        article_ref:  GDPR Art 13 sub-clause reference.
    """
    element: Art13Element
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
class Art13TransparencyPackage:
    """
    A fully-assembled Art 13 transparency package.

    Fields:
        system_id:     Identifier for the processing activity/system.
        records:       Tuple of Art13Record — one per element.
        complete:      True only when all Art13Element values have provided=True.
        generated_at:  ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    records: tuple[Art13Record, ...]
    complete: bool
    generated_at: str

    def get_record(self, element: Art13Element) -> Optional[Art13Record]:
        """Return the Art13Record for the given element, or None."""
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

class GDPRArt13Engine:
    """
    Assembles and validates an Art13TransparencyPackage.

    Thread-safe. All state held in instance; no external persistence.

    Methods:
        add_record():        Register an Art13Record.
        generate_package():  Build a package for the given system_id.
        check_completeness(): Return True if all elements are provided.
        missing_elements():   Return list of elements not yet provided.
    """

    FRAMEWORK_ID = "GDPR"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._records: List[Art13Record] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[Art13Element],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art 13 transparency gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-049",
            rule_id="gdpr-art13-transparency-gap",
            actor_id=system_id,
            violation_type="gdpr_art13_transparency_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 13 engine emission",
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

    def add_record(self, record: Art13Record) -> None:
        """
        Register an Art13Record.

        If a record for the same element already exists it is replaced.

        Args:
            record: The Art13Record to register.
        """
        with self._lock:
            self._records = [
                r for r in self._records if r.element != record.element
            ]
            self._records.append(record)

    def generate_package(self, system_id: str) -> Art13TransparencyPackage:
        """
        Build an Art13TransparencyPackage for the given system_id.

        Args:
            system_id: Unique identifier for the processing activity.

        Returns:
            An Art13TransparencyPackage (may be incomplete).
        """
        with self._lock:
            records = tuple(self._records)

        complete = _evaluate_completeness(records)
        generated_at = datetime.now(timezone.utc).isoformat()

        package = Art13TransparencyPackage(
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
        """Return True if all Art13Element values are provided."""
        with self._lock:
            return _evaluate_completeness(tuple(self._records))

    def missing_elements(self) -> list[Art13Element]:
        """Return Art13Element values not yet provided."""
        with self._lock:
            return _find_missing(tuple(self._records))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_completeness(records: tuple[Art13Record, ...]) -> bool:
    provided: set[Art13Element] = {r.element for r in records if r.provided}
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(records: tuple[Art13Record, ...]) -> list[Art13Element]:
    provided: set[Art13Element] = {r.element for r in records if r.provided}
    return [e for e in Art13Element if e not in provided]
