"""
Tests for WQ-UNI-103 — ISO 42001 Clause 7.2/7.3 Personnel Competence & Awareness.

Covers:
  - CompetenceArea enum values are correct
  - TrainingStatus enum values are correct
  - PersonnelLevel enum values are correct
  - PersonnelRole frozen dataclass with all fields
  - CompetenceRecord frozen dataclass with all fields
  - AwarenessTraining frozen dataclass with all fields
  - AwarenessProgram frozen dataclass with all fields
  - PersonnelCompetenceStore role registration and lookup
  - PersonnelCompetenceStore competence record persistence
  - PersonnelCompetenceStore awareness program registration
  - PersonnelCompetenceStore awareness training persistence
  - PersonnelCompetenceEngine.define_competence_requirements()
  - PersonnelCompetenceEngine.record_competence()
  - PersonnelCompetenceEngine.create_awareness_program()
  - PersonnelCompetenceEngine.track_training_completion()
  - PersonnelCompetenceEngine.get_competence_gaps()
  - PersonnelCompetenceEngine.is_personnel_competent_for_role()
  - PersonnelCompetenceEngine.has_required_awareness()
  - All to_dict() methods are complete
  - UCL control traceability present on all records
  - ISO8601 UTC timestamps on all records
  - Thread safety of PersonnelCompetenceStore
"""

from __future__ import annotations

import pytest
import threading

