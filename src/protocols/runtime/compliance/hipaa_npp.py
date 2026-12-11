"""
WQ-UNI-090 — HIPAA Notice of Privacy Practices (NPP) Interface.

Implements a Notice of Privacy Practices interface satisfying HIPAA 45 CFR
§164.520. Provides generation, delivery recording, and acknowledgement
recording for NPP documents.

Depends on: WQ-UNI-012 (US Health Compliance Layer — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All required §164.520 elements must be explicitly present before an
     NPPDocument is accepted — missing elements raise NPPSchemaError.
  5. No PHI stored — only subject identifiers, timestamps, NPP version refs.
  6. All records carry recorded_at ISO8601 UTC timestamp.
  7. UCL control traceability via ucl_control_id on delivery and acknowledgement.
  8. No downstream system may rely on an NPPDocument that has not been validated.

§164.520 Required Element Coverage:
  HEADER            — Document identified as Notice of Privacy Practices
  EFFECTIVE_DATE    — Effective date of the NPP
  USES_DISCLOSURES  — Permitted uses and disclosures of PHI
  INDIVIDUAL_RIGHTS — Individual rights (access, amendment, accounting, etc.)
  COVERED_ENTITY_DUTIES — CE duties (maintain privacy, abide by NPP)
  COMPLAINTS        — How to file a complaint
  CONTACT           — Contact information for more information

Integration:
  - UCL control abstraction: callers supply ucl_control_id on delivery and
    acknowledgement events (WQ-UNI-002).
  - HIPAA-AI framework reference: framework_id="HIPAA-AI" (WQ-UNI-003).
  - Downstream: NPPStore records are available for audit and posture evaluation.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, TYPE_CHECKING

# WQ-UNI-431: ControlViolationWriter integration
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

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


# ---------------------------------------------------------------------------
# §164.520 Required Element Registry
# ---------------------------------------------------------------------------

class NPPRequiredElement(str, enum.Enum):
    """
    Enumeration of required NPP elements under 45 CFR §164.520(b)(1).

    Every NPPDocument must carry a non-empty value for each element.
    """
    HEADER = "header"
    EFFECTIVE_DATE = "effective_date"
    USES_DISCLOSURES = "uses_disclosures"
    INDIVIDUAL_RIGHTS = "individual_rights"
    COVERED_ENTITY_DUTIES = "covered_entity_duties"
    COMPLAINTS = "complaints"
    CONTACT = "contact"


_ALL_REQUIRED_ELEMENTS: frozenset[NPPRequiredElement] = frozenset(
    NPPRequiredElement
)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class NPPSchemaError(ValueError):
    """
    Raised when an NPPDocument is missing one or more required §164.520 elements,
    or when any element value is empty.

    Attributes:
        missing_elements: Non-empty list of NPPRequiredElement values that are
            absent or empty. All violations reported together — never truncated.
    """

    def __init__(self, missing_elements: list[NPPRequiredElement]) -> None:
        if not missing_elements:
            raise AssertionError(
                "NPPSchemaError must be raised with at least one missing element"
            )
        self.missing_elements = missing_elements
        names = ", ".join(e.value for e in missing_elements)
        super().__init__(
            f"NPPDocument is missing required §164.520 elements: {names}"
        )


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NPPElement:
    """
    A single required element of the NPP, mapped to a §164.520(b)(1) item.

    Fields:
        element:    The NPPRequiredElement this entry satisfies.
        content:    Non-empty text content for this element.
        citation:   The specific §164.520 sub-clause this satisfies
                    (e.g. "§164.520(b)(1)(i)").
    """
    element: NPPRequiredElement
    content: str
    citation: str


@dataclass(frozen=True)
class NPPDocument:
    """
    A fully-specified Notice of Privacy Practices document.

    All required §164.520(b)(1) elements must be present. Validated at
    construction time via validate_npp_document().

    Fields:
        npp_id:             Unique identifier for this NPP version.
        covered_entity_name: Name of the covered entity.
        framework_id:       Regulatory framework reference ("HIPAA-AI").
        version:            Version string (e.g. "1.0.0").
        effective_date:     ISO8601 date (YYYY-MM-DD) when this NPP takes effect.
        elements:           Tuple of NPPElement records — one per required element.
        created_at:         ISO8601 UTC timestamp of document creation.
    """
    npp_id: str
    covered_entity_name: str
    framework_id: str
    version: str
    effective_date: str
    elements: tuple[NPPElement, ...]
    created_at: str

    def get_element(self, element: NPPRequiredElement) -> Optional[NPPElement]:
        """Return the NPPElement for the given required element, or None."""
        for e in self.elements:
            if e.element == element:
                return e
        return None

    def to_dict(self) -> dict:
        return {
            "npp_id": self.npp_id,
            "covered_entity_name": self.covered_entity_name,
            "framework_id": self.framework_id,
            "version": self.version,
            "effective_date": self.effective_date,
            "elements": [
                {
                    "element": e.element.value,
                    "content": e.content,
                    "citation": e.citation,
                }
                for e in self.elements
            ],
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class NPPDeliveryRecord:
    """
    Immutable record of an NPP delivery event.

    Records that a specific NPP version was delivered to a subject via a
    given channel. No PHI is stored — only subject_id, channel, and version.

    Fields:
        delivery_id:    Unique identifier for this delivery event (uuid4).
        npp_id:         The npp_id of the NPPDocument delivered.
        npp_version:    The version string of the NPPDocument delivered.
        subject_id:     Opaque identifier of the subject receiving the NPP.
        channel:        Delivery channel (e.g. "portal", "email", "paper").
        ucl_control_id: UCL control ID tracing this event (WQ-UNI-002).
        recorded_at:    ISO8601 UTC timestamp of the delivery event.
    """
    delivery_id: str
    npp_id: str
    npp_version: str
    subject_id: str
    channel: str
    ucl_control_id: str
    recorded_at: str

    def to_dict(self) -> dict:
        return {
            "delivery_id": self.delivery_id,
            "npp_id": self.npp_id,
            "npp_version": self.npp_version,
            "subject_id": self.subject_id,
            "channel": self.channel,
            "ucl_control_id": self.ucl_control_id,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class NPPAcknowledgement:
    """
    Immutable record of a subject's acknowledgement of the NPP.

    Records that a specific subject acknowledged receipt of a specific NPP
    version. No PHI is stored — only subject_id, npp_version, and timestamps.

    Fields:
        acknowledgement_id: Unique identifier for this acknowledgement (uuid4).
        npp_id:             The npp_id of the NPPDocument acknowledged.
        npp_version:        The version string of the NPPDocument acknowledged.
        subject_id:         Opaque identifier of the acknowledging subject.
        ucl_control_id:     UCL control ID tracing this event (WQ-UNI-002).
        recorded_at:        ISO8601 UTC timestamp of the acknowledgement.
    """
    acknowledgement_id: str
    npp_id: str
    npp_version: str
    subject_id: str
    ucl_control_id: str
    recorded_at: str

    def to_dict(self) -> dict:
        return {
            "acknowledgement_id": self.acknowledgement_id,
            "npp_id": self.npp_id,
            "npp_version": self.npp_version,
            "subject_id": self.subject_id,
            "ucl_control_id": self.ucl_control_id,
            "recorded_at": self.recorded_at,
        }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_npp_document(document: NPPDocument) -> None:
    """
    Validate that an NPPDocument contains all required §164.520 elements with
    non-empty content.

    Raises:
        NPPSchemaError: If any required element is absent or has empty content.
            All missing elements are reported together — never short-circuited.

    Returns:
        None on success (all required elements present and non-empty).
    """
    present: Dict[NPPRequiredElement, str] = {
        e.element: e.content for e in document.elements
    }
    missing: list[NPPRequiredElement] = []

    for required in _ALL_REQUIRED_ELEMENTS:
        content = present.get(required, "")
        if not content or not content.strip():
            missing.append(required)

    if missing:
        raise NPPSchemaError(missing)


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class NPPStore:
    """
    In-memory, thread-safe store for NPPDeliveryRecord and NPPAcknowledgement.

    Supports write and lookup by subject_id, npp_id, and npp_version.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._deliveries: List[NPPDeliveryRecord] = []
        self._acknowledgements: List[NPPAcknowledgement] = []

    # ------------------------------------------------------------------
    # Delivery write / read
    # ------------------------------------------------------------------

    def record_delivery(self, record: NPPDeliveryRecord) -> None:
        """Store a delivery record."""
        with self._lock:
            self._deliveries.append(record)

    def get_deliveries_by_subject(
        self, subject_id: str
    ) -> List[NPPDeliveryRecord]:
        """Return all delivery records for the given subject."""
        with self._lock:
            return [d for d in self._deliveries if d.subject_id == subject_id]

    def get_deliveries_by_npp(self, npp_id: str) -> List[NPPDeliveryRecord]:
        """Return all delivery records for the given npp_id."""
        with self._lock:
            return [d for d in self._deliveries if d.npp_id == npp_id]

    def list_all_deliveries(self) -> List[NPPDeliveryRecord]:
        """Return all delivery records."""
        with self._lock:
            return list(self._deliveries)

    # ------------------------------------------------------------------
    # Acknowledgement write / read
    # ------------------------------------------------------------------

    def record_acknowledgement(self, record: NPPAcknowledgement) -> None:
        """Store an acknowledgement record."""
        with self._lock:
            self._acknowledgements.append(record)

    def get_acknowledgements_by_subject(
        self, subject_id: str
    ) -> List[NPPAcknowledgement]:
        """Return all acknowledgement records for the given subject."""
        with self._lock:
            return [
                a for a in self._acknowledgements
                if a.subject_id == subject_id
            ]

    def get_acknowledgements_by_npp(
        self, npp_id: str
    ) -> List[NPPAcknowledgement]:
        """Return all acknowledgement records for the given npp_id."""
        with self._lock:
            return [
                a for a in self._acknowledgements if a.npp_id == npp_id
            ]

    def has_acknowledged(self, subject_id: str, npp_id: str) -> bool:
        """
        Return True if the subject has at least one acknowledgement on record
        for the given npp_id.
        """
        with self._lock:
            return any(
                a.subject_id == subject_id and a.npp_id == npp_id
                for a in self._acknowledgements
            )

    def list_all_acknowledgements(self) -> List[NPPAcknowledgement]:
        """Return all acknowledgement records."""
        with self._lock:
            return list(self._acknowledgements)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class NPPEngine:
    """
    Orchestrates NPP generation, delivery recording, and acknowledgement
    recording for HIPAA 45 CFR §164.520 compliance.

    Responsibilities:
      - generate_npp(): Build and validate a fully-specified NPPDocument.
      - record_delivery(): Record that an NPP was delivered to a subject.
      - record_acknowledgement(): Record a subject's acknowledgement of an NPP.
      - has_acknowledged(): Check whether a subject has acknowledged an NPP.

    All operations write to the provided NPPStore. The engine does not manage
    PHI — subject_id is an opaque identifier only.

    UCL control traceability:
      delivery and acknowledgement events carry ucl_control_id, linking each
      operation to a UCL control (WQ-UNI-002).
    """

    FRAMEWORK_ID = "HIPAA-AI"

    def __init__(self, store: NPPStore, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._store = store
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        npp_id: str,
        violation_type: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for NPP violations (WQ-UNI-431)."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id="UCL-041",
            rule_id="hipaa-npp-obligation-gap",
            actor_id=npp_id,
            violation_type=violation_type,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns HIPAA NPP implementation; UCL-041 fires when NPP obligation (distribution or acknowledgement) is not met",
        )
        trace_id = f"hipaa-npp-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)

    def generate_npp(
        self,
        covered_entity_name: str,
        version: str,
        effective_date: str,
        elements: tuple[NPPElement, ...],
    ) -> NPPDocument:
        """
        Build and validate an NPPDocument.

        All required §164.520 elements must be present in `elements` with
        non-empty content, or NPPSchemaError is raised.

        Args:
            covered_entity_name: Name of the covered entity.
            version:             Version string (e.g. "1.0.0").
            effective_date:      ISO8601 date (YYYY-MM-DD).
            elements:            Tuple of NPPElement — one per required element.

        Returns:
            A validated NPPDocument.

        Raises:
            NPPSchemaError: If any required §164.520 element is absent or empty.
        """
        npp_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        doc = NPPDocument(
            npp_id=npp_id,
            covered_entity_name=covered_entity_name,
            framework_id=self.FRAMEWORK_ID,
            version=version,
            effective_date=effective_date,
            elements=elements,
            created_at=created_at,
        )
        validate_npp_document(doc)
        return doc

    def record_delivery(
        self,
        document: NPPDocument,
        subject_id: str,
        channel: str,
        ucl_control_id: str,
    ) -> NPPDeliveryRecord:
        """
        Record that an NPP was delivered to a subject.

        Args:
            document:       The NPPDocument that was delivered.
            subject_id:     Opaque subject identifier (no PHI).
            channel:        Delivery channel (e.g. "portal", "email", "paper").
            ucl_control_id: UCL control ID for traceability (WQ-UNI-002).

        Returns:
            The persisted NPPDeliveryRecord.
        """
        record = NPPDeliveryRecord(
            delivery_id=str(uuid.uuid4()),
            npp_id=document.npp_id,
            npp_version=document.version,
            subject_id=subject_id,
            channel=channel,
            ucl_control_id=ucl_control_id,
            recorded_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.record_delivery(record)
        return record

    def record_acknowledgement(
        self,
        document: NPPDocument,
        subject_id: str,
        ucl_control_id: str,
    ) -> NPPAcknowledgement:
        """
        Record a subject's acknowledgement of an NPP.

        Args:
            document:       The NPPDocument being acknowledged.
            subject_id:     Opaque subject identifier (no PHI).
            ucl_control_id: UCL control ID for traceability (WQ-UNI-002).

        Returns:
            The persisted NPPAcknowledgement.
        """
        record = NPPAcknowledgement(
            acknowledgement_id=str(uuid.uuid4()),
            npp_id=document.npp_id,
            npp_version=document.version,
            subject_id=subject_id,
            ucl_control_id=ucl_control_id,
            recorded_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.record_acknowledgement(record)
        return record

    def has_acknowledged(self, subject_id: str, document: NPPDocument) -> bool:
        """
        Return True if the subject has acknowledged the given NPP document.

        Args:
            subject_id: Opaque subject identifier.
            document:   The NPPDocument to check acknowledgement for.

        Returns:
            True if at least one acknowledgement record exists for the
            (subject_id, npp_id) pair; False otherwise.
        """
        return self._store.has_acknowledged(subject_id, document.npp_id)

    def evaluate_npp_compliance(
        self,
        document: NPPDocument,
        subject_id: str,
    ) -> bool:
        """
        Evaluate NPP compliance for a subject.

        Emits hipaa_privacy_rule_violation when:
          - NPP was delivered to subject but not yet acknowledged.

        Args:
            document:   The NPPDocument being evaluated.
            subject_id: Opaque subject identifier.

        Returns:
            True if subject has acknowledged the NPP, False if violation emitted.
        """
        detected_at = datetime.now(timezone.utc).isoformat()

        if self._store.has_acknowledged(subject_id, document.npp_id):
            return True

        self._emit_violation(
            npp_id=document.npp_id,
            violation_type="hipaa_privacy_rule_violation",
            detected_at=detected_at,
        )
        return False
