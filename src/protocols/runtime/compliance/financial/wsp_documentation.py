"""
WQ-UNI-098 — FINRA Written Supervisory Procedures (WSP) Documentation.

Implements FINRA Rule 3110(b) compliance for Written Supervisory Procedures.
Provides WSP document structure, UCL control traceability, supervisory review
cadence, and versioned document generation for AI/algorithmic trading activities.

Depends on:
  - WQ-UNI-013 (US Financial Compliance Layer — schema patterns)
  - WQ-UNI-002 (UCL Control Abstraction — traceability)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All records carry recorded_at ISO8601 UTC timestamp.
  5. UCL control traceability via ucl_control_id on all procedures.
  6. All dataclasses are frozen — no mutation after construction.
  7. Document versioning is explicit and traceable.
  8. Review cadence is explicitly defined and enforced.

FINRA Rule 3110(b) Coverage:
  - Written supervisory procedures reasonably designed to achieve compliance
  - Procedures specific to each registered principal's responsibilities
  - Review and update of procedures at least annually
  - Procedures covering all AI/algorithmic trading activities

Integration:
  - UCL control abstraction: procedures link to UCL control IDs (WQ-UNI-002).
  - US Financial schema: uses frozen dataclass patterns (WQ-UNI-013).
  - Downstream: WSPDocument outputs available for audit and examination.
"""

from __future__ import annotations

import enum
import hashlib
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

# Import ControlViolationWriter from WQ-UNI-007 (WQ-UNI-176 integration)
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

# IncidentResponseEngine for canonical incident promotion (WQ-UNI-3171)
try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _INCIDENT_ENGINE_AVAILABLE = True
except ImportError:
    _INCIDENT_ENGINE_AVAILABLE = False
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Procedure Categories — FINRA Rule 3110(b) AI/Algorithmic Trading Scope
# ---------------------------------------------------------------------------

class ProcedureCategory(str, enum.Enum):
    """
    Enumeration of WSP procedure categories under FINRA Rule 3110(b).

    Covers all AI/algorithmic trading activities requiring written
    supervisory procedures.

    Values:
        MODEL_VALIDATION      — Procedures for validating AI/ML models.
        TRADE_SUPERVISION     — Procedures for supervising algorithmic trades.
        CUSTOMER_COMMUNICATIONS — Procedures for AI-generated customer comms.
        RECORD_KEEPING        — Procedures for maintaining AI trading records.
    """
    MODEL_VALIDATION = "model_validation"
    TRADE_SUPERVISION = "trade_supervision"
    CUSTOMER_COMMUNICATIONS = "customer_communications"
    RECORD_KEEPING = "record_keeping"


class ReviewCadence(str, enum.Enum):
    """
    Enumeration of supervisory review cadences.

    Values:
        DAILY       — Daily supervisory review.
        WEEKLY      — Weekly supervisory review.
        MONTHLY     — Monthly supervisory review.
        QUARTERLY   — Quarterly supervisory review.
        ANNUAL      — Annual review (minimum for WSP under Rule 3110(b)).
        EVENT_DRIVEN — Review triggered by specific events.
    """
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"
    EVENT_DRIVEN = "event_driven"


class DocumentStatus(str, enum.Enum):
    """
    Enumeration of WSP document lifecycle statuses.

    Values:
        DRAFT       — Document is in draft status.
        UNDER_REVIEW — Document is under supervisory review.
        APPROVED    — Document is approved and active.
        SUPERSEDED  — Document has been superseded by a newer version.
        ARCHIVED    — Document is archived (retained for regulatory purposes).
    """
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class WSPSchemaError(ValueError):
    """
    Raised when a WSPDocument or WSPProcedure is invalid.

    Attributes:
        violations: Non-empty list of validation violations.
    """

    def __init__(self, violations: list[str]) -> None:
        if not violations:
            raise AssertionError(
                "WSPSchemaError must be raised with at least one violation"
            )
        self.violations = violations
        violations_text = "; ".join(violations)
        super().__init__(f"WSP validation failed: {violations_text}")


class WSPNotFoundError(KeyError):
    """
    Raised when a requested WSP document or procedure is not found.
    """
    pass