from src.protocols.runtime.compliance.iso_42001.personnel_competence import (
    AwarenessProgram,
    AwarenessTraining,
    CompetenceArea,
    CompetenceRecord,
    PersonnelCompetenceEngine,
    PersonnelCompetenceStore,
    PersonnelLevel,
    PersonnelRole,
    TrainingStatus,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_store() -> PersonnelCompetenceStore:
    """Create a fresh PersonnelCompetenceStore."""
    return PersonnelCompetenceStore()


def _make_engine(store: PersonnelCompetenceStore) -> PersonnelCompetenceEngine:
    """Create a PersonnelCompetenceEngine with the given store."""
    return PersonnelCompetenceEngine(store)


def _make_role() -> PersonnelRole:
    """Create a sample PersonnelRole for testing."""
    from datetime import datetime, timezone
    return PersonnelRole(
        role_id="ai_operator_001",
        role_name="AI System Operator",
        required_competence=(
            (CompetenceArea.ai_governance, PersonnelLevel.practitioner),
            (CompetenceArea.risk_management, PersonnelLevel.foundational),
        ),
        description="Operates AI systems under governance framework",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def _make_competence_record(
    personnel_id: str = "pers-001",
    role_id: str = "ai_operator_001",
) -> CompetenceRecord:
    """Create a sample CompetenceRecord for testing."""
    from datetime import datetime, timezone
    return CompetenceRecord(
        record_id="rec-001",
        personnel_id=personnel_id,
        role_id=role_id,
        competence_area=CompetenceArea.ai_governance,
        demonstrated_level=PersonnelLevel.practitioner,
        evidence_type="certification",
        evidence_ref="CERT-AI-001",
        ucl_control_id="UCL-ISO42001-001",
        valid_from="2026-01-01",
        valid_until="2027-01-01",
        recorded_at=datetime.now(timezone.utc).isoformat(),
    )


def _make_awareness_program() -> AwarenessProgram:
    """Create a sample AwarenessProgram for testing."""
    from datetime import datetime, timezone
    return AwarenessProgram(
        program_id="prog-001",
        program_name="AI Governance Awareness",
        curriculum=(
            "AI Policy Overview",
            "Risk Management Basics",
            "Ethics in AI",
            "Incident Reporting",
        ),
        required_for_roles=("ai_operator_001", "ai_validator_001"),
        duration_minutes=60,
        assessment_required=True,
        validity_period_days=365,
        framework_id="ISO42001-AI",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def _make_awareness_training(
    personnel_id: str = "pers-001",
    program_id: str = "prog-001",
    status: TrainingStatus = TrainingStatus.completed,
) -> AwarenessTraining:
    """Create a sample AwarenessTraining for testing."""
    from datetime import datetime, timezone
    return AwarenessTraining(
        training_id="train-001",
        personnel_id=personnel_id,
        training_name=program_id,
        training_type="awareness",
        status=status,
        score=0.85 if status == TrainingStatus.completed else None,
        ucl_control_id="UCL-ISO42001-AWARENESS-001",
        completed_at=datetime.now(timezone.utc).isoformat() if status == TrainingStatus.completed else None,
        expires_at=None,
        recorded_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class TestCompetenceAreaEnum:
    """Test CompetenceArea enum values."""

    def test_all_areas_defined(self) -> None:
        """Verify all competence areas are defined."""
        assert CompetenceArea.ai_governance.value == "ai_governance"
        assert CompetenceArea.model_validation.value == "model_validation"
        assert CompetenceArea.risk_management.value == "risk_management"
        assert CompetenceArea.ethics.value == "ethics"

    def test_competence_area_count(self) -> None:
        """Verify expected number of competence areas."""
        assert len(list(CompetenceArea)) == 4


class TestTrainingStatusEnum:
    """Test TrainingStatus enum values."""

    def test_all_statuses_defined(self) -> None:
        """Verify all training statuses are defined."""
        assert TrainingStatus.not_started.value == "not_started"
        assert TrainingStatus.in_progress.value == "in_progress"
        assert TrainingStatus.completed.value == "completed"
        assert TrainingStatus.expired.value == "expired"

    def test_training_status_count(self) -> None:
        """Verify expected number of training statuses."""
        assert len(list(TrainingStatus)) == 4


class TestPersonnelLevelEnum:
    """Test PersonnelLevel enum values."""

    def test_all_levels_defined(self) -> None:
        """Verify all personnel levels are defined."""
        assert PersonnelLevel.foundational.value == "foundational"
        assert PersonnelLevel.practitioner.value == "practitioner"
        assert PersonnelLevel.expert.value == "expert"

    def test_personnel_level_count(self) -> None:
        """Verify expected number of personnel levels."""
        assert len(list(PersonnelLevel)) == 3


# ---------------------------------------------------------------------------
# PersonnelRole dataclass
# ---------------------------------------------------------------------------

class TestPersonnelRole:
    """Test PersonnelRole frozen dataclass."""

    def test_role_creation(self) -> None:
        """Test PersonnelRole can be created with all fields."""
        role = _make_role()
        assert role.role_id == "ai_operator_001"
        assert role.role_name == "AI System Operator"
        assert len(role.required_competence) == 2
        assert role.description == "Operates AI systems under governance framework"
        assert role.created_at  # non-empty timestamp

    def test_role_is_frozen(self) -> None:
        """Test PersonnelRole is immutable."""
        role = _make_role()
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            role.role_id = "new_id"  # type: ignore

    def test_get_required_level_returns_correct_level(self) -> None:
        """Test get_required_level returns the correct level for an area."""
        role = _make_role()
        level = role.get_required_level(CompetenceArea.ai_governance)
        assert level == PersonnelLevel.practitioner

    def test_get_required_level_returns_none_for_absent_area(self) -> None:
        """Test get_required_level returns None for areas not in role."""
        role = _make_role()
        level = role.get_required_level(CompetenceArea.ethics)
        assert level is None

    def test_to_dict_contains_all_fields(self) -> None:
        """Test to_dict() returns all fields."""
        role = _make_role()
        d = role.to_dict()
        assert d["role_id"] == role.role_id
        assert d["role_name"] == role.role_name
        assert isinstance(d["required_competence"], list)
        assert len(d["required_competence"]) == 2
        assert d["description"] == role.description
        assert d["created_at"] == role.created_at

    def test_to_dict_competence_format(self) -> None:
        """Test to_dict() competence has correct structure."""
        role = _make_role()
        d = role.to_dict()
        for comp in d["required_competence"]:
            assert "area" in comp
            assert "level" in comp


# ---------------------------------------------------------------------------
# CompetenceRecord dataclass
# ---------------------------------------------------------------------------

class TestCompetenceRecord:
    """Test CompetenceRecord frozen dataclass."""

    def test_record_creation(self) -> None:
        """Test CompetenceRecord can be created with all fields."""
        record = _make_competence_record()
        assert record.record_id == "rec-001"
        assert record.personnel_id == "pers-001"
        assert record.role_id == "ai_operator_001"
        assert record.competence_area == CompetenceArea.ai_governance
        assert record.demonstrated_level == PersonnelLevel.practitioner
        assert record.evidence_type == "certification"
        assert record.evidence_ref == "CERT-AI-001"
        assert record.ucl_control_id == "UCL-ISO42001-001"
        assert record.valid_from == "2026-01-01"
        assert record.valid_until == "2027-01-01"
        assert record.recorded_at  # non-empty timestamp

    def test_record_is_frozen(self) -> None:
        """Test CompetenceRecord is immutable."""
        record = _make_competence_record()
        with pytest.raises(Exception):
            record.personnel_id = "new_id"  # type: ignore

    def test_to_dict_contains_all_fields(self) -> None:
        """Test to_dict() returns all fields."""
        record = _make_competence_record()
        d = record.to_dict()
        assert d["record_id"] == record.record_id
        assert d["personnel_id"] == record.personnel_id
        assert d["role_id"] == record.role_id
        assert d["competence_area"] == record.competence_area.value
        assert d["demonstrated_level"] == record.demonstrated_level.value
        assert d["evidence_type"] == record.evidence_type
        assert d["evidence_ref"] == record.evidence_ref
        assert d["ucl_control_id"] == record.ucl_control_id
        assert d["valid_from"] == record.valid_from
        assert d["valid_until"] == record.valid_until
        assert d["recorded_at"] == record.recorded_at

    def test_ucl_control_traceability_present(self) -> None:
        """Test UCL control ID is present on record."""
        record = _make_competence_record()
        d = record.to_dict()
        assert "ucl_control_id" in d
        assert d["ucl_control_id"].startswith("UCL-")


# ---------------------------------------------------------------------------
# AwarenessTraining dataclass
# ---------------------------------------------------------------------------

class TestAwarenessTraining:
    """Test AwarenessTraining frozen dataclass."""

    def test_training_creation(self) -> None:
        """Test AwarenessTraining can be created with all fields."""
        training = _make_awareness_training()
        assert training.training_id == "train-001"
        assert training.personnel_id == "pers-001"
        assert training.training_name == "prog-001"
        assert training.training_type == "awareness"
        assert training.status == TrainingStatus.completed
        assert training.score == 0.85
        assert training.ucl_control_id == "UCL-ISO42001-AWARENESS-001"
        assert training.completed_at  # non-empty for completed
        assert training.recorded_at  # non-empty timestamp

    def test_training_is_frozen(self) -> None:
        """Test AwarenessTraining is immutable."""
        training = _make_awareness_training()
        with pytest.raises(Exception):
            training.personnel_id = "new_id"  # type: ignore

    def test_to_dict_contains_all_fields(self) -> None:
        """Test to_dict() returns all fields."""
        training = _make_awareness_training()
        d = training.to_dict()
        assert d["training_id"] == training.training_id
        assert d["personnel_id"] == training.personnel_id
        assert d["training_name"] == training.training_name
        assert d["training_type"] == training.training_type
        assert d["status"] == training.status.value
        assert d["score"] == training.score
        assert d["ucl_control_id"] == training.ucl_control_id
        assert d["completed_at"] == training.completed_at
        assert d["expires_at"] == training.expires_at
        assert d["recorded_at"] == training.recorded_at

    def test_not_started_training_has_no_completed_at(self) -> None:
        """Test not_started training has None for completed_at."""
        training = _make_awareness_training(status=TrainingStatus.not_started)
        assert training.completed_at is None
        assert training.score is None


# ---------------------------------------------------------------------------
# AwarenessProgram dataclass
# ---------------------------------------------------------------------------

class TestAwarenessProgram:
    """Test AwarenessProgram frozen dataclass."""

    def test_program_creation(self) -> None:
        """Test AwarenessProgram can be created with all fields."""
        program = _make_awareness_program()
        assert program.program_id == "prog-001"
        assert program.program_name == "AI Governance Awareness"
        assert len(program.curriculum) == 4
        assert len(program.required_for_roles) == 2
        assert program.duration_minutes == 60
        assert program.assessment_required is True
        assert program.validity_period_days == 365
        assert program.framework_id == "ISO42001-AI"
        assert program.created_at  # non-empty timestamp

    def test_program_is_frozen(self) -> None:
        """Test AwarenessProgram is immutable."""
        program = _make_awareness_program()
        with pytest.raises(Exception):
            program.program_name = "New Name"  # type: ignore

    def test_to_dict_contains_all_fields(self) -> None:
        """Test to_dict() returns all fields."""
        program = _make_awareness_program()
        d = program.to_dict()
        assert d["program_id"] == program.program_id
        assert d["program_name"] == program.program_name
        assert isinstance(d["curriculum"], list)
        assert len(d["curriculum"]) == 4
        assert d["required_for_roles"] == list(program.required_for_roles)
        assert d["duration_minutes"] == program.duration_minutes
        assert d["assessment_required"] == program.assessment_required
        assert d["validity_period_days"] == program.validity_period_days
        assert d["framework_id"] == program.framework_id
        assert d["created_at"] == program.created_at


# ---------------------------------------------------------------------------
# PersonnelCompetenceStore - Role management
# ---------------------------------------------------------------------------

class TestPersonnelCompetenceStoreRoles:
    """Test PersonnelCompetenceStore role management."""

    def test_register_role(self) -> None:
        """Test role registration."""
        store = _make_store()
        role = _make_role()
        store.register_role(role)
        assert store.get_role("ai_operator_001") == role

    def test_get_role_returns_none_for_unknown(self) -> None:
        """Test get_role returns None for unknown role_id."""
        store = _make_store()
        assert store.get_role("unknown_role") is None

    def test_list_all_roles(self) -> None:
        """Test listing all registered roles."""
        store = _make_store()
        role1 = _make_role()
        role2 = PersonnelRole(
            role_id="ai_validator_001",
            role_name="AI Model Validator",
            required_competence=(
                (CompetenceArea.model_validation, PersonnelLevel.expert),
            ),
            description="Validates AI model outputs",
            created_at="2026-04-14T00:00:00Z",
        )
        store.register_role(role1)
        store.register_role(role2)
        roles = store.list_all_roles()
        assert len(roles) == 2


# ---------------------------------------------------------------------------
# PersonnelCompetenceStore - Competence records
# ---------------------------------------------------------------------------

class TestPersonnelCompetenceStoreCompetence:
    """Test PersonnelCompetenceStore competence record management."""

    def test_record_competence(self) -> None:
        """Test competence record persistence."""
        store = _make_store()
        record = _make_competence_record()
        store.record_competence(record)
        records = store.get_competence_by_personnel("pers-001")
        assert len(records) == 1
        assert records[0] == record

    def test_get_competence_by_role(self) -> None:
        """Test competence lookup by role."""
        store = _make_store()
        record = _make_competence_record()
        store.record_competence(record)
        records = store.get_competence_by_role("ai_operator_001")
        assert len(records) == 1

    def test_get_competence_by_area(self) -> None:
        """Test competence lookup by area."""
        store = _make_store()
        record = _make_competence_record()
        store.record_competence(record)
        records = store.get_competence_by_area(CompetenceArea.ai_governance)
        assert len(records) == 1

    def test_list_all_competence_records(self) -> None:
        """Test listing all competence records."""
        store = _make_store()
        record1 = _make_competence_record()
        record2 = _make_competence_record(personnel_id="pers-002")
        store.record_competence(record1)
        store.record_competence(record2)
        records = store.list_all_competence_records()
        assert len(records) == 2


# ---------------------------------------------------------------------------
# PersonnelCompetenceStore - Awareness programs
# ---------------------------------------------------------------------------

class TestPersonnelCompetenceStorePrograms:
    """Test PersonnelCompetenceStore awareness program management."""

    def test_register_program(self) -> None:
        """Test program registration."""
        store = _make_store()
        program = _make_awareness_program()
        store.register_program(program)
        assert store.get_program("prog-001") == program

    def test_get_program_returns_none_for_unknown(self) -> None:
        """Test get_program returns None for unknown program_id."""
        store = _make_store()
        assert store.get_program("unknown_program") is None

    def test_list_all_programs(self) -> None:
        """Test listing all registered programs."""
        store = _make_store()
        program1 = _make_awareness_program()
        program2 = AwarenessProgram(
            program_id="prog-002",
            program_name="AI Ethics Awareness",
            curriculum=("Ethics Basics", "Fairness in AI"),
            required_for_roles=("ai_operator_001",),
            duration_minutes=30,
            assessment_required=False,
            validity_period_days=180,
            framework_id="ISO42001-AI",
            created_at="2026-04-14T00:00:00Z",
        )
        store.register_program(program1)
        store.register_program(program2)
        programs = store.list_all_programs()
        assert len(programs) == 2


# ---------------------------------------------------------------------------
# PersonnelCompetenceStore - Awareness training
# ---------------------------------------------------------------------------

class TestPersonnelCompetenceStoreTraining:
    """Test PersonnelCompetenceStore awareness training management."""

    def test_record_training(self) -> None:
        """Test training record persistence."""
        store = _make_store()
        training = _make_awareness_training()
        store.record_training(training)
        records = store.get_training_by_personnel("pers-001")
        assert len(records) == 1
        assert records[0] == training

    def test_get_training_by_program(self) -> None:
        """Test training lookup by program."""
        store = _make_store()
        training = _make_awareness_training()
        store.record_training(training)
        records = store.get_training_by_program("prog-001")
        assert len(records) == 1

    def test_has_completed_training_returns_true(self) -> None:
        """Test has_completed_training returns True for completed training."""
        store = _make_store()
        training = _make_awareness_training(status=TrainingStatus.completed)
        store.record_training(training)
        assert store.has_completed_training("pers-001", "prog-001") is True

    def test_has_completed_training_returns_false_for_not_started(self) -> None:
        """Test has_completed_training returns False for not_started."""
        store = _make_store()
        training = _make_awareness_training(status=TrainingStatus.not_started)
        store.record_training(training)
        assert store.has_completed_training("pers-001", "prog-001") is False

    def test_has_completed_training_returns_false_for_unknown(self) -> None:
        """Test has_completed_training returns False for unknown personnel."""
        store = _make_store()
        assert store.has_completed_training("unknown", "prog-001") is False

    def test_list_all_training_records(self) -> None:
        """Test listing all training records."""
        store = _make_store()
        training1 = _make_awareness_training()
        training2 = _make_awareness_training(personnel_id="pers-002")
        store.record_training(training1)
        store.record_training(training2)
        records = store.list_all_training_records()
        assert len(records) == 2


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - define_competence_requirements
# ---------------------------------------------------------------------------

class TestDefineCompetenceRequirements:
    """Test PersonnelCompetenceEngine.define_competence_requirements()."""

    def test_define_requirements_creates_role(self) -> None:
        """Test defining competence requirements creates and registers role."""
        store = _make_store()
        engine = _make_engine(store)
        role = engine.define_competence_requirements(
            role_id="ai_lead_001",
            role_name="AI Team Lead",
            competence_requirements=(
                (CompetenceArea.ai_governance, PersonnelLevel.expert),
                (CompetenceArea.ethics, PersonnelLevel.practitioner),
            ),
            description="Leads AI development team",
        )
        assert role.role_id == "ai_lead_001"
        assert store.get_role("ai_lead_001") == role

    def test_define_requirements_empty_raises(self) -> None:
        """Test empty competence requirements raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        with pytest.raises(ValueError, match="at least one"):
            engine.define_competence_requirements(
                role_id="empty_role",
                role_name="Empty Role",
                competence_requirements=(),
                description="No requirements",
            )

    def test_define_requirements_timestamp_present(self) -> None:
        """Test created_at timestamp is present on role."""
        store = _make_store()
        engine = _make_engine(store)
        role = engine.define_competence_requirements(
            role_id="role_ts",
            role_name="Role",
            competence_requirements=((CompetenceArea.ethics, PersonnelLevel.foundational),),
            description="Desc",
        )
        assert role.created_at  # non-empty


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - record_competence
# ---------------------------------------------------------------------------

class TestRecordCompetence:
    """Test PersonnelCompetenceEngine.record_competence()."""

    def test_record_competence_persists(self) -> None:
        """Test recording competence persists to store."""
        store = _make_store()
        engine = _make_engine(store)
        # First register the role
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.practitioner),),
            description="Operator",
        )
        record = engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-ISO42001-001",
            valid_from="2026-01-01",
        )
        assert record.record_id  # non-empty uuid
        assert record.ucl_control_id == "UCL-ISO42001-001"
        stored = store.get_competence_by_personnel("pers-001")
        assert len(stored) == 1

    def test_record_competence_unknown_role_raises(self) -> None:
        """Test recording competence for unknown role raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        with pytest.raises(ValueError, match="not registered"):
            engine.record_competence(
                personnel_id="pers-001",
                role_id="unknown_role",
                competence_area=CompetenceArea.ai_governance,
                demonstrated_level=PersonnelLevel.foundational,
                evidence_type="training",
                evidence_ref="TRAIN-001",
                ucl_control_id="UCL-001",
                valid_from="2026-01-01",
            )

    def test_record_competence_area_not_required_raises(self) -> None:
        """Test recording competence for area not required by role raises."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="limited_role",
            role_name="Limited Role",
            competence_requirements=((CompetenceArea.ethics, PersonnelLevel.foundational),),
            description="Only ethics required",
        )
        with pytest.raises(ValueError, match="not required"):
            engine.record_competence(
                personnel_id="pers-001",
                role_id="limited_role",
                competence_area=CompetenceArea.risk_management,
                demonstrated_level=PersonnelLevel.foundational,
                evidence_type="training",
                evidence_ref="TRAIN-001",
                ucl_control_id="UCL-001",
                valid_from="2026-01-01",
            )


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - create_awareness_program
# ---------------------------------------------------------------------------

class TestCreateAwarenessProgram:
    """Test PersonnelCompetenceEngine.create_awareness_program()."""

    def test_create_program_registers(self) -> None:
        """Test creating program registers it in store."""
        store = _make_store()
        engine = _make_engine(store)
        program = engine.create_awareness_program(
            program_name="Test Program",
            curriculum=("Module 1", "Module 2"),
            required_for_roles=("role_001",),
            duration_minutes=45,
        )
        assert program.program_id  # non-empty uuid
        assert program.framework_id == "ISO42001-AI"
        assert store.get_program(program.program_id) == program

    def test_create_program_empty_curriculum_raises(self) -> None:
        """Test empty curriculum raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        with pytest.raises(ValueError, match="at least one module"):
            engine.create_awareness_program(
                program_name="Empty Program",
                curriculum=(),
                required_for_roles=(),
                duration_minutes=30,
            )

    def test_create_program_invalid_duration_raises(self) -> None:
        """Test invalid duration raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        with pytest.raises(ValueError, match="must be positive"):
            engine.create_awareness_program(
                program_name="Bad Duration",
                curriculum=("Module 1",),
                required_for_roles=(),
                duration_minutes=0,
            )


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - track_training_completion
# ---------------------------------------------------------------------------

class TestTrackTrainingCompletion:
    """Test PersonnelCompetenceEngine.track_training_completion()."""

    def test_track_completion_persists(self) -> None:
        """Test tracking training persists to store."""
        store = _make_store()
        engine = _make_engine(store)
        program = engine.create_awareness_program(
            program_name="Test Program",
            curriculum=("Module 1",),
            required_for_roles=("role_001",),
            duration_minutes=30,
        )
        training = engine.track_training_completion(
            personnel_id="pers-001",
            program_id=program.program_id,
            status=TrainingStatus.completed,
            score=0.90,
        )
        assert training.training_id  # non-empty uuid
        assert training.status == TrainingStatus.completed
        assert training.score == 0.90
        stored = store.get_training_by_personnel("pers-001")
        assert len(stored) == 1

    def test_track_completion_invalid_score_raises(self) -> None:
        """Test invalid score raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        program = engine.create_awareness_program(
            program_name="Test",
            curriculum=("M1",),
            required_for_roles=(),
            duration_minutes=30,
        )
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            engine.track_training_completion(
                personnel_id="pers-001",
                program_id=program.program_id,
                status=TrainingStatus.in_progress,
                score=1.5,
            )

    def test_track_completion_completed_without_score_raises(self) -> None:
        """Test completed training without score raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        program = engine.create_awareness_program(
            program_name="Test",
            curriculum=("M1",),
            required_for_roles=(),
            duration_minutes=30,
        )
        with pytest.raises(ValueError, match="must have an assessment score"):
            engine.track_training_completion(
                personnel_id="pers-001",
                program_id=program.program_id,
                status=TrainingStatus.completed,
                score=None,
            )

    def test_track_completion_unknown_program_raises(self) -> None:
        """Test tracking for unknown program raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        with pytest.raises(ValueError, match="not registered"):
            engine.track_training_completion(
                personnel_id="pers-001",
                program_id="unknown_program",
                status=TrainingStatus.in_progress,
            )


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - competence gap analysis
# ---------------------------------------------------------------------------

class TestCompetenceGapAnalysis:
    """Test PersonnelCompetenceEngine.get_competence_gaps()."""

    def test_no_gaps_when_competent(self) -> None:
        """Test no gaps when personnel meets all requirements."""
        store = _make_store()
        engine = _make_engine(store)
        # Define role requiring practitioner in ai_governance
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.practitioner),),
            description="Operator",
        )
        # Record matching competence
        engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-001",
            valid_from="2026-01-01",
        )
        gaps = engine.get_competence_gaps("pers-001", "ai_operator_001")
        assert len(gaps) == 0

    def test_gap_when_missing_competence(self) -> None:
        """Test gap identified when personnel lacks required competence."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=(
                (CompetenceArea.ai_governance, PersonnelLevel.practitioner),
                (CompetenceArea.risk_management, PersonnelLevel.foundational),
            ),
            description="Operator",
        )
        # Only record ai_governance, not risk_management
        engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-001",
            valid_from="2026-01-01",
        )
        gaps = engine.get_competence_gaps("pers-001", "ai_operator_001")
        assert len(gaps) == 1
        assert gaps[0][0] == CompetenceArea.risk_management

    def test_gap_when_level_insufficient(self) -> None:
        """Test gap identified when personnel level is below required."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.expert),),
            description="Operator",
        )
        # Record only practitioner level
        engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-001",
            valid_from="2026-01-01",
        )
        gaps = engine.get_competence_gaps("pers-001", "ai_operator_001")
        assert len(gaps) == 1
        assert gaps[0] == (CompetenceArea.ai_governance, PersonnelLevel.expert)

    def test_unknown_role_raises(self) -> None:
        """Test get_competence_gaps for unknown role raises ValueError."""
        store = _make_store()
        engine = _make_engine(store)
        with pytest.raises(ValueError, match="not registered"):
            engine.get_competence_gaps("pers-001", "unknown_role")


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - is_personnel_competent_for_role
# ---------------------------------------------------------------------------

