"""
WQ-UNI-096 — SEC Regulation SCI Notification Workflow Tests.

Comprehensive test suite for the SEC Reg SCI §242.1002 notification workflow.
Covers:
  - SCI event classification
  - 24-hour notification trigger
  - Immutable record writing (UCL-014)
  - SLA deadline compliance checking
  - Determinism and reproducibility guarantees

All tests use deterministic, reproducible inputs and verify ISO8601 UTC timestamps.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.sec_reg_sci.notification_workflow import (
    ClassificationResult,
    NotificationWorkflowEngine,
    NotificationStatus,
    SCINotification,
    SCINotificationStore,
    SCIEvent,
    SCIEventType,
    SECSubmissionResult,
    SLAComplianceResult,
    classify_control_violation_as_sci,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventRecord


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_event_log():
    """Create a temporary ImmutableEventLog for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = Path(tmpdir) / "events.jsonl"
        fallback_path = Path(tmpdir) / "fallback.jsonl"
        wal_path = Path(tmpdir) / "wal"
        event_log = ImmutableEventLog(
            log_path=log_path,
            fallback_path=fallback_path,
            wal_path=wal_path,
        )
        yield event_log, log_path, fallback_path, wal_path


@pytest.fixture
def store():
    """Create an in-memory SCINotificationStore for testing."""
    return SCINotificationStore()


@pytest.fixture
def engine(store, temp_event_log):
    """Create a NotificationWorkflowEngine for testing."""
    event_log, _, _, _ = temp_event_log
    return NotificationWorkflowEngine(
        store=store,
        event_log=event_log,
        subject_entity="Test SCI Entity",
        ucl_control_id="UCL-014-TEST",
    )


# ---------------------------------------------------------------------------
# SCIEventType Enum Tests
# ---------------------------------------------------------------------------

class TestSCIEventType:
    """Test SCIEventType enumeration."""

    def test_event_type_values(self):
        """Verify all SCI event types are defined."""
        assert SCIEventType.systems_disruption.value == "systems_disruption"
        assert SCIEventType.security_intrusion.value == "security_intrusion"
        assert SCIEventType.compliance_issue.value == "compliance_issue"
        assert SCIEventType.other.value == "other"

    def test_event_type_is_string_enum(self):
        """Verify SCIEventType is a string enum."""
        assert isinstance(SCIEventType.systems_disruption, str)
        assert SCIEventType.systems_disruption == "systems_disruption"


# ---------------------------------------------------------------------------
# NotificationStatus Enum Tests
# ---------------------------------------------------------------------------

class TestNotificationStatus:
    """Test NotificationStatus enumeration."""

    def test_status_values(self):
        """Verify all notification statuses are defined."""
        assert NotificationStatus.pending.value == "pending"
        assert NotificationStatus.sent.value == "sent"
        assert NotificationStatus.overdue.value == "overdue"
        assert NotificationStatus.acknowledged.value == "acknowledged"


# ---------------------------------------------------------------------------
# SCIEvent Dataclass Tests
# ---------------------------------------------------------------------------

class TestSCIEvent:
    """Test SCIEvent frozen dataclass."""

    def test_sci_event_is_frozen(self):
        """Verify SCIEvent is immutable."""
        event = SCIEvent(
            event_id="test-event-001",
            event_type=SCIEventType.systems_disruption,
            source_alert_id="alert-001",
            description="Test disruption",
            affected_systems=("system-a", "system-b"),
            detected_at="2026-04-14T10:00:00+00:00",
            classified_at="2026-04-14T10:05:00+00:00",
            severity="high",
            metadata={},
        )
        with pytest.raises(Exception):  # frozen dataclass raises AttributeError
            event.event_id = "modified"  # type: ignore

    def test_sci_event_to_dict(self):
        """Verify SCIEvent serialization."""
        event = SCIEvent(
            event_id="test-event-002",
            event_type=SCIEventType.security_intrusion,
            source_alert_id=None,
            description="Security breach detected",
            affected_systems=("auth-system",),
            detected_at="2026-04-14T11:00:00+00:00",
            classified_at="2026-04-14T11:10:00+00:00",
            severity="critical",
            metadata={"attacker_ip": "192.168.1.100"},
        )
        d = event.to_dict()
        assert d["event_id"] == "test-event-002"
        assert d["event_type"] == "security_intrusion"
        assert d["source_alert_id"] is None
        assert d["description"] == "Security breach detected"
        assert d["affected_systems"] == ["auth-system"]
        assert d["severity"] == "critical"
        assert d["metadata"]["attacker_ip"] == "192.168.1.100"

    def test_sci_event_iso8601_timestamps(self):
        """Verify SCIEvent uses ISO8601 UTC timestamps."""
        event = SCIEvent(
            event_id="test-event-003",
            event_type=SCIEventType.compliance_issue,
            source_alert_id="alert-003",
            description="Compliance failure",
            affected_systems=("compliance-engine",),
            detected_at="2026-04-14T12:00:00+00:00",
            classified_at="2026-04-14T12:05:00+00:00",
            severity="medium",
            metadata={},
        )
        # Verify timestamps are valid ISO8601
        datetime.fromisoformat(event.detected_at)
        datetime.fromisoformat(event.classified_at)