# ---------------------------------------------------------------------------
# Core Types — Frozen Dataclasses for Determinism
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WSPProcedure:
    """
    A single written supervisory procedure under FINRA Rule 3110(b).

    Each procedure must reference a controlling UCL control ID and specify
    the supervisory review cadence.

    Fields:
        procedure_id:       Unique identifier for this procedure (uuid4).
        category:           The ProcedureCategory this procedure belongs to.
        title:              Human-readable title of the procedure.
        description:        Detailed description of the supervisory procedure.
        ucl_control_id:     UCL control ID this procedure implements (WQ-UNI-002).
        review_cadence:     The ReviewCadence for supervisory review.
        responsible_role:   The registered principal role responsible.
        version:            Version string for this procedure (e.g. "1.0.0").
        created_at:         ISO8601 UTC timestamp of procedure creation.
        effective_date:     ISO8601 date when this procedure takes effect.
    """
    procedure_id: str
    category: ProcedureCategory
    title: str
    description: str
    ucl_control_id: str
    review_cadence: ReviewCadence
    responsible_role: str
    version: str
    created_at: str
    effective_date: str

    def to_dict(self) -> dict:
        return {
            "procedure_id": self.procedure_id,
            "category": self.category.value,
            "title": self.title,
            "description": self.description,
            "ucl_control_id": self.ucl_control_id,
            "review_cadence": self.review_cadence.value,
            "responsible_role": self.responsible_role,
            "version": self.version,
            "created_at": self.created_at,
            "effective_date": self.effective_date,
        }


@dataclass(frozen=True)
class WSPVersion:
    """
    Immutable record of a WSP document version.

    Tracks version history for regulatory traceability and audit purposes.

    Fields:
        version_id:         Unique identifier for this version record (uuid4).
        document_id:        The WSPDocument this version belongs to.
        version:            Version string (e.g. "1.0.0").
        status:             Current DocumentStatus of this version.
        change_description: Description of changes in this version.
        superseded_by:      Version ID that superseded this one (None if current).
        created_at:         ISO8601 UTC timestamp of version creation.
        approved_at:        ISO8601 UTC timestamp of approval (None if not approved).
        approved_by:        Name/ID of approving authority (None if not approved).
    """
    version_id: str
    document_id: str
    version: str
    status: DocumentStatus
    change_description: str
    superseded_by: Optional[str]
    created_at: str
    approved_at: Optional[str]
    approved_by: Optional[str]

    def to_dict(self) -> dict:
        return {
            "version_id": self.version_id,
            "document_id": self.document_id,
            "version": self.version,
            "status": self.status.value,
            "change_description": self.change_description,
            "superseded_by": self.superseded_by,
            "created_at": self.created_at,
            "approved_at": self.approved_at,
            "approved_by": self.approved_by,
        }


