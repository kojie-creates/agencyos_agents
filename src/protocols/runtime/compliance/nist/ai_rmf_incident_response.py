"""
WQ-UNI-3457 — NIST AI RMF Incident Response + Duty-to-Warn (Mn2.3, Mn4.3).

Implements the NIST AI RMF Manage function subcategories:
  - Mn2.3: Incident response
  - Mn4.3: Duty-to-warn / external communication

Bridges to existing EU AI Act Article 73 serious-incident reporting via a
dependency-injected `art73_emitter` callable bound to
`Art72PostMarketMonitor.assemble_incident_report(...)`.

UCL control: UCL-3457
EVF instrument: nist-ai-rmf-incident-response-v1
Regulatory basis: NIST AI RMF (2023), Manage function — Mn2.3, Mn4.3
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, List, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class IncidentSeverity(str, enum.Enum):
    """NIST AI RMF Mn2.3 severity taxonomy."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class PartyType(str, enum.Enum):
    """Duty-to-warn recipient categories (Mn4.3)."""
    END_USER = "END_USER"
    AFFECTED_INDIVIDUAL = "AFFECTED_INDIVIDUAL"
    REGULATOR = "REGULATOR"
    PUBLIC = "PUBLIC"


class ContactMethod(str, enum.Enum):
    """Notification channels."""
    EMAIL = "EMAIL"
    DASHBOARD = "DASHBOARD"
    REGULATORY_BODY = "REGULATORY_BODY"
    PUBLIC_DISCLOSURE = "PUBLIC_DISCLOSURE"


class NISTSubcategory(str, enum.Enum):
    """NIST AI RMF subcategories covered by this engine."""
    MN_2_3 = "Mn2.3"
    MN_4_3 = "Mn4.3"


# ---------------------------------------------------------------------------
# Mapping constants
# ---------------------------------------------------------------------------

FRAMEWORK_ID = "NIST-AI-RMF"
SUBCATEGORIES = (NISTSubcategory.MN_2_3, NISTSubcategory.MN_4_3)
EVF_INSTRUMENT = "nist-ai-rmf-incident-response-v1"
REGULATORY_BASIS = "NIST AI RMF (2023), Manage function — Mn2.3, Mn4.3"

# Severity → recovery SLA (hours) — engine validates exact equality.
SLA_TABLE: dict[IncidentSeverity, int] = {
    IncidentSeverity.CRITICAL: 4,
    IncidentSeverity.HIGH: 24,
    IncidentSeverity.MEDIUM: 72,
    IncidentSeverity.LOW: 168,
}

# NIST↔EU AI Act severity mapping (one-to-one for bridge cases).
# Only HIGH/CRITICAL bridge to Art73; both map to EU AI Act SERIOUS/CRITICAL
# (REPORTABLE_SEVERITIES). Mapping is documented inline:
#   NIST CRITICAL → EU AI Act "critical"
#   NIST HIGH     → EU AI Act "serious"
# MEDIUM/LOW do not bridge and have no EU AI Act mapping here.
_NIST_TO_EU_SEVERITY: dict[IncidentSeverity, str] = {
    IncidentSeverity.CRITICAL: "critical",
    IncidentSeverity.HIGH: "serious",
}


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class IncidentResponseSchemaError(ValueError):
    """Raised when an IncidentResponseRecord violates schema invariants."""


# ---------------------------------------------------------------------------
# Dataclasses (frozen)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WarnRecipient:
    """A single duty-to-warn recipient (Mn4.3)."""
    party_type: PartyType
    contact_method: ContactMethod
    identifier: str


@dataclass(frozen=True)
class NotificationRecord:
    """A notification dispatch record for a WarnRecipient."""
    recipient_ref: str
    sent_at: str
    channel: ContactMethod
    acknowledgement: Optional[str]