# ---------------------------------------------------------------------------
# SCINotification Dataclass Tests
# ---------------------------------------------------------------------------

class TestSCINotification:
    """Test SCINotification frozen dataclass."""

    def test_notification_is_frozen(self):
        """Verify SCINotification is immutable."""
        notification = SCINotification(
            notification_id="notif-001",
            sci_event_id="event-001",
            event_type=SCIEventType.systems_disruption,
            subject_entity="Test Entity",
            notification_text="Test notification",
            status=NotificationStatus.pending,
            deadline_at="2026-04-15T10:00:00+00:00",
            sent_at=None,
            acknowledged_at=None,
            recorded_at="2026-04-14T10:00:00+00:00",
            ucl_control_id="UCL-014",
        )
        with pytest.raises(Exception):
            notification.status = NotificationStatus.sent  # type: ignore

    def test_notification_to_dict(self):
        """Verify SCINotification serialization."""
        notification = SCINotification(
            notification_id="notif-002",
            sci_event_id="event-002",
            event_type=SCIEventType.security_intrusion,
            subject_entity="Secure Entity",
            notification_text="Intrusion notification",
            status=NotificationStatus.sent,
            deadline_at="2026-04-15T11:00:00+00:00",
            sent_at="2026-04-14T12:00:00+00:00",
            acknowledged_at=None,
            recorded_at="2026-04-14T11:00:00+00:00",
            ucl_control_id="UCL-014",
        )
        d = notification.to_dict()
        assert d["notification_id"] == "notif-002"
        assert d["status"] == "sent"
        assert d["sent_at"] == "2026-04-14T12:00:00+00:00"


# ---------------------------------------------------------------------------
# ClassificationResult Tests
# ---------------------------------------------------------------------------