@dataclass(frozen=True)
class WSPDocument:
    """
    A FINRA Rule 3110(b) Written Supervisory Procedures document.

    Aggregates WSPProcedures into a versioned, traceable document suitable
    for regulatory examination and internal audit.

    Fields:
        document_id:        Unique identifier for this WSP document (uuid4).
        title:              Document title.
        framework_id:       Regulatory framework reference ("FINRA-3110").
        version:            Current version string (e.g. "1.0.0").
        procedures:         Tuple of WSPProcedure records in this document.
        versions:           Tuple of WSPVersion records for version history.
        content_hash:       SHA-256 hash of document content for integrity.
        created_at:         ISO8601 UTC timestamp of document creation.
        updated_at:         ISO8601 UTC timestamp of last update.
    """
    document_id: str
    title: str
    framework_id: str
    version: str
    procedures: tuple[WSPProcedure, ...]
    versions: tuple[WSPVersion, ...]
    content_hash: str
    created_at: str
    updated_at: str

    def get_procedure(self, procedure_id: str) -> Optional[WSPProcedure]:
        """Return the WSPProcedure with the given ID, or None."""
        for p in self.procedures:
            if p.procedure_id == procedure_id:
                return p
        return None

    def get_current_version(self) -> Optional[WSPVersion]:
        """Return the current (non-superseded) version record."""
        for v in self.versions:
            if v.status == DocumentStatus.APPROVED and v.superseded_by is None:
                return v
        return None

    def to_dict(self) -> dict:
        return {
            "document_id": self.document_id,
            "title": self.title,
            "framework_id": self.framework_id,
            "version": self.version,
            "procedures": [p.to_dict() for p in self.procedures],
            "versions": [v.to_dict() for v in self.versions],
            "content_hash": self.content_hash,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ReviewSchedule:
    """
    Immutable record of a supervisory review schedule.

    Defines when and how procedures must be reviewed under FINRA Rule 3110(b).

    Fields:
        schedule_id:        Unique identifier for this schedule (uuid4).
        procedure_id:       The WSPProcedure this schedule applies to.
        cadence:            The ReviewCadence for this procedure.
        next_review_date:   ISO8601 date of the next scheduled review.
        last_review_date:   ISO8601 date of the last completed review (None if new).
        reviewer_role:      The role responsible for conducting the review.
        created_at:         ISO8601 UTC timestamp of schedule creation.
    """
    schedule_id: str
    procedure_id: str
    cadence: ReviewCadence
    next_review_date: str
    last_review_date: Optional[str]
    reviewer_role: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "schedule_id": self.schedule_id,
            "procedure_id": self.procedure_id,
            "cadence": self.cadence.value,
            "next_review_date": self.next_review_date,
            "last_review_date": self.last_review_date,
            "reviewer_role": self.reviewer_role,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_procedure(procedure: WSPProcedure) -> list[str]:
    """
    Validate a WSPProcedure for FINRA Rule 3110(b) compliance.

    Returns:
        List of validation violations (empty if valid).
    """
    violations: list[str] = []

    if not procedure.title or not procedure.title.strip():
        violations.append("Procedure title is empty")

    if not procedure.description or not procedure.description.strip():
        violations.append("Procedure description is empty")

    if not procedure.ucl_control_id or not procedure.ucl_control_id.strip():
        violations.append("UCL control ID is empty (required for traceability)")

    if not procedure.responsible_role or not procedure.responsible_role.strip():
        violations.append("Responsible role is empty")

    if not procedure.version or not procedure.version.strip():
        violations.append("Procedure version is empty")

    return violations


def validate_document(document: WSPDocument) -> list[str]:
    """
    Validate a WSPDocument for FINRA Rule 3110(b) compliance.

    Returns:
        List of validation violations (empty if valid).
    """
    violations: list[str] = []

    if not document.title or not document.title.strip():
        violations.append("Document title is empty")

    if not document.framework_id or not document.framework_id.strip():
        violations.append("Framework ID is empty")

    if not document.version or not document.version.strip():
        violations.append("Document version is empty")

    if len(document.procedures) == 0:
        violations.append("Document has no procedures")

    # Validate each procedure
    for proc in document.procedures:
        proc_violations = validate_procedure(proc)
        for v in proc_violations:
            violations.append(f"Procedure {proc.procedure_id}: {v}")

    return violations


def compute_content_hash(document_id: str, procedures: tuple[WSPProcedure, ...], version: str) -> str:
    """
    Compute a deterministic SHA-256 hash of document content for integrity verification.

    Args:
        document_id: The document's unique identifier.
        procedures: Tuple of procedures in the document.
        version: The document version string.

    Returns:
        Hex-encoded SHA-256 hash of the content.
    """
    content_parts = [
        f"document_id:{document_id}",
        f"version:{version}",
    ]
    for proc in sorted(procedures, key=lambda p: p.procedure_id):
        content_parts.append(
            f"procedure:{proc.procedure_id}|{proc.category.value}|{proc.title}|{proc.ucl_control_id}"
        )

    content = "\n".join(content_parts)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# In-memory Store
# ---------------------------------------------------------------------------

class WSPStore:
    """
    In-memory, thread-safe store for WSP documents, procedures, and review schedules.

    Supports write and lookup by document_id, procedure_id, and UCL control ID.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._documents: List[WSPDocument] = []
        self._schedules: List[ReviewSchedule] = []
        self._procedure_ucl_map: Dict[str, str] = {}  # procedure_id -> ucl_control_id

    # ------------------------------------------------------------------
    # Document write / read
    # ------------------------------------------------------------------

    def store_document(self, document: WSPDocument) -> None:
        """Store a WSP document."""
        with self._lock:
            # Remove any existing version of the same document
            self._documents = [d for d in self._documents if d.document_id != document.document_id]
            self._documents.append(document)

    def get_document(self, document_id: str) -> Optional[WSPDocument]:
        """Return the WSPDocument with the given ID."""
        with self._lock:
            for d in self._documents:
                if d.document_id == document_id:
                    return d
            return None

    def list_all_documents(self) -> List[WSPDocument]:
        """Return all WSP documents."""
        with self._lock:
            return list(self._documents)

    def get_documents_by_framework(self, framework_id: str) -> List[WSPDocument]:
        """Return all WSP documents for the given framework."""
        with self._lock:
            return [d for d in self._documents if d.framework_id == framework_id]

    # ------------------------------------------------------------------
    # Review schedule write / read
    # ------------------------------------------------------------------

    def store_schedule(self, schedule: ReviewSchedule) -> None:
        """Store a review schedule."""
        with self._lock:
            # Remove any existing schedule for the same procedure
            self._schedules = [s for s in self._schedules if s.procedure_id != schedule.procedure_id]
            self._schedules.append(schedule)

    def get_schedule(self, procedure_id: str) -> Optional[ReviewSchedule]:
        """Return the review schedule for the given procedure."""
        with self._lock:
            for s in self._schedules:
                if s.procedure_id == procedure_id:
                    return s
            return None

    def list_all_schedules(self) -> List[ReviewSchedule]:
        """Return all review schedules."""
        with self._lock:
            return list(self._schedules)

    def get_schedules_by_cadence(self, cadence: ReviewCadence) -> List[ReviewSchedule]:
        """Return all schedules with the given cadence."""
        with self._lock:
            return [s for s in self._schedules if s.cadence == cadence]

    # ------------------------------------------------------------------
    # UCL control mapping
    # ------------------------------------------------------------------

    def map_procedure_to_ucl(self, procedure_id: str, ucl_control_id: str) -> None:
        """Store the mapping from procedure to UCL control."""
        with self._lock:
            self._procedure_ucl_map[procedure_id] = ucl_control_id

    def get_ucl_control(self, procedure_id: str) -> Optional[str]:
        """Return the UCL control ID for the given procedure."""
        with self._lock:
            return self._procedure_ucl_map.get(procedure_id)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class WSPDocumentationEngine:
    """
    Orchestrates WSP document creation, UCL control linking, review cadence
    setting, and document generation for FINRA Rule 3110(b) compliance.

    Responsibilities:
      - create_procedure(): Create a new WSP procedure.
      - link_ucl_control(): Associate procedure with UCL control.
      - set_review_cadence(): Define supervisory review schedule.
      - generate_wsp_document(): Produce versioned WSP document.

    All operations write to the provided WSPStore.

    UCL control traceability:
      All procedures carry ucl_control_id, linking each to a UCL control (WQ-UNI-002).

    FINRA Rule 3110(b) compliance:
      - Procedures are specific to AI/algorithmic trading activities.
      - Review cadence is explicitly defined (minimum annual).
      - Document versioning is maintained for audit trail.
    """

    FRAMEWORK_ID = "FINRA-3110"

    def __init__(
        self,
        store: WSPStore,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._store = store
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            IncidentResponseEngine() if _INCIDENT_ENGINE_AVAILABLE else None
        )

    def create_procedure(
        self,
        category: ProcedureCategory,
        title: str,
        description: str,
        ucl_control_id: str,
        review_cadence: ReviewCadence,
        responsible_role: str,
        version: str = "1.0.0",
        effective_date: Optional[str] = None,
    ) -> WSPProcedure:
        """
        Create a new WSP procedure under FINRA Rule 3110(b).

        Args:
            category:         The ProcedureCategory for this procedure.
            title:            Human-readable title.
            description:      Detailed procedure description.
            ucl_control_id:   UCL control ID this procedure implements.
            review_cadence:   Supervisory review cadence.
            responsible_role: Registered principal role responsible.
            version:          Procedure version string (default "1.0.0").
            effective_date:   ISO8601 date when procedure takes effect (default: today).

        Returns:
            A validated WSPProcedure.

        Raises:
            WSPSchemaError: If procedure validation fails.
        """
        procedure_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        if effective_date is None:
            effective_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        procedure = WSPProcedure(
            procedure_id=procedure_id,
            category=category,
            title=title,
            description=description,
            ucl_control_id=ucl_control_id,
            review_cadence=review_cadence,
            responsible_role=responsible_role,
            version=version,
            created_at=created_at,
            effective_date=effective_date,
        )

        # Validate
        violations = validate_procedure(procedure)
        if violations:
            self._write_control_violation(
                rule_id="finra-wsp-procedure-validation",
                actor_id=title,
                violation_reason="; ".join(violations),
            )
            raise WSPSchemaError(violations)

        # Store UCL mapping
        self._store.map_procedure_to_ucl(procedure_id, ucl_control_id)

        return procedure

    def link_ucl_control(
        self,
        procedure: WSPProcedure,
        ucl_control_id: str,
    ) -> WSPProcedure:
        """
        Link or update a procedure's UCL control reference.

        Since WSPProcedure is frozen, this returns a new procedure instance
        with the updated ucl_control_id.

        Args:
            procedure:      The procedure to update.
            ucl_control_id: The UCL control ID to link.

        Returns:
            A new WSPProcedure with the updated ucl_control_id.

        Raises:
            WSPSchemaError: If the UCL control ID is empty.
        """
        if not ucl_control_id or not ucl_control_id.strip():
            raise WSPSchemaError(["UCL control ID is empty"])

        new_procedure = WSPProcedure(
            procedure_id=procedure.procedure_id,
            category=procedure.category,
            title=procedure.title,
            description=procedure.description,
            ucl_control_id=ucl_control_id,
            review_cadence=procedure.review_cadence,
            responsible_role=procedure.responsible_role,
            version=procedure.version,
            created_at=procedure.created_at,
            effective_date=procedure.effective_date,
        )

        # Update store mapping
        self._store.map_procedure_to_ucl(procedure.procedure_id, ucl_control_id)

        return new_procedure

    def set_review_cadence(
        self,
        procedure: WSPProcedure,
        cadence: ReviewCadence,
        reviewer_role: str,
        next_review_date: Optional[str] = None,
    ) -> ReviewSchedule:
        """
        Set the supervisory review cadence for a procedure.

        Args:
            procedure:      The procedure to schedule.
            cadence:        The ReviewCadence for this procedure.
            reviewer_role:  The role responsible for conducting review.
            next_review_date: ISO8601 date of next review (default: computed from cadence).

        Returns:
            A ReviewSchedule record.

        Raises:
            WSPSchemaError: If reviewer_role is empty.
        """
        if not reviewer_role or not reviewer_role.strip():
            raise WSPSchemaError(["Reviewer role is empty"])

        schedule_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        # Compute next review date based on cadence if not provided
        if next_review_date is None:
            from datetime import timedelta

            today = datetime.now(timezone.utc)
            if cadence == ReviewCadence.DAILY:
                next_review = today + timedelta(days=1)
            elif cadence == ReviewCadence.WEEKLY:
                next_review = today + timedelta(weeks=1)
            elif cadence == ReviewCadence.MONTHLY:
                next_review = today + timedelta(days=30)
            elif cadence == ReviewCadence.QUARTERLY:
                next_review = today + timedelta(days=90)
            elif cadence == ReviewCadence.ANNUAL:
                next_review = today + timedelta(days=365)
            else:  # EVENT_DRIVEN
                next_review = today  # No fixed schedule
            next_review_date = next_review.strftime("%Y-%m-%d")

        schedule = ReviewSchedule(
            schedule_id=schedule_id,
            procedure_id=procedure.procedure_id,
            cadence=cadence,
            next_review_date=next_review_date,
            last_review_date=None,
            reviewer_role=reviewer_role,
            created_at=created_at,
        )

        self._store.store_schedule(schedule)
        return schedule

    def generate_wsp_document(
        self,
        title: str,
        procedures: tuple[WSPProcedure, ...],
        version: str = "1.0.0",
        change_description: str = "Initial version",
        approver: Optional[str] = None,
    ) -> WSPDocument:
        """
        Generate a versioned WSP document aggregating procedures.

        Args:
            title:             Document title.
            procedures:        Tuple of WSPProcedure records to include.
            version:           Document version string (default "1.0.0").
            change_description: Description of changes in this version.
            approver:          Name/ID of approving authority (optional).

        Returns:
            A validated WSPDocument with version history.

        Raises:
            WSPSchemaError: If document validation fails.
        """
        document_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        # Create version record
        version_id = str(uuid.uuid4())
        approved_at = datetime.now(timezone.utc).isoformat() if approver else None
        status = DocumentStatus.APPROVED if approver else DocumentStatus.DRAFT

        version_record = WSPVersion(
            version_id=version_id,
            document_id=document_id,
            version=version,
            status=status,
            change_description=change_description,
            superseded_by=None,
            created_at=created_at,
            approved_at=approved_at,
            approved_by=approver,
        )

        # Compute content hash
        content_hash = compute_content_hash(document_id, procedures, version)

        document = WSPDocument(
            document_id=document_id,
            title=title,
            framework_id=self.FRAMEWORK_ID,
            version=version,
            procedures=procedures,
            versions=(version_record,),
            content_hash=content_hash,
            created_at=created_at,
            updated_at=created_at,
        )

        # Validate
        violations = validate_document(document)
        if violations:
            self._write_control_violation(
                rule_id="finra-wsp-document-validation",
                actor_id=title,
                violation_reason="; ".join(violations),
            )
            raise WSPSchemaError(violations)

        # Store document
        self._store.store_document(document)

        return document

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        violation_reason: str,
    ) -> None:
        """
        Write a ControlViolationRecord for FINRA WSP violations (WQ-UNI-176).

        Args:
            rule_id: Identifier for the rule that was violated.
            actor_id: Identity of the actor who triggered the violation.
            violation_reason: Human-readable description of the violation.
        """
        if not _CONTROL_VIOLATION_AVAILABLE or self._control_writer is None:
            return

        record = ControlViolationRecord(
            control_id="UCL-015",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="finra_wsp_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; FINRA WSP engine emission",
        )

        trace_id = f"finra-wsp-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(violation, engine=self._incident_engine)

    def get_document(self, document_id: str) -> WSPDocument:
        """
        Retrieve a WSP document by ID.

        Args:
            document_id: The document's unique identifier.

        Returns:
            The WSPDocument.

        Raises:
            WSPNotFoundError: If the document is not found.
        """
        doc = self._store.get_document(document_id)
        if doc is None:
            raise WSPNotFoundError(f"WSPDocument not found: {document_id}")
        return doc

    def list_documents(self) -> list[WSPDocument]:
        """
        List all WSP documents in the store.

        Returns:
            List of WSPDocument records.
        """
        return self._store.list_all_documents()

    def get_review_schedule(self, procedure_id: str) -> Optional[ReviewSchedule]:
        """
        Get the review schedule for a procedure.

        Args:
            procedure_id: The procedure's unique identifier.

        Returns:
            The ReviewSchedule, or None if not found.
        """
        return self._store.get_schedule(procedure_id)

    def get_upcoming_reviews(self, days_ahead: int = 30) -> list[ReviewSchedule]:
        """
        Get all review schedules due within the specified number of days.

        Args:
            days_ahead: Number of days to look ahead (default 30).

        Returns:
            List of ReviewSchedule records due within the window.
        """
        from datetime import timedelta

        today = datetime.now(timezone.utc).date()
        cutoff = today + timedelta(days=days_ahead)

        upcoming = []
        for schedule in self._store.list_all_schedules():
            try:
                next_review = datetime.strptime(schedule.next_review_date, "%Y-%m-%d").date()
                if next_review <= cutoff:
                    upcoming.append(schedule)
            except ValueError:
                continue  # Skip invalid dates

        return sorted(upcoming, key=lambda s: s.next_review_date)


# ---------------------------------------------------------------------------
# Convenience Functions
# ---------------------------------------------------------------------------

def create_default_ai_trading_wsp(
    store: Optional[WSPStore] = None,
    approver: Optional[str] = None,
) -> tuple[WSPDocumentationEngine, WSPDocument]:
    """
    Create a default WSP document covering AI/algorithmic trading activities.

    This is a convenience function that creates a baseline WSP document
    with procedures for all four major categories:
    - Model validation
    - Trade supervision
    - Customer communications
    - Record keeping

    Args:
        store:    Optional WSPStore (creates new one if None).
        approver: Optional approver name/ID.

    Returns:
        Tuple of (WSPDocumentationEngine, WSPDocument).
    """
    if store is None:
        store = WSPStore()

    engine = WSPDocumentationEngine(store)

    # Create procedures for each category
    procedures = []

    # Model Validation Procedure
    model_val = engine.create_procedure(
        category=ProcedureCategory.MODEL_VALIDATION,
        title="AI/ML Model Validation and Backtesting",
        description=(
            "All AI/ML models used in trading decisions must undergo rigorous "
            "validation before deployment. Validation includes: (1) backtesting "
            "against historical data, (2) out-of-sample testing, (3) stress testing "
            "under adverse market conditions, (4) documentation of model assumptions "
            "and limitations, (5) independent review by qualified personnel. "
            "Models must be revalidated quarterly and after any material market change."
        ),
        ucl_control_id="UCL-AI-VAL-001",
        review_cadence=ReviewCadence.QUARTERLY,
        responsible_role="Chief Model Risk Officer",
    )
    procedures.append(model_val)

    # Trade Supervision Procedure
    trade_sup = engine.create_procedure(
        category=ProcedureCategory.TRADE_SUPERVISION,
        title="Algorithmic Trade Order Supervision",
        description=(
            "All algorithmic trade orders must be supervised to ensure compliance "
            "with regulatory requirements and internal risk limits. Supervision includes: "
            "(1) pre-trade risk checks, (2) real-time monitoring of order flow, "
            "(3) post-trade analysis of execution quality, (4) alert escalation for "
            "anomalous trading patterns, (5) daily reconciliation of algorithmic trades. "
            "Registered principals must review trading activity daily."
        ),
        ucl_control_id="UCL-AI-TRD-001",
        review_cadence=ReviewCadence.DAILY,
        responsible_role="Registered Principal - Trading",
    )
    procedures.append(trade_sup)

    # Customer Communications Procedure
    cust_com = engine.create_procedure(
        category=ProcedureCategory.CUSTOMER_COMMUNICATIONS,
        title="AI-Generated Customer Communications Review",
        description=(
            "All customer communications generated by AI systems must be reviewed "
            "for accuracy, appropriateness, and regulatory compliance before delivery. "
            "Review includes: (1) content accuracy verification, (2) suitability for "
            "recipient's investment profile, (3) compliance with disclosure requirements, "
            "(4) retention of all communications for examination purposes. "
            "Communications must be approved by a registered principal."
        ),
        ucl_control_id="UCL-AI-COM-001",
        review_cadence=ReviewCadence.WEEKLY,
        responsible_role="Registered Principal - Compliance",
    )
    procedures.append(cust_com)

    # Record Keeping Procedure
    rec_keep = engine.create_procedure(
        category=ProcedureCategory.RECORD_KEEPING,
        title="AI Trading Activity Record Retention",
        description=(
            "All records related to AI trading activity must be retained in accordance "
            "with FINRA recordkeeping requirements. Records include: (1) model documentation "
            "and validation reports, (2) trade order logs and execution reports, "
            "(3) customer communications and approvals, (4) system access logs, "
            "(5) incident reports and remediation actions. Records must be retained "
            "for minimum of three years, first two years in easily accessible place."
        ),
        ucl_control_id="UCL-AI-REC-001",
        review_cadence=ReviewCadence.ANNUAL,
        responsible_role="Chief Compliance Officer",
    )
    procedures.append(rec_keep)

    # Generate the WSP document
    document = engine.generate_wsp_document(
        title="Written Supervisory Procedures — AI/Algorithmic Trading Activities",
        procedures=tuple(procedures),
        version="1.0.0",
        change_description="Initial WSP document for AI/algorithmic trading compliance",
        approver=approver,
    )

    return engine, document


# ---------------------------------------------------------------------------
# Module Exports
# ---------------------------------------------------------------------------

__all__ = [
    # Enums
    "ProcedureCategory",
    "ReviewCadence",
    "DocumentStatus",
    # Dataclasses
    "WSPProcedure",
    "WSPVersion",
    "WSPDocument",
    "ReviewSchedule",
    # Store
    "WSPStore",
    # Engine
    "WSPDocumentationEngine",
    # Errors
    "WSPSchemaError",
    "WSPNotFoundError",
    # Convenience
    "create_default_ai_trading_wsp",
]
