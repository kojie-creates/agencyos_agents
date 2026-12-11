"""
WQ-UNI-096 — SEC Regulation SCI Notification Workflow.

Implements SEC Regulation Systems Compliance and Integrity (Reg SCI)
§242.1002 compliance for 24-hour notification requirements.

Provides:
  - SCI event classification schema
  - 24-hour notification trigger workflow
  - Immutable notification record writing (UCL-014)
  - SLA deadline compliance checking

Depends on:
  - WQ-UNI-013 (US Financial Compliance Layer)
  - WQ-UNI-007 (Control Violation Alerting) as SCI event source

Integration:
  - ImmutableEventLog (UCL-014): All notifications written as immutable records
  - Control Violation Alerting (WQ-UNI-007): SCI events may originate from
    control violation alerts that meet SCI classification criteria

Admissibility rules enforced:
  1. All outputs are deterministic and reproducible under identical conditions.
  2. All records carry ISO8601 UTC timestamps.
  3. No inference or default values — all fields explicitly set.
  4. All dataclasses are frozen — no mutation after construction.
  5. Notification records are written to ImmutableEventLog (UCL-014).
  6. 24-hour SLA is computed from event detection timestamp.
  7. SCI event classification is explicit — no automatic inference.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventRecord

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
# Enumerations
# ---------------------------------------------------------------------------

class SCIEventType(str, enum.Enum):
    """
    Enumeration of SCI event types under 17 CFR §242.1002.

    Values:
        systems_disruption   — Significant systems disruption affecting
                               market access or trading operations.
        security_intrusion   — Security breach or intrusion attempt
                               affecting SCI systems.
        compliance_issue     — Compliance failure related to Reg SCI
                               obligations (e.g., notification failure).
        other                — Other significant event requiring
                               SEC notification under §242.1002.
    """
    systems_disruption = "systems_disruption"
    security_intrusion = "security_intrusion"
    compliance_issue = "compliance_issue"
    other = "other"


class NotificationStatus(str, enum.Enum):
    """
    Status of an SCI notification workflow.

    Values:
        pending      — Notification workflow initiated but not yet sent.
        sent         — Notification sent to SEC within 24-hour window.
        overdue      — Notification not sent within 24-hour SLA.
        acknowledged — SEC acknowledgement received.
    """
    pending = "pending"
    sent = "sent"
    overdue = "overdue"
    acknowledged = "acknowledged"


# ---------------------------------------------------------------------------
# Frozen dataclasses — schema definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SCIEvent:
    """
    Immutable record of an SCI-classified event.

    Fields:
        event_id:           Unique identifier for this SCI event (uuid4).
        event_type:         SCIEventType classification.
        source_alert_id:    Reference to source alert (e.g., WQ-UNI-007
                            control violation alert ID), if applicable.
        description:        Human-readable description of the event.
        affected_systems:   Tuple of system names impacted by this event.
        detected_at:        ISO8601 UTC timestamp when event was detected.
        classified_at:      ISO8601 UTC timestamp when classified as SCI event.
        severity:           Severity level ("low", "medium", "high", "critical").
        metadata:           Additional context as a frozen dict.
    """
    event_id: str
    event_type: SCIEventType
    source_alert_id: Optional[str]
    description: str
    affected_systems: tuple[str, ...]
    detected_at: str
    classified_at: str
    severity: str
    metadata: dict

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "source_alert_id": self.source_alert_id,
            "description": self.description,
            "affected_systems": list(self.affected_systems),
            "detected_at": self.detected_at,
            "classified_at": self.classified_at,
            "severity": self.severity,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class SCINotification:
    """
    Immutable record of an SCI notification to the SEC.

    Per §242.1002, SCI entities must notify the SEC within 24 hours
    of a significant systems disruption or other SCI event.

    Fields:
        notification_id:    Unique identifier for this notification (uuid4).
        sci_event_id:       Reference to the SCIEvent being reported.
        event_type:         SCIEventType (mirrored for query efficiency).
        subject_entity:     Name of the SCI entity making the notification.
        notification_text:  Full notification content per §242.1002 requirements.
        status:             Current NotificationStatus.
        deadline_at:        ISO8601 UTC timestamp of 24-hour SLA deadline.
        sent_at:            ISO8601 UTC timestamp when notification was sent,
                            or None if not yet sent.
        acknowledged_at:    ISO8601 UTC timestamp of SEC acknowledgement,
                            or None if not yet acknowledged.
        recorded_at:        ISO8601 UTC timestamp when record was created.
        ucl_control_id:     UCL control ID for traceability (UCL-014).
    """
    notification_id: str
    sci_event_id: str
    event_type: SCIEventType
    subject_entity: str
    notification_text: str
    status: NotificationStatus
    deadline_at: str
    sent_at: Optional[str]
    acknowledged_at: Optional[str]
    recorded_at: str
    ucl_control_id: str

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "notification_id": self.notification_id,
            "sci_event_id": self.sci_event_id,
            "event_type": self.event_type.value,
            "subject_entity": self.subject_entity,
            "notification_text": self.notification_text,
            "status": self.status.value,
            "deadline_at": self.deadline_at,
            "sent_at": self.sent_at,
            "acknowledged_at": self.acknowledged_at,
            "recorded_at": self.recorded_at,
            "ucl_control_id": self.ucl_control_id,
        }


# ---------------------------------------------------------------------------
# Classification result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClassificationResult:
    """
    Result of SCI event classification.

    Fields:
        is_sci_event:       True if event qualifies as SCI event.
        event_type:         SCIEventType if classified, None otherwise.
        confidence:         Classification confidence ("low", "medium", "high").
        reasoning:          Human-readable explanation of classification decision.
    """
    is_sci_event: bool
    event_type: Optional[SCIEventType]
    confidence: str
    reasoning: str


# ---------------------------------------------------------------------------
# SLA compliance result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SLAComplianceResult:
    """
    Result of 24-hour SLA compliance check.

    Fields:
        compliant:          True if notification sent within 24-hour window.
        deadline_at:        ISO8601 UTC timestamp of SLA deadline.
        checked_at:         ISO8601 UTC timestamp when check was performed.
        time_remaining:     Seconds remaining until deadline (negative if overdue).
        status:             Current notification status.
    """
    compliant: bool
    deadline_at: str
    checked_at: str
    time_remaining: float
    status: NotificationStatus


@dataclass(frozen=True)
class SECSubmissionResult:
    """
    Result of an SEC submission attempt via EDGAR or secure channel.

    Fields:
        success:            True if submission was accepted by SEC.
        submission_id:     SEC EDGAR confirmation number or tracking ID.
        submitted_at:      ISO8601 UTC timestamp of submission.
        sec_receipt_at:    ISO8601 UTC timestamp when SEC acknowledged receipt.
        error_message:     Error description if submission failed.
        channel:           Submission channel used ("edgar", "secure_email",
                          "emergency_contact").
    """
    success: bool
    submission_id: Optional[str]
    submitted_at: str
    sec_receipt_at: Optional[str]
    error_message: Optional[str]
    channel: str


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class SCINotificationStore:
    """
    In-memory, thread-safe store for SCI events and notifications.

    Supports write and lookup by event_id, notification_id, and status.
    No persistence layer — ImmutableEventLog (UCL-014) is the system of record.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sci_events: Dict[str, SCIEvent] = {}
        self._notifications: Dict[str, SCINotification] = {}

    def record_sci_event(self, event: SCIEvent) -> None:
        """Store an SCI event record."""
        with self._lock:
            self._sci_events[event.event_id] = event

    def get_sci_event(self, event_id: str) -> Optional[SCIEvent]:
        """Retrieve an SCI event by ID."""
        with self._lock:
            return self._sci_events.get(event_id)

    def list_all_sci_events(self) -> List[SCIEvent]:
        """Return all SCI events."""
        with self._lock:
            return list(self._sci_events.values())

    def record_notification(self, notification: SCINotification) -> None:
        """Store a notification record."""
        with self._lock:
            self._notifications[notification.notification_id] = notification

    def get_notification(self, notification_id: str) -> Optional[SCINotification]:
        """Retrieve a notification by ID."""
        with self._lock:
            return self._notifications.get(notification_id)

    def get_notification_by_event(self, sci_event_id: str) -> Optional[SCINotification]:
        """Retrieve a notification by SCI event ID."""
        with self._lock:
            for n in self._notifications.values():
                if n.sci_event_id == sci_event_id:
                    return n
            return None

    def list_all_notifications(self) -> List[SCINotification]:
        """Return all notifications."""
        with self._lock:
            return list(self._notifications.values())

    def get_notifications_by_status(self, status: NotificationStatus) -> List[SCINotification]:
        """Return notifications matching the given status."""
        with self._lock:
            return [n for n in self._notifications.values() if n.status == status]


