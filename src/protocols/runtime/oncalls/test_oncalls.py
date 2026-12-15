"""
WQ-379 — Unit tests for on-call system and SLA enforcement.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.oncalls.evidence import (
    ONCALL_SHIFT_ENDED,
    ONCALL_SHIFT_STARTED,
    SLA_MET,
    SLA_VIOLATION,
    OnCallEvidenceRecorder,
)
from src.protocols.runtime.oncalls.escalation import SLAViolationEscalator
from src.protocols.runtime.oncalls.rotation import OnCallRotation, NoActiveShiftError, OnCallRole
from src.protocols.runtime.oncalls.schema import (
    ResponseTimeRecord,
    SLAPriority,
    SLATarget,
    SLATargetStore,
)
from src.protocols.runtime.oncalls.tracker import ResponseTracker


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def utc_offset(days: int = 0, seconds: int = 0) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days, seconds=seconds)


def make_sla(
    sla_id: str = "SLA-001",
    priority: SLAPriority = SLAPriority.HIGH,
    response_secs: int = 300,
    resolution_secs: int = 3600,
) -> SLATarget:
    return SLATarget(
        sla_id=sla_id,
        priority=priority,
        response_deadline_secs=response_secs,
        resolution_deadline_secs=resolution_secs,
        escalation_interval_secs=60,
        escalation_notify=["oncall@example.com"],
        created_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# OnCallRotation tests
# ---------------------------------------------------------------------------

class TestOnCallRotation:
    def test_create_shift_creates_primary(self) -> None:
        rotation = OnCallRotation(
            rotation_order=["alice", "bob", "carol"],
            shift_duration_hours=8,
        )
        shift = rotation.create_shift("alice", OnCallRole.PRIMARY)
        assert shift.assignee == "alice"
        assert shift.role == OnCallRole.PRIMARY
        assert shift.ended_at is None
        assert shift.rotation_index == 0

    def test_create_shift_closes_previous_active(self) -> None:
        rotation = OnCallRotation(
            rotation_order=["alice", "bob"],
            shift_duration_hours=8,
        )
        rotation.create_shift("alice", OnCallRole.PRIMARY)
        rotation.create_shift("bob", OnCallRole.PRIMARY)
        # Retrieve the first shift from history — it should be closed now
        shifts = rotation.list_shifts(role=OnCallRole.PRIMARY)
        s1 = shifts[0]
        assert s1.ended_at is not None
        assert rotation.get_current_assignee(OnCallRole.PRIMARY) == "bob"

    def test_get_active_shift_raises_when_none(self) -> None:
        rotation = OnCallRotation(rotation_order=["alice"], shift_duration_hours=8)
        with pytest.raises(NoActiveShiftError):
            rotation.get_active_shift(OnCallRole.PRIMARY)

    def test_end_shift_updates_ended_at(self) -> None:
        rotation = OnCallRotation(rotation_order=["alice"], shift_duration_hours=8)
        shift = rotation.create_shift("alice", OnCallRole.PRIMARY)
        ended = rotation.end_shift(shift.shift_id)
        assert ended.ended_at is not None
        with pytest.raises(NoActiveShiftError):
            rotation.get_active_shift(OnCallRole.PRIMARY)

    def test_next_assignee_cycles_rotation(self) -> None:
        rotation = OnCallRotation(
            rotation_order=["alice", "bob", "carol"],
            shift_duration_hours=8,
        )
        rotation.create_shift("alice", OnCallRole.PRIMARY)
        assert rotation.next_assignee(OnCallRole.PRIMARY) == "bob"
        rotation.create_shift("bob", OnCallRole.PRIMARY)
        assert rotation.next_assignee(OnCallRole.PRIMARY) == "carol"
        rotation.create_shift("carol", OnCallRole.PRIMARY)
        assert rotation.next_assignee(OnCallRole.PRIMARY) == "alice"

    def test_different_roles_independent(self) -> None:
        rotation = OnCallRotation(
            rotation_order=["alice", "bob"],
            shift_duration_hours=8,
        )
        rotation.create_shift("alice", OnCallRole.PRIMARY)
        rotation.create_shift("bob", OnCallRole.SECONDARY)
        assert rotation.get_current_assignee(OnCallRole.PRIMARY) == "alice"
        assert rotation.get_current_assignee(OnCallRole.SECONDARY) == "bob"

    def test_list_shifts_filters_by_role_and_assignee(self) -> None:
        rotation = OnCallRotation(
            rotation_order=["alice", "bob"],
            shift_duration_hours=8,
        )
        rotation.create_shift("alice", OnCallRole.PRIMARY)
        rotation.create_shift("bob", OnCallRole.SECONDARY)
        all_shifts = rotation.list_shifts()
        assert len(all_shifts) == 2
        primary_only = rotation.list_shifts(role=OnCallRole.PRIMARY)
        assert len(primary_only) == 1
        assert primary_only[0].assignee == "alice"


# ---------------------------------------------------------------------------
# SLATargetStore tests
# ---------------------------------------------------------------------------

class TestSLATargetStore:
    def test_add_and_get_target(self) -> None:
        store = SLATargetStore()
        sla = make_sla("SLA-001")
        store.add_target(sla)
        assert store.get_target("SLA-001") == sla

    def test_get_target_by_priority(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla("SLA-CRIT", priority=SLAPriority.CRITICAL))
        store.add_target(make_sla("SLA-HIGH", priority=SLAPriority.HIGH))
        result = store.get_target_by_priority(SLAPriority.CRITICAL)
        assert result is not None
        assert result.sla_id == "SLA-CRIT"

    def test_list_targets(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla("SLA-1"))
        store.add_target(make_sla("SLA-2"))
        targets = store.list_targets()
        assert len(targets) == 2


# ---------------------------------------------------------------------------
# ResponseTracker tests
# ---------------------------------------------------------------------------

class TestResponseTracker:
    def test_start_and_get_tracking(self) -> None:
        store = SLATargetStore()
        tracker = ResponseTracker(store)
        record = tracker.start_tracking("INC-001", sla_id="SLA-001")
        assert record.incident_id == "INC-001"
        assert record.sla_id == "SLA-001"
        assert record.acknowledged_at is None
        assert record.resolved_at is None

    def test_acknowledge_within_deadline(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla(response_secs=300))  # 5 minutes
        tracker = ResponseTracker(store)
        tracker.start_tracking("INC-001", sla_id="SLA-001")
        record = tracker.acknowledge("INC-001")
        assert record.response_met is True
        assert record.violated is False

    def test_acknowledge_outside_deadline(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla(response_secs=1))  # 1 second
        tracker = ResponseTracker(store)
        created = datetime.now(timezone.utc) - timedelta(seconds=10)
        tracker.start_tracking("INC-001", sla_id="SLA-001", created_at=created)
        record = tracker.acknowledge("INC-001")
        assert record.response_met is False
        assert record.violated is True
        assert "Response deadline missed" in record.violation_detail

    def test_resolve_within_deadline(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla(resolution_secs=3600))  # 1 hour
        tracker = ResponseTracker(store)
        tracker.start_tracking("INC-001", sla_id="SLA-001")
        record = tracker.resolve("INC-001")
        assert record.resolution_met is True
        assert record.violated is False

    def test_resolve_outside_deadline(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla(resolution_secs=1))  # 1 second
        tracker = ResponseTracker(store)
        created = datetime.now(timezone.utc) - timedelta(seconds=10)
        tracker.start_tracking("INC-001", sla_id="SLA-001", created_at=created)
        record = tracker.resolve("INC-001")
        assert record.resolution_met is False
        assert record.violated is True
        assert "Resolution deadline missed" in record.violation_detail

    def test_get_violations_returns_only_violated(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla("SLA-FAST", response_secs=1))
        tracker = ResponseTracker(store)
        # INC-001: violated
        created1 = datetime.now(timezone.utc) - timedelta(seconds=10)
        tracker.start_tracking("INC-001", sla_id="SLA-FAST", created_at=created1)
        tracker.acknowledge("INC-001")
        # INC-002: met
        tracker.start_tracking("INC-002", sla_id="SLA-FAST")
        tracker.acknowledge("INC-002")
        violations = tracker.get_violations()
        assert len(violations) == 1
        assert violations[0].incident_id == "INC-001"

    def test_acknowledge_unknown_incident_raises(self) -> None:
        store = SLATargetStore()
        tracker = ResponseTracker(store)
        with pytest.raises(ValueError, match="No tracking record"):
            tracker.acknowledge("UNKNOWN")


# ---------------------------------------------------------------------------
# SLAViolationEscalator tests
# ---------------------------------------------------------------------------

class TestSLAViolationEscalator:
    def test_send_violation_calls_on_violation(self) -> None:
        store = SLATargetStore()
        store.add_target(make_sla(response_secs=1))
        tracker = ResponseTracker(store)
        created = datetime.now(timezone.utc) - timedelta(seconds=10)
        tracker.start_tracking("INC-001", sla_id="SLA-001", created_at=created)
        tracker.acknowledge("INC-001")
        violation_messages: list = []

        def on_violation(msg: str) -> None:
            violation_messages.append(msg)

        escalator = SLAViolationEscalator(
            tracker=tracker,
            sla_store=store,
            on_violation=on_violation,
        )
        from src.protocols.runtime.incident.schema import EscalationAction, IncidentRecord, IncidentSeverity
        incident = IncidentRecord(
            incident_id="INC-001",
            rule_id="RULE-001",
            decision_id="DEC-001",
            severity=IncidentSeverity.high,
            escalation_action=EscalationAction.notify,
            detail="Test incident",
            created_at=datetime.now(timezone.utc),
            resolved_at=None,
            resolution_note=None,
        )
        escalator.send(incident)
        assert len(violation_messages) == 1
        assert "SLA VIOLATION" in violation_messages[0]
        assert "INC-001" in violation_messages[0]


# ---------------------------------------------------------------------------
# OnCallEvidenceRecorder tests
# ---------------------------------------------------------------------------

class TestOnCallEvidenceRecorder:
    def test_record_shift_started(self) -> None:
        recorder = OnCallEvidenceRecorder()
        from src.protocols.runtime.oncalls.rotation import OnCallShift
        shift = OnCallShift(
            shift_id="SHIFT-001",
            assignee="alice",
            role=OnCallRole.PRIMARY,
            started_at=datetime.now(timezone.utc),
            ended_at=None,
            rotation_index=0,
        )
        event = recorder.record_shift_started(shift)
        assert event.event_type == ONCALL_SHIFT_STARTED
        assert event.payload["shift_id"] == "SHIFT-001"
        assert event.payload["assignee"] == "alice"
        assert event.normalization_version == "1.0"

    def test_record_sla_violation(self) -> None:
        recorder = OnCallEvidenceRecorder()
        sla = make_sla(priority=SLAPriority.HIGH)
        record = ResponseTimeRecord(
            record_id="RCD-001",
            incident_id="INC-001",
            sla_id="SLA-001",
            created_at=datetime.now(timezone.utc),
            response_met=False,
            violated=True,
            violation_detail="Response deadline missed",
        )
        event = recorder.record_sla_violation(record, sla, incident_id="INC-001")
        assert event.event_type == SLA_VIOLATION
        assert event.payload["incident_id"] == "INC-001"
        assert event.payload["response_met"] is False
        assert event.correlation_id == "INC-001"
