# WQ-UNI-110
"""
WQ-UNI-110 — HITRUST CSF 12.b Incident Response Procedure Module Test Suite.

This test suite validates the incident response implementation against
HITRUST CSF 12.b requirements:
  1. Detection phase — WQ-UNI-006/007 integration
  2. Containment phase — Isolation and scope limiting
  3. Eradication phase — Root cause removal
  4. Recovery phase — System restoration
  5. Lessons learned — Post-incident review

Dependencies tested:
  - WQ-UNI-006: Detection inputs from monitoring surfaces (SURF-001..SURF-005)
  - WQ-UNI-007: UCL control violation alerts
  - UCL-014: Evidence references to immutable event log
  - WQ-UNI-096: SEC Reg SCI notification alignment

Test categories:
  - test_schema_types: Frozen dataclass immutability
  - test_detection: Incident creation from WQ-UNI-006/007 inputs
  - test_containment: Containment strategy execution
  - test_eradication: Root cause removal
  - test_recovery: System restoration
  - test_lessons_learned: Post-incident review
  - test_sec_reg_sci: SEC Reg SCI notification deadline tracking
  - test_evidence_binding: UCL-014 evidence integration
  - test_phase_transitions: Valid phase lifecycle
"""

import pytest
from datetime import datetime, timezone, timedelta
from typing import List