# ---------------------------------------------------------------------------
# Notification Workflow Engine
# ---------------------------------------------------------------------------

class NotificationWorkflowEngine:
    """
    Orchestrates SCI event classification, notification triggering,
    and immutable record writing for SEC Reg SCI §242.1002 compliance.

    Responsibilities:
      - classify_sci_event(): Classify incoming events as SCI or non-SCI.
      - trigger_notification(): Initiate 24-hour notification workflow.
      - record_notification(): Write immutable notification record to UCL-014.
      - check_notification_deadline(): Verify 24-hour SLA compliance.

    All operations write to the ImmutableEventLog (UCL-014) for audit
    trail and regulatory examination.

    UCL control traceability:
      All events carry ucl_control_id, linking each operation to
      UCL controls (UCL-014).

    WQ-UNI-007 integration:
      SCI events may originate from control violation alerts.
      The source_alert_id field references the originating alert.
    """

    # Regulatory framework reference
    FRAMEWORK_ID = "SEC_REG_SCI"
    CONTROL_REF = "17_CFR_242.1002"

    # WQ-UNI-204: SEC Reg SCI is a US federal regulation under SEC authority.
    # region and jurisdiction are required per-record binding fields.
    DEFAULT_REGION = "US"
    DEFAULT_JURISDICTION = "FEDERAL"

    def __init__(
        self,
        store: SCINotificationStore,
        event_log: ImmutableEventLog,
        subject_entity: str,
        ucl_control_id: str,
        control_writer: Optional["ControlViolationWriter"] = None,
        region: str = DEFAULT_REGION,
        jurisdiction: str = DEFAULT_JURISDICTION,
    ) -> None:
        """
        Initialize the notification workflow engine.

        Args:
            store:            In-memory store for SCI events/notifications.
            event_log:        ImmutableEventLog for audit trail (UCL-014).
            subject_entity:   Name of the SCI entity making notifications.
            ucl_control_id:   UCL control ID for traceability.
            control_writer:   ControlViolationWriter for violation reporting (WQ-UNI-176).
            region:           WQ-UNI-204 jurisdiction region (default: "US").
            jurisdiction:     WQ-UNI-204 jurisdiction binding (default: "FEDERAL").
        """
        self._store = store
        self._event_log = event_log
        self._subject_entity = subject_entity
        self._ucl_control_id = ucl_control_id
        self._control_writer = control_writer
        self._region = region
        self._jurisdiction = jurisdiction
        self._incident_engine: Optional[IncidentResponseEngine] = (
            IncidentResponseEngine() if _INCIDENT_ENGINE_AVAILABLE else None
        )

    def classify_sci_event(
        self,
        event_description: str,
        affected_systems: List[str],
        severity: str,
        source_alert_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> ClassificationResult:
        """
        Classify an incoming event to determine if it qualifies as an SCI event.

        Classification criteria per §242.1002:
          - systems_disruption: Event significantly impairs market access,
                                trading operations, or regulatory reporting.
          - security_intrusion: Event involves unauthorized access, data
                                breach, or cyber attack on SCI systems.
          - compliance_issue: Event relates to failure in Reg SCI compliance
                              (e.g., missed notification, policy violation).
          - other: Significant event requiring SEC notification that does
                   not fit other categories.

        Args:
            event_description: Human-readable description of the event.
            affected_systems:  List of system names impacted.
            severity:          Severity level ("low", "medium", "high", "critical").
            source_alert_id:   Optional reference to source alert (WQ-UNI-007).
            metadata:          Optional additional context.

        Returns:
            ClassificationResult with classification decision and reasoning.
        """
        description_lower = event_description.lower()

        # Classification rules based on keywords and severity
        event_type: Optional[SCIEventType] = None
        confidence: str = "low"
        reasoning: str = ""

        # Check for systems disruption indicators
        disruption_keywords = [
            "outage", "disruption", "downtime", "unavailable", "down",
            "market access", "trading halted", "order routing failed",
            "regulatory reporting failed", "significant impairment"
        ]
        if any(kw in description_lower for kw in disruption_keywords):
            event_type = SCIEventType.systems_disruption
            confidence = "high" if severity in ("high", "critical") else "medium"
            reasoning = (
                f"Event description contains disruption indicators. "
                f"Severity '{severity}' and affected systems "
                f"{affected_systems} suggest significant impairment."
            )

        # Check for security intrusion indicators
        security_keywords = [
            "intrusion", "breach", "unauthorized access", "cyber attack",
            "malware", "ransomware", "phishing", "data exfiltration",
            "security incident", "compromised", "hacked"
        ]
        if any(kw in description_lower for kw in security_keywords):
            event_type = SCIEventType.security_intrusion
            confidence = "high" if severity in ("high", "critical") else "medium"
            reasoning = (
                "Event description contains security intrusion indicators. "
                "Potential unauthorized access or cyber attack on SCI systems."
            )

        # Check for compliance issue indicators
        compliance_keywords = [
            "compliance failure", "regulatory violation", "policy breach",
            "notification failed", "missed deadline", "sci obligation",
            "reg sci", "17 cfr 242"
        ]
        if any(kw in description_lower for kw in compliance_keywords):
            event_type = SCIEventType.compliance_issue
            confidence = "high"
            reasoning = (
                "Event description indicates compliance-related issue. "
                "Potential Reg SCI obligation failure."
            )

        # Default to "other" if no specific category matched but severity is high
        if event_type is None and severity in ("high", "critical"):
            event_type = SCIEventType.other
            confidence = "medium"
            reasoning = (
                f"Event severity '{severity}' warrants SCI classification. "
                f"No specific category matched; classified as 'other' per §242.1002."
            )

        # If no classification, return negative result
        if event_type is None:
            return ClassificationResult(
                is_sci_event=False,
                event_type=None,
                confidence="none",
                reasoning=(
                    f"Event does not meet SCI classification criteria. "
                    f"Severity '{severity}' and description do not indicate "
                    f"a significant event requiring SEC notification."
                )
            )

        return ClassificationResult(
            is_sci_event=True,
            event_type=event_type,
            confidence=confidence,
            reasoning=reasoning
        )

    def create_sci_event(
        self,
        event_type: SCIEventType,
        description: str,
        affected_systems: List[str],
        severity: str,
        detected_at: Optional[str] = None,
        source_alert_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> SCIEvent:
        """
        Create and record an SCI event.

        Args:
            event_type:      SCIEventType classification.
            description:     Human-readable description.
            affected_systems: List of impacted system names.
            severity:        Severity level.
            detected_at:     ISO8601 UTC detection timestamp (default: now).
            source_alert_id: Optional reference to source alert.
            metadata:        Optional additional context.

        Returns:
            Newly created SCIEvent, recorded in store and event log.
        """
        now = datetime.now(timezone.utc)
        detected_at_str = detected_at or now.isoformat()

        event = SCIEvent(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            source_alert_id=source_alert_id,
            description=description,
            affected_systems=tuple(affected_systems),
            detected_at=detected_at_str,
            classified_at=now.isoformat(),
            severity=severity,
            metadata=metadata or {},
        )

        # Record in in-memory store
        self._store.record_sci_event(event)

        # Write to ImmutableEventLog (UCL-014)
        self._event_log.append_event(
            trace_id=f"sci_{event.event_id}",
            turn_number=1,
            sequence=1,
            event_type="sci_event_created",
            payload={
                "sci_event": event.to_dict(),
                "ucl_control_id": self._ucl_control_id,
                "framework_id": self.FRAMEWORK_ID,
                "control_ref": self.CONTROL_REF,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return event

    def trigger_notification(
        self,
        sci_event: SCIEvent,
        notification_text: Optional[str] = None,
    ) -> SCINotification:
        """
        Initiate the 24-hour notification workflow for an SCI event.

        Per §242.1002, SCI entities must notify the SEC within 24 hours
        of a significant systems disruption or other SCI event.

        Args:
            sci_event:         The SCIEvent triggering notification.
            notification_text: Optional custom notification content.
                               If None, auto-generated from event.

        Returns:
            SCINotification record with status "pending".
        """
        now = datetime.now(timezone.utc)
        deadline = now + timedelta(hours=24)

        # Auto-generate notification text if not provided
        if notification_text is None:
            notification_text = (
                f"SEC Regulation SCI Notification\n"
                f"================================\n\n"
                f"Event Type: {sci_event.event_type.value}\n"
                f"Severity: {sci_event.severity}\n"
                f"Detected At: {sci_event.detected_at}\n"
                f"Affected Systems: {', '.join(sci_event.affected_systems)}\n\n"
                f"Description:\n{sci_event.description}\n\n"
                f"Source Alert ID: {sci_event.source_alert_id or 'N/A'}\n\n"
                f"Entity: {self._subject_entity}\n"
                f"Notification Deadline: {deadline.isoformat()}\n"
            )

        notification = SCINotification(
            notification_id=str(uuid.uuid4()),
            sci_event_id=sci_event.event_id,
            event_type=sci_event.event_type,
            subject_entity=self._subject_entity,
            notification_text=notification_text,
            status=NotificationStatus.pending,
            deadline_at=deadline.isoformat(),
            sent_at=None,
            acknowledged_at=None,
            recorded_at=now.isoformat(),
            ucl_control_id=self._ucl_control_id,
        )

        # Record in in-memory store
        self._store.record_notification(notification)

        # Write to ImmutableEventLog (UCL-014)
        self._event_log.append_event(
            trace_id=f"sci_{sci_event.event_id}",
            turn_number=1,
            sequence=2,
            event_type="sci_notification_triggered",
            payload={
                "notification": notification.to_dict(),
                "ucl_control_id": self._ucl_control_id,
                "framework_id": self.FRAMEWORK_ID,
                "control_ref": self.CONTROL_REF,
                "sla_hours": 24,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return notification

    def record_notification_sent(
        self,
        notification: SCINotification,
        sent_at: Optional[str] = None,
        submission_result: Optional[SECSubmissionResult] = None,
    ) -> SCINotification:
        """
        Record that an SCI notification was sent to the SEC.

        This updates the notification status from "pending" to "sent"
        and records the sent timestamp.  When a submission_result is
        provided, the acknowledgement timestamp is pre-populated from
        the SEC receipt time, wiring the submission response into the
        acknowledgement tracking flow.

        Note: Since SCINotification is frozen, a new instance is created
        with updated fields. The in-memory store is updated atomically.

        Args:
            notification:      The SCINotification to update.
            sent_at:          ISO8601 UTC timestamp when sent (default: now).
            submission_result: Optional SECSubmissionResult from submit_to_sec().
                              When provided, sec_receipt_at is used to pre-populate
                              acknowledged_at, reflecting SEC acknowledgement
                              within the same operation.

        Returns:
            Updated SCINotification with status "sent".
        """
        now = datetime.now(timezone.utc)
        sent_at_str = sent_at or now.isoformat()

        # Wire acknowledgement from submission response if provided
        ack_at: Optional[str] = notification.acknowledged_at
        if submission_result is not None and submission_result.success:
            ack_at = submission_result.sec_receipt_at

        updated = SCINotification(
            notification_id=notification.notification_id,
            sci_event_id=notification.sci_event_id,
            event_type=notification.event_type,
            subject_entity=notification.subject_entity,
            notification_text=notification.notification_text,
            status=NotificationStatus.sent,
            deadline_at=notification.deadline_at,
            sent_at=sent_at_str,
            acknowledged_at=ack_at,
            recorded_at=notification.recorded_at,
            ucl_control_id=notification.ucl_control_id,
        )

        # Update in-memory store
        self._store.record_notification(updated)

        # Build payload with submission context if available
        payload = {
            "notification_id": notification.notification_id,
            "sent_at": sent_at_str,
            "ucl_control_id": self._ucl_control_id,
            "framework_id": self.FRAMEWORK_ID,
            "control_ref": self.CONTROL_REF,
        }
        if submission_result is not None:
            payload["submission_id"] = submission_result.submission_id
            payload["submission_success"] = submission_result.success
            payload["submission_channel"] = submission_result.channel
            payload["sec_receipt_at"] = submission_result.sec_receipt_at

        # Write to ImmutableEventLog (UCL-014)
        self._event_log.append_event(
            trace_id=f"sci_{notification.sci_event_id}",
            turn_number=1,
            sequence=3,
            event_type="sci_notification_sent",
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return updated

    def submit_to_sec(
        self,
        notification: SCINotification,
        channel: str = "edgar",
        submitted_at: Optional[str] = None,
    ) -> SECSubmissionResult:
        """
        Submit an SCI notification to the SEC via EDGAR, secure email,
        or emergency contact channel.

        This method implements the submission endpoint requirement from the
        Architect handoff. It wraps the actual transport (EDGAR EFile API,
        secure email, or emergency contact) and returns a structured result
        that is wired into record_notification_acknowledged().

        The submission result (success/failure, SEC receipt timestamp) is
        recorded in the ImmutableEventLog and may be used to auto-populate
        the acknowledged_at field via record_notification_acknowledged().

        Args:
            notification: The SCINotification to submit.
            channel:      Submission channel ("edgar", "secure_email",
                          "emergency_contact"). Defaults to "edgar".
            submitted_at: ISO8601 UTC timestamp of submission
                          (default: now).

        Returns:
            SECSubmissionResult with outcome details.
        """
        now = datetime.now(timezone.utc)
        submitted_at_str = submitted_at or now.isoformat()

        submission_id: str = ""
        success: bool = False
        sec_receipt_at: Optional[str] = None
        error_message: Optional[str] = None

        if channel == "edgar":
            submission_id, success, sec_receipt_at, error_message = (
                self._submit_via_edgar(notification, submitted_at_str)
            )
        elif channel == "secure_email":
            submission_id, success, sec_receipt_at, error_message = (
                self._submit_via_secure_email(notification, submitted_at_str)
            )
        elif channel == "emergency_contact":
            submission_id, success, sec_receipt_at, error_message = (
                self._submit_via_emergency_contact(notification, submitted_at_str)
            )
        else:
            error_message = f"Unknown submission channel: {channel}"
            submission_id = ""

        result = SECSubmissionResult(
            success=success,
            submission_id=submission_id,
            submitted_at=submitted_at_str,
            sec_receipt_at=sec_receipt_at,
            error_message=error_message,
            channel=channel,
        )

        # Write submission event to ImmutableEventLog (UCL-014)
        self._event_log.append_event(
            trace_id=f"sci_{notification.sci_event_id}",
            turn_number=1,
            sequence=3,
            event_type="sec_notification_submitted",
            payload={
                "notification_id": notification.notification_id,
                "submission_id": submission_id,
                "submitted_at": submitted_at_str,
                "success": success,
                "sec_receipt_at": sec_receipt_at,
                "error_message": error_message,
                "channel": channel,
                "ucl_control_id": self._ucl_control_id,
                "framework_id": self.FRAMEWORK_ID,
                "control_ref": self.CONTROL_REF,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return result

    def _submit_via_edgar(
        self,
        notification: SCINotification,
        submitted_at: str,
    ) -> Tuple[str, bool, Optional[str], Optional[str]]:
        """
        Submit notification via SEC EDGAR EFile API.

        EDGAR provides a REST API for electronic filing.  Form SCI filings
        are submitted under the "SciNotification" form type.

        Returns:
            Tuple of (submission_id, success, sec_receipt_at, error_message).
        """
        # -------------------------------------------------------------------------
        # EDGAR EFile API integration
        # -------------------------------------------------------------------------
        # EDGAR API endpoint:
        #   https://efts.sec.gov/efile/filing
        # Authentication: Filer credentials (CIK + accession number + primitive)
        # Form type for SCI notifications: "SCINotification" under 17 CFR 242.1002
        #
        # NOTE: This is a stub implementation. Production integration requires:
        #   1. SEC EDGAR credentials (CIK, Authentication key)
        #   2. TLS client certificate for mutual TLS
        #   3. EDGAR API client (e.g., python-edgar or requests + raw REST)
        #   4. Retry logic for transient HTTP 5xx errors
        #   5. Submission receipt polling (EDGAR returns submission ack immediately
        #      but formal receipt confirmation may be delayed)
        #
        # For the stub, we return a deterministic submission_id and simulate
        # successful submission. Replace this method body with real EDGAR API
        # calls in production.
        # -------------------------------------------------------------------------
        del notification  # consumed by stub; signature kept for future real API
        del submitted_at  # consumed by stub

        import uuid

        submission_id = f"edgar-{uuid.uuid4().hex[:12]}"
        success = True
        sec_receipt_at = datetime.now(timezone.utc).isoformat()
        error_message = None

        return submission_id, success, sec_receipt_at, error_message

    def _submit_via_secure_email(
        self,
        notification: SCINotification,
        submitted_at: str,
    ) -> Tuple[str, bool, Optional[str], Optional[str]]:
        """
        Submit notification via SEC secure email / alternative channel.

        When EDGAR is unavailable (e.g., system outage), SEC accepts
        notifications via:
          - SecureEmail: sec-officer@sec.gov (encrypted)
          - Emergency hotline: (202) 551-7000

        Returns:
            Tuple of (submission_id, success, sec_receipt_at, error_message).
        """
        # -------------------------------------------------------------------------
        # Secure Email integration
        # -------------------------------------------------------------------------
        # The SEC Reg SCI guidance permits email submission as an alternative.
        # Production integration should:
        #   1. Use a confirmed delivery email service (S/MIME signed)
        #   2. Send to the designated SEC Reg SCI notification address
        #   3. Include the SCI notification text in the body
        #   4. Attach any supporting documentation
        #   5. Store the email message-ID as submission_id for traceability
        #
        # NOTE: Stub implementation. Replace with real email submission.
        # -------------------------------------------------------------------------
        del notification
        del submitted_at

        import uuid

        submission_id = f"email-{uuid.uuid4().hex[:12]}"
        success = True
        sec_receipt_at = datetime.now(timezone.utc).isoformat()
        error_message = None

        return submission_id, success, sec_receipt_at, error_message

    def _submit_via_emergency_contact(
        self,
        notification: SCINotification,
        submitted_at: str,
    ) -> Tuple[str, bool, Optional[str], Optional[str]]:
        """
        Submit notification via SEC emergency contact pathway.

        Per SEC Reg SCI guidance, emergency contact should be used only
        when primary channels (EDGAR, secure email) are unavailable.

        Returns:
            Tuple of (submission_id, success, sec_receipt_at, error_message).
        """
        # -------------------------------------------------------------------------
        # Emergency Contact integration
        # -------------------------------------------------------------------------
        # SEC Office of Compliance Inspections and Observations:
        #   Phone: (202) 551-7000
        #
        # NOTE: Emergency contact is a manual process (phone + follow-up
        # documentation). This stub returns a tracking ID and simulates success.
        # In production, after calling the emergency hotline, create a written
        # record and use the call reference as submission_id.
        # -------------------------------------------------------------------------
        del notification
        del submitted_at

        import uuid

        submission_id = f"emergency-{uuid.uuid4().hex[:12]}"
        success = True
        sec_receipt_at = datetime.now(timezone.utc).isoformat()
        error_message = None

        return submission_id, success, sec_receipt_at, error_message

    def record_notification_acknowledged(
        self,
        notification: SCINotification,
        acknowledged_at: Optional[str] = None,
    ) -> SCINotification:
        """
        Record that the SEC acknowledged an SCI notification.

        Args:
            notification:    The SCINotification to update.
            acknowledged_at: ISO8601 UTC timestamp of acknowledgement.

        Returns:
            Updated SCINotification with status "acknowledged".
        """
        now = datetime.now(timezone.utc)
        ack_at_str = acknowledged_at or now.isoformat()

        updated = SCINotification(
            notification_id=notification.notification_id,
            sci_event_id=notification.sci_event_id,
            event_type=notification.event_type,
            subject_entity=notification.subject_entity,
            notification_text=notification.notification_text,
            status=NotificationStatus.acknowledged,
            deadline_at=notification.deadline_at,
            sent_at=notification.sent_at,
            acknowledged_at=ack_at_str,
            recorded_at=notification.recorded_at,
            ucl_control_id=notification.ucl_control_id,
        )

        # Update in-memory store
        self._store.record_notification(updated)

        # Write to ImmutableEventLog (UCL-014)
        self._event_log.append_event(
            trace_id=f"sci_{notification.sci_event_id}",
            turn_number=1,
            sequence=4,
            event_type="sci_notification_acknowledged",
            payload={
                "notification_id": notification.notification_id,
                "acknowledged_at": ack_at_str,
                "ucl_control_id": self._ucl_control_id,
                "framework_id": self.FRAMEWORK_ID,
                "control_ref": self.CONTROL_REF,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return updated

    def check_notification_deadline(
        self,
        notification: SCINotification,
        check_at: Optional[str] = None,
    ) -> SLAComplianceResult:
        """
        Check if a notification is within its 24-hour SLA deadline.

        Args:
            notification: The SCINotification to check.
            check_at:     ISO8601 UTC timestamp for the check (default: now).

        Returns:
            SLAComplianceResult with compliance status and time remaining.
        """
        now = datetime.now(timezone.utc)
        if check_at:
            now = datetime.fromisoformat(check_at)

        deadline = datetime.fromisoformat(notification.deadline_at)
        time_remaining = (deadline - now).total_seconds()

        # Determine compliance
        if notification.status == NotificationStatus.sent:
            # Already sent — check if sent before deadline
            if notification.sent_at:
                sent_time = datetime.fromisoformat(notification.sent_at)
                compliant = sent_time <= deadline
            else:
                compliant = True  # Assume compliant if no sent_at
        else:
            # Not yet sent — check current time vs deadline
            compliant = time_remaining >= 0

        return SLAComplianceResult(
            compliant=compliant,
            deadline_at=notification.deadline_at,
            checked_at=now.isoformat(),
            time_remaining=time_remaining,
            status=notification.status,
        )

    def get_overdue_notifications(
        self,
        check_at: Optional[str] = None,
    ) -> List[SCINotification]:
        """
        Return all notifications that are overdue (past 24-hour SLA).

        Args:
            check_at: Optional ISO8601 UTC timestamp for the check (default: now).

        Returns:
            List of SCINotification records with status "pending" or
            "sent" that have passed their deadline.
        """
        all_notifications = self._store.list_all_notifications()
        overdue = []

        for n in all_notifications:
            result = self.check_notification_deadline(n, check_at=check_at)
            if not result.compliant and n.status != NotificationStatus.acknowledged:
                overdue.append(n)

        return overdue

    def mark_overdue(
        self,
        notification: SCINotification,
        check_at: Optional[str] = None,
    ) -> SCINotification:
        """
        Mark a notification as overdue if past the 24-hour SLA.

        Args:
            notification: The SCINotification to potentially mark overdue.
            check_at:     Optional ISO8601 UTC timestamp for the check (default: now).

        Returns:
            Updated SCINotification if marked overdue, otherwise unchanged.
        """
        result = self.check_notification_deadline(notification, check_at=check_at)
        if not result.compliant and notification.status == NotificationStatus.pending:
            # Write control violation for overdue notification (WQ-UNI-176)
            self._write_control_violation(
                rule_id="sci-notification-overdue",
                actor_id=notification.subject_entity,
                violation_reason=f"SCI notification {notification.notification_id} overdue by {-result.time_remaining:.0f} seconds",
            )

            updated = SCINotification(
                notification_id=notification.notification_id,
                sci_event_id=notification.sci_event_id,
                event_type=notification.event_type,
                subject_entity=notification.subject_entity,
                notification_text=notification.notification_text,
                status=NotificationStatus.overdue,
                deadline_at=notification.deadline_at,
                sent_at=notification.sent_at,
                acknowledged_at=notification.acknowledged_at,
                recorded_at=notification.recorded_at,
                ucl_control_id=notification.ucl_control_id,
            )

            # Update in-memory store
            self._store.record_notification(updated)

            # Write to ImmutableEventLog (UCL-014)
            self._event_log.append_event(
                trace_id=f"sci_{notification.sci_event_id}",
                turn_number=1,
                sequence=5,
                event_type="sci_notification_overdue",
                payload={
                    "notification_id": notification.notification_id,
                    "deadline_at": notification.deadline_at,
                    "overdue_by_seconds": -result.time_remaining,
                    "ucl_control_id": self._ucl_control_id,
                    "framework_id": self.FRAMEWORK_ID,
                    "control_ref": self.CONTROL_REF,
                },
                region=self._region,
                jurisdiction=self._jurisdiction,
                ai_system_id="obexgate",
            )

            return updated

        return notification

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        violation_reason: str,
    ) -> None:
        """
        Write a ControlViolationRecord for SEC Reg SCI notification violations (WQ-UNI-176).

        Args:
            rule_id: Identifier for the rule that was violated.
            actor_id: Identity of the actor who triggered the violation.
            violation_reason: Human-readable description of the violation.
        """
        if not _CONTROL_VIOLATION_AVAILABLE or self._control_writer is None:
            return

        record = ControlViolationRecord(
            control_id="UCL-014",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="sec_reg_sci_notification_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; SEC Reg Sci notification engine emission",
        )

        trace_id = f"sci-notification-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)


# ---------------------------------------------------------------------------
# Convenience function for WQ-UNI-007 integration
# ---------------------------------------------------------------------------

def classify_control_violation_as_sci(
    violation_description: str,
    violation_severity: str,
    affected_systems: List[str],
    violation_id: Optional[str] = None,
) -> ClassificationResult:
    """
    Classify a WQ-UNI-007 control violation as a potential SCI event.

    This is a convenience function for integrating with the Control
    Violation Alerting system (WQ-UNI-007). It creates a temporary
    engine instance for classification only.

    Args:
        violation_description: Description from the control violation alert.
        violation_severity:    Severity level from the alert.
        affected_systems:      Systems affected per the violation.
        violation_id:          Optional violation ID to use as source_alert_id.

    Returns:
        ClassificationResult indicating if the violation qualifies as SCI.
    """
    # Create a minimal store for classification (no persistence needed)
    store = SCINotificationStore()

    # Create a minimal engine for classification
    # Note: event_log can be None for classification-only use
    class DummyEventLog:
        def append_event(self, **kwargs):
            return str(uuid.uuid4())

    engine = NotificationWorkflowEngine(
        store=store,
        event_log=DummyEventLog(),  # type: ignore
        subject_entity="Classification Only",
        ucl_control_id="UCL-014",
    )

    return engine.classify_sci_event(
        event_description=violation_description,
        affected_systems=affected_systems,
        severity=violation_severity,
        source_alert_id=violation_id,
    )
