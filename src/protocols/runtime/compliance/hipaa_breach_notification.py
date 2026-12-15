# coding: utf-8
"""
WQ-UNI-397 — HIPAA Breach Notification Engine.

Implements a breach notification engine satisfying 45 CFR §164.400–414.
Covered entities and business associates must identify/classify breach
incidents, assess harm, determine affected individuals, and provide
notification within 60 days of discovery.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. notification_due_date is computed as discovery_date + 60 days at intake.
  5. No raw PHI stored — only hashed subject identifiers (subject_id_hash).
  6. All records carry ISO8601 UTC timestamps.
  7. UCL control traceability via ucl_control_refs (UCL-014 for audit trail).
  8. hhs_notification_required and media_notification_required are set based
     on the >=500 threshold per 45 CFR §164.404(b) and §164.406(b).

Constants:
  HHS_NOTIFICATION_THRESHOLD = 500   (45 CFR §164.404(b))
  MEDIA_NOTIFICATION_THRESHOLD = 500 (45 CFR §164.406(b))
  NOTIFICATION_DEADLINE_DAYS = 60    (45 CFR §164.404(b)(1))

Integration:
  - HIPAA-AI framework reference: framework_id="HIPAA-AI" (WQ-UNI-003).
  - UCL-014 (audit log) for all breach evidence items.
  - UCL-003 (encryption) for notification transmission security.
  - UCL-011 (integrity gate) for breach evidence integrity.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: 45 CFR §164.404(b) — HHS Secretary notification threshold
HHS_NOTIFICATION_THRESHOLD: int = 500

#: 45 CFR §164.406(b) — media notification threshold
MEDIA_NOTIFICATION_THRESHOLD: int = 500

#: 45 CFR §164.404(b)(1) — notification deadline in days from discovery
NOTIFICATION_DEADLINE_DAYS: int = 60

#: Valid notification delivery channels
NOTIFICATION_CHANNELS: frozenset[str] = frozenset({
    "email",
    "portal",
    "written",
    "certified_mail",
})


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class BreachHarmClassification(str, enum.Enum):
    """
    Harm classification for breach incidents — 45 CFR §164.400–414.

    Values:
        UNKNOWN  — Initial state before assessment
        NO_HARM  — No harm to affected individuals
        LOW      — Low harm
        MEDIUM   — Medium harm
        HIGH     — High harm
        CRITICAL — Critical harm
    """
    UNKNOWN = "unknown"
    NO_HARM = "no_harm"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationStatus(str, enum.Enum):
    """
    Status of a breach notification event.

    Values:
        PENDING       — Notification queued but not yet sent
        SENT         — Notification sent
        OVERDUE      — Notification overdue
        NOT_REQUIRED — Notification not required for this breach
    """
    PENDING = "pending"
    SENT = "sent"
    OVERDUE = "overdue"
    NOT_REQUIRED = "not_required"


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class BreachIncidentError(ValueError):
    """
    Raised when a BreachIncident fails validation.

    Attributes:
        field:   The field that failed validation.
        reason:  Human-readable explanation.
    """

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        self.reason = reason
        super().__init__(f"BreachIncident field '{field}': {reason}")


class BreachNotificationError(ValueError):
    """
    Raised when a breach notification operation fails.

    Attributes:
        incident_id: The incident involved.
        reason:      Human-readable explanation.
    """

    def __init__(self, incident_id: str, reason: str) -> None:
        self.incident_id = incident_id
        self.reason = reason
        super().__init__(f"BreachNotification [{incident_id}]: {reason}")


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BreachIncident:
    """
    Immutable breach incident intake record.

    Fields (per WQ-UNI-397 architect design):
        incident_id:                 Unique identifier (UUID4 string).
        system_id:                   AI system where breach occurred.
        breach_description:          Narrative description of the breach.
        affected_individual_count:   Estimated number of affected individuals.
        discovery_date:              ISO8601 UTC date when breach was discovered.
        breach_date:                 ISO8601 UTC date when breach occurred.
        harm_classification:          BreachHarmClassification enum value.
        notification_due_date:       ISO8601 UTC date — discovery_date + 60 days.
        hhs_notification_required:   True if affected_count >= 500.
        media_notification_required: True if affected_count >= 500 and state-level.
        ucl_control_refs:            Tuple of UCL control IDs (UCL-014 for audit trail).
        trace_id:                    Runtime trace identifier for audit binding.
        reported_at:                 ISO8601 UTC when incident was reported.
        reported_by:                 Customer role reporting the incident.
    """

    incident_id: str
    system_id: str
    breach_description: str
    affected_individual_count: int
    discovery_date: str  # ISO8601 UTC date
    breach_date: str  # ISO8601 UTC date
    harm_classification: BreachHarmClassification
    notification_due_date: str  # ISO8601 UTC date
    hhs_notification_required: bool
    media_notification_required: bool
    ucl_control_refs: tuple[str, ...]
    trace_id: str
    reported_at: str  # ISO8601 UTC
    reported_by: str

    def __post_init__(self) -> None:
        """Validate intake invariants."""
        if not self.incident_id or not self.incident_id.strip():
            raise BreachIncidentError("incident_id", "required field cannot be empty")
        if not self.system_id or not self.system_id.strip():
            raise BreachIncidentError("system_id", "required field cannot be empty")
        if not self.discovery_date or not self.discovery_date.strip():
            raise BreachIncidentError("discovery_date", "required field cannot be empty")
        if not self.breach_date or not self.breach_date.strip():
            raise BreachIncidentError("breach_date", "required field cannot be empty")
        if not self.trace_id or not self.trace_id.strip():
            raise BreachIncidentError("trace_id", "required field cannot be empty")
        if not self.reported_at or not self.reported_at.strip():
            raise BreachIncidentError("reported_at", "required field cannot be empty")
        if not self.reported_by or not self.reported_by.strip():
            raise BreachIncidentError("reported_by", "required field cannot be empty")
        if self.affected_individual_count < 0:
            raise BreachIncidentError(
                "affected_individual_count",
                f"must be non-negative, got {self.affected_individual_count}",
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "incident_id": self.incident_id,
            "system_id": self.system_id,
            "breach_description": self.breach_description,
            "affected_individual_count": self.affected_individual_count,
            "discovery_date": self.discovery_date,
            "breach_date": self.breach_date,
            "harm_classification": self.harm_classification.value,
            "notification_due_date": self.notification_due_date,
            "hhs_notification_required": self.hhs_notification_required,
            "media_notification_required": self.media_notification_required,
            "ucl_control_refs": list(self.ucl_control_refs),
            "trace_id": self.trace_id,
            "reported_at": self.reported_at,
            "reported_by": self.reported_by,
        }


@dataclass(frozen=True)
class BreachNotificationRecord:
    """
    Immutable record of a breach notification event.

    No raw PHI stored — only hashed subject identifiers.

    Fields (per WQ-UNI-397 architect design):
        notification_id:    Unique identifier (UUID4 string).
        incident_id:        Reference to the breach incident.
        subject_id_hash:    Hashed subject identifier — never raw PHI.
        notification_channel: "email" | "portal" | "written" | "certified_mail".
        sent_at:            ISO8601 UTC timestamp when notification was sent.
        status:             NotificationStatus enum value.
        ucl_control_refs:   Tuple of UCL control IDs (UCL-014).
    """

    notification_id: str
    incident_id: str
    subject_id_hash: str
    notification_channel: str
    sent_at: str  # ISO8601 UTC
    status: NotificationStatus
    ucl_control_refs: tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate notification record invariants."""
        if not self.notification_id or not self.notification_id.strip():
            raise BreachNotificationError(self.incident_id, "notification_id is required")
        if not self.incident_id or not self.incident_id.strip():
            raise BreachNotificationError("(unknown)", "incident_id is required")
        if not self.subject_id_hash or not self.subject_id_hash.strip():
            raise BreachNotificationError(self.incident_id, "subject_id_hash is required")
        if self.notification_channel not in NOTIFICATION_CHANNELS:
            raise BreachNotificationError(
                self.incident_id,
                f"invalid notification_channel {self.notification_channel!r}; "
                f"valid: {sorted(NOTIFICATION_CHANNELS)}",
            )
        if not self.sent_at or not self.sent_at.strip():
            raise BreachNotificationError(self.incident_id, "sent_at is required")

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "notification_id": self.notification_id,
            "incident_id": self.incident_id,
            "subject_id_hash": self.subject_id_hash,
            "notification_channel": self.notification_channel,
            "sent_at": self.sent_at,
            "status": self.status.value,
            "ucl_control_refs": list(self.ucl_control_refs),
        }