class TestClassificationResult:
    """Test ClassificationResult dataclass."""

    def test_positive_classification(self):
        """Test positive SCI classification result."""
        result = ClassificationResult(
            is_sci_event=True,
            event_type=SCIEventType.systems_disruption,
            confidence="high",
            reasoning="Disruption indicators detected",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.systems_disruption
        assert result.confidence == "high"

    def test_negative_classification(self):
        """Test negative SCI classification result."""
        result = ClassificationResult(
            is_sci_event=False,
            event_type=None,
            confidence="none",
            reasoning="No SCI criteria met",
        )
        assert result.is_sci_event is False
        assert result.event_type is None


# ---------------------------------------------------------------------------
# SLAComplianceResult Tests
# ---------------------------------------------------------------------------

class TestSLAComplianceResult:
    """Test SLAComplianceResult dataclass."""

    def test_compliant_result(self):
        """Test compliant SLA result."""
        result = SLAComplianceResult(
            compliant=True,
            deadline_at="2026-04-15T10:00:00+00:00",
            checked_at="2026-04-14T12:00:00+00:00",
            time_remaining=79200.0,  # 22 hours
            status=NotificationStatus.pending,
        )
        assert result.compliant is True
        assert result.time_remaining > 0

    def test_overdue_result(self):
        """Test overdue SLA result."""
        result = SLAComplianceResult(
            compliant=False,
            deadline_at="2026-04-14T10:00:00+00:00",
            checked_at="2026-04-14T12:00:00+00:00",
            time_remaining=-7200.0,  # -2 hours
            status=NotificationStatus.pending,
        )
        assert result.compliant is False
        assert result.time_remaining < 0


# ---------------------------------------------------------------------------
# SECSubmissionResult Tests
# ---------------------------------------------------------------------------

class TestSECSubmissionResult:
    """Test SECSubmissionResult dataclass."""

    def test_submission_result_success(self):
        """Test successful submission result."""
        result = SECSubmissionResult(
            success=True,
            submission_id="edgar-abc123def456",
            submitted_at="2026-04-14T12:00:00+00:00",
            sec_receipt_at="2026-04-14T12:00:05+00:00",
            error_message=None,
            channel="edgar",
        )
        assert result.success is True
        assert result.submission_id == "edgar-abc123def456"
        assert result.sec_receipt_at == "2026-04-14T12:00:05+00:00"
        assert result.channel == "edgar"

    def test_submission_result_failure(self):
        """Test failed submission result."""
        result = SECSubmissionResult(
            success=False,
            submission_id="",
            submitted_at="2026-04-14T12:00:00+00:00",
            sec_receipt_at=None,
            error_message="EDGAR API unavailable: HTTP 503",
            channel="edgar",
        )
        assert result.success is False
        assert result.submission_id == ""
        assert "503" in result.error_message


# ---------------------------------------------------------------------------
# SCINotificationStore Tests
# ---------------------------------------------------------------------------

class TestSCINotificationStore:
    """Test SCINotificationStore in-memory storage."""

    def test_record_and_retrieve_sci_event(self, store):
        """Test recording and retrieving SCI events."""
        event = SCIEvent(
            event_id="store-test-001",
            event_type=SCIEventType.other,
            source_alert_id=None,
            description="Store test event",
            affected_systems=("test-system",),
            detected_at="2026-04-14T10:00:00+00:00",
            classified_at="2026-04-14T10:05:00+00:00",
            severity="low",
            metadata={},
        )
        store.record_sci_event(event)
        retrieved = store.get_sci_event("store-test-001")
        assert retrieved is not None
        assert retrieved.event_id == "store-test-001"

    def test_record_and_retrieve_notification(self, store):
        """Test recording and retrieving notifications."""
        notification = SCINotification(
            notification_id="notif-store-001",
            sci_event_id="event-001",
            event_type=SCIEventType.other,
            subject_entity="Test",
            notification_text="Test",
            status=NotificationStatus.pending,
            deadline_at="2026-04-15T10:00:00+00:00",
            sent_at=None,
            acknowledged_at=None,
            recorded_at="2026-04-14T10:00:00+00:00",
            ucl_control_id="UCL-014",
        )
        store.record_notification(notification)
        retrieved = store.get_notification("notif-store-001")
        assert retrieved is not None
        assert retrieved.notification_id == "notif-store-001"

    def test_get_notification_by_event(self, store):
        """Test retrieving notification by SCI event ID."""
        notification = SCINotification(
            notification_id="notif-by-event-001",
            sci_event_id="sci-event-xyz",
            event_type=SCIEventType.compliance_issue,
            subject_entity="Test",
            notification_text="Test",
            status=NotificationStatus.pending,
            deadline_at="2026-04-15T10:00:00+00:00",
            sent_at=None,
            acknowledged_at=None,
            recorded_at="2026-04-14T10:00:00+00:00",
            ucl_control_id="UCL-014",
        )
        store.record_notification(notification)
        retrieved = store.get_notification_by_event("sci-event-xyz")
        assert retrieved is not None
        assert retrieved.sci_event_id == "sci-event-xyz"

    def test_get_notifications_by_status(self, store):
        """Test filtering notifications by status."""
        pending = SCINotification(
            notification_id="pending-001",
            sci_event_id="event-001",
            event_type=SCIEventType.other,
            subject_entity="Test",
            notification_text="Test",
            status=NotificationStatus.pending,
            deadline_at="2026-04-15T10:00:00+00:00",
            sent_at=None,
            acknowledged_at=None,
            recorded_at="2026-04-14T10:00:00+00:00",
            ucl_control_id="UCL-014",
        )
        sent = SCINotification(
            notification_id="sent-001",
            sci_event_id="event-002",
            event_type=SCIEventType.other,
            subject_entity="Test",
            notification_text="Test",
            status=NotificationStatus.sent,
            deadline_at="2026-04-15T10:00:00+00:00",
            sent_at="2026-04-14T11:00:00+00:00",
            acknowledged_at=None,
            recorded_at="2026-04-14T10:00:00+00:00",
            ucl_control_id="UCL-014",
        )
        store.record_notification(pending)
        store.record_notification(sent)

        pending_list = store.get_notifications_by_status(NotificationStatus.pending)
        sent_list = store.get_notifications_by_status(NotificationStatus.sent)

        assert len(pending_list) == 1
        assert len(sent_list) == 1
        assert pending_list[0].notification_id == "pending-001"
        assert sent_list[0].notification_id == "sent-001"


# ---------------------------------------------------------------------------
# NotificationWorkflowEngine Classification Tests
# ---------------------------------------------------------------------------

class TestNotificationWorkflowEngineClassification:
    """Test NotificationWorkflowEngine event classification."""

    def test_classify_systems_disruption(self, engine):
        """Test classification of systems disruption events."""
        result = engine.classify_sci_event(
            event_description="Major outage affecting market access and order routing",
            affected_systems=["trading-platform", "order-router"],
            severity="critical",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.systems_disruption
        assert result.confidence == "high"

    def test_classify_security_intrusion(self, engine):
        """Test classification of security intrusion events."""
        result = engine.classify_sci_event(
            event_description="Unauthorized access detected - potential data breach",
            affected_systems=["auth-system"],
            severity="high",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.security_intrusion
        assert result.confidence == "high"

    def test_classify_compliance_issue(self, engine):
        """Test classification of compliance issue events."""
        result = engine.classify_sci_event(
            event_description="Compliance failure - notification mechanism failed",
            affected_systems=["notification-service"],
            severity="high",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.compliance_issue
        assert result.confidence == "high"

    def test_classify_high_severity_other(self, engine):
        """Test classification of high severity events as 'other'."""
        result = engine.classify_sci_event(
            event_description="Unusual system behavior detected",
            affected_systems=["monitoring-system"],
            severity="critical",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.other
        assert result.confidence == "medium"

    def test_classify_low_severity_not_sci(self, engine):
        """Test that low severity events are not classified as SCI."""
        result = engine.classify_sci_event(
            event_description="Minor performance degradation",
            affected_systems=["analytics"],
            severity="low",
        )
        assert result.is_sci_event is False
        assert result.event_type is None

    def test_classify_with_source_alert_id(self, engine):
        """Test classification preserves source alert ID reference."""
        result = engine.classify_sci_event(
            event_description="Trading system outage",
            affected_systems=["trading-platform"],
            severity="critical",
            source_alert_id="WQ-UNI-007-alert-123",
        )
        assert result.is_sci_event is True
        # Classification result doesn't include source_alert_id,
        # but it's used when creating the SCIEvent


# ---------------------------------------------------------------------------
# NotificationWorkflowEngine Event Creation Tests
# ---------------------------------------------------------------------------

class TestNotificationWorkflowEngineEventCreation:
    """Test NotificationWorkflowEngine SCI event creation."""

    def test_create_sci_event(self, engine, store):
        """Test creating an SCI event."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Complete trading platform outage",
            affected_systems=["trading-platform"],
            severity="critical",
            detected_at="2026-04-14T08:00:00+00:00",
            source_alert_id="alert-001",
        )
        assert event.event_id is not None
        assert event.event_type == SCIEventType.systems_disruption
        assert event.source_alert_id == "alert-001"
        assert event.severity == "critical"

        # Verify stored in memory
        stored = store.get_sci_event(event.event_id)
        assert stored is not None
        assert stored.event_id == event.event_id

    def test_create_sci_event_records_to_event_log(self, engine, temp_event_log):
        """Test that SCI event creation writes to ImmutableEventLog."""
        event_log, log_path, _, _ = temp_event_log

        event = engine.create_sci_event(
            event_type=SCIEventType.security_intrusion,
            description="Security breach",
            affected_systems=["auth"],
            severity="high",
        )

        # Verify event was written to log
        assert log_path.exists()
        with open(log_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1

        record = json.loads(lines[0])
        assert record["event_type"] == "sci_event_created"
        assert record["payload"]["sci_event"]["event_id"] == event.event_id


# ---------------------------------------------------------------------------
# NotificationWorkflowEngine Notification Tests
# ---------------------------------------------------------------------------

class TestNotificationWorkflowEngineNotification:
    """Test NotificationWorkflowEngine notification workflow."""

    def test_trigger_notification(self, engine, store):
        """Test triggering a notification."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test disruption",
            affected_systems=["system-a"],
            severity="high",
        )

        notification = engine.trigger_notification(event)

        assert notification.notification_id is not None
        assert notification.sci_event_id == event.event_id
        assert notification.status == NotificationStatus.pending
        assert notification.subject_entity == "Test SCI Entity"
        assert "SEC Regulation SCI Notification" in notification.notification_text

        # Verify stored
        stored = store.get_notification(notification.notification_id)
        assert stored is not None

    def test_trigger_notification_custom_text(self, engine):
        """Test triggering notification with custom text."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )

        custom_text = "Custom notification content"
        notification = engine.trigger_notification(event, notification_text=custom_text)

        assert notification.notification_text == custom_text

    def test_record_notification_sent(self, engine):
        """Test recording notification as sent."""
        event = engine.create_sci_event(
            event_type=SCIEventType.compliance_issue,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        assert notification.status == NotificationStatus.pending
        assert notification.sent_at is None

        sent_notification = engine.record_notification_sent(notification)

        assert sent_notification.status == NotificationStatus.sent
        assert sent_notification.sent_at is not None

        # Verify original unchanged (frozen)
        assert notification.status == NotificationStatus.pending

    def test_record_notification_acknowledged(self, engine):
        """Test recording notification as acknowledged."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test",
            affected_systems=["system"],
            severity="critical",
        )
        notification = engine.trigger_notification(event)
        sent = engine.record_notification_sent(notification)

        ack_notification = engine.record_notification_acknowledged(sent)

        assert ack_notification.status == NotificationStatus.acknowledged
        assert ack_notification.acknowledged_at is not None

    def test_submit_to_sec_via_edgar(self, engine):
        """Test submitting notification via EDGAR channel."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="EDGAR submission test",
            affected_systems=["trading-platform"],
            severity="critical",
        )
        notification = engine.trigger_notification(event)

        result = engine.submit_to_sec(notification, channel="edgar")

        assert result.success is True
        assert result.submission_id.startswith("edgar-")
        assert result.channel == "edgar"
        assert result.submitted_at is not None
        assert result.sec_receipt_at is not None
        assert result.error_message is None

    def test_submit_to_sec_via_secure_email(self, engine):
        """Test submitting notification via secure email channel."""
        event = engine.create_sci_event(
            event_type=SCIEventType.security_intrusion,
            description="Email submission test",
            affected_systems=["auth-system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        result = engine.submit_to_sec(notification, channel="secure_email")

        assert result.success is True
        assert result.submission_id.startswith("email-")
        assert result.channel == "secure_email"

    def test_submit_to_sec_via_emergency_contact(self, engine):
        """Test submitting notification via emergency contact."""
        event = engine.create_sci_event(
            event_type=SCIEventType.compliance_issue,
            description="Emergency contact test",
            affected_systems=["notification-service"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        result = engine.submit_to_sec(notification, channel="emergency_contact")

        assert result.success is True
        assert result.submission_id.startswith("emergency-")
        assert result.channel == "emergency_contact"

    def test_submit_to_sec_unknown_channel(self, engine):
        """Test submitting with unknown channel returns failure."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Unknown channel test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        result = engine.submit_to_sec(notification, channel="unknown_channel")

        assert result.success is False
        assert result.submission_id == ""
        assert result.error_message is not None
        assert "Unknown submission channel" in result.error_message

    def test_record_notification_sent_with_submission_result(self, engine):
        """Test that submission result pre-populates acknowledged_at."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Submission wiring test",
            affected_systems=["system"],
            severity="critical",
        )
        notification = engine.trigger_notification(event)

        submission = engine.submit_to_sec(notification, channel="edgar")
        sent = engine.record_notification_sent(notification, submission_result=submission)

        assert sent.status == NotificationStatus.sent
        assert sent.sent_at is not None
        # acknowledged_at pre-populated from SEC receipt
        assert sent.acknowledged_at is not None
        assert sent.acknowledged_at == submission.sec_receipt_at

    def test_record_notification_sent_with_failed_submission(self, engine):
        """Test that failed submission does not pre-populate acknowledged_at."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Failed submission test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        # Simulate a failed submission
        failed_submission = SECSubmissionResult(
            success=False,
            submission_id="",
            submitted_at="2026-04-14T12:00:00+00:00",
            sec_receipt_at=None,
            error_message="EDGAR API unavailable",
            channel="edgar",
        )
        sent = engine.record_notification_sent(notification, submission_result=failed_submission)

        assert sent.status == NotificationStatus.sent
        # acknowledged_at should NOT be set on failure
        assert sent.acknowledged_at is None

    def test_full_submission_and_acknowledgement_flow(self, engine):
        """Test complete flow: submit via EDGAR, record sent, verify acknowledgement."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Full flow test",
            affected_systems=["trading-platform"],
            severity="critical",
        )
        notification = engine.trigger_notification(event)

        # Submit to SEC
        submission = engine.submit_to_sec(notification, channel="edgar")
        assert submission.success is True

        # Record as sent with submission context
        sent = engine.record_notification_sent(notification, submission_result=submission)
        assert sent.status == NotificationStatus.sent
        assert sent.sent_at is not None
        assert sent.acknowledged_at is not None  # Wired from SEC receipt

        # Record acknowledgement explicitly (idempotent)
        ack = engine.record_notification_acknowledged(sent)
        assert ack.status == NotificationStatus.acknowledged
        assert ack.acknowledged_at is not None


# ---------------------------------------------------------------------------
# SLA Compliance Tests
# ---------------------------------------------------------------------------

class TestSLACompliance:
    """Test 24-hour SLA compliance checking."""

    def test_check_deadline_within_sla(self, engine):
        """Test SLA check when within 24-hour window."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        # Check immediately - should have ~24 hours remaining
        result = engine.check_notification_deadline(notification)

        assert result.compliant is True
        assert result.time_remaining > 0
        assert result.time_remaining <= 86400  # 24 hours in seconds

    def test_check_deadline_overdue(self, engine):
        """Test SLA check when past deadline."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        # Check with a time past the deadline
        future_check = datetime.fromisoformat(notification.deadline_at) + timedelta(hours=1)
        result = engine.check_notification_deadline(
            notification,
            check_at=future_check.isoformat(),
        )

        assert result.compliant is False
        assert result.time_remaining < 0

    def test_check_sent_notification_compliant(self, engine):
        """Test SLA check for notification sent before deadline."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        # Send before deadline
        sent = engine.record_notification_sent(
            notification,
            sent_at=notification.deadline_at,  # Exactly at deadline
        )

        result = engine.check_notification_deadline(sent)
        assert result.compliant is True

    def test_get_overdue_notifications(self, engine):
        """Test retrieving overdue notifications."""
        event1 = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test 1",
            affected_systems=["system1"],
            severity="high",
        )
        event2 = engine.create_sci_event(
            event_type=SCIEventType.security_intrusion,
            description="Test 2",
            affected_systems=["system2"],
            severity="critical",
        )

        notif1 = engine.trigger_notification(event1)
        notif2 = engine.trigger_notification(event2)

        # Check overdue with a future time (past the deadline)
        future_check = datetime.fromisoformat(notif1.deadline_at) + timedelta(hours=2)
        overdue = engine.get_overdue_notifications(check_at=future_check.isoformat())

        # Both are pending and past deadline, so both overdue
        assert len(overdue) == 2
        assert notif1.notification_id in [n.notification_id for n in overdue]
        assert notif2.notification_id in [n.notification_id for n in overdue]

    def test_get_overdue_notifications_sent_is_compliant(self, engine):
        """Test that sent notifications are compliant if sent before deadline."""
        event1 = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test 1",
            affected_systems=["system1"],
            severity="high",
        )
        event2 = engine.create_sci_event(
            event_type=SCIEventType.security_intrusion,
            description="Test 2",
            affected_systems=["system2"],
            severity="critical",
        )

        notif1 = engine.trigger_notification(event1)
        notif2 = engine.trigger_notification(event2)

        # Mark notif2 as sent (sent immediately, so before deadline)
        engine.record_notification_sent(notif2)

        # Check overdue with a future time (past the deadline)
        future_check = datetime.fromisoformat(notif1.deadline_at) + timedelta(hours=2)
        overdue = engine.get_overdue_notifications(check_at=future_check.isoformat())

        # Only notif1 is overdue; notif2 was sent before deadline so compliant
        assert len(overdue) == 1
        assert overdue[0].notification_id == notif1.notification_id

    def test_get_overdue_notifications_excludes_acknowledged(self, engine):
        """Test that acknowledged notifications are excluded from overdue list."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notif = engine.trigger_notification(event)
        sent = engine.record_notification_sent(notif)
        engine.record_notification_acknowledged(sent)

        # Check in future
        future_check = datetime.fromisoformat(notif.deadline_at) + timedelta(hours=2)
        overdue = engine.get_overdue_notifications(check_at=future_check.isoformat())

        # Acknowledged should not be in overdue list
        assert len(overdue) == 0

    def test_mark_overdue(self, engine):
        """Test marking notification as overdue."""
        event = engine.create_sci_event(
            event_type=SCIEventType.compliance_issue,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)

        # Check in future - should be overdue
        future_check = datetime.fromisoformat(notification.deadline_at) + timedelta(hours=1)
        result = engine.check_notification_deadline(notification, check_at=future_check.isoformat())
        assert result.compliant is False

        # Mark as overdue with the same future check time
        updated = engine.mark_overdue(notification, check_at=future_check.isoformat())
        assert updated.status == NotificationStatus.overdue

    def test_mark_overdue_already_sent_unchanged(self, engine):
        """Test that sent notifications are not marked overdue."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Test",
            affected_systems=["system"],
            severity="high",
        )
        notification = engine.trigger_notification(event)
        sent = engine.record_notification_sent(notification)

        # Check in future
        future_check = datetime.fromisoformat(notification.deadline_at) + timedelta(hours=1)

        # Mark as overdue - should remain sent since already sent
        updated = engine.mark_overdue(sent, check_at=future_check.isoformat())
        assert updated.status == NotificationStatus.sent

    def test_mark_overdue_already_acknowledged_unchanged(self, engine):
        """Test that acknowledged notifications are not marked overdue."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test",
            affected_systems=["system"],
            severity="critical",
        )
        notification = engine.trigger_notification(event)
        sent = engine.record_notification_sent(notification)
        ack = engine.record_notification_acknowledged(sent)

        # Check in future
        future_check = datetime.fromisoformat(notification.deadline_at) + timedelta(hours=1)

        # Mark as overdue - should remain acknowledged
        updated = engine.mark_overdue(ack, check_at=future_check.isoformat())
        assert updated.status == NotificationStatus.acknowledged


# ---------------------------------------------------------------------------
# ImmutableEventLog Integration Tests
# ---------------------------------------------------------------------------

class TestImmutableEventLogIntegration:
    """Test integration with ImmutableEventLog (UCL-014)."""

    def test_all_operations_write_to_event_log(self, engine, temp_event_log):
        """Test that all workflow operations write to ImmutableEventLog."""
        event_log, log_path, _, _ = temp_event_log

        # Create event
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Full workflow test",
            affected_systems=["trading-platform"],
            severity="critical",
        )

        # Trigger notification
        notification = engine.trigger_notification(event)

        # Send notification
        sent = engine.record_notification_sent(notification)

        # Acknowledge
        ack = engine.record_notification_acknowledged(sent)

        # Verify all events in log
        assert log_path.exists()
        with open(log_path, "r") as f:
            lines = f.readlines()

        # Should have at least 4 events: event_created, notification_triggered, notification_sent, notification_acknowledged
        assert len(lines) >= 4

        event_types = [json.loads(line)["event_type"] for line in lines]
        assert "sci_event_created" in event_types
        assert "sci_notification_triggered" in event_types
        assert "sci_notification_sent" in event_types
        assert "sci_notification_acknowledged" in event_types

    def test_event_log_payload_contains_ucl_control_id(self, engine, temp_event_log):
        """Test that event log payloads contain UCL control ID."""
        event_log, log_path, _, _ = temp_event_log

        event = engine.create_sci_event(
            event_type=SCIEventType.security_intrusion,
            description="UCL test",
            affected_systems=["auth"],
            severity="high",
        )

        with open(log_path, "r") as f:
            record = json.loads(f.readline())

        assert record["payload"]["ucl_control_id"] == "UCL-014-TEST"
        assert record["payload"]["framework_id"] == "SEC_REG_SCI"
        assert record["payload"]["control_ref"] == "17_CFR_242.1002"


# ---------------------------------------------------------------------------
# WQ-UNI-007 Integration Tests
# ---------------------------------------------------------------------------

class TestWQUNI007Integration:
    """Test integration with WQ-UNI-007 Control Violation Alerting."""

    def test_classify_control_violation_as_sci_disruption(self):
        """Test classifying a control violation as SCI systems disruption."""
        result = classify_control_violation_as_sci(
            violation_description="Trading system outage - market access unavailable",
            violation_severity="critical",
            affected_systems=["trading-platform"],
            violation_id="WQ-UNI-007-viol-001",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.systems_disruption

    def test_classify_control_violation_as_sci_security(self):
        """Test classifying a control violation as SCI security intrusion."""
        result = classify_control_violation_as_sci(
            violation_description="Unauthorized access - potential breach detected",
            violation_severity="high",
            affected_systems=["auth-system"],
            violation_id="WQ-UNI-007-viol-002",
        )
        assert result.is_sci_event is True
        assert result.event_type == SCIEventType.security_intrusion

    def test_classify_control_violation_not_sci(self):
        """Test classifying a control violation that is not SCI."""
        result = classify_control_violation_as_sci(
            violation_description="Minor logging issue",
            violation_severity="low",
            affected_systems=["logging-service"],
            violation_id="WQ-UNI-007-viol-003",
        )
        assert result.is_sci_event is False
        assert result.event_type is None


# ---------------------------------------------------------------------------
# Determinism and Reproducibility Tests
# ---------------------------------------------------------------------------

class TestDeterminism:
    """Test determinism and reproducibility guarantees."""

    def test_classification_is_deterministic(self, engine):
        """Test that classification produces consistent results."""
        inputs = {
            "event_description": "Trading platform outage",
            "affected_systems": ["trading-platform"],
            "severity": "critical",
        }

        results = [engine.classify_sci_event(**inputs) for _ in range(5)]

        # All results should be identical
        for result in results[1:]:
            assert result.is_sci_event == results[0].is_sci_event
            assert result.event_type == results[0].event_type
            assert result.confidence == results[0].confidence

    def test_notification_deadline_is_deterministic(self, engine):
        """Test that deadline calculation is deterministic."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Test",
            affected_systems=["system"],
            severity="high",
            detected_at="2026-04-14T10:00:00+00:00",  # Fixed timestamp
        )
        notification = engine.trigger_notification(event)

        # Deadline should be exactly 24 hours from recorded_at
        recorded = datetime.fromisoformat(notification.recorded_at)
        deadline = datetime.fromisoformat(notification.deadline_at)
        diff = (deadline - recorded).total_seconds()

        # Should be very close to 24 hours (86400 seconds)
        assert 86399 <= diff <= 86401  # Allow 1 second tolerance


# ---------------------------------------------------------------------------
# Edge Cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_empty_affected_systems(self, engine):
        """Test event creation with empty affected systems list."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Test with no systems",
            affected_systems=[],
            severity="low",
        )
        assert event.affected_systems == ()

    def test_notification_with_no_source_alert(self, engine):
        """Test event creation without source alert ID."""
        event = engine.create_sci_event(
            event_type=SCIEventType.systems_disruption,
            description="Test without source alert",
            affected_systems=["system"],
            severity="high",
            source_alert_id=None,
        )
        assert event.source_alert_id is None

    def test_multiple_notifications_same_event(self, engine):
        """Test that multiple notifications can be created for same event."""
        event = engine.create_sci_event(
            event_type=SCIEventType.other,
            description="Multi-notify test",
            affected_systems=["system"],
            severity="high",
        )

        notif1 = engine.trigger_notification(event)
        notif2 = engine.trigger_notification(event, notification_text="Second notification")

        assert notif1.sci_event_id == event.event_id
        assert notif2.sci_event_id == event.event_id
        assert notif1.notification_id != notif2.notification_id
