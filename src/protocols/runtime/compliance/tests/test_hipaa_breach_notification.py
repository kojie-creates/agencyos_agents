"""
Tests for WQ-UNI-397 — HIPAA Breach Notification Engine.

Covers:
  - BreachIncident construction and validation
  - BreachNotificationRecord construction and validation
  - HHSBreachEntry construction and validation
  - BreachNotificationReadinessReport
  - BreachNotificationEngine.intake_incident() — 60-day deadline, threshold enforcement
  - BreachNotificationEngine.assess_harm()
  - BreachNotificationEngine.queue_notification()
  - BreachNotificationEngine.generate_hhs_entry()
  - BreachNotificationEngine.generate_accounting()
  - BreachNotificationEngine.evaluate_breach_notification_readiness()
  - BreachNotificationStore thread safety
  - No PHI stored — only hashed identifiers
  - HHS and media threshold boundaries (499 vs 500)
  - Overdue incident detection
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.hipaa_breach_notification import (
    BreachHarmClassification,
    BreachIncident,
    BreachIncidentError,
    BreachNotificationEngine,
    BreachNotificationError,
    BreachNotificationReadinessReport,
    BreachNotificationRecord,
    BreachNotificationStore,
    HHSBreachEntry,
    HHS_NOTIFICATION_THRESHOLD,
    MEDIA_NOTIFICATION_THRESHOLD,
    NotificationStatus,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_store() -> BreachNotificationStore:
    return BreachNotificationStore()


def _make_engine(
    store: BreachNotificationStore | None = None,
) -> tuple[BreachNotificationEngine, BreachNotificationStore]:
    if store is None:
        store = _make_store()
    engine = BreachNotificationEngine(store)
    return engine, store


def _now_str() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

class TestConstants:
    def test_hhs_threshold_is_500(self) -> None:
        assert HHS_NOTIFICATION_THRESHOLD == 500

    def test_media_threshold_is_500(self) -> None:
        assert MEDIA_NOTIFICATION_THRESHOLD == 500

    def test_notification_deadline_is_60(self) -> None:
        from src.protocols.runtime.compliance.hipaa_breach_notification import NOTIFICATION_DEADLINE_DAYS
        assert NOTIFICATION_DEADLINE_DAYS == 60


# ---------------------------------------------------------------------------
# BreachHarmClassification
# ---------------------------------------------------------------------------

class TestBreachHarmClassification:
    def test_all_values_present(self) -> None:
        expected = {"unknown", "no_harm", "low", "medium", "high", "critical"}
        actual = {v.value for v in BreachHarmClassification}
        assert actual == expected


# ---------------------------------------------------------------------------
# NotificationStatus
# ---------------------------------------------------------------------------

class TestNotificationStatus:
    def test_all_values_present(self) -> None:
        expected = {"pending", "sent", "overdue", "not_required"}
        actual = {v.value for v in NotificationStatus}
        assert actual == expected


# ---------------------------------------------------------------------------
# BreachIncident construction and validation
# ---------------------------------------------------------------------------

class TestBreachIncident:
    def test_valid_incident_construction(self) -> None:
        incident = BreachIncident(
            incident_id="inc-001",
            system_id="system-ai-001",
            breach_description="Unauthorized access to patient records",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            harm_classification=BreachHarmClassification.UNKNOWN,
            notification_due_date="2026-05-31",
            hhs_notification_required=False,
            media_notification_required=False,
            ucl_control_refs=("UCL-014",),
            trace_id="trace-001",
            reported_at=_now_str(),
            reported_by="PrivacyOfficer",
        )
        assert incident.incident_id == "inc-001"
        assert incident.affected_individual_count == 100

    def test_empty_incident_id_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at=_now_str(),
                reported_by="PrivacyOfficer",
            )
        assert "incident_id" in str(exc_info.value)

    def test_empty_system_id_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at=_now_str(),
                reported_by="PrivacyOfficer",
            )
        assert "system_id" in str(exc_info.value)

    def test_negative_affected_count_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=-1,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at=_now_str(),
                reported_by="PrivacyOfficer",
            )
        assert "affected_individual_count" in str(exc_info.value)

    def test_empty_discovery_date_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="   ",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at=_now_str(),
                reported_by="PrivacyOfficer",
            )
        assert "discovery_date" in str(exc_info.value)

    def test_empty_breach_date_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="2026-04-01",
                breach_date="  ",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at=_now_str(),
                reported_by="PrivacyOfficer",
            )
        assert "breach_date" in str(exc_info.value)

    def test_empty_trace_id_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="  ",
                reported_at=_now_str(),
                reported_by="PrivacyOfficer",
            )
        assert "trace_id" in str(exc_info.value)

    def test_empty_reported_at_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at="  ",
                reported_by="PrivacyOfficer",
            )
        assert "reported_at" in str(exc_info.value)

    def test_empty_reported_by_raises(self) -> None:
        with pytest.raises(BreachIncidentError) as exc_info:
            BreachIncident(
                incident_id="inc-001",
                system_id="system-ai-001",
                breach_description="desc",
                affected_individual_count=100,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                harm_classification=BreachHarmClassification.UNKNOWN,
                notification_due_date="2026-05-31",
                hhs_notification_required=False,
                media_notification_required=False,
                ucl_control_refs=(),
                trace_id="trace-001",
                reported_at=_now_str(),
                reported_by="  ",
            )
        assert "reported_by" in str(exc_info.value)

    def test_to_dict_contains_all_fields(self) -> None:
        incident = BreachIncident(
            incident_id="inc-001",
            system_id="system-ai-001",
            breach_description="Unauthorized access",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            harm_classification=BreachHarmClassification.LOW,
            notification_due_date="2026-05-31",
            hhs_notification_required=False,
            media_notification_required=False,
            ucl_control_refs=("UCL-014", "UCL-003"),
            trace_id="trace-001",
            reported_at="2026-04-01T00:00:00+00:00",
            reported_by="PrivacyOfficer",
        )
        d = incident.to_dict()
        assert d["incident_id"] == "inc-001"
        assert d["system_id"] == "system-ai-001"
        assert d["affected_individual_count"] == 100
        assert d["discovery_date"] == "2026-04-01"
        assert d["breach_date"] == "2026-03-15"
        assert d["harm_classification"] == "low"
        assert d["notification_due_date"] == "2026-05-31"
        assert d["hhs_notification_required"] is False
        assert d["media_notification_required"] is False
        assert d["ucl_control_refs"] == ["UCL-014", "UCL-003"]
        assert d["trace_id"] == "trace-001"
        assert d["reported_at"] == "2026-04-01T00:00:00+00:00"
        assert d["reported_by"] == "PrivacyOfficer"


# ---------------------------------------------------------------------------
# BreachNotificationRecord construction and validation
# ---------------------------------------------------------------------------

class TestBreachNotificationRecord:
    def test_valid_record_construction(self) -> None:
        record = BreachNotificationRecord(
            notification_id="notif-001",
            incident_id="inc-001",
            subject_id_hash="sha256-hash-of-subject-id",
            notification_channel="email",
            sent_at=_now_str(),
            status=NotificationStatus.PENDING,
            ucl_control_refs=("UCL-014",),
        )
        assert record.notification_id == "notif-001"
        assert record.subject_id_hash == "sha256-hash-of-subject-id"
        assert record.notification_channel == "email"

    def test_invalid_channel_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            BreachNotificationRecord(
                notification_id="notif-001",
                incident_id="inc-001",
                subject_id_hash="hash",
                notification_channel="invalid_channel",
                sent_at=_now_str(),
                status=NotificationStatus.PENDING,
                ucl_control_refs=(),
            )
        assert "invalid notification_channel" in str(exc_info.value)

    def test_empty_subject_id_hash_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            BreachNotificationRecord(
                notification_id="notif-001",
                incident_id="inc-001",
                subject_id_hash="",
                notification_channel="email",
                sent_at=_now_str(),
                status=NotificationStatus.PENDING,
                ucl_control_refs=(),
            )
        assert "subject_id_hash" in str(exc_info.value)

    def test_empty_notification_id_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            BreachNotificationRecord(
                notification_id="  ",
                incident_id="inc-001",
                subject_id_hash="hash",
                notification_channel="email",
                sent_at=_now_str(),
                status=NotificationStatus.PENDING,
                ucl_control_refs=(),
            )
        assert "notification_id" in str(exc_info.value)

    def test_empty_incident_id_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            BreachNotificationRecord(
                notification_id="notif-001",
                incident_id="  ",
                subject_id_hash="hash",
                notification_channel="email",
                sent_at=_now_str(),
                status=NotificationStatus.PENDING,
                ucl_control_refs=(),
            )
        assert "incident_id" in str(exc_info.value)

    def test_empty_sent_at_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            BreachNotificationRecord(
                notification_id="notif-001",
                incident_id="inc-001",
                subject_id_hash="hash",
                notification_channel="email",
                sent_at="  ",
                status=NotificationStatus.PENDING,
                ucl_control_refs=(),
            )
        assert "sent_at" in str(exc_info.value)

    def test_record_has_no_raw_phi(self) -> None:
        record = BreachNotificationRecord(
            notification_id="notif-001",
            incident_id="inc-001",
            subject_id_hash="sha256-hash-abc123",
            notification_channel="portal",
            sent_at=_now_str(),
            status=NotificationStatus.SENT,
            ucl_control_refs=("UCL-014",),
        )
        d = record.to_dict()
        assert "phi" not in d
        assert "patient_name" not in d
        assert "ssn" not in d
        assert d["subject_id_hash"] == "sha256-hash-abc123"


# ---------------------------------------------------------------------------
# HHSBreachEntry construction and validation
# ---------------------------------------------------------------------------

class TestHHSBreachEntry:
    def test_valid_entry_construction(self) -> None:
        entry = HHSBreachEntry(
            entry_id="entry-001",
            incident_id="inc-001",
            covered_entity_name="Test Covered Entity",
            affected_individual_count=600,
            breach_date="2026-03-15",
            discovery_date="2026-04-01",
            notification_date="2026-05-15",
            hhs_portal_entry=True,
            description="Unauthorized access to patient records",
            ucl_control_refs=("UCL-014",),
        )
        assert entry.entry_id == "entry-001"
        assert entry.covered_entity_name == "Test Covered Entity"
        assert entry.affected_individual_count == 600

    def test_negative_count_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="inc-001",
                covered_entity_name="Test CE",
                affected_individual_count=-5,
                breach_date="2026-03-15",
                discovery_date="2026-04-01",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "affected_individual_count" in str(exc_info.value)

    def test_empty_entry_id_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="  ",
                incident_id="inc-001",
                covered_entity_name="Test CE",
                affected_individual_count=600,
                breach_date="2026-03-15",
                discovery_date="2026-04-01",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "entry_id" in str(exc_info.value)

    def test_empty_incident_id_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="  ",
                covered_entity_name="Test CE",
                affected_individual_count=600,
                breach_date="2026-03-15",
                discovery_date="2026-04-01",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "incident_id" in str(exc_info.value)

    def test_empty_covered_entity_name_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="inc-001",
                covered_entity_name="  ",
                affected_individual_count=600,
                breach_date="2026-03-15",
                discovery_date="2026-04-01",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "covered_entity_name" in str(exc_info.value)

    def test_empty_breach_date_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="inc-001",
                covered_entity_name="Test CE",
                affected_individual_count=600,
                breach_date="  ",
                discovery_date="2026-04-01",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "breach_date" in str(exc_info.value)

    def test_empty_discovery_date_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="inc-001",
                covered_entity_name="Test CE",
                affected_individual_count=600,
                breach_date="2026-03-15",
                discovery_date="  ",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "discovery_date" in str(exc_info.value)

    def test_empty_notification_date_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="inc-001",
                covered_entity_name="Test CE",
                affected_individual_count=600,
                breach_date="2026-03-15",
                discovery_date="2026-04-01",
                notification_date="  ",
                hhs_portal_entry=True,
                description="desc",
                ucl_control_refs=(),
            )
        assert "notification_date" in str(exc_info.value)

    def test_empty_description_raises(self) -> None:
        with pytest.raises(BreachNotificationError) as exc_info:
            HHSBreachEntry(
                entry_id="entry-001",
                incident_id="inc-001",
                covered_entity_name="Test CE",
                affected_individual_count=600,
                breach_date="2026-03-15",
                discovery_date="2026-04-01",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="  ",
                ucl_control_refs=(),
            )
        assert "description" in str(exc_info.value)

    def test_to_dict_contains_all_fields(self) -> None:
        entry = HHSBreachEntry(
            entry_id="entry-001",
            incident_id="inc-001",
            covered_entity_name="Test CE",
            affected_individual_count=600,
            breach_date="2026-03-15",
            discovery_date="2026-04-01",
            notification_date="2026-05-15",
            hhs_portal_entry=True,
            description="Unauthorized access",
            ucl_control_refs=("UCL-014", "UCL-003"),
        )
        d = entry.to_dict()
        assert d["entry_id"] == "entry-001"
        assert d["incident_id"] == "inc-001"
        assert d["covered_entity_name"] == "Test CE"
        assert d["affected_individual_count"] == 600
        assert d["breach_date"] == "2026-03-15"
        assert d["discovery_date"] == "2026-04-01"
        assert d["notification_date"] == "2026-05-15"
        assert d["hhs_portal_entry"] is True
        assert d["description"] == "Unauthorized access"
        assert d["ucl_control_refs"] == ["UCL-014", "UCL-003"]


# ---------------------------------------------------------------------------
# BreachNotificationReadinessReport
# ---------------------------------------------------------------------------

class TestBreachNotificationReadinessReport:
    def test_report_construction(self) -> None:
        report = BreachNotificationReadinessReport(
            incident_id="inc-001",
            evaluated_at=_now_str(),
            notification_deadline_met=True,
            hhs_threshold_met=True,
            media_threshold_met=False,
            harm_classification=BreachHarmClassification.MEDIUM,
            is_ready=True,
            summary="Breach notification ready.",
        )
        assert report.is_ready is True
        assert report.harm_classification == BreachHarmClassification.MEDIUM

    def test_report_to_dict(self) -> None:
        report = BreachNotificationReadinessReport(
            incident_id="inc-001",
            evaluated_at="2026-04-21T00:00:00+00:00",
            notification_deadline_met=True,
            hhs_threshold_met=True,
            media_threshold_met=False,
            harm_classification=BreachHarmClassification.MEDIUM,
            is_ready=True,
            summary="Ready.",
        )
        d = report.to_dict()
        assert d["incident_id"] == "inc-001"
        assert d["is_ready"] is True
        assert d["harm_classification"] == "medium"


# ---------------------------------------------------------------------------
# BreachNotificationEngine.intake_incident
# ---------------------------------------------------------------------------

class TestIntakeIncident:
    def test_intake_computes_notification_due_date(self) -> None:
        engine, store = _make_engine()
        now_fn = lambda: "2026-04-01T00:00:00+00:00"
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="Unauthorized access",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
            now_fn=now_fn,
        )
        # 2026-04-01 + 60 days = 2026-05-31
        assert incident.notification_due_date == "2026-05-31"

    def test_intake_hhs_threshold_false_when_below_500(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=499,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        assert incident.hhs_notification_required is False
        assert incident.media_notification_required is False

    def test_intake_hhs_threshold_true_when_at_500(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=500,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        assert incident.hhs_notification_required is True
        assert incident.media_notification_required is True

    def test_intake_hhs_threshold_true_above_500(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=1000,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        assert incident.hhs_notification_required is True
        assert incident.media_notification_required is True

    def test_intake_stored_in_store(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        retrieved = store.get_incident(incident.incident_id)
        assert retrieved is not None
        assert retrieved.incident_id == incident.incident_id

    def test_intake_default_ucl_control_refs(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        assert incident.ucl_control_refs == ("UCL-014",)

    def test_intake_custom_ucl_control_refs(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
            ucl_control_refs=("UCL-014", "UCL-003"),
        )
        assert incident.ucl_control_refs == ("UCL-014", "UCL-003")


# ---------------------------------------------------------------------------
# BreachNotificationEngine.assess_harm
# ---------------------------------------------------------------------------

class TestAssessHarm:
    def test_assess_harm_returns_updated_incident(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        updated = engine.assess_harm(incident, BreachHarmClassification.HIGH)
        assert updated.incident_id == incident.incident_id
        assert updated.harm_classification == BreachHarmClassification.HIGH

    def test_assess_harm_does_not_modify_original(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        updated = engine.assess_harm(incident, BreachHarmClassification.HIGH)
        assert incident.harm_classification == BreachHarmClassification.UNKNOWN
        assert updated.harm_classification == BreachHarmClassification.HIGH

    def test_assess_harm_updates_store(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        engine.assess_harm(incident, BreachHarmClassification.CRITICAL)
        retrieved = store.get_incident(incident.incident_id)
        assert retrieved is not None
        # The store now has the updated version
        assert retrieved.harm_classification == BreachHarmClassification.CRITICAL


# ---------------------------------------------------------------------------
# BreachNotificationEngine.queue_notification
# ---------------------------------------------------------------------------

class TestQueueNotification:
    def test_queue_notification_stores_record(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        record = engine.queue_notification(
            incident=incident,
            subject_id_hash="sha256-abc123",
            channel="email",
        )
        assert record.notification_id
        assert record.incident_id == incident.incident_id
        assert record.subject_id_hash == "sha256-abc123"
        assert record.notification_channel == "email"
        assert record.status == NotificationStatus.PENDING

    def test_queue_notification_invalid_channel_raises(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        with pytest.raises(BreachNotificationError) as exc_info:
            engine.queue_notification(
                incident=incident,
                subject_id_hash="hash",
                channel="invalid",
            )
        assert "invalid channel" in str(exc_info.value)

    def test_queue_notification_record_has_no_phi(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        record = engine.queue_notification(
            incident=incident,
            subject_id_hash="sha256-xyz789",
            channel="portal",
        )
        d = record.to_dict()
        assert "phi" not in d
        assert "patient" not in d
        assert d["subject_id_hash"] == "sha256-xyz789"


# ---------------------------------------------------------------------------
# BreachNotificationEngine.generate_hhs_entry
# ---------------------------------------------------------------------------

class TestGenerateHHSEntry:
    def test_generate_hhs_entry_when_required(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=600,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        entry = engine.generate_hhs_entry(
            incident=incident,
            covered_entity_name="Test Covered Entity",
            notification_date="2026-05-15",
            hhs_portal_entry=True,
            description="Unauthorized access to records",
        )
        assert entry.entry_id
        assert entry.incident_id == incident.incident_id
        assert entry.covered_entity_name == "Test Covered Entity"
        assert entry.affected_individual_count == 600
        assert entry.hhs_portal_entry is True

    def test_generate_hhs_entry_raises_when_not_required(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,  # below threshold
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        with pytest.raises(BreachNotificationError) as exc_info:
            engine.generate_hhs_entry(
                incident=incident,
                covered_entity_name="Test CE",
                notification_date="2026-05-15",
                hhs_portal_entry=True,
                description="desc",
            )
        assert "hhs_notification_required is False" in str(exc_info.value)

    def test_generate_hhs_entry_stored_in_store(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=600,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        entry = engine.generate_hhs_entry(
            incident=incident,
            covered_entity_name="Test CE",
            notification_date="2026-05-15",
            hhs_portal_entry=True,
            description="desc",
        )
        entries = store.get_hhs_entries(incident.incident_id)
        assert len(entries) == 1
        assert entries[0].entry_id == entry.entry_id


# ---------------------------------------------------------------------------
# BreachNotificationEngine.generate_accounting
# ---------------------------------------------------------------------------

class TestGenerateAccounting:
    def test_generate_accounting_returns_records(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        engine.queue_notification(
            incident=incident,
            subject_id_hash="sha256-hash1",
            channel="email",
        )
        engine.queue_notification(
            incident=incident,
            subject_id_hash="sha256-hash2",
            channel="portal",
        )
        records = engine.generate_accounting(incident.incident_id)
        assert len(records) == 2

    def test_generate_accounting_empty_for_unknown_incident(self) -> None:
        engine, store = _make_engine()
        records = engine.generate_accounting("unknown-incident-id")
        assert records == []


# ---------------------------------------------------------------------------
# BreachNotificationEngine.evaluate_breach_notification_readiness
# ---------------------------------------------------------------------------

class TestEvaluateBreachNotificationReadiness:
    def test_not_ready_when_no_notifications_sent(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        report = engine.evaluate_breach_notification_readiness(
            incident, now="2026-06-01T00:00:00+00:00"
        )
        assert report.is_ready is False

    def test_ready_when_all_sent_and_hhs_met(self) -> None:
        engine, store = _make_engine()
        now_fn = lambda: "2026-04-01T00:00:00+00:00"
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=600,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
            now_fn=now_fn,
        )
        # Mark notification as SENT
        record = engine.queue_notification(
            incident=incident,
            subject_id_hash="sha256-hash",
            channel="email",
        )
        # Simulate sent status update by re-creating with SENT
        sent_record = BreachNotificationRecord(
            notification_id=record.notification_id,
            incident_id=incident.incident_id,
            subject_id_hash=record.subject_id_hash,
            notification_channel=record.notification_channel,
            sent_at=record.sent_at,
            status=NotificationStatus.SENT,
            ucl_control_refs=record.ucl_control_refs,
        )
        store.save_notification_record(sent_record)
        # Generate HHS entry
        engine.generate_hhs_entry(
            incident=incident,
            covered_entity_name="Test CE",
            notification_date="2026-05-15",
            hhs_portal_entry=True,
            description="desc",
        )
        report = engine.evaluate_breach_notification_readiness(
            incident, now="2026-06-01T00:00:00+00:00"
        )
        assert report.is_ready is True
        assert report.hhs_threshold_met is True
        assert report.media_threshold_met is True

    def test_readiness_report_fields(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        report = engine.evaluate_breach_notification_readiness(
            incident, now="2026-04-01T00:00:00+00:00"
        )
        assert report.incident_id == incident.incident_id
        assert report.evaluated_at
        assert report.harm_classification == BreachHarmClassification.UNKNOWN
        assert "summary" in report.to_dict()

    def test_evaluate_readiness_uses_current_time_when_now_not_provided(self) -> None:
        # Line 769: when now=None, defaults to datetime.now(timezone.utc).isoformat()
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
        )
        # Call WITHOUT passing `now` to exercise the default branch at line 769
        report = engine.evaluate_breach_notification_readiness(incident)
        assert report.incident_id == incident.incident_id
        assert report.evaluated_at is not None


# ---------------------------------------------------------------------------
# BreachNotificationStore.list_overdue_incidents
# ---------------------------------------------------------------------------

class TestListOverdueIncidents:
    def test_overdue_when_past_due_date(self) -> None:
        engine, store = _make_engine()
        now_fn = lambda: "2026-04-01T00:00:00+00:00"
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
            now_fn=now_fn,
        )
        # notification_due_date = 2026-05-31; check at 2026-06-01
        overdue = store.list_overdue_incidents("2026-06-01T00:00:00+00:00")
        assert incident in overdue

    def test_not_overdue_when_before_due_date(self) -> None:
        engine, store = _make_engine()
        now_fn = lambda: "2026-04-01T00:00:00+00:00"
        incident = engine.intake_incident(
            system_id="system-ai-001",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PrivacyOfficer",
            trace_id="trace-001",
            now_fn=now_fn,
        )
        overdue = store.list_overdue_incidents("2026-05-30T00:00:00+00:00")
        assert incident not in overdue


# ---------------------------------------------------------------------------
# Store list methods
# ---------------------------------------------------------------------------

class TestBreachNotificationStoreListMethods:
    def test_list_incidents(self) -> None:
        engine, store = _make_engine()
        inc1 = engine.intake_incident(
            system_id="sys-1",
            breach_description="desc1",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PO",
            trace_id="trace-1",
        )
        inc2 = engine.intake_incident(
            system_id="sys-2",
            breach_description="desc2",
            affected_individual_count=200,
            discovery_date="2026-04-02",
            breach_date="2026-03-16",
            reported_by="PO",
            trace_id="trace-2",
        )
        incidents = store.list_incidents()
        assert len(incidents) == 2
        ids = {i.incident_id for i in incidents}
        assert ids == {inc1.incident_id, inc2.incident_id}

    def test_get_notification_records(self) -> None:
        engine, store = _make_engine()
        incident = engine.intake_incident(
            system_id="sys-1",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PO",
            trace_id="trace-1",
        )
        engine.queue_notification(incident, "hash1", "email")
        engine.queue_notification(incident, "hash2", "portal")
        records = store.get_notification_records(incident.incident_id)
        assert len(records) == 2


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestBreachNotificationStoreThreadSafety:
    def test_concurrent_incident_writes(self) -> None:
        store = BreachNotificationStore()
        engine = BreachNotificationEngine(store)
        n = 50

        def write(i: int) -> None:
            engine.intake_incident(
                system_id=f"sys-{i}",
                breach_description=f"desc{i}",
                affected_individual_count=i * 10,
                discovery_date="2026-04-01",
                breach_date="2026-03-15",
                reported_by="PO",
                trace_id=f"trace-{i}",
            )

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        incidents = store.list_incidents()
        assert len(incidents) == n

    def test_concurrent_notification_writes(self) -> None:
        store = BreachNotificationStore()
        engine = BreachNotificationEngine(store)
        incident = engine.intake_incident(
            system_id="sys-1",
            breach_description="desc",
            affected_individual_count=100,
            discovery_date="2026-04-01",
            breach_date="2026-03-15",
            reported_by="PO",
            trace_id="trace-1",
        )
        n = 50

        def write(i: int) -> None:
            engine.queue_notification(
                incident=incident,
                subject_id_hash=f"hash-{i}",
                channel="email",
            )

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        records = store.get_notification_records(incident.incident_id)
        assert len(records) == n
