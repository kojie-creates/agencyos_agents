"""
WQ-UNI-062 — Supervisory System Layer: Tests

Test suite for supervisory system implementation.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.governance.supervisory_schema import (
    SupervisorRole,
    SupervisorAssignment,
    InterventionRecord,
    SupervisoryHandoffPacket,
    SupervisoryEvent,
    SupervisoryReport,
    SUPERVISOR_ROLES,
)
from src.protocols.runtime.governance.supervisory_store import (
    SupervisorAssignmentStore,
    InterventionRecordStore,
    SupervisoryEventStore,
    get_supervisor_assignment_store,
    get_intervention_record_store,
    get_supervisory_event_store,
)
from src.protocols.runtime.governance.supervisory_engine import (
    SupervisorySystemEngine,
    SupervisoryError,
    create_supervisory_system_engine,
)


# ---------------------------------------------------------------------------
# Test: SupervisorRole Enum
# ---------------------------------------------------------------------------

class TestSupervisorRole:
    """Test the SupervisorRole closed taxonomy."""

    def test_supervisor_roles_exist(self):
        """Verify all four supervisor roles exist."""
        assert SupervisorRole.ADVISORY.value == "advisory"
        assert SupervisorRole.OVERSIGHT.value == "oversight"
        assert SupervisorRole.CONTROL.value == "control"
        assert SupervisorRole.EMERGENCY.value == "emergency"

    def test_all_roles_in_frozenset(self):
        """Verify SUPERVISOR_ROLES frozenset contains all roles."""
        assert len(SUPERVISOR_ROLES) == 4
        for role in SupervisorRole:
            assert role in SUPERVISOR_ROLES

    def test_role_count(self):
        """Verify exactly 4 roles in closed taxonomy."""
        assert len(list(SupervisorRole)) == 4


# ---------------------------------------------------------------------------
# Test: SupervisorAssignment Dataclass
# ---------------------------------------------------------------------------

class TestSupervisorAssignment:
    """Test the SupervisorAssignment dataclass."""

    def test_assignment_creation(self):
        """Verify SupervisorAssignment can be created."""
        assignment = SupervisorAssignment(
            assignment_id="assign_001",
            system_id="sys_001",
            supervisor_id="human_001",
            role=SupervisorRole.OVERSIGHT,
            scope="system:sys_001",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin_001",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        assert assignment.system_id == "sys_001"
        assert assignment.supervisor_id == "human_001"
        assert assignment.role == SupervisorRole.OVERSIGHT
        assert assignment.intervention_count == 0

    def test_assignment_to_dict(self):
        """Verify to_dict serialization."""
        assignment = SupervisorAssignment(
            assignment_id="assign_002",
            system_id="sys_002",
            supervisor_id="human_002",
            role=SupervisorRole.CONTROL,
            scope="global",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin_001",
            valid_from="2026-04-14T00:00:00Z",
            valid_until="2027-04-14T00:00:00Z",
            intervention_count=5,
            last_intervention_at="2026-04-14T12:00:00Z",
        )
        d = assignment.to_dict()
        assert d["assignment_id"] == "assign_002"
        assert d["role"] == "control"
        assert d["intervention_count"] == 5


# ---------------------------------------------------------------------------
# Test: InterventionRecord Dataclass
# ---------------------------------------------------------------------------

class TestInterventionRecord:
    """Test the InterventionRecord dataclass."""

    def test_intervention_creation(self):
        """Verify InterventionRecord can be created."""
        intervention = InterventionRecord(
            intervention_id="int_001",
            assignment_id="assign_001",
            system_id="sys_001",
            supervisor_id="human_001",
            intervention_type="halt",
            reason="Safety concern detected",
            timestamp="2026-04-14T00:00:00Z",
            prior_state_hash="abc123",
            post_state_hash=None,
            outcome="pending",
        )
        assert intervention.system_id == "sys_001"
        assert intervention.intervention_type == "halt"
        assert intervention.outcome == "pending"

    def test_intervention_to_dict(self):
        """Verify to_dict serialization."""
        intervention = InterventionRecord(
            intervention_id="int_002",
            assignment_id="assign_002",
            system_id="sys_002",
            supervisor_id="human_002",
            intervention_type="override",
            reason="Override for testing",
            timestamp="2026-04-14T00:00:00Z",
            prior_state_hash="def456",
            post_state_hash="ghi789",
            outcome="executed",
        )
        d = intervention.to_dict()
        assert d["intervention_id"] == "int_002"
        assert d["outcome"] == "executed"
        assert d["post_state_hash"] == "ghi789"


# ---------------------------------------------------------------------------
# Test: SupervisoryHandoffPacket Dataclass
# ---------------------------------------------------------------------------

class TestSupervisoryHandoffPacket:
    """Test the SupervisoryHandoffPacket dataclass."""

    def test_packet_creation(self):
        """Verify SupervisoryHandoffPacket can be created."""
        packet = SupervisoryHandoffPacket(
            packet_id="packet_001",
            system_id="sys_001",
            current_state={"status": "running"},
            pending_operation="model_deploy",
            supervisor_id="human_001",
            intervention_deadline="2026-04-15T00:00:00Z",
            auto_action_on_timeout="halt",
            created_at="2026-04-14T00:00:00Z",
            created_by="system",
        )
        assert packet.system_id == "sys_001"
        assert packet.pending_operation == "model_deploy"
        assert packet.auto_action_on_timeout == "halt"

    def test_packet_to_dict(self):
        """Verify to_dict serialization."""
        packet = SupervisoryHandoffPacket(
            packet_id="packet_002",
            system_id="sys_002",
            current_state={"status": "pending"},
            pending_operation="data_export",
            supervisor_id="human_002",
            intervention_deadline="2026-04-15T00:00:00Z",
            auto_action_on_timeout="escalate",
            created_at="2026-04-14T00:00:00Z",
            created_by="system",
        )
        d = packet.to_dict()
        assert d["packet_id"] == "packet_002"
        assert d["current_state"] == {"status": "pending"}


# ---------------------------------------------------------------------------
# Test: SupervisoryEvent Dataclass
# ---------------------------------------------------------------------------

class TestSupervisoryEvent:
    """Test the SupervisoryEvent dataclass."""

    def test_event_creation(self):
        """Verify SupervisoryEvent can be created."""
        event = SupervisoryEvent(
            event_id="evt_001",
            event_type="supervisor_assigned",
            system_id="sys_001",
            supervisor_id="human_001",
            timestamp="2026-04-14T00:00:00Z",
            context={"role": "oversight"},
        )
        assert event.event_type == "supervisor_assigned"
        assert event.system_id == "sys_001"

    def test_event_to_dict(self):
        """Verify to_dict serialization."""
        event = SupervisoryEvent(
            event_id="evt_002",
            event_type="intervention_triggered",
            system_id="sys_002",
            supervisor_id="human_002",
            timestamp="2026-04-14T00:00:00Z",
            context={"intervention_type": "halt"},
        )
        d = event.to_dict()
        assert d["event_id"] == "evt_002"
        assert d["context"] == {"intervention_type": "halt"}


# ---------------------------------------------------------------------------
# Test: SupervisoryReport Dataclass
# ---------------------------------------------------------------------------

class TestSupervisoryReport:
    """Test the SupervisoryReport dataclass."""

    def test_report_creation(self):
        """Verify SupervisoryReport can be created."""
        report = SupervisoryReport(
            report_id="report_001",
            generated_at="2026-04-14T00:00:00Z",
            total_assignments=10,
            active_interventions=2,
            interventions_by_type={"halt": 1, "override": 1},
            emergency_halts=1,
            assignment_details=[],
        )
        assert report.total_assignments == 10
        assert report.active_interventions == 2
        assert report.emergency_halts == 1

    def test_report_to_dict(self):
        """Verify to_dict serialization."""
        report = SupervisoryReport(
            report_id="report_002",
            generated_at="2026-04-14T00:00:00Z",
            total_assignments=5,
            active_interventions=0,
            interventions_by_type={},
            emergency_halts=0,
            assignment_details=[],
        )
        d = report.to_dict()
        assert d["report_id"] == "report_002"
        assert d["total_assignments"] == 5


# ---------------------------------------------------------------------------
# Test: SupervisorAssignmentStore
# ---------------------------------------------------------------------------

class TestSupervisorAssignmentStore:
    """Test the SupervisorAssignmentStore."""

    def test_append_assignment(self, tmp_path):
        """Verify assignment append works."""
        store = SupervisorAssignmentStore(storage_path=tmp_path / "assignments.jsonl")
        assignment = SupervisorAssignment(
            assignment_id="assign_store_001",
            system_id="sys_store_001",
            supervisor_id="human_store_001",
            role=SupervisorRole.ADVISORY,
            scope="system:sys_store_001",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        store.append(assignment)
        retrieved = store.get_by_system("sys_store_001")
        assert retrieved is not None
        assert retrieved.supervisor_id == "human_store_001"

    def test_append_none_raises(self, tmp_path):
        """Verify appending None raises."""
        store = SupervisorAssignmentStore(storage_path=tmp_path / "assignments.jsonl")
        with pytest.raises(ValueError):
            store.append(None)

    def test_get_by_system_not_found(self, tmp_path):
        """Verify get_by_system returns None for unknown system."""
        store = SupervisorAssignmentStore(storage_path=tmp_path / "assignments.jsonl")
        result = store.get_by_system("unknown_sys")
        assert result is None

    def test_get_by_supervisor(self, tmp_path):
        """Verify get_by_supervisor returns all assignments for supervisor."""
        store = SupervisorAssignmentStore(storage_path=tmp_path / "assignments.jsonl")
        a1 = SupervisorAssignment(
            assignment_id="assign_s1",
            system_id="sys_s1",
            supervisor_id="human_multi",
            role=SupervisorRole.OVERSIGHT,
            scope="system:sys_s1",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        a2 = SupervisorAssignment(
            assignment_id="assign_s2",
            system_id="sys_s2",
            supervisor_id="human_multi",
            role=SupervisorRole.CONTROL,
            scope="system:sys_s2",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        store.append(a1)
        store.append(a2)
        results = store.get_by_supervisor("human_multi")
        assert len(results) == 2

    def test_get_by_role(self, tmp_path):
        """Verify get_by_role returns all assignments with that role."""
        store = SupervisorAssignmentStore(storage_path=tmp_path / "assignments.jsonl")
        a1 = SupervisorAssignment(
            assignment_id="assign_r1",
            system_id="sys_r1",
            supervisor_id="human_r1",
            role=SupervisorRole.EMERGENCY,
            scope="global",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        a2 = SupervisorAssignment(
            assignment_id="assign_r2",
            system_id="sys_r2",
            supervisor_id="human_r2",
            role=SupervisorRole.ADVISORY,
            scope="system:sys_r2",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        store.append(a1)
        store.append(a2)
        emergency = store.get_by_role(SupervisorRole.EMERGENCY)
        assert len(emergency) == 1
        assert emergency[0].role == SupervisorRole.EMERGENCY

    def test_get_assignment_summary(self, tmp_path):
        """Verify summary generation."""
        store = SupervisorAssignmentStore(storage_path=tmp_path / "assignments.jsonl")
        a1 = SupervisorAssignment(
            assignment_id="assign_sum_001",
            system_id="sys_sum_001",
            supervisor_id="human_sum_001",
            role=SupervisorRole.OVERSIGHT,
            scope="system:sys_sum_001",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        a2 = SupervisorAssignment(
            assignment_id="assign_sum_002",
            system_id="sys_sum_002",
            supervisor_id="human_sum_002",
            role=SupervisorRole.OVERSIGHT,
            scope="system:sys_sum_002",
            assigned_at="2026-04-14T00:00:00Z",
            assigned_by="admin",
            valid_from="2026-04-14T00:00:00Z",
            valid_until=None,
        )
        store.append(a1)
        store.append(a2)
        summary = store.get_assignment_summary()
        assert summary["total_assignments"] == 2
        assert summary["role_distribution"]["oversight"] == 2


# ---------------------------------------------------------------------------
# Test: InterventionRecordStore
# ---------------------------------------------------------------------------

class TestInterventionRecordStore:
    """Test the InterventionRecordStore."""

    def test_append_intervention(self, tmp_path):
        """Verify intervention append works."""
        store = InterventionRecordStore(storage_path=tmp_path / "interventions.jsonl")
        intervention = InterventionRecord(
            intervention_id="int_store_001",
            assignment_id="assign_store_001",
            system_id="sys_store_001",
            supervisor_id="human_store_001",
            intervention_type="halt",
            reason="Test halt",
            timestamp="2026-04-14T00:00:00Z",
            prior_state_hash="abc123",
            post_state_hash=None,
            outcome="pending",
        )
        store.append(intervention)
        results = store.get_by_system("sys_store_001")
        assert len(results) == 1
        assert results[0].intervention_type == "halt"

    def test_get_by_type(self, tmp_path):
        """Verify get_by_type returns interventions of that type."""
        store = InterventionRecordStore(storage_path=tmp_path / "interventions.jsonl")
        i1 = InterventionRecord(
            intervention_id="int_t1",
            assignment_id="assign_t1",
            system_id="sys_t1",
            supervisor_id="human_t1",
            intervention_type="override",
            reason="Test override",
            timestamp="2026-04-14T00:00:00Z",
            prior_state_hash="abc",
            post_state_hash=None,
            outcome="executed",
        )
        i2 = InterventionRecord(
            intervention_id="int_t2",
            assignment_id="assign_t2",
            system_id="sys_t2",
            supervisor_id="human_t2",
            intervention_type="halt",
            reason="Test halt",
            timestamp="2026-04-14T00:00:00Z",
            prior_state_hash="def",
            post_state_hash=None,
            outcome="blocked",
        )
        store.append(i1)
        store.append(i2)
        overrides = store.get_by_type("override")
        assert len(overrides) == 1
        assert overrides[0].intervention_type == "override"

    def test_get_intervention_summary(self, tmp_path):
        """Verify summary generation."""
        store = InterventionRecordStore(storage_path=tmp_path / "interventions.jsonl")
        i1 = InterventionRecord(
            intervention_id="int_sum_001",
            assignment_id="assign_sum_001",
            system_id="sys_sum_001",
            supervisor_id="human_sum_001",
            intervention_type="halt",
            reason="Test",
            timestamp="2026-04-14T00:00:00Z",
            prior_state_hash="abc",
            post_state_hash=None,
            outcome="blocked",
        )
        store.append(i1)
        summary = store.get_intervention_summary()
        assert summary["total_interventions"] == 1
        assert summary["type_distribution"]["halt"] == 1


# ---------------------------------------------------------------------------
# Test: SupervisoryEventStore
# ---------------------------------------------------------------------------

class TestSupervisoryEventStore:
    """Test the SupervisoryEventStore."""

    def test_append_event(self, tmp_path):
        """Verify event append works."""
        store = SupervisoryEventStore(storage_path=tmp_path / "events.jsonl")
        event = SupervisoryEvent(
            event_id="evt_store_001",
            event_type="supervisor_assigned",
            system_id="sys_store_001",
            supervisor_id="human_store_001",
            timestamp="2026-04-14T00:00:00Z",
            context={"role": "oversight"},
        )
        store.append(event)
        results = store.get_by_system("sys_store_001")
        assert len(results) == 1
        assert results[0].event_type == "supervisor_assigned"

    def test_get_by_type(self, tmp_path):
        """Verify get_by_type returns events of that type."""
        store = SupervisoryEventStore(storage_path=tmp_path / "events.jsonl")
        e1 = SupervisoryEvent(
            event_id="evt_t1",
            event_type="supervisor_assigned",
            system_id="sys_t1",
            supervisor_id="human_t1",
            timestamp="2026-04-14T00:00:00Z",
            context={},
        )
        e2 = SupervisoryEvent(
            event_id="evt_t2",
            event_type="intervention_triggered",
            system_id="sys_t2",
            supervisor_id="human_t2",
            timestamp="2026-04-14T00:00:00Z",
            context={},
        )
        store.append(e1)
        store.append(e2)
        assigned = store.get_by_type("supervisor_assigned")
        assert len(assigned) == 1


# ---------------------------------------------------------------------------
# Test: SupervisorySystemEngine
# ---------------------------------------------------------------------------

class TestSupervisorySystemEngine:
    """Test the SupervisorySystemEngine."""

    def test_assign_supervisor(self, tmp_path, monkeypatch):
        """Verify supervisor assignment."""
        # Create fresh stores for this test
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        assignment = engine.assign_supervisor(
            system_id="sys_eng_001",
            supervisor_id="human_eng_001",
            role="oversight",
            scope="system:sys_eng_001",
            assigned_by="admin",
        )
        assert assignment.system_id == "sys_eng_001"
        assert assignment.role == SupervisorRole.OVERSIGHT

    def test_assign_invalid_role_raises(self, tmp_path, monkeypatch):
        """Verify invalid role raises SupervisoryError."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        with pytest.raises(SupervisoryError):
            engine.assign_supervisor(
                system_id="sys_eng_002",
                supervisor_id="human_eng_002",
                role="invalid_role",
                scope="system:sys_eng_002",
                assigned_by="admin",
            )

    def test_assign_duplicate_system_raises(self, tmp_path, monkeypatch):
        """Verify duplicate assignment raises."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_dup_001",
            supervisor_id="human_dup_001",
            role="advisory",
            scope="system:sys_dup_001",
            assigned_by="admin",
        )
        with pytest.raises(SupervisoryError):
            engine.assign_supervisor(
                system_id="sys_dup_001",
                supervisor_id="human_dup_002",
                role="oversight",
                scope="system:sys_dup_001",
                assigned_by="admin",
            )

    def test_get_applicable_supervisor(self, tmp_path, monkeypatch):
        """Verify getting applicable supervisor."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_get_001",
            supervisor_id="human_get_001",
            role="control",
            scope="system:sys_get_001",
            assigned_by="admin",
        )
        assignment = engine.get_applicable_supervisor("sys_get_001")
        assert assignment.supervisor_id == "human_get_001"

    def test_get_supervisor_not_found_raises(self, tmp_path, monkeypatch):
        """Verify missing supervisor raises."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        with pytest.raises(SupervisoryError):
            engine.get_applicable_supervisor("sys_unknown")

    def test_trigger_intervention(self, tmp_path, monkeypatch):
        """Verify intervention triggering."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_int_001",
            supervisor_id="human_int_001",
            role="control",
            scope="system:sys_int_001",
            assigned_by="admin",
        )
        intervention = engine.trigger_intervention(
            system_id="sys_int_001",
            intervention_type="halt",
            reason="Safety concern",
            prior_state={"status": "running"},
        )
        assert intervention.intervention_type == "halt"
        assert intervention.outcome == "pending"

    def test_trigger_intervention_invalid_type_raises(self, tmp_path, monkeypatch):
        """Verify invalid intervention type raises."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        with pytest.raises(SupervisoryError):
            engine.trigger_intervention(
                system_id="sys_int_002",
                intervention_type="invalid_type",
                reason="Test",
                prior_state={},
            )

    def test_resolve_intervention(self, tmp_path, monkeypatch):
        """Verify intervention resolution."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_res_001",
            supervisor_id="human_res_001",
            role="control",
            scope="system:sys_res_001",
            assigned_by="admin",
        )
        intervention = engine.trigger_intervention(
            system_id="sys_res_001",
            intervention_type="override",
            reason="Test override",
            prior_state={"status": "running"},
        )
        resolved = engine.resolve_intervention(
            intervention_id=intervention.intervention_id,
            outcome="executed",
            post_state={"status": "overridden"},
        )
        assert resolved.outcome == "executed"

    def test_emergency_halt_requires_emergency_role(self, tmp_path, monkeypatch):
        """Verify emergency halt requires EMERGENCY role."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_emerg_001",
            supervisor_id="human_emerg_001",
            role="oversight",
            scope="system:sys_emerg_001",
            assigned_by="admin",
        )
        with pytest.raises(SupervisoryError):
            engine.emergency_halt(
                system_id="sys_emerg_001",
                reason="Emergency",
            )

    def test_generate_supervisory_report(self, tmp_path, monkeypatch):
        """Verify report generation."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_rep_001",
            supervisor_id="human_rep_001",
            role="control",
            scope="system:sys_rep_001",
            assigned_by="admin",
        )
        report = engine.generate_supervisory_report()
        assert report.total_assignments >= 1

    def test_create_handoff_packet(self, tmp_path, monkeypatch):
        """Verify handoff packet creation."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()
        engine.assign_supervisor(
            system_id="sys_pkt_001",
            supervisor_id="human_pkt_001",
            role="oversight",
            scope="system:sys_pkt_001",
            assigned_by="admin",
        )
        packet = engine.create_handoff_packet(
            system_id="sys_pkt_001",
            pending_operation="model_deploy",
            current_state={"status": "pending"},
            auto_action_on_timeout="halt",
            created_by="system",
        )
        assert packet.pending_operation == "model_deploy"
        assert packet.supervisor_id == "human_pkt_001"


# ---------------------------------------------------------------------------
# Test: Integration
# ---------------------------------------------------------------------------

class TestIntegration:
    """Integration tests for the supervisory system."""

    def test_full_supervisory_workflow(self, tmp_path, monkeypatch):
        """Test complete supervisory workflow: assign -> intervene -> resolve -> report."""
        from src.protocols.runtime.governance import supervisory_store
        monkeypatch.setattr(supervisory_store, '_SUPERVISOR_ASSIGNMENT_STORE',
                           SupervisorAssignmentStore(storage_path=tmp_path / "a.jsonl"))
        monkeypatch.setattr(supervisory_store, '_INTERVENTION_RECORD_STORE',
                           InterventionRecordStore(storage_path=tmp_path / "i.jsonl"))
        monkeypatch.setattr(supervisory_store, '_SUPERVISORY_EVENT_STORE',
                           SupervisoryEventStore(storage_path=tmp_path / "e.jsonl"))

        engine = create_supervisory_system_engine()

        # Step 1: Assign supervisor
        assignment = engine.assign_supervisor(
            system_id="sys_full_001",
            supervisor_id="human_full_001",
            role="control",
            scope="system:sys_full_001",
            assigned_by="admin",
        )
        assert assignment.role == SupervisorRole.CONTROL

        # Step 2: Create handoff packet
        packet = engine.create_handoff_packet(
            system_id="sys_full_001",
            pending_operation="model_deploy",
            current_state={"status": "pending"},
            auto_action_on_timeout="halt",
            created_by="system",
        )
        assert packet.packet_id is not None

        # Step 3: Trigger intervention
        intervention = engine.trigger_intervention(
            system_id="sys_full_001",
            intervention_type="halt",
            reason="Safety review required",
            prior_state={"status": "running"},
        )
        assert intervention.outcome == "pending"

        # Step 4: Resolve intervention
        resolved = engine.resolve_intervention(
            intervention_id=intervention.intervention_id,
            outcome="blocked",
        )
        assert resolved.outcome == "blocked"

        # Step 5: Generate report
        report = engine.generate_supervisory_report()
        assert report.total_assignments >= 1
        assert report.active_interventions >= 0