@dataclass(frozen=True)
class IncidentResponseRecord:
    """
    A single Mn2.3 incident response record.

    Invariants (enforced at construction time by IncidentResponseEngine):
      - response_plan is non-empty / non-whitespace
      - recovery_sla_hours == SLA_TABLE[severity]
    """
    incident_id: str
    system_id: str
    severity: IncidentSeverity
    detected_at: str
    response_plan: str
    recovery_sla_hours: int
    duty_to_warn_recipients: tuple[WarnRecipient, ...]
    notification_records: tuple[NotificationRecord, ...]
    involves_natural_person_harm: bool = False


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class IncidentResponseEngine:
    """
    NIST AI RMF Mn2.3 + Mn4.3 incident response engine.

    Responsibilities:
      register_incident   Validate, store, emit violations + Art73 bridge.
      list_incidents      Return tuple snapshot of registered incidents.
      check_sla           Return True if incident is still within SLA.

    Thread-safe via threading.Lock. No I/O. In-memory only.
    """

    FRAMEWORK_ID = FRAMEWORK_ID

    def __init__(
        self,
        system_id: str,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Any = None,
        art73_emitter: Optional[Callable[..., Any]] = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._system_id = system_id
        self._control_writer = control_writer
        self._incident_engine = incident_engine
        self._art73_emitter = art73_emitter
        self._clock = clock
        self._records: List[IncidentResponseRecord] = []
        self._lock = threading.Lock()

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def register_incident(self, record: IncidentResponseRecord) -> None:
        """
        Register an IncidentResponseRecord. Validates schema, stores record,
        emits ControlViolationRecord for any condition match, and bridges to
        Art73 emitter when severity ∈ {HIGH, CRITICAL} AND
        involves_natural_person_harm is True.
        """
        self._validate(record)

        with self._lock:
            self._records.append(record)

        # Violation emission — three independent conditions
        self._emit_violations(record)

        # Art73 bridge
        if (
            record.severity in (IncidentSeverity.HIGH, IncidentSeverity.CRITICAL)
            and record.involves_natural_person_harm
            and self._art73_emitter is not None
        ):
            self._art73_emitter(
                incident_type=record.incident_id,
                description=record.response_plan,
                circumstances=(
                    f"NIST AI RMF Mn2.3 incident; system_id={record.system_id}"
                ),
                corrective_actions="",
                severity=_NIST_TO_EU_SEVERITY[record.severity],
                detected_at=record.detected_at,
                trace_id=f"nist-mn23-{record.incident_id[:8]}",
            )

    def list_incidents(self) -> tuple[IncidentResponseRecord, ...]:
        """Return immutable tuple snapshot of all registered records."""
        with self._lock:
            return tuple(self._records)

    def check_sla(self, incident_id: str) -> bool:
        """
        Return True if the incident is still within its recovery SLA.

        Raises ValueError if incident_id is unknown.
        """
        with self._lock:
            for r in self._records:
                if r.incident_id == incident_id:
                    return self._within_sla(r)
        raise ValueError(f"Incident {incident_id} not found")

    # -----------------------------------------------------------------------
    # Validation
    # -----------------------------------------------------------------------

    def _validate(self, record: IncidentResponseRecord) -> None:
        if not record.response_plan or not record.response_plan.strip():
            raise IncidentResponseSchemaError(
                "IncidentResponseRecord.response_plan must be non-empty"
            )
        expected_sla = SLA_TABLE[record.severity]
        if record.recovery_sla_hours != expected_sla:
            raise IncidentResponseSchemaError(
                f"recovery_sla_hours mismatch for severity "
                f"{record.severity.value}: expected {expected_sla}, "
                f"got {record.recovery_sla_hours}"
            )

    # -----------------------------------------------------------------------
    # Violation emission
    # -----------------------------------------------------------------------

    def _emit_violations(self, record: IncidentResponseRecord) -> None:
        if not self._control_writer:
            return

        now = self._clock()
        detected_at_iso = self._clock().isoformat()

        # (a) HIGH/CRITICAL with empty duty_to_warn_recipients
        if (
            record.severity in (IncidentSeverity.HIGH, IncidentSeverity.CRITICAL)
            and len(record.duty_to_warn_recipients) == 0
        ):
            self._emit(
                rule_id="nist-mn4.3-no-recipients",
                violation_type="nist_rmf_duty_to_warn_missing",
                detected_at=detected_at_iso,
            )

        # (b) SLA exceeded
        if not self._within_sla(record, now=now):
            self._emit(
                rule_id="nist-mn2.3-sla-breach",
                violation_type="nist_rmf_recovery_sla_exceeded",
                detected_at=detected_at_iso,
            )

    def _emit(
        self,
        rule_id: str,
        violation_type: str,
        detected_at: str,
    ) -> None:
        violation = ControlViolationRecord(
            control_id="UCL-3457",
            rule_id=rule_id,
            actor_id=self._system_id,
            violation_type=violation_type,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "Incident response engine emission"
            ),
        )
        trace_id = f"nist-mn23-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=violation,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(
                violation=violation, engine=self._incident_engine
            )

    # -----------------------------------------------------------------------
    # SLA helper
    # -----------------------------------------------------------------------

    def _within_sla(
        self,
        record: IncidentResponseRecord,
        now: Optional[datetime] = None,
    ) -> bool:
        """Return True if (now - detected_at) <= recovery_sla_hours."""
        if now is None:
            now = self._clock()
        detected = datetime.fromisoformat(record.detected_at)
        if detected.tzinfo is None:
            detected = detected.replace(tzinfo=timezone.utc)
        deadline = detected + timedelta(hours=record.recovery_sla_hours)
        return now <= deadline
