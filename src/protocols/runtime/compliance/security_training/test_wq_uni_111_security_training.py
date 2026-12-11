# WQ-UNI-111
"""
WQ-UNI-111 — Tests for HITRUST CSF 07.b Security Awareness & Training Program.

Covers:
  - Schema types: instantiation, frozen immutability, to_dict serialization.
  - TrainingRequirement: ISO 42001 Clause 7.2/7.3 alignment verification.
  - TrainingProgram: structure, scope, cadence specification.
  - SecurityTrainingEngine: assign_training(), track_completion(),
    generate_compliance_report().
  - Completion tracking: status transitions, expiry calculation.
  - Compliance report: overall_compliance derivation, by_requirement,
    by_category breakdowns.
  - HITRUST CSF 07.b success criteria:
      - Training program structure defined
      - Scope covers all personnel with access
      - Training cadence specified
      - Completion tracking defined
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.compliance.security_training.schema import (
    CompletionStatus,
    PersonnelCategory,
    TrainingComplianceReport,
    TrainingProgram,
    TrainingRecord,
    TrainingRequirement,
    TrainingType,
)
from src.protocols.runtime.compliance.security_training.engine import (
    SecurityTrainingEngine,
    _DEFAULT_REQUIREMENTS,
    _create_default_program,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def engine() -> SecurityTrainingEngine:
    return SecurityTrainingEngine()


@pytest.fixture
def default_program() -> TrainingProgram:
    return _create_default_program()


# ---------------------------------------------------------------------------
# Schema tests - CompletionStatus
# ---------------------------------------------------------------------------

class TestCompletionStatus:
    def test_all_values_present(self):
        values = {s.value for s in CompletionStatus}
        expected = {
            "not_assigned", "assigned", "in_progress",
            "completed", "expired", "overdue", "failed",
        }
        assert values == expected

    def test_is_str_enum(self):
        assert isinstance(CompletionStatus.completed, str)
        assert CompletionStatus.completed == "completed"


# ---------------------------------------------------------------------------
# Schema tests - TrainingType
# ---------------------------------------------------------------------------

class TestTrainingType:
    def test_all_values_present(self):
        values = {t.value for t in TrainingType}
        expected = {
            "security_awareness", "role_based", "compliance",
            "ai_systems", "incident_response", "data_protection",
        }
        assert values == expected

    def test_is_str_enum(self):
        assert isinstance(TrainingType.SECURITY_AWARENESS, str)


# ---------------------------------------------------------------------------
# Schema tests - PersonnelCategory
# ---------------------------------------------------------------------------

class TestPersonnelCategory:
    def test_all_values_present(self):
        values = {c.value for c in PersonnelCategory}
        expected = {
            "employee", "contractor", "third_party",
            "intern", "executive", "technical",
        }
        assert values == expected

    def test_is_str_enum(self):
        assert isinstance(PersonnelCategory.EMPLOYEE, str)


# ---------------------------------------------------------------------------
# Schema tests - TrainingRequirement
# ---------------------------------------------------------------------------

class TestTrainingRequirement:
    def test_instantiation(self):
        req = TrainingRequirement(
            requirement_id="TEST-001",
            title="Test Training",
            training_type=TrainingType.SECURITY_AWARENESS,
            description="Test description.",
            iso_42001_clause="7.3",
            iso_42001_alignment="Test alignment.",
            cadence_days=365,
            target_categories=(PersonnelCategory.EMPLOYEE,),
            hitrust_ref="07.b",
        )
        assert req.requirement_id == "TEST-001"
        assert req.cadence_days == 365
        assert req.iso_42001_clause == "7.3"

    def test_frozen(self):
        req = TrainingRequirement(
            requirement_id="TEST-001",
            title="Test Training",
            training_type=TrainingType.SECURITY_AWARENESS,
            description="Test.",
            iso_42001_clause="7.2",
            iso_42001_alignment="Test.",
            cadence_days=365,
            target_categories=(PersonnelCategory.EMPLOYEE,),
        )
        with pytest.raises((AttributeError, TypeError)):
            req.cadence_days = 180  # type: ignore[misc]

    def test_to_dict(self):
        req = TrainingRequirement(
            requirement_id="TEST-001",
            title="Test Training",
            training_type=TrainingType.AI_SYSTEMS,
            description="AI training.",
            iso_42001_clause="7.3",
            iso_42001_alignment="AI awareness.",
            cadence_days=365,
            target_categories=(PersonnelCategory.TECHNICAL, PersonnelCategory.EMPLOYEE),
            hitrust_ref="07.b",
        )
        d = req.to_dict()
        assert d["requirement_id"] == "TEST-001"
        assert d["training_type"] == "ai_systems"
        assert d["cadence_days"] == 365
        assert d["target_categories"] == ["technical", "employee"]

    def test_iso_42001_alignment_present(self):
        """Verify all requirements have explicit ISO 42001 alignment."""
        for req in _DEFAULT_REQUIREMENTS.values():
            assert req.iso_42001_clause in ("7.2", "7.3")
            assert len(req.iso_42001_alignment) > 0


# ---------------------------------------------------------------------------
# Schema tests - TrainingRecord
# ---------------------------------------------------------------------------

class TestTrainingRecord:
    def test_instantiation(self):
        record = TrainingRecord(
            record_id="TR-001",
            personnel_id="EMP-123",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_id="SEC-AWR-001",
            status=CompletionStatus.completed,
            assigned_date="2026-01-01",
            due_date="2026-01-31",
            completed_date="2026-01-15",
            expiry_date="2027-01-15",
            score=95.0,
            attempts=1,
        )
        assert record.record_id == "TR-001"
        assert record.status == CompletionStatus.completed
        assert record.score == 95.0

    def test_frozen(self):
        record = TrainingRecord(
            record_id="TR-001",
            personnel_id="EMP-123",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_id="SEC-AWR-001",
            status=CompletionStatus.assigned,
            assigned_date="2026-01-01",
            due_date="2026-01-31",
            completed_date=None,
            expiry_date=None,
            score=None,
            attempts=0,
        )
        with pytest.raises((AttributeError, TypeError)):
            record.status = CompletionStatus.completed  # type: ignore[misc]

    def test_to_dict(self):
        record = TrainingRecord(
            record_id="TR-001",
            personnel_id="EMP-123",
            personnel_category=PersonnelCategory.CONTRACTOR,
            requirement_id="ROLE-SEC-001",
            status=CompletionStatus.in_progress,
            assigned_date="2026-01-01",
            due_date="2026-01-31",
            completed_date=None,
            expiry_date=None,
            score=None,
            attempts=1,
        )
        d = record.to_dict()
        assert d["record_id"] == "TR-001"
        assert d["personnel_category"] == "contractor"
        assert d["status"] == "in_progress"


# ---------------------------------------------------------------------------
# Schema tests - TrainingProgram
# ---------------------------------------------------------------------------

class TestTrainingProgram:
    def test_instantiation(self):
        req = TrainingRequirement(
            requirement_id="TEST-001",
            title="Test",
            training_type=TrainingType.SECURITY_AWARENESS,
            description="Test.",
            iso_42001_clause="7.3",
            iso_42001_alignment="Test.",
            cadence_days=365,
            target_categories=(PersonnelCategory.EMPLOYEE,),
        )
        program = TrainingProgram(
            program_id="TEST-PROG",
            name="Test Program",
            description="Test description.",
            requirements=(req,),
            version="1.0.0",
            effective_date="2026-01-01",
            scope_statement="Test scope.",
        )
        assert program.program_id == "TEST-PROG"
        assert len(program.requirements) == 1

    def test_frozen(self):
        req = TrainingRequirement(
            requirement_id="TEST-001",
            title="Test",
            training_type=TrainingType.SECURITY_AWARENESS,
            description="Test.",
            iso_42001_clause="7.3",
            iso_42001_alignment="Test.",
            cadence_days=365,
            target_categories=(PersonnelCategory.EMPLOYEE,),
        )
        program = TrainingProgram(
            program_id="TEST-PROG",
            name="Test Program",
            description="Test.",
            requirements=(req,),
            version="1.0.0",
            effective_date="2026-01-01",
            scope_statement="Test.",
        )
        with pytest.raises((AttributeError, TypeError)):
            program.version = "2.0.0"  # type: ignore[misc]

    def test_to_dict(self):
        req = TrainingRequirement(
            requirement_id="TEST-001",
            title="Test",
            training_type=TrainingType.SECURITY_AWARENESS,
            description="Test.",
            iso_42001_clause="7.3",
            iso_42001_alignment="Test.",
            cadence_days=365,
            target_categories=(PersonnelCategory.EMPLOYEE,),
        )
        program = TrainingProgram(
            program_id="TEST-PROG",
            name="Test Program",
            description="Test.",
            requirements=(req,),
            version="1.0.0",
            effective_date="2026-01-01",
            scope_statement="Test.",
        )
        d = program.to_dict()
        assert "program_id" in d
        assert "requirements" in d
        assert len(d["requirements"]) == 1


# ---------------------------------------------------------------------------
# Default program tests - HITRUST CSF 07.b structure
# ---------------------------------------------------------------------------

class TestDefaultProgramStructure:
    def test_program_has_required_structure(self, default_program: TrainingProgram):
        """Verify training program structure is defined."""
        assert default_program.program_id == "HITRUST-07b-DEFAULT"
        assert len(default_program.requirements) >= 1
        assert "HITRUST" in default_program.name
        assert all(
            req.hitrust_ref == "07.b" for req in default_program.requirements
        )

    def test_scope_covers_all_personnel_categories(self, default_program: TrainingProgram):
        """Verify scope covers all personnel with access."""
        all_categories = set(PersonnelCategory)
        covered_categories = set()
        for req in default_program.requirements:
            covered_categories.update(req.target_categories)
        assert covered_categories == all_categories

    def test_training_cadence_specified(self, default_program: TrainingProgram):
        """Verify training cadence is specified for all requirements."""
        for req in default_program.requirements:
            assert req.cadence_days > 0
            assert req.cadence_days <= 365 * 2  # Max 2 years

    def test_iso_42001_alignment_all_requirements(self, default_program: TrainingProgram):
        """Verify all requirements align with ISO 42001 Clause 7.2 or 7.3."""
        for req in default_program.requirements:
            assert req.iso_42001_clause in ("7.2", "7.3")
            alignment_lower = req.iso_42001_alignment.lower()
            # Check for ISO 42001 keywords: awareness/aware, competent/competence, contribution
            assert ("awareness" in alignment_lower or \
                   "aware " in alignment_lower or \
                   "competent" in alignment_lower or \
                   "competence" in alignment_lower or \
                   "contribution" in alignment_lower)


# ---------------------------------------------------------------------------
# SecurityTrainingEngine - assign_training() tests
# ---------------------------------------------------------------------------

class TestAssignTraining:
    def test_assign_single_requirement(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        assert len(records) == 1
        assert records[0].personnel_id == "EMP-001"
        assert records[0].status == CompletionStatus.assigned

    def test_assign_auto_selects_by_category(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
        )
        assert len(records) >= 1
        for record in records:
            assert record.personnel_category == PersonnelCategory.EMPLOYEE

    def test_assign_executive_gets_governance_training(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EXEC-001",
            personnel_category=PersonnelCategory.EXECUTIVE,
        )
        req_ids = [r.requirement_id for r in records]
        assert "EXEC-GOV-001" in req_ids

    def test_assign_technical_gets_incident_response(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="TECH-001",
            personnel_category=PersonnelCategory.TECHNICAL,
        )
        req_ids = [r.requirement_id for r in records]
        assert "IR-RESP-001" in req_ids

    def test_assign_invalid_requirement_raises(self, engine: SecurityTrainingEngine):
        with pytest.raises(ValueError):
            engine.assign_training(
                personnel_id="EMP-001",
                personnel_category=PersonnelCategory.EMPLOYEE,
                requirement_ids=["INVALID-REQ-999"],
            )

    def test_assign_creates_unique_record_ids(self, engine: SecurityTrainingEngine):
        records1 = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        records2 = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        assert records1[0].record_id != records2[0].record_id


# ---------------------------------------------------------------------------
# SecurityTrainingEngine - track_completion() tests
# ---------------------------------------------------------------------------

class TestTrackCompletion:
    def test_complete_training(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        # Must transition through in_progress before completed
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        record = engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.completed,
            score=95.0,
            attempts=1,
        )
        assert record.status == CompletionStatus.completed
        assert record.score == 95.0
        assert record.completed_date is not None
        assert record.expiry_date is not None

    def test_invalid_record_id_raises_key_error(self, engine: SecurityTrainingEngine):
        with pytest.raises(KeyError):
            engine.track_completion(
                record_id="NONEXISTENT-RECORD",
                status=CompletionStatus.completed,
            )

    def test_invalid_status_transition_raises(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        with pytest.raises(ValueError):
            engine.track_completion(
                record_id=records[0].record_id,
                status=CompletionStatus.expired,  # Can't go from assigned to expired
            )

    def test_status_transition_assigned_to_in_progress(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        record = engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        assert record.status == CompletionStatus.in_progress

    def test_status_transition_failed_to_assigned(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        record = engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.failed,
        )
        assert record.status == CompletionStatus.failed

        # Re-assign after failure
        records2 = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        assert len(records2) == 1

    def test_expiry_calculated_on_completion(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        record = engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.completed,
        )
        assert record.expiry_date is not None
        completed = datetime.strptime(record.completed_date, "%Y-%m-%d").date()
        expiry = datetime.strptime(record.expiry_date, "%Y-%m-%d").date()
        delta = (expiry - completed).days
        assert delta == 365  # SEC-AWR-001 has 365 day cadence


# ---------------------------------------------------------------------------
# SecurityTrainingEngine - generate_compliance_report() tests
# ---------------------------------------------------------------------------

class TestGenerateComplianceReport:
    def test_empty_engine_returns_100_compliance(self, engine: SecurityTrainingEngine):
        report = engine.generate_compliance_report()
        assert report.overall_compliance == 100.0
        assert len(report.records) == 0

    def test_report_has_iso8601_timestamp(self, engine: SecurityTrainingEngine):
        report = engine.generate_compliance_report()
        parsed = datetime.fromisoformat(report.generated_at)
        assert parsed.tzinfo is not None

    def test_report_with_completed_training(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.completed,
            score=90.0,
        )
        report = engine.generate_compliance_report()
        assert report.overall_compliance == 100.0
        assert "SEC-AWR-001" in report.by_requirement

    def test_report_with_mixed_compliance(self, engine: SecurityTrainingEngine):
        # Assign and complete one training
        records1 = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.track_completion(
            record_id=records1[0].record_id,
            status=CompletionStatus.in_progress,
        )
        engine.track_completion(
            record_id=records1[0].record_id,
            status=CompletionStatus.completed,
        )

        # Assign but don't complete another
        engine.assign_training(
            personnel_id="EMP-002",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )

        report = engine.generate_compliance_report()
        assert report.overall_compliance == 50.0

    def test_report_by_category_breakdown(self, engine: SecurityTrainingEngine):
        engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.assign_training(
            personnel_id="TECH-001",
            personnel_category=PersonnelCategory.TECHNICAL,
            requirement_ids=["SEC-AWR-001"],
        )
        report = engine.generate_compliance_report()
        assert "employee" in report.by_category
        assert "technical" in report.by_category

    def test_report_is_frozen(self, engine: SecurityTrainingEngine):
        report = engine.generate_compliance_report()
        with pytest.raises((AttributeError, TypeError)):
            report.overall_compliance = 99.9  # type: ignore[misc]

    def test_to_dict_serialization(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.completed,
        )
        report = engine.generate_compliance_report()
        d = report.to_dict()
        assert "program" in d
        assert "records" in d
        assert "overall_compliance" in d
        assert "generated_at" in d


# ---------------------------------------------------------------------------
# SecurityTrainingEngine - helper methods tests
# ---------------------------------------------------------------------------

class TestHelperMethods:
    def test_get_overdue_records(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
            due_date_days=-1,  # Due yesterday (already overdue)
        )
        # Record is still in "assigned" status, past due date = overdue
        overdue = engine.get_overdue_records()
        assert len(overdue) == 1
        assert overdue[0].record_id == records[0].record_id

    def test_get_overdue_excludes_completed(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
            due_date_days=-1,
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.completed,
        )
        overdue = engine.get_overdue_records()
        assert len(overdue) == 0

    def test_get_expiring_soon(self, engine: SecurityTrainingEngine):
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.in_progress,
        )
        engine.track_completion(
            record_id=records[0].record_id,
            status=CompletionStatus.completed,
        )
        expiring = engine.get_expiring_soon(days=400)  # 365 day cadence + buffer
        assert len(expiring) == 1

    def test_get_expiring_soon_excludes_not_completed(self, engine: SecurityTrainingEngine):
        engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
            requirement_ids=["SEC-AWR-001"],
        )
        expiring = engine.get_expiring_soon(days=365)
        assert len(expiring) == 0


# ---------------------------------------------------------------------------
# Integration tests - Full workflow
# ---------------------------------------------------------------------------

class TestFullWorkflow:
    def test_end_to_end_training_lifecycle(self, engine: SecurityTrainingEngine):
        # 1. Assign training to employee
        records = engine.assign_training(
            personnel_id="EMP-001",
            personnel_category=PersonnelCategory.EMPLOYEE,
        )
        assert len(records) >= 1

        # 2. Start training
        for record in records:
            engine.track_completion(
                record_id=record.record_id,
                status=CompletionStatus.in_progress,
            )

        # 3. Complete training
        for record in records:
            engine.track_completion(
                record_id=record.record_id,
                status=CompletionStatus.completed,
                score=85.0 + (hash(record.record_id) % 15),
                attempts=1,
            )

        # 4. Generate compliance report
        report = engine.generate_compliance_report()
        assert report.overall_compliance == 100.0
        assert len(report.records) == len(records)

    def test_multiple_personnel_categories(self, engine: SecurityTrainingEngine):
        categories = [
            ("EMP-001", PersonnelCategory.EMPLOYEE),
            ("CONTR-001", PersonnelCategory.CONTRACTOR),
            ("TECH-001", PersonnelCategory.TECHNICAL),
            ("EXEC-001", PersonnelCategory.EXECUTIVE),
        ]

        for pid, cat in categories:
            engine.assign_training(
                personnel_id=pid,
                personnel_category=cat,
            )

        report = engine.generate_compliance_report()
        assert len(report.by_category) == len(categories)

    def test_training_program_coverage(self, default_program: TrainingProgram):
        """Verify the training program covers all HITRUST 07.b requirements."""
        # Check all training types are represented
        types_covered = {req.training_type for req in default_program.requirements}
        assert TrainingType.SECURITY_AWARENESS in types_covered
        assert TrainingType.ROLE_BASED in types_covered
        assert TrainingType.AI_SYSTEMS in types_covered

        # Check all personnel categories are covered
        categories_covered = set()
        for req in default_program.requirements:
            categories_covered.update(req.target_categories)
        assert categories_covered == set(PersonnelCategory)