@dataclass(frozen=True)
class HHSBreachEntry:
    """
    Immutable record of a breach entry for HHS Secretary notification.

    Per 45 CFR §164.404(b)(2): covered entities must notify HHS Secretary
    for breaches affecting 500 or more individuals within 60 days of discovery.

    Fields (per WQ-UNI-397 architect design):
        entry_id:                    Unique identifier (UUID4 string).
        incident_id:                 Reference to the breach incident.
        covered_entity_name:         Name of the covered entity.
        affected_individual_count:    Number of affected individuals.
        breach_date:                  ISO8601 UTC date when breach occurred.
        discovery_date:               ISO8601 UTC date when breach was discovered.
        notification_date:           ISO8601 UTC date when HHS was notified.
        hhs_portal_entry:             Whether entry was submitted via HHS breach portal.
        description:                  Description of breach (not raw PHI).
        ucl_control_refs:             Tuple of UCL control IDs.
    """

    entry_id: str
    incident_id: str
    covered_entity_name: str
    affected_individual_count: int
    breach_date: str
    discovery_date: str
    notification_date: str  # ISO8601 UTC date
    hhs_portal_entry: bool
    description: str
    ucl_control_refs: tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate HHS breach entry invariants."""
        if not self.entry_id or not self.entry_id.strip():
            raise BreachNotificationError(self.incident_id, "entry_id is required")
        if not self.incident_id or not self.incident_id.strip():
            raise BreachNotificationError("(unknown)", "incident_id is required")
        if not self.covered_entity_name or not self.covered_entity_name.strip():
            raise BreachNotificationError(self.incident_id, "covered_entity_name is required")
        if not self.breach_date or not self.breach_date.strip():
            raise BreachNotificationError(self.incident_id, "breach_date is required")
        if not self.discovery_date or not self.discovery_date.strip():
            raise BreachNotificationError(self.incident_id, "discovery_date is required")
        if not self.notification_date or not self.notification_date.strip():
            raise BreachNotificationError(self.incident_id, "notification_date is required")
        if not self.description or not self.description.strip():
            raise BreachNotificationError(self.incident_id, "description is required")
        if self.affected_individual_count < 0:
            raise BreachNotificationError(
                self.incident_id,
                f"affected_individual_count must be non-negative, "
                f"got {self.affected_individual_count}",
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "entry_id": self.entry_id,
            "incident_id": self.incident_id,
            "covered_entity_name": self.covered_entity_name,
            "affected_individual_count": self.affected_individual_count,
            "breach_date": self.breach_date,
            "discovery_date": self.discovery_date,
            "notification_date": self.notification_date,
            "hhs_portal_entry": self.hhs_portal_entry,
            "description": self.description,
            "ucl_control_refs": list(self.ucl_control_refs),
        }


@dataclass(frozen=True)
class BreachNotificationReadinessReport:
    """
    Readiness report for breach notification compliance.

    Fields (per WQ-UNI-397 architect design):
        incident_id:                 Reference to the breach incident.
        evaluated_at:                ISO8601 UTC timestamp.
        notification_deadline_met:   True if notification was within 60-day window.
        hhs_threshold_met:           True if HHS notification is required and was triggered.
        media_threshold_met:         True if media notification is required and was triggered.
        harm_classification:         BreachHarmClassification at time of evaluation.
        is_ready:                    True when all applicable notification obligations are met.
        summary:                     Human-readable summary.
    """

    incident_id: str
    evaluated_at: str
    notification_deadline_met: bool
    hhs_threshold_met: bool
    media_threshold_met: bool
    harm_classification: BreachHarmClassification
    is_ready: bool
    summary: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "incident_id": self.incident_id,
            "evaluated_at": self.evaluated_at,
            "notification_deadline_met": self.notification_deadline_met,
            "hhs_threshold_met": self.hhs_threshold_met,
            "media_threshold_met": self.media_threshold_met,
            "harm_classification": self.harm_classification.value,
            "is_ready": self.is_ready,
            "summary": self.summary,
        }


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class BreachNotificationStore:
    """
    In-memory, thread-safe store for breach notification records.

    Stores BreachIncident, BreachNotificationRecord, and HHSBreachEntry.
    Provides retrieval by incident_id and queue listing.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._incidents: Dict[str, BreachIncident] = {}
        self._notification_records: Dict[str, List[BreachNotificationRecord]] = {}
        self._hhs_entries: Dict[str, List[HHSBreachEntry]] = {}

    # ------------------------------------------------------------------
    # Incident storage
    # ------------------------------------------------------------------

    def save_incident(self, incident: BreachIncident) -> None:
        """Store a breach incident."""
        with self._lock:
            self._incidents[incident.incident_id] = incident

    def get_incident(self, incident_id: str) -> Optional[BreachIncident]:
        """Return the breach incident for the given ID, or None."""
        with self._lock:
            return self._incidents.get(incident_id)

    def list_incidents(self) -> List[BreachIncident]:
        """Return all stored breach incidents in insertion order."""
        with self._lock:
            return list(self._incidents.values())

    def list_overdue_incidents(self, now: str) -> List[BreachIncident]:
        """
        Return all incidents where notification_due_date < now and
        notification status is not SENT for all records.

        Args:
            now: ISO8601 UTC date string to compare against.

        Returns:
            List of overdue BreachIncident records.
        """
        with self._lock:
            # Compare date strings directly (both YYYY-MM-DD format)
            now_date = now[:10] if len(now) >= 10 else now
            overdue: List[BreachIncident] = []
            for incident in self._incidents.values():
                if incident.notification_due_date < now_date:
                    # Check if all notification records are SENT
                    records = self._notification_records.get(incident.incident_id, [])
                    if not records or not all(r.status == NotificationStatus.SENT for r in records):
                        overdue.append(incident)
            return overdue

    # ------------------------------------------------------------------
    # Notification record storage
    # ------------------------------------------------------------------

    def save_notification_record(self, record: BreachNotificationRecord) -> None:
        """Store a notification record. Replaces existing record with same notification_id."""
        with self._lock:
            if record.incident_id not in self._notification_records:
                self._notification_records[record.incident_id] = []
            else:
                # Replace existing record with same notification_id if present
                existing = [
                    r for r in self._notification_records[record.incident_id]
                    if r.notification_id != record.notification_id
                ]
                self._notification_records[record.incident_id] = existing
            self._notification_records[record.incident_id].append(record)

    def get_notification_records(
        self, incident_id: str
    ) -> List[BreachNotificationRecord]:
        """Return all notification records for the given incident."""
        with self._lock:
            return list(self._notification_records.get(incident_id, []))

    # ------------------------------------------------------------------
    # HHS entry storage
    # ------------------------------------------------------------------

    def save_hhs_entry(self, entry: HHSBreachEntry) -> None:
        """Store an HHS breach entry."""
        with self._lock:
            if entry.incident_id not in self._hhs_entries:
                self._hhs_entries[entry.incident_id] = []
            self._hhs_entries[entry.incident_id].append(entry)

    def get_hhs_entries(self, incident_id: str) -> List[HHSBreachEntry]:
        """Return all HHS breach entries for the given incident."""
        with self._lock:
            return list(self._hhs_entries.get(incident_id, []))


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class BreachNotificationEngine:
    """
    Orchestrates HIPAA breach notification per 45 CFR §164.400–414.

    Responsibilities:
      - intake_incident(): Validate and store a breach incident.
      - assess_harm(): Update an incident with harm classification.
      - queue_notification(): Enqueue a notification for an individual/batch.
      - generate_hhs_entry(): Create an HHS breach portal entry.
      - generate_accounting(): Produce notification accounting record.
      - evaluate_breach_notification_readiness(): Return readiness report.

    All operations write to the provided BreachNotificationStore.
    No raw PHI stored — only hashed identifiers.

    Thread safety:
        All public methods are thread-safe via the store's internal lock.

    Integration:
        UCL-014 (audit log) for all breach evidence items.
        HIPAA-AI framework: framework_id="HIPAA-AI".
    """

    FRAMEWORK_ID = "HIPAA-AI"
    NOTIFICATION_DEADLINE_DAYS = NOTIFICATION_DEADLINE_DAYS

    def __init__(self, store: BreachNotificationStore) -> None:
        self._store = store

    def intake_incident(
        self,
        system_id: str,
        breach_description: str,
        affected_individual_count: int,
        discovery_date: str,
        breach_date: str,
        reported_by: str,
        trace_id: str,
        *,
        ucl_control_refs: Optional[tuple[str, ...]] = None,
        now_fn=None,
    ) -> BreachIncident:
        """
        Intake a new breach incident and compute notification_due_date.

        Args:
            system_id:                   AI system where breach occurred.
            breach_description:          Narrative description.
            affected_individual_count:    Estimated number of affected individuals.
            discovery_date:               ISO8601 UTC date when breach was discovered.
            breach_date:                  ISO8601 UTC date when breach occurred.
            reported_by:                  Customer role reporting the incident.
            trace_id:                     Runtime trace identifier.
            ucl_control_refs:             Optional tuple of UCL control IDs.
            now_fn:                       Optional time source for deterministic testing.

        Returns:
            Stored BreachIncident with computed notification_due_date,
            hhs_notification_required, and media_notification_required.

        Raises:
            BreachIncidentError: If required fields are missing or invalid.
        """
        _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())

        # Compute 60-day notification due date (stored as YYYY-MM-DD date string)
        discovery_dt = datetime.fromisoformat(discovery_date.replace("Z", "+00:00"))
        due_dt = discovery_dt + timedelta(days=NOTIFICATION_DEADLINE_DAYS)
        # Store as date string for deterministic comparison
        notification_due_date = due_dt.date().isoformat()

        # Compute thresholds
        hhs_required = affected_individual_count >= HHS_NOTIFICATION_THRESHOLD
        media_required = affected_individual_count >= MEDIA_NOTIFICATION_THRESHOLD

        # Default UCL control refs
        if ucl_control_refs is None:
            ucl_control_refs = ("UCL-014",)

        incident = BreachIncident(
            incident_id=str(uuid.uuid4()),
            system_id=system_id,
            breach_description=breach_description,
            affected_individual_count=affected_individual_count,
            discovery_date=discovery_date,
            breach_date=breach_date,
            harm_classification=BreachHarmClassification.UNKNOWN,
            notification_due_date=notification_due_date,
            hhs_notification_required=hhs_required,
            media_notification_required=media_required,
            ucl_control_refs=ucl_control_refs,
            trace_id=trace_id,
            reported_at=_now(),
            reported_by=reported_by,
        )

        self._store.save_incident(incident)
        return incident

    def assess_harm(
        self,
        incident: BreachIncident,
        harm_level: BreachHarmClassification,
    ) -> BreachIncident:
        """
        Update a breach incident with a harm classification.

        Returns a new BreachIncident with harm_classification set.
        The original incident is not modified (immutable).

        Args:
            incident:   The BreachIncident to update.
            harm_level:  The BreachHarmClassification to assign.

        Returns:
            A new BreachIncident with the updated harm_classification.
        """
        updated = BreachIncident(
            incident_id=incident.incident_id,
            system_id=incident.system_id,
            breach_description=incident.breach_description,
            affected_individual_count=incident.affected_individual_count,
            discovery_date=incident.discovery_date,
            breach_date=incident.breach_date,
            harm_classification=harm_level,
            notification_due_date=incident.notification_due_date,
            hhs_notification_required=incident.hhs_notification_required,
            media_notification_required=incident.media_notification_required,
            ucl_control_refs=incident.ucl_control_refs,
            trace_id=incident.trace_id,
            reported_at=incident.reported_at,
            reported_by=incident.reported_by,
        )
        self._store.save_incident(updated)
        return updated

    def queue_notification(
        self,
        incident: BreachIncident,
        subject_id_hash: str,
        channel: str,
        *,
        ucl_control_refs: Optional[tuple[str, ...]] = None,
        now_fn=None,
    ) -> BreachNotificationRecord:
        """
        Enqueue a notification for an individual or batch.

        Args:
            incident:        The BreachIncident to notify for.
            subject_id_hash: Hashed subject identifier (no raw PHI).
            channel:         Notification delivery channel.
            ucl_control_refs: Optional tuple of UCL control IDs.
            now_fn:          Optional time source for deterministic testing.

        Returns:
            Stored BreachNotificationRecord.

        Raises:
            BreachNotificationError: If channel is invalid.
        """
        _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())

        if channel not in NOTIFICATION_CHANNELS:
            raise BreachNotificationError(
                incident.incident_id,
                f"invalid channel {channel!r}; valid: {sorted(NOTIFICATION_CHANNELS)}",
            )

        if ucl_control_refs is None:
            ucl_control_refs = ("UCL-014",)

        record = BreachNotificationRecord(
            notification_id=str(uuid.uuid4()),
            incident_id=incident.incident_id,
            subject_id_hash=subject_id_hash,
            notification_channel=channel,
            sent_at=_now(),
            status=NotificationStatus.PENDING,
            ucl_control_refs=ucl_control_refs,
        )

        self._store.save_notification_record(record)
        return record

    def generate_hhs_entry(
        self,
        incident: BreachIncident,
        covered_entity_name: str,
        notification_date: str,
        hhs_portal_entry: bool,
        description: str,
        *,
        ucl_control_refs: Optional[tuple[str, ...]] = None,
    ) -> HHSBreachEntry:
        """
        Generate an HHS breach portal entry for a breach incident.

        Only valid when incident.hhs_notification_required is True.

        Args:
            incident:             The BreachIncident to generate HHS entry for.
            covered_entity_name:  Name of the covered entity.
            notification_date:    ISO8601 UTC date when HHS was notified.
            hhs_portal_entry:     Whether entry was submitted via HHS breach portal.
            description:          Description of breach (not raw PHI).
            ucl_control_refs:     Optional tuple of UCL control IDs.

        Returns:
            Stored HHSBreachEntry.

        Raises:
            BreachNotificationError: If hhs_notification_required is False.
        """
        if not incident.hhs_notification_required:
            raise BreachNotificationError(
                incident.incident_id,
                "hhs_notification_required is False on this incident; "
                "HHS entry generation is not permitted",
            )

        if ucl_control_refs is None:
            ucl_control_refs = ("UCL-014",)

        entry = HHSBreachEntry(
            entry_id=str(uuid.uuid4()),
            incident_id=incident.incident_id,
            covered_entity_name=covered_entity_name,
            affected_individual_count=incident.affected_individual_count,
            breach_date=incident.breach_date,
            discovery_date=incident.discovery_date,
            notification_date=notification_date,
            hhs_portal_entry=hhs_portal_entry,
            description=description,
            ucl_control_refs=ucl_control_refs,
        )

        self._store.save_hhs_entry(entry)
        return entry

    def generate_accounting(
        self, incident_id: str
    ) -> List[BreachNotificationRecord]:
        """
        Generate a notification accounting record for a breach incident.

        Returns all BreachNotificationRecord entries for the incident.

        Args:
            incident_id: The incident to generate accounting for.

        Returns:
            List of BreachNotificationRecord for the incident.
        """
        return self._store.get_notification_records(incident_id)

    def evaluate_breach_notification_readiness(
        self,
        incident: BreachIncident,
        *,
        now: Optional[str] = None,
    ) -> BreachNotificationReadinessReport:
        """
        Evaluate breach notification readiness for an incident.

        Returns BreachNotificationReadinessReport with deadline, threshold,
        and harm classification assessment.

        Args:
            incident: The BreachIncident to evaluate.
            now:      Optional ISO8601 UTC date string for deterministic testing.

        Returns:
            BreachNotificationReadinessReport.
        """
        if now is None:
            now = datetime.now(timezone.utc).isoformat()

        # Retrieve notification records for this incident
        records = self._store.get_notification_records(incident.incident_id)
        # all_sent is True only if there ARE records and all are SENT
        has_records = len(records) > 0
        all_sent = has_records and all(r.status == NotificationStatus.SENT for r in records)

        # Compare dates for deadline check (both are YYYY-MM-DD strings)
        now_date = now[:10] if len(now) >= 10 else now
        notification_deadline_met = all_sent and incident.notification_due_date <= now_date

        # HHS threshold met: required and at least one HHS entry exists
        hhs_entries = self._store.get_hhs_entries(incident.incident_id)
        hhs_threshold_met = (
            incident.hhs_notification_required and len(hhs_entries) > 0
        )

        # Media threshold met: required and media notification was triggered
        # For media, we check if the incident has media_notification_required=True
        # and records exist (media notification is tracked via notification records)
        media_threshold_met = incident.media_notification_required and len(records) > 0

        # is_ready: all applicable obligations are met
        is_ready = (
            notification_deadline_met
            and (not incident.hhs_notification_required or hhs_threshold_met)
            and (not incident.media_notification_required or media_threshold_met)
        )

        summary_parts = [
            f"Breach notification {'ready' if is_ready else 'not ready'} for incident {incident.incident_id}.",
            f"Harm classification: {incident.harm_classification.value}.",
        ]
        if incident.hhs_notification_required:
            summary_parts.append(
                f"HHS notification {'met' if hhs_threshold_met else 'NOT met'} (>=500 threshold)."
            )
        if incident.media_notification_required:
            summary_parts.append(
                f"Media notification {'met' if media_threshold_met else 'NOT met'} (>=500 threshold)."
            )
        if notification_deadline_met:
            summary_parts.append("60-day deadline met.")
        else:
            summary_parts.append("60-day deadline NOT met or notifications pending.")

        summary = " ".join(summary_parts)

        return BreachNotificationReadinessReport(
            incident_id=incident.incident_id,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            notification_deadline_met=notification_deadline_met,
            hhs_threshold_met=hhs_threshold_met,
            media_threshold_met=media_threshold_met,
            harm_classification=incident.harm_classification,
            is_ready=is_ready,
            summary=summary,
        )


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------

__all__ = [
    # Constants
    "HHS_NOTIFICATION_THRESHOLD",
    "MEDIA_NOTIFICATION_THRESHOLD",
    "NOTIFICATION_DEADLINE_DAYS",
    "NOTIFICATION_CHANNELS",
    # Enums
    "BreachHarmClassification",
    "NotificationStatus",
    # Error types
    "BreachIncidentError",
    "BreachNotificationError",
    # Frozen dataclasses
    "BreachIncident",
    "BreachNotificationRecord",
    "HHSBreachEntry",
    "BreachNotificationReadinessReport",
    # Store
    "BreachNotificationStore",
    # Engine
    "BreachNotificationEngine",
]