class TestIsPersonnelCompetentForRole:
    """Test PersonnelCompetenceEngine.is_personnel_competent_for_role()."""

    def test_returns_true_when_competent(self) -> None:
        """Test returns True when personnel meets all requirements."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.practitioner),),
            description="Operator",
        )
        engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-001",
            valid_from="2026-01-01",
        )
        assert engine.is_personnel_competent_for_role("pers-001", "ai_operator_001") is True

    def test_returns_false_when_gaps_exist(self) -> None:
        """Test returns False when personnel has gaps."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=(
                (CompetenceArea.ai_governance, PersonnelLevel.practitioner),
                (CompetenceArea.risk_management, PersonnelLevel.foundational),
            ),
            description="Operator",
        )
        # Only record ai_governance
        engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.practitioner,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-001",
            valid_from="2026-01-01",
        )
        assert engine.is_personnel_competent_for_role("pers-001", "ai_operator_001") is False

    def test_returns_true_when_exceeds_requirements(self) -> None:
        """Test returns True when personnel exceeds requirements."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.foundational),),
            description="Operator",
        )
        # Record expert level (exceeds foundational)
        engine.record_competence(
            personnel_id="pers-001",
            role_id="ai_operator_001",
            competence_area=CompetenceArea.ai_governance,
            demonstrated_level=PersonnelLevel.expert,
            evidence_type="certification",
            evidence_ref="CERT-001",
            ucl_control_id="UCL-001",
            valid_from="2026-01-01",
        )
        assert engine.is_personnel_competent_for_role("pers-001", "ai_operator_001") is True


# ---------------------------------------------------------------------------
# PersonnelCompetenceEngine - has_required_awareness
# ---------------------------------------------------------------------------

class TestHasRequiredAwareness:
    """Test PersonnelCompetenceEngine.has_required_awareness()."""

    def test_returns_true_when_training_completed(self) -> None:
        """Test returns True when personnel completed required training."""
        store = _make_store()
        engine = _make_engine(store)
        # Define role
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.practitioner),),
            description="Operator",
        )
        # Create program required for role
        program = engine.create_awareness_program(
            program_name="AI Awareness",
            curriculum=("Module 1",),
            required_for_roles=("ai_operator_001",),
            duration_minutes=30,
        )
        # Record completed training
        engine.track_training_completion(
            personnel_id="pers-001",
            program_id=program.program_id,
            status=TrainingStatus.completed,
            score=0.85,
        )
        assert engine.has_required_awareness("pers-001", "ai_operator_001") is True

    def test_returns_false_when_training_not_completed(self) -> None:
        """Test returns False when personnel has not completed training."""
        store = _make_store()
        engine = _make_engine(store)
        engine.define_competence_requirements(
            role_id="ai_operator_001",
            role_name="AI Operator",
            competence_requirements=((CompetenceArea.ai_governance, PersonnelLevel.practitioner),),
            description="Operator",
        )
        program = engine.create_awareness_program(
            program_name="AI Awareness",
            curriculum=("Module 1",),
            required_for_roles=("ai_operator_001",),
            duration_minutes=30,
        )
        # Record in_progress training
        engine.track_training_completion(
            personnel_id="pers-001",
            program_id=program.program_id,
            status=TrainingStatus.in_progress,
        )
        assert engine.has_required_awareness("pers-001", "ai_operator_001") is False

    def test_returns_false_for_unknown_role(self) -> None:
        """Test returns False for unknown role."""
        store = _make_store()
        engine = _make_engine(store)
        assert engine.has_required_awareness("pers-001", "unknown_role") is False


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestPersonnelCompetenceStoreThreadSafety:
    """Test PersonnelCompetenceStore thread safety."""

    def test_concurrent_competence_records(self) -> None:
        """Test concurrent competence record writes."""
        store = _make_store()
        n = 50

        def write(i: int) -> None:
            from datetime import datetime, timezone
            record = CompetenceRecord(
                record_id=f"rec-{i}",
                personnel_id=f"pers-{i}",
                role_id="ai_operator_001",
                competence_area=CompetenceArea.ai_governance,
                demonstrated_level=PersonnelLevel.foundational,
                evidence_type="training",
                evidence_ref=f"TRAIN-{i}",
                ucl_control_id="UCL-001",
                valid_from="2026-01-01",
                valid_until=None,
                recorded_at=datetime.now(timezone.utc).isoformat(),
            )
            store.record_competence(record)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_competence_records()) == n

    def test_concurrent_training_records(self) -> None:
        """Test concurrent training record writes."""
        store = _make_store()
        n = 50

        def write(i: int) -> None:
            from datetime import datetime, timezone
            training = AwarenessTraining(
                training_id=f"train-{i}",
                personnel_id=f"pers-{i}",
                training_name="prog-001",
                training_type="awareness",
                status=TrainingStatus.completed,
                score=0.80,
                ucl_control_id="UCL-001",
                completed_at=datetime.now(timezone.utc).isoformat(),
                expires_at=None,
                recorded_at=datetime.now(timezone.utc).isoformat(),
            )
            store.record_training(training)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_training_records()) == n