from src.protocols.runtime.compliance.incident_response.schema import (
    IncidentPhase,
    IncidentSeverity,
    IncidentCategory,
    IncidentSource,
    EvidenceReference,
    DetectionInput,
    IncidentRecord,
    PhaseAction,
    ContainmentStrategy,
    EradicationRecord,
    RecoveryRecord,
    LessonsLearned,
    IRProcedure,
    IncidentReport,
)
from src.protocols.runtime.compliance.incident_response.engine import (
    IncidentResponseEngine,
    create_hitrust_compliant_engine,
    get_procedure_definition,
    _compute_severity,
    _map_source_to_category,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_detection_input_surf001() -> DetectionInput:
    """WQ-UNI-006 SURF-001 detection input (runpack file integrity drift)."""
    return DetectionInput(
        input_id="det-001",
        source=IncidentSource.WQ_UNI_006_SURF_001,
        source_alert_id="drift-alert-001",
        detected_at=datetime.now(timezone.utc).isoformat(),
        surface_id="SURF-001",
        control_id=None,
        description="SHA-256 mismatch detected in runpack file runtime/state/events.py",
        raw_payload={"file": "runtime/state/events.py", "expected_hash": "abc123", "actual_hash": "def456"},
    )


@pytest.fixture
def sample_detection_input_ucl_violation() -> DetectionInput:
    """WQ-UNI-007 UCL control violation detection input."""
    return DetectionInput(
        input_id="det-002",
        source=IncidentSource.WQ_UNI_007_UCL,
        source_alert_id="ucl-violation-001",
        detected_at=datetime.now(timezone.utc).isoformat(),
        surface_id=None,
        control_id="UCL-001",
        description="Cryptographic integrity failure detected - unsigned audit event",
        raw_payload={"control_id": "UCL-001", "violation_type": "cryptographic_failure"},
    )


@pytest.fixture
def sample_evidence() -> EvidenceReference:
    """Sample UCL-014 evidence reference."""
    return EvidenceReference(
        evidence_id="evid-001",
        event_type="drift_detected",
        event_timestamp=datetime.now(timezone.utc).isoformat(),
        log_path="runtime.state.immutable_event_log/2026/04/14/drift-001.json",
        content_hash="sha256:abc123def456...",
        description="Drift detection event from SURF-001",
    )


@pytest.fixture
def sample_phase_action() -> PhaseAction:
    """Sample phase action record."""
    return PhaseAction(
        action_id="action-001",
        incident_id="incident-001",
        phase=IncidentPhase.CONTAINMENT,
        action_type="isolate_system",
        description="Isolated affected system from network",
        performed_by="responder-001",
        performed_at=datetime.now(timezone.utc).isoformat(),
        outcome="success",
        evidence_created=None,
        notes="System isolated pending investigation",
    )


@pytest.fixture
def engine() -> IncidentResponseEngine:
    """Create a fresh IncidentResponseEngine instance."""
    return IncidentResponseEngine()


# ---------------------------------------------------------------------------
# Test Schema Types - Immutability
# ---------------------------------------------------------------------------

class TestSchemaImmutability:
    """Test that all schema types are frozen (immutable)."""

    def test_incident_record_is_frozen(self):
        """IncidentRecord should be frozen - no mutation after creation."""
        record = IncidentRecord(
            incident_id="test-001",
            title="Test Incident",
            description="Test description",
            category=IncidentCategory.CONTROL_VIOLATION,
            severity=IncidentSeverity.HIGH,
            current_phase=IncidentPhase.DETECTION,
            detected_at=datetime.now(timezone.utc).isoformat(),
            created_at=datetime.now(timezone.utc).isoformat(),
            updated_at=datetime.now(timezone.utc).isoformat(),
            detection_inputs=(),
            evidence=(),
            assigned_responder="responder-001",
            escalation_level=0,
            sec_reg_sci_flag=False,
            ucl_014_binding="binding-001",
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            record.title = "Modified Title"

    def test_evidence_reference_is_frozen(self):
        """EvidenceReference should be frozen."""
        evidence = EvidenceReference(
            evidence_id="evid-001",
            event_type="test_event",
            event_timestamp=datetime.now(timezone.utc).isoformat(),
            log_path="test/path.json",
            content_hash="sha256:test",
            description="Test evidence",
        )
        with pytest.raises(Exception):
            evidence.description = "Modified description"

    def test_detection_input_is_frozen(self):
        """DetectionInput should be frozen."""
        det_input = DetectionInput(
            input_id="det-001",
            source=IncidentSource.WQ_UNI_006_SURF_001,
            source_alert_id="alert-001",
            detected_at=datetime.now(timezone.utc).isoformat(),
            surface_id="SURF-001",
            control_id=None,
            description="Test detection",
            raw_payload={},
        )
        with pytest.raises(Exception):
            det_input.description = "Modified description"

    def test_lessons_learned_is_frozen(self):
        """LessonsLearned should be frozen."""
        lessons = LessonsLearned(
            lessons_id="lessons-001",
            incident_id="incident-001",
            review_date=datetime.now(timezone.utc).isoformat(),
            participants=("participant-001",),
            what_worked=("Good communication",),
            what_failed=("Slow escalation",),
            gaps_identified=("Missing runbook",),
            procedure_updates=("Update escalation procedure",),
            training_needs=("Incident response training",),
            preventive_measures=("Add monitoring",),
            sec_reg_sci_notification=False,
            sec_notification_date=None,
            ucl_014_evidence_refs=(),
        )
        with pytest.raises(Exception):
            lessons.review_date = "modified"


# ---------------------------------------------------------------------------
# Test Detection Phase - WQ-UNI-006/007 Integration
# ---------------------------------------------------------------------------

class TestDetectionPhase:
    """Test incident detection from WQ-UNI-006/007 inputs."""

    def test_detect_from_surf001_drift(self, engine, sample_detection_input_surf001):
        """Test incident creation from WQ-UNI-006 SURF-001 drift detection."""
        incident = engine.detect(
            title="Runpack File Integrity Drift",
            description="SHA-256 mismatch detected in critical runtime file",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        assert incident.incident_id is not None
        assert incident.category == IncidentCategory.DRIFT_DETECTED
        assert incident.severity == IncidentSeverity.MEDIUM
        assert incident.current_phase == IncidentPhase.DETECTION
        assert len(incident.detection_inputs) == 1
        assert incident.detection_inputs[0].source == IncidentSource.WQ_UNI_006_SURF_001
        assert incident.detection_inputs[0].surface_id == "SURF-001"

    def test_detect_from_ucl_violation(self, engine, sample_detection_input_ucl_violation):
        """Test incident creation from WQ-UNI-007 UCL control violation."""
        incident = engine.detect(
            title="Cryptographic Integrity Failure",
            description="Unsigned audit event detected",
            detection_inputs=[sample_detection_input_ucl_violation],
            assigned_responder="responder-001",
        )

        assert incident.category == IncidentCategory.CONTROL_VIOLATION
        assert incident.severity == IncidentSeverity.HIGH
        assert incident.detection_inputs[0].control_id == "UCL-001"

    def test_detect_with_multiple_inputs(self, engine, sample_detection_input_surf001, sample_detection_input_ucl_violation):
        """Test incident creation with multiple detection inputs."""
        incident = engine.detect(
            title="Multi-Surface Incident",
            description="Correlated detection from multiple surfaces",
            detection_inputs=[sample_detection_input_surf001, sample_detection_input_ucl_violation],
            assigned_responder="responder-001",
        )

        assert len(incident.detection_inputs) == 2

    def test_detect_with_sec_reg_sci_flag(self, engine, sample_detection_input_surf001):
        """Test incident creation with SEC Reg SCI notification flag."""
        incident = engine.detect(
            title="Major SCI Event",
            description="System-wide disruption requiring SEC notification",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            sec_reg_sci_flag=True,
        )

        assert incident.sec_reg_sci_flag is True
        assert incident.category == IncidentCategory.REGULATORY_NOTIFICATION
        assert incident.severity == IncidentSeverity.CRITICAL

    def test_detect_requires_at_least_one_input(self, engine):
        """Test that detect() requires at least one detection input."""
        with pytest.raises(ValueError, match="At least one detection_input"):
            engine.detect(
                title="Test",
                description="Test",
                detection_inputs=[],
                assigned_responder="responder-001",
            )

    def test_detect_with_evidence_binding(self, engine, sample_detection_input_surf001, sample_evidence):
        """Test incident creation with UCL-014 evidence references."""
        incident = engine.detect(
            title="Incident with Evidence",
            description="Incident with initial evidence",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            initial_evidence=[sample_evidence],
        )

        assert len(incident.evidence) == 1
        assert incident.evidence[0].evidence_id == "evid-001"
        # UCL-014 binding is a UUID reference; evidence contains the actual log path
        assert incident.ucl_014_binding.startswith("incident:")
        assert "runtime.state.immutable_event_log" in incident.evidence[0].log_path


# ---------------------------------------------------------------------------
# Test Containment Phase
# ---------------------------------------------------------------------------

class TestContainmentPhase:
    """Test incident containment strategies."""

    def test_contain_success(self, engine, sample_detection_input_surf001):
        """Test successful containment execution."""
        incident = engine.detect(
            title="Test Incident",
            description="Test description",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        action = PhaseAction(
            action_id="action-001",
            incident_id=incident.incident_id,
            phase=IncidentPhase.CONTAINMENT,
            action_type="isolate_system",
            description="Isolated affected system",
            performed_by="responder-001",
            performed_at=datetime.now(timezone.utc).isoformat(),
            outcome="success",
            evidence_created=None,
        )

        containment = engine.contain(
            incident_id=incident.incident_id,
            scope="Affected runtime systems",
            isolation_method="network_segment",
            performed_by="responder-001",
            actions=[action],
            effectiveness=0.9,
        )

        assert containment.strategy_id is not None
        assert containment.incident_id == incident.incident_id
        assert containment.isolation_method == "network_segment"
        assert containment.effectiveness == 0.9
        assert len(containment.actions_taken) == 1

        # Verify incident phase updated
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.CONTAINMENT

    def test_contain_invalid_phase(self, engine, sample_detection_input_surf001):
        """Test containment fails if incident not in DETECTION phase."""
        incident = engine.detect(
            title="Test Incident",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Manually advance phase to simulate invalid state
        engine._incidents[incident.incident_id] = incident.__class__(
            incident_id=incident.incident_id,
            title=incident.title,
            description=incident.description,
            category=incident.category,
            severity=incident.severity,
            current_phase=IncidentPhase.ERADICATION,  # Wrong phase
            detected_at=incident.detected_at,
            created_at=incident.created_at,
            updated_at=incident.updated_at,
            detection_inputs=incident.detection_inputs,
            evidence=incident.evidence,
            assigned_responder=incident.assigned_responder,
            escalation_level=incident.escalation_level,
            sec_reg_sci_flag=incident.sec_reg_sci_flag,
            ucl_014_binding=incident.ucl_014_binding,
        )

        with pytest.raises(ValueError, match="expected detection"):
            engine.contain(
                incident_id=incident.incident_id,
                scope="test",
                isolation_method="test",
                performed_by="responder-001",
                actions=[],
            )

    def test_contain_unknown_incident(self, engine):
        """Test containment fails for unknown incident ID."""
        with pytest.raises(ValueError, match="not found"):
            engine.contain(
                incident_id="unknown-001",
                scope="test",
                isolation_method="test",
                performed_by="responder-001",
                actions=[],
            )


# ---------------------------------------------------------------------------
# Test Eradication Phase
# ---------------------------------------------------------------------------

class TestEradicationPhase:
    """Test incident eradication execution."""

    def test_eradicate_success(self, engine, sample_detection_input_surf001):
        """Test successful eradication execution."""
        incident = engine.detect(
            title="Test Incident",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Advance to CONTAINMENT
        engine.contain(
            incident_id=incident.incident_id,
            scope="test",
            isolation_method="network_segment",
            performed_by="responder-001",
            actions=[],
        )

        action = PhaseAction(
            action_id="action-002",
            incident_id=incident.incident_id,
            phase=IncidentPhase.ERADICATION,
            action_type="remove_malicious_code",
            description="Removed unauthorized code from runpack",
            performed_by="technical-lead-001",
            performed_at=datetime.now(timezone.utc).isoformat(),
            outcome="success",
            evidence_created=None,
        )

        eradication = engine.eradicate(
            incident_id=incident.incident_id,
            root_cause="Unauthorized code modification in runpack",
            threat_removed="Malicious code removed from runtime file",
            verification="SHA-256 hash verified against known-good baseline",
            performed_by="technical-lead-001",
            actions=[action],
            verified_by="verifier-001",
        )

        assert eradication.eradication_id is not None
        assert eradication.root_cause == "Unauthorized code modification in runpack"
        assert eradication.verified_by == "verifier-001"

        # Verify incident phase updated
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.ERADICATION


# ---------------------------------------------------------------------------
# Test Recovery Phase
# ---------------------------------------------------------------------------

class TestRecoveryPhase:
    """Test incident recovery execution."""

    def test_recovery_success(self, engine, sample_detection_input_surf001):
        """Test successful recovery execution."""
        incident = engine.detect(
            title="Test Incident",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Advance through CONTAINMENT and ERADICATION
        engine.contain(
            incident_id=incident.incident_id,
            scope="test",
            isolation_method="network_segment",
            performed_by="responder-001",
            actions=[],
        )

        engine.eradicate(
            incident_id=incident.incident_id,
            root_cause="test root cause",
            threat_removed="test threat",
            verification="verified",
            performed_by="technical-lead",
            actions=[],
            verified_by="verifier-001",
        )

        action = PhaseAction(
            action_id="action-003",
            incident_id=incident.incident_id,
            phase=IncidentPhase.RECOVERY,
            action_type="restore_from_backup",
            description="Restored system from known-good backup",
            performed_by="responder-001",
            performed_at=datetime.now(timezone.utc).isoformat(),
            outcome="success",
            evidence_created=None,
        )

        recovery = engine.recover(
            incident_id=incident.incident_id,
            systems_restored=["runtime-state", "audit-log"],
            integrity_verified=True,
            performed_by="responder-001",
            actions=[action],
            monitoring_enhanced=True,
            verified_by="verifier-001",
        )

        assert recovery.recovery_id is not None
        assert len(recovery.systems_restored) == 2
        assert recovery.integrity_verified is True
        assert recovery.monitoring_enhanced is True

        # Verify incident phase updated
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.RECOVERY


# ---------------------------------------------------------------------------
# Test Lessons Learned Phase
# ---------------------------------------------------------------------------

class TestLessonsLearnedPhase:
    """Test post-incident lessons learned."""

    def test_lessons_learned_success(self, engine, sample_detection_input_surf001):
        """Test successful lessons learned capture."""
        incident = engine.detect(
            title="Test Incident",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Advance through all phases
        engine.contain(
            incident_id=incident.incident_id,
            scope="test",
            isolation_method="network_segment",
            performed_by="responder-001",
            actions=[],
        )

        engine.eradicate(
            incident_id=incident.incident_id,
            root_cause="test root cause",
            threat_removed="test threat",
            verification="verified",
            performed_by="technical-lead",
            actions=[],
            verified_by="verifier-001",
        )

        engine.recover(
            incident_id=incident.incident_id,
            systems_restored=["runtime-state"],
            integrity_verified=True,
            performed_by="responder-001",
            actions=[],
            monitoring_enhanced=True,
            verified_by="verifier-001",
        )

        lessons = engine.lessons_learned(
            incident_id=incident.incident_id,
            participants=["incident-commander", "technical-lead", "responder-001"],
            what_worked=["Quick detection", "Effective containment"],
            what_failed=["Slow escalation", "Missing runbook"],
            gaps_identified=["No automated containment", "Insufficient monitoring"],
            procedure_updates=["Update escalation procedure", "Add containment runbook"],
            training_needs=["Incident response training for responders"],
            preventive_measures=["Add integrity monitoring", "Implement automated containment"],
            sec_reg_sci_notification=False,
        )

        assert lessons.lessons_id is not None
        assert len(lessons.participants) == 3
        assert len(lessons.what_worked) == 2
        assert len(lessons.gaps_identified) == 2
        assert lessons.sec_reg_sci_notification is False

        # Verify incident phase updated
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.LESSONS_LEARNED

    def test_lessons_learned_with_sec_notification(self, engine, sample_detection_input_surf001):
        """Test lessons learned with SEC Reg SCI notification recorded."""
        incident = engine.detect(
            title="Major SCI Event",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            sec_reg_sci_flag=True,
        )

        # Advance through phases
        engine.contain(incident.incident_id, "test", "test", "responder-001", [])
        engine.eradicate(incident.incident_id, "test", "test", "verified", "tech-lead", [], "verifier-001")
        engine.recover(incident.incident_id, ["system"], True, "responder-001", [], True, "verifier-001")

        sec_notification_date = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()

        lessons = engine.lessons_learned(
            incident_id=incident.incident_id,
            participants=["incident-commander"],
            what_worked=[],
            what_failed=[],
            gaps_identified=[],
            procedure_updates=[],
            training_needs=[],
            preventive_measures=[],
            sec_reg_sci_notification=True,
            sec_notification_date=sec_notification_date,
        )

        assert lessons.sec_reg_sci_notification is True
        assert lessons.sec_notification_date == sec_notification_date


# ---------------------------------------------------------------------------
# Test SEC Reg SCI Notification Alignment
# ---------------------------------------------------------------------------

class TestSECRegSCINotification:
    """Test SEC Reg SCI notification deadline tracking (WQ-UNI-096 alignment)."""

    def test_sec_deadline_tracking(self, engine, sample_detection_input_surf001):
        """Test SEC Reg SCI notification deadline computation."""
        incident = engine.detect(
            title="Major SCI Event",
            description="System-wide disruption",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            sec_reg_sci_flag=True,
        )

        status = engine.check_sec_reg_sci_deadline(incident.incident_id)

        assert status["requires_notification"] is True
        assert status["deadline"] is not None
        assert status["hours_remaining"] is not None
        assert status["status"] == "pending"

    def test_sec_deadline_not_required(self, engine, sample_detection_input_surf001):
        """Test SEC deadline check for non-SCI incident."""
        incident = engine.detect(
            title="Minor Incident",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            sec_reg_sci_flag=False,
        )

        status = engine.check_sec_reg_sci_deadline(incident.incident_id)

        assert status["requires_notification"] is False
        assert status["status"] == "not_required"

    def test_sec_deadline_completed(self, engine, sample_detection_input_surf001):
        """Test SEC deadline status after notification completed."""
        incident = engine.detect(
            title="Major SCI Event",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            sec_reg_sci_flag=True,
        )

        # Advance through all phases and record SEC notification
        engine.contain(incident.incident_id, "test", "test", "responder-001", [])
        engine.eradicate(incident.incident_id, "test", "test", "verified", "tech-lead", [], "verifier-001")
        engine.recover(incident.incident_id, ["system"], True, "responder-001", [], True, "verifier-001")

        engine.lessons_learned(
            incident_id=incident.incident_id,
            participants=[],
            what_worked=[],
            what_failed=[],
            gaps_identified=[],
            procedure_updates=[],
            training_needs=[],
            preventive_measures=[],
            sec_reg_sci_notification=True,
            sec_notification_date=datetime.now(timezone.utc).isoformat(),
        )

        status = engine.check_sec_reg_sci_deadline(incident.incident_id)
        assert status["status"] == "completed"


# ---------------------------------------------------------------------------
# Test Evidence Binding (UCL-014)
# ---------------------------------------------------------------------------

class TestEvidenceBinding:
    """Test UCL-014 evidence integration."""

    def test_evidence_reference_creation(self, sample_evidence):
        """Test EvidenceReference creation with UCL-014 binding."""
        assert "immutable_event_log" in sample_evidence.log_path
        assert sample_evidence.content_hash.startswith("sha256:")

    def test_incident_evidence_aggregation(self, engine, sample_detection_input_surf001, sample_evidence):
        """Test incident aggregates multiple evidence references."""
        evidence2 = EvidenceReference(
            evidence_id="evid-002",
            event_type="control_violation",
            event_timestamp=datetime.now(timezone.utc).isoformat(),
            log_path="runtime.state.immutable_event_log/2026/04/14/violation-001.json",
            content_hash="sha256:xyz789...",
            description="Control violation event",
        )

        incident = engine.detect(
            title="Incident with Evidence",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            initial_evidence=[sample_evidence, evidence2],
        )

        assert len(incident.evidence) == 2
        assert incident.evidence[0].evidence_id == "evid-001"
        assert incident.evidence[1].evidence_id == "evid-002"


# ---------------------------------------------------------------------------
# Test Phase Transitions
# ---------------------------------------------------------------------------

class TestPhaseTransitions:
    """Test valid incident phase lifecycle transitions."""

    def test_full_lifecycle(self, engine, sample_detection_input_surf001):
        """Test complete incident lifecycle through all phases."""
        incident = engine.detect(
            title="Full Lifecycle Test",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )
        assert incident.current_phase == IncidentPhase.DETECTION

        engine.contain(incident.incident_id, "test", "test", "responder-001", [])
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.CONTAINMENT

        engine.eradicate(incident.incident_id, "test", "test", "verified", "tech-lead", [], "verifier-001")
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.ERADICATION

        engine.recover(incident.incident_id, ["system"], True, "responder-001", [], True, "verifier-001")
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.RECOVERY

        engine.lessons_learned(
            incident_id=incident.incident_id,
            participants=[],
            what_worked=[],
            what_failed=[],
            gaps_identified=[],
            procedure_updates=[],
            training_needs=[],
            preventive_measures=[],
            sec_reg_sci_notification=False,
        )
        updated = engine.get_incident(incident.incident_id)
        assert updated.current_phase == IncidentPhase.LESSONS_LEARNED

    def test_list_incidents_by_phase(self, engine, sample_detection_input_surf001):
        """Test filtering incidents by phase."""
        # Create incident in DETECTION
        engine.detect(
            title="Detection Phase",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Create incident in CONTAINMENT
        incident2 = engine.detect(
            title="Containment Phase",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )
        engine.contain(incident2.incident_id, "test", "test", "responder-001", [])

        detection_incidents = engine.list_incidents(phase=IncidentPhase.DETECTION)
        containment_incidents = engine.list_incidents(phase=IncidentPhase.CONTAINMENT)

        assert len(detection_incidents) == 1
        assert len(containment_incidents) == 1

    def test_list_incidents_by_severity(self, engine, sample_detection_input_surf001, sample_detection_input_ucl_violation):
        """Test filtering incidents by severity."""
        # Create MEDIUM severity incident (drift)
        engine.detect(
            title="Drift Incident",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Create HIGH severity incident (UCL violation)
        engine.detect(
            title="UCL Violation Incident",
            description="Test",
            detection_inputs=[sample_detection_input_ucl_violation],
            assigned_responder="responder-001",
        )

        medium_incidents = engine.list_incidents(severity=IncidentSeverity.MEDIUM)
        high_incidents = engine.list_incidents(severity=IncidentSeverity.HIGH)

        assert len(medium_incidents) == 1
        assert len(high_incidents) == 1


# ---------------------------------------------------------------------------
# Test Incident Report Generation
# ---------------------------------------------------------------------------

class TestIncidentReport:
    """Test incident report generation."""

    def test_generate_report_full_lifecycle(self, engine, sample_detection_input_surf001):
        """Test report generation after full incident lifecycle."""
        incident = engine.detect(
            title="Report Test Incident",
            description="Test incident for report generation",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )

        # Advance through all phases
        engine.contain(incident.incident_id, "test scope", "network_segment", "responder-001", [])
        engine.eradicate(incident.incident_id, "root cause", "threat removed", "verified", "tech-lead", [], "verifier-001")
        engine.recover(incident.incident_id, ["system-1", "system-2"], True, "responder-001", [], True, "verifier-001")
        engine.lessons_learned(
            incident_id=incident.incident_id,
            participants=["participant-1"],
            what_worked=["good response"],
            what_failed=["slow escalation"],
            gaps_identified=["missing runbook"],
            procedure_updates=["update procedure"],
            training_needs=["training needed"],
            preventive_measures=["add monitoring"],
            sec_reg_sci_notification=False,
        )

        report = engine.generate_report(incident.incident_id, generated_by="reporter-001")

        assert report is not None
        assert report.report_id is not None
        assert report.incident.incident_id == incident.incident_id
        assert report.containment is not None
        assert report.eradication is not None
        assert report.recovery is not None
        assert report.lessons_learned is not None
        assert len(report.timeline) > 0
        assert report.classification == "INTERNAL"

    def test_generate_report_sec_reg_sci_classification(self, engine, sample_detection_input_surf001):
        """Test report classification for SEC Reg SCI incidents."""
        incident = engine.detect(
            title="Major SCI Event",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
            sec_reg_sci_flag=True,
        )

        # Minimal advancement to allow report generation
        engine.contain(incident.incident_id, "test", "test", "responder-001", [])

        report = engine.generate_report(incident.incident_id, generated_by="reporter-001")

        assert report.classification == "REGULATORY_SENSITIVE"

    def test_generate_report_unknown_incident(self, engine):
        """Test report generation for unknown incident returns None."""
        report = engine.generate_report("unknown-001", generated_by="reporter-001")
        assert report is None


# ---------------------------------------------------------------------------
# Test Helper Functions
# ---------------------------------------------------------------------------

class TestHelperFunctions:
    """Test internal helper functions."""

    def test_compute_severity_critical_for_sec_flag(self):
        """Test severity is CRITICAL when SEC Reg SCI flag is True."""
        severity = _compute_severity(
            IncidentCategory.DRIFT_DETECTED,
            IncidentSource.WQ_UNI_006_SURF_001,
            sec_reg_sci_flag=True,
        )
        assert severity == IncidentSeverity.CRITICAL

    def test_compute_severity_critical_for_data_breach(self):
        """Test severity is CRITICAL for data breach category."""
        severity = _compute_severity(
            IncidentCategory.DATA_BREACH,
            IncidentSource.MANUAL_REPORT,
            sec_reg_sci_flag=False,
        )
        assert severity == IncidentSeverity.CRITICAL

    def test_compute_severity_high_for_unauthorized_access(self):
        """Test severity is HIGH for unauthorized access."""
        severity = _compute_severity(
            IncidentCategory.UNAUTHORIZED_ACCESS,
            IncidentSource.UCL_014_AUDIT,
            sec_reg_sci_flag=False,
        )
        assert severity == IncidentSeverity.HIGH

    def test_map_source_to_category(self):
        """Test source to category mapping."""
        assert _map_source_to_category(IncidentSource.WQ_UNI_006_SURF_001) == IncidentCategory.DRIFT_DETECTED
        assert _map_source_to_category(IncidentSource.WQ_UNI_007_UCL) == IncidentCategory.CONTROL_VIOLATION
        assert _map_source_to_category(IncidentSource.REGULATORY_INQUIRY) == IncidentCategory.REGULATORY_NOTIFICATION


# ---------------------------------------------------------------------------
# Test Convenience Functions
# ---------------------------------------------------------------------------

class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_create_hitrust_compliant_engine(self):
        """Test create_hitrust_compliant_engine() creates configured engine."""
        engine = create_hitrust_compliant_engine()
        assert engine is not None
        assert engine.get_procedure() is not None

    def test_get_procedure_definition(self):
        """Test get_procedure_definition() returns valid procedure."""
        procedure = get_procedure_definition()
        assert procedure.procedure_id == "hitrust-ir-procedure-12b"
        assert len(procedure.phases) == 5  # All 5 HITRUST phases
        assert "detection" in [p["phase"] for p in procedure.phases]
        assert "containment" in [p["phase"] for p in procedure.phases]
        assert "eradication" in [p["phase"] for p in procedure.phases]
        assert "recovery" in [p["phase"] for p in procedure.phases]
        assert "lessons_learned" in [p["phase"] for p in procedure.phases]


# ---------------------------------------------------------------------------
# Test To-Dict Serialization
# ---------------------------------------------------------------------------

class TestSerialization:
    """Test to_dict() serialization for all schema types."""

    def test_incident_record_to_dict(self, sample_detection_input_surf001):
        """Test IncidentRecord.to_dict() serialization."""
        record = IncidentRecord(
            incident_id="test-001",
            title="Test Incident",
            description="Test description",
            category=IncidentCategory.CONTROL_VIOLATION,
            severity=IncidentSeverity.HIGH,
            current_phase=IncidentPhase.DETECTION,
            detected_at=datetime.now(timezone.utc).isoformat(),
            created_at=datetime.now(timezone.utc).isoformat(),
            updated_at=datetime.now(timezone.utc).isoformat(),
            detection_inputs=(sample_detection_input_surf001,),
            evidence=(),
            assigned_responder="responder-001",
            escalation_level=0,
            sec_reg_sci_flag=False,
            ucl_014_binding="binding-001",
        )

        d = record.to_dict()
        assert d["incident_id"] == "test-001"
        assert d["category"] == "control_violation"
        assert d["severity"] == "high"
        assert d["current_phase"] == "detection"
        assert len(d["detection_inputs"]) == 1

    def test_evidence_reference_to_dict(self, sample_evidence):
        """Test EvidenceReference.to_dict() serialization."""
        d = sample_evidence.to_dict()
        assert d["evidence_id"] == "evid-001"
        assert d["log_path"] == "runtime.state.immutable_event_log/2026/04/14/drift-001.json"

    def test_detection_input_to_dict(self, sample_detection_input_surf001):
        """Test DetectionInput.to_dict() serialization."""
        d = sample_detection_input_surf001.to_dict()
        assert d["source"] == "wq_uni_006_surf_001"
        assert d["surface_id"] == "SURF-001"

    def test_lessons_learned_to_dict(self):
        """Test LessonsLearned.to_dict() serialization."""
        lessons = LessonsLearned(
            lessons_id="lessons-001",
            incident_id="incident-001",
            review_date=datetime.now(timezone.utc).isoformat(),
            participants=("p1", "p2"),
            what_worked=("good",),
            what_failed=("bad",),
            gaps_identified=("gap",),
            procedure_updates=("update",),
            training_needs=("training",),
            preventive_measures=("prevent",),
            sec_reg_sci_notification=False,
            sec_notification_date=None,
            ucl_014_evidence_refs=("evid-001",),
        )
        d = lessons.to_dict()
        assert d["lessons_id"] == "lessons-001"
        assert len(d["participants"]) == 2
        assert d["ucl_014_evidence_refs"] == ["evid-001"]

    def test_incident_report_to_dict(self, engine, sample_detection_input_surf001):
        """Test IncidentReport.to_dict() serialization."""
        incident = engine.detect(
            title="Test",
            description="Test",
            detection_inputs=[sample_detection_input_surf001],
            assigned_responder="responder-001",
        )
        engine.contain(incident.incident_id, "test", "test", "responder-001", [])

        report = engine.generate_report(incident.incident_id, generated_by="reporter-001")
        d = report.to_dict()

        assert d["report_id"] is not None
        assert d["incident"]["incident_id"] == incident.incident_id
        assert d["classification"] == "INTERNAL"
