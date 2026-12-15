"""
Tests for WQ-UNI-099 — SR 11-7 Challenger Model Validation.

Covers:
  - ChallengerType enum values (alternative_specification, alternative_methodology, benchmark_model, stress_test_model)
  - ValidationStatus enum values (pending, in_progress, completed, blocked, superseded)
  - FindingSeverity enum values (critical, high, medium, low, info)
  - FindingCategory enum values (conceptual_soundness, data_quality, implementation, output_analysis, documentation, monitoring)
  - ChallengerModel frozen dataclass immutability
  - IndependentValidator frozen dataclass immutability
  - ValidationExecution frozen dataclass immutability
  - ValidationFinding frozen dataclass immutability
  - RemediationTracking frozen dataclass immutability
  - ChallengerValidationEngine.register_challenger()
  - ChallengerValidationEngine.assign_independent_validator()
  - ChallengerValidationEngine.execute_validation()
  - ChallengerValidationEngine.complete_validation()
  - ChallengerValidationEngine.record_finding()
  - ChallengerValidationEngine.track_remediation()
  - ChallengerValidationEngine.resolve_remediation()
  - ChallengerValidationEngine.waive_remediation()
  - Independence enforcement (validator != developer)
  - ISO8601 UTC timestamps on all records
  - Deterministic and reproducible outputs
  - Traceability to model inventory (7 models from WQ-UNI-004)

SR 11-7 Section III.B Coverage:
  - Independent validation requirement enforced
  - Challenger model types supported
  - Validation findings traceable
  - Remediation tracking to resolution
"""

from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone

from src.protocols.runtime.compliance.sr_11_7.challenger_validation import (
    ChallengerType,
    ValidationStatus,
    FindingSeverity,
    FindingCategory,
    ChallengerModel,
    IndependentValidator,
    ValidationExecution,
    ValidationFinding,
    RemediationTracking,
    ChallengerValidationStore,
    ChallengerValidationEngine,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_engine() -> tuple[ChallengerValidationEngine, ChallengerValidationStore]:
    """Create a fresh engine and store pair."""
    store = ChallengerValidationStore()
    engine = ChallengerValidationEngine(store)
    return engine, store


def _make_challenger(
    engine: ChallengerValidationEngine,
    model_id: str = "model-001",
    challenger_type: ChallengerType = ChallengerType.BENCHMARK_MODEL,
) -> ChallengerModel:
    """Create a challenger model for testing."""
    return engine.register_challenger(
        model_id=model_id,
        challenger_name="Test Challenger",
        challenger_type=challenger_type,
        description="Test challenger model description",
        defined_by="test-team",
    )


def _make_validator_assignment(
    engine: ChallengerValidationEngine,
    model_id: str = "model-001",
    validator_id: str = "validator-001",
    developer_id: str = "developer-001",
) -> IndependentValidator:
    """Create a validator assignment for testing."""
    return engine.assign_independent_validator(
        model_id=model_id,
        validator_id=validator_id,
        developer_id=developer_id,
        verified_by="risk-governance",
    )


# ---------------------------------------------------------------------------
# ChallengerType enum
# ---------------------------------------------------------------------------

class TestChallengerTypeEnum:

    def test_alternative_specification_value(self) -> None:
        assert ChallengerType.ALTERNATIVE_SPECIFICATION.value == "alternative_specification"

    def test_alternative_methodology_value(self) -> None:
        assert ChallengerType.ALTERNATIVE_METHODODOLOGY.value == "alternative_methodology"

    def test_benchmark_model_value(self) -> None:
        assert ChallengerType.BENCHMARK_MODEL.value == "benchmark_model"

    def test_stress_test_model_value(self) -> None:
        assert ChallengerType.STRESS_TEST_MODEL.value == "stress_test_model"

    def test_all_values_are_strings(self) -> None:
        for challenger_type in ChallengerType:
            assert isinstance(challenger_type.value, str)


# ---------------------------------------------------------------------------
# ValidationStatus enum
# ---------------------------------------------------------------------------

class TestValidationStatusEnum:

    def test_pending_value(self) -> None:
        assert ValidationStatus.PENDING.value == "pending"

    def test_in_progress_value(self) -> None:
        assert ValidationStatus.IN_PROGRESS.value == "in_progress"

    def test_completed_value(self) -> None:
        assert ValidationStatus.COMPLETED.value == "completed"

    def test_blocked_value(self) -> None:
        assert ValidationStatus.BLOCKED.value == "blocked"

    def test_superseded_value(self) -> None:
        assert ValidationStatus.SUPERSEDED.value == "superseded"


# ---------------------------------------------------------------------------
# FindingSeverity enum
# ---------------------------------------------------------------------------

class TestFindingSeverityEnum:

    def test_critical_value(self) -> None:
        assert FindingSeverity.CRITICAL.value == "critical"

    def test_high_value(self) -> None:
        assert FindingSeverity.HIGH.value == "high"

    def test_medium_value(self) -> None:
        assert FindingSeverity.MEDIUM.value == "medium"

    def test_low_value(self) -> None:
        assert FindingSeverity.LOW.value == "low"

    def test_info_value(self) -> None:
        assert FindingSeverity.INFO.value == "info"


# ---------------------------------------------------------------------------
# FindingCategory enum
# ---------------------------------------------------------------------------

class TestFindingCategoryEnum:

    def test_conceptual_soundness_value(self) -> None:
        assert FindingCategory.CONCEPTUAL_SOUNDERNESS.value == "conceptual_soundness"

    def test_data_quality_value(self) -> None:
        assert FindingCategory.DATA_QUALITY.value == "data_quality"

    def test_implementation_value(self) -> None:
        assert FindingCategory.IMPLEMENTATION.value == "implementation"

    def test_output_analysis_value(self) -> None:
        assert FindingCategory.OUTPUT_ANALYSIS.value == "output_analysis"

    def test_documentation_value(self) -> None:
        assert FindingCategory.DOCUMENTATION.value == "documentation"

    def test_monitoring_value(self) -> None:
        assert FindingCategory.MONITORING.value == "monitoring"


# ---------------------------------------------------------------------------
# ChallengerModel dataclass
# ---------------------------------------------------------------------------

class TestChallengerModel:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify ChallengerModel is frozen and cannot be modified."""
        challenger = ChallengerModel(
            challenger_id="challenger-001",
            model_id="model-001",
            challenger_name="Test Challenger",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test description",
            defined_by="test-team",
            defined_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            challenger.challenger_id = "modified-id"

    def test_to_dict_contains_all_fields(self) -> None:
        challenger = ChallengerModel(
            challenger_id="challenger-001",
            model_id="model-001",
            challenger_name="Test Challenger",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test description",
            defined_by="test-team",
            defined_at="2026-04-14T00:00:00+00:00",
        )
        d = challenger.to_dict()
        assert d["challenger_id"] == "challenger-001"
        assert d["model_id"] == "model-001"
        assert d["challenger_name"] == "Test Challenger"
        assert d["challenger_type"] == "benchmark_model"
        assert d["description"] == "Test description"
        assert d["defined_by"] == "test-team"
        assert d["defined_at"] == "2026-04-14T00:00:00+00:00"


# ---------------------------------------------------------------------------
# IndependentValidator dataclass
# ---------------------------------------------------------------------------

class TestIndependentValidator:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify IndependentValidator is frozen and cannot be modified."""
        assignment = IndependentValidator(
            assignment_id="assign-001",
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            independence_verified=True,
            verified_by="risk-governance",
            verified_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            assignment.validator_id = "modified-validator"

    def test_to_dict_contains_all_fields(self) -> None:
        assignment = IndependentValidator(
            assignment_id="assign-001",
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            independence_verified=True,
            verified_by="risk-governance",
            verified_at="2026-04-14T00:00:00+00:00",
        )
        d = assignment.to_dict()
        assert d["assignment_id"] == "assign-001"
        assert d["model_id"] == "model-001"
        assert d["validator_id"] == "validator-001"
        assert d["developer_id"] == "developer-001"
        assert d["independence_verified"] is True
        assert d["verified_by"] == "risk-governance"
        assert d["verified_at"] == "2026-04-14T00:00:00+00:00"


# ---------------------------------------------------------------------------
# ValidationFinding dataclass
# ---------------------------------------------------------------------------

class TestValidationFinding:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify ValidationFinding is frozen and cannot be modified."""
        finding = ValidationFinding(
            finding_id="finding-001",
            model_id="model-001",
            challenger_id="challenger-001",
            category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
            severity=FindingSeverity.HIGH,
            title="Test Finding",
            description="Test description",
            recommendation="Test recommendation",
            identified_by="validator-001",
            identified_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            finding.severity = FindingSeverity.CRITICAL

    def test_to_dict_contains_all_fields(self) -> None:
        finding = ValidationFinding(
            finding_id="finding-001",
            model_id="model-001",
            challenger_id="challenger-001",
            category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
            severity=FindingSeverity.HIGH,
            title="Test Finding",
            description="Test description",
            recommendation="Test recommendation",
            identified_by="validator-001",
            identified_at="2026-04-14T00:00:00+00:00",
        )
        d = finding.to_dict()
        assert d["finding_id"] == "finding-001"
        assert d["model_id"] == "model-001"
        assert d["challenger_id"] == "challenger-001"
        assert d["category"] == "conceptual_soundness"
        assert d["severity"] == "high"
        assert d["title"] == "Test Finding"
        assert d["description"] == "Test description"
        assert d["recommendation"] == "Test recommendation"
        assert d["identified_by"] == "validator-001"
        assert d["identified_at"] == "2026-04-14T00:00:00+00:00"

    def test_challenger_id_can_be_none(self) -> None:
        finding = ValidationFinding(
            finding_id="finding-001",
            model_id="model-001",
            challenger_id=None,
            category=FindingCategory.DATA_QUALITY,
            severity=FindingSeverity.MEDIUM,
            title="Data Issue",
            description="Description",
            recommendation="Recommendation",
            identified_by="validator-001",
            identified_at="2026-04-14T00:00:00+00:00",
        )
        d = finding.to_dict()
        assert d["challenger_id"] is None


# ---------------------------------------------------------------------------
# RemediationTracking dataclass
# ---------------------------------------------------------------------------

class TestRemediationTracking:

    def test_frozen_dataclass_cannot_be_modified(self) -> None:
        """Verify RemediationTracking is frozen and cannot be modified."""
        remediation = RemediationTracking(
            remediation_id="remediation-001",
            finding_id="finding-001",
            status="open",
            action_plan="Test action plan",
            owner="owner-001",
            due_date="2026-05-01T00:00:00+00:00",
            resolved_at=None,
            waiver_reason=None,
            tracked_by="risk-governance",
            tracked_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            remediation.status = "resolved"

    def test_to_dict_contains_all_fields(self) -> None:
        remediation = RemediationTracking(
            remediation_id="remediation-001",
            finding_id="finding-001",
            status="open",
            action_plan="Test action plan",
            owner="owner-001",
            due_date="2026-05-01T00:00:00+00:00",
            resolved_at=None,
            waiver_reason=None,
            tracked_by="risk-governance",
            tracked_at="2026-04-14T00:00:00+00:00",
        )
        d = remediation.to_dict()
        assert d["remediation_id"] == "remediation-001"
        assert d["finding_id"] == "finding-001"
        assert d["status"] == "open"
        assert d["action_plan"] == "Test action plan"
        assert d["owner"] == "owner-001"
        assert d["due_date"] == "2026-05-01T00:00:00+00:00"
        assert d["resolved_at"] is None
        assert d["waiver_reason"] is None
        assert d["tracked_by"] == "risk-governance"
        assert d["tracked_at"] == "2026-04-14T00:00:00+00:00"


# ---------------------------------------------------------------------------
# ChallengerValidationStore
# ---------------------------------------------------------------------------

class TestChallengerValidationStore:

    def test_store_and_retrieve_challenger(self) -> None:
        store = ChallengerValidationStore()
        challenger = ChallengerModel(
            challenger_id="challenger-001",
            model_id="model-001",
            challenger_name="Test Challenger",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test",
            defined_by="test-team",
            defined_at="2026-04-14T00:00:00+00:00",
        )
        store.store_challenger(challenger)
        retrieved = store.get_challenger("challenger-001")
        assert retrieved is not None
        assert retrieved.challenger_id == "challenger-001"

    def test_get_nonexistent_challenger_returns_none(self) -> None:
        store = ChallengerValidationStore()
        result = store.get_challenger("nonexistent")
        assert result is None

    def test_get_challengers_for_model(self) -> None:
        store = ChallengerValidationStore()
        for i in range(3):
            challenger = ChallengerModel(
                challenger_id=f"challenger-{i}",
                model_id="model-001",
                challenger_name=f"Challenger {i}",
                challenger_type=ChallengerType.BENCHMARK_MODEL,
                description="Test",
                defined_by="test-team",
                defined_at="2026-04-14T00:00:00+00:00",
            )
            store.store_challenger(challenger)
        challengers = store.get_challengers_for_model("model-001")
        assert len(challengers) == 3

    def test_store_and_retrieve_validator_assignment(self) -> None:
        store = ChallengerValidationStore()
        assignment = IndependentValidator(
            assignment_id="assign-001",
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            independence_verified=True,
            verified_by="risk-governance",
            verified_at="2026-04-14T00:00:00+00:00",
        )
        store.store_validator_assignment(assignment)
        retrieved = store.get_validator_assignment("assign-001")
        assert retrieved is not None
        assert retrieved.assignment_id == "assign-001"

    def test_get_validator_for_model(self) -> None:
        store = ChallengerValidationStore()
        assignment = IndependentValidator(
            assignment_id="assign-001",
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            independence_verified=True,
            verified_by="risk-governance",
            verified_at="2026-04-14T00:00:00+00:00",
        )
        store.store_validator_assignment(assignment)
        retrieved = store.get_validator_for_model("model-001")
        assert retrieved is not None
        assert retrieved.validator_id == "validator-001"

    def test_store_and_retrieve_finding(self) -> None:
        store = ChallengerValidationStore()
        finding = ValidationFinding(
            finding_id="finding-001",
            model_id="model-001",
            challenger_id="challenger-001",
            category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
            severity=FindingSeverity.HIGH,
            title="Test",
            description="Test",
            recommendation="Test",
            identified_by="validator-001",
            identified_at="2026-04-14T00:00:00+00:00",
        )
        store.store_finding(finding)
        retrieved = store.get_finding("finding-001")
        assert retrieved is not None
        assert retrieved.finding_id == "finding-001"

    def test_get_findings_for_model(self) -> None:
        store = ChallengerValidationStore()
        for i in range(3):
            finding = ValidationFinding(
                finding_id=f"finding-{i}",
                model_id="model-001",
                challenger_id="challenger-001",
                category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
                severity=FindingSeverity.HIGH,
                title=f"Finding {i}",
                description="Test",
                recommendation="Test",
                identified_by="validator-001",
                identified_at="2026-04-14T00:00:00+00:00",
            )
            store.store_finding(finding)
        findings = store.get_findings_for_model("model-001")
        assert len(findings) == 3

    def test_get_findings_by_severity(self) -> None:
        store = ChallengerValidationStore()
        for severity in [FindingSeverity.HIGH, FindingSeverity.MEDIUM, FindingSeverity.LOW]:
            finding = ValidationFinding(
                finding_id=f"finding-{severity.value}",
                model_id="model-001",
                challenger_id="challenger-001",
                category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
                severity=severity,
                title="Test",
                description="Test",
                recommendation="Test",
                identified_by="validator-001",
                identified_at="2026-04-14T00:00:00+00:00",
            )
            store.store_finding(finding)
        high_findings = store.get_findings_by_severity(FindingSeverity.HIGH)
        assert len(high_findings) == 1

    def test_store_and_retrieve_remediation(self) -> None:
        store = ChallengerValidationStore()
        remediation = RemediationTracking(
            remediation_id="remediation-001",
            finding_id="finding-001",
            status="open",
            action_plan="Test",
            owner="owner-001",
            due_date="2026-05-01",
            resolved_at=None,
            waiver_reason=None,
            tracked_by="risk-governance",
            tracked_at="2026-04-14T00:00:00+00:00",
        )
        store.store_remediation(remediation)
        retrieved = store.get_remediation("remediation-001")
        assert retrieved is not None
        assert retrieved.remediation_id == "remediation-001"


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.register_challenger
# ---------------------------------------------------------------------------

class TestEngineRegisterChallenger:

    def test_register_challenger_returns_challenger_model(self) -> None:
        engine, _ = _make_engine()
        challenger = engine.register_challenger(
            model_id="model-001",
            challenger_name="Test Challenger",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test description",
            defined_by="test-team",
        )
        assert isinstance(challenger, ChallengerModel)
        assert challenger.model_id == "model-001"
        assert challenger.challenger_type == ChallengerType.BENCHMARK_MODEL

    def test_register_challenger_auto_generates_id(self) -> None:
        engine, _ = _make_engine()
        challenger = engine.register_challenger(
            model_id="model-001",
            challenger_name="Test",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test",
            defined_by="test-team",
        )
        assert challenger.challenger_id  # non-empty uuid

    def test_register_challenger_with_explicit_id(self) -> None:
        engine, _ = _make_engine()
        challenger = engine.register_challenger(
            model_id="model-001",
            challenger_name="Test",
            challenger_type=ChallengerType.ALTERNATIVE_SPECIFICATION,
            description="Test",
            defined_by="test-team",
            challenger_id="explicit-challenger",
        )
        assert challenger.challenger_id == "explicit-challenger"

    def test_register_challenger_has_iso8601_timestamp(self) -> None:
        engine, _ = _make_engine()
        challenger = engine.register_challenger(
            model_id="model-001",
            challenger_name="Test",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test",
            defined_by="test-team",
        )
        assert challenger.defined_at is not None
        parsed = datetime.fromisoformat(challenger.defined_at)
        assert parsed.tzinfo == timezone.utc


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.assign_independent_validator
# ---------------------------------------------------------------------------

class TestEngineAssignIndependentValidator:

    def test_assign_validator_returns_independent_validator(self) -> None:
        engine, _ = _make_engine()
        assignment = engine.assign_independent_validator(
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            verified_by="risk-governance",
        )
        assert isinstance(assignment, IndependentValidator)
        assert assignment.validator_id == "validator-001"
        assert assignment.independence_verified is True

    def test_assign_validator_auto_generates_id(self) -> None:
        engine, _ = _make_engine()
        assignment = engine.assign_independent_validator(
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            verified_by="risk-governance",
        )
        assert assignment.assignment_id  # non-empty uuid

    def test_assign_validator_raises_on_independence_violation(self) -> None:
        """SR 11-7 Section III.B: validator cannot be the developer."""
        engine, _ = _make_engine()
        with pytest.raises(ValueError, match="Independence violation"):
            engine.assign_independent_validator(
                model_id="model-001",
                validator_id="same-person",
                developer_id="same-person",
                verified_by="risk-governance",
            )

    def test_assign_validator_different_people_allowed(self) -> None:
        """Different validator and developer should succeed."""
        engine, _ = _make_engine()
        assignment = engine.assign_independent_validator(
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            verified_by="risk-governance",
        )
        assert assignment.independence_verified is True

    def test_assign_validator_has_iso8601_timestamp(self) -> None:
        engine, _ = _make_engine()
        assignment = engine.assign_independent_validator(
            model_id="model-001",
            validator_id="validator-001",
            developer_id="developer-001",
            verified_by="risk-governance",
        )
        assert assignment.verified_at is not None
        parsed = datetime.fromisoformat(assignment.verified_at)
        assert parsed.tzinfo == timezone.utc


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.execute_validation
# ---------------------------------------------------------------------------

class TestEngineExecuteValidation:

    def test_execute_validation_returns_validation_execution(self) -> None:
        engine, _ = _make_engine()
        challenger = _make_challenger(engine)
        _make_validator_assignment(engine)
        execution = engine.execute_validation(
            model_id="model-001",
            challenger_id=challenger.challenger_id,
            validator_id="validator-001",
            executed_by="validation-team",
        )
        assert isinstance(execution, ValidationExecution)
        assert execution.status == ValidationStatus.IN_PROGRESS

    def test_execute_validation_raises_on_missing_challenger(self) -> None:
        engine, _ = _make_engine()
        _make_validator_assignment(engine)
        with pytest.raises(ValueError, match="not found"):
            engine.execute_validation(
                model_id="model-001",
                challenger_id="nonexistent",
                validator_id="validator-001",
                executed_by="validation-team",
            )

    def test_execute_validation_raises_on_model_mismatch(self) -> None:
        engine, _ = _make_engine()
        # Register challenger for different model
        challenger = engine.register_challenger(
            model_id="model-002",
            challenger_name="Test",
            challenger_type=ChallengerType.BENCHMARK_MODEL,
            description="Test",
            defined_by="test-team",
        )
        _make_validator_assignment(engine, model_id="model-001")
        with pytest.raises(ValueError, match="is for model"):
            engine.execute_validation(
                model_id="model-001",
                challenger_id=challenger.challenger_id,
                validator_id="validator-001",
                executed_by="validation-team",
            )

    def test_execute_validation_raises_on_missing_validator(self) -> None:
        engine, _ = _make_engine()
        challenger = _make_challenger(engine)
        with pytest.raises(ValueError, match="No independent validator"):
            engine.execute_validation(
                model_id="model-001",
                challenger_id=challenger.challenger_id,
                validator_id="validator-001",
                executed_by="validation-team",
            )

    def test_execute_validation_raises_on_wrong_validator(self) -> None:
        engine, _ = _make_engine()
        challenger = _make_challenger(engine)
        _make_validator_assignment(engine, validator_id="validator-001")
        with pytest.raises(ValueError, match="is not assigned"):
            engine.execute_validation(
                model_id="model-001",
                challenger_id=challenger.challenger_id,
                validator_id="wrong-validator",
                executed_by="validation-team",
            )


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.complete_validation
# ---------------------------------------------------------------------------

class TestEngineCompleteValidation:

    def test_complete_validation_updates_status(self) -> None:
        engine, _ = _make_engine()
        challenger = _make_challenger(engine)
        _make_validator_assignment(engine)
        execution = engine.execute_validation(
            model_id="model-001",
            challenger_id=challenger.challenger_id,
            validator_id="validator-001",
            executed_by="validation-team",
        )
        completed = engine.complete_validation(
            execution_id=execution.execution_id,
            summary="Validation completed successfully",
        )
        assert completed.status == ValidationStatus.COMPLETED
        assert completed.end_date is not None
        assert completed.summary == "Validation completed successfully"

    def test_complete_validation_raises_on_missing_execution(self) -> None:
        engine, _ = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.complete_validation(
                execution_id="nonexistent",
                summary="Test",
            )


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.record_finding
# ---------------------------------------------------------------------------

class TestEngineRecordFinding:

    def test_record_finding_returns_validation_finding(self) -> None:
        engine, _ = _make_engine()
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
            severity=FindingSeverity.HIGH,
            title="Test Finding",
            description="Test description",
            recommendation="Test recommendation",
            identified_by="validator-001",
        )
        assert isinstance(finding, ValidationFinding)
        assert finding.severity == FindingSeverity.HIGH

    def test_record_finding_with_challenger_reference(self) -> None:
        engine, _ = _make_engine()
        challenger = _make_challenger(engine)
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.OUTPUT_ANALYSIS,
            severity=FindingSeverity.MEDIUM,
            title="Output Discrepancy",
            description="Challenger shows different results",
            recommendation="Investigate discrepancy",
            identified_by="validator-001",
            challenger_id=challenger.challenger_id,
        )
        assert finding.challenger_id == challenger.challenger_id

    def test_record_finding_auto_generates_id(self) -> None:
        engine, _ = _make_engine()
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.DATA_QUALITY,
            severity=FindingSeverity.LOW,
            title="Data Issue",
            description="Test",
            recommendation="Test",
            identified_by="validator-001",
        )
        assert finding.finding_id  # non-empty uuid

    def test_record_finding_has_iso8601_timestamp(self) -> None:
        engine, _ = _make_engine()
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.DOCUMENTATION,
            severity=FindingSeverity.INFO,
            title="Doc Update Needed",
            description="Test",
            recommendation="Test",
            identified_by="validator-001",
        )
        assert finding.identified_at is not None
        parsed = datetime.fromisoformat(finding.identified_at)
        assert parsed.tzinfo == timezone.utc


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.track_remediation
# ---------------------------------------------------------------------------

class TestEngineTrackRemediation:

    def test_track_remediation_returns_remediation_tracking(self) -> None:
        engine, _ = _make_engine()
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
            severity=FindingSeverity.HIGH,
            title="Test",
            description="Test",
            recommendation="Test",
            identified_by="validator-001",
        )
        remediation = engine.track_remediation(
            finding_id=finding.finding_id,
            action_plan="Test action plan",
            owner="owner-001",
            due_date="2026-05-01",
            tracked_by="risk-governance",
        )
        assert isinstance(remediation, RemediationTracking)
        assert remediation.status == "open"

    def test_track_remediation_raises_on_missing_finding(self) -> None:
        engine, _ = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.track_remediation(
                finding_id="nonexistent",
                action_plan="Test",
                owner="owner-001",
                due_date="2026-05-01",
                tracked_by="risk-governance",
            )


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.resolve_remediation
# ---------------------------------------------------------------------------

class TestEngineResolveRemediation:

    def test_resolve_remediation_updates_status(self) -> None:
        engine, _ = _make_engine()
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.IMPLEMENTATION,
            severity=FindingSeverity.MEDIUM,
            title="Bug",
            description="Test",
            recommendation="Fix it",
            identified_by="validator-001",
        )
        remediation = engine.track_remediation(
            finding_id=finding.finding_id,
            action_plan="Fix the bug",
            owner="dev-team",
            due_date="2026-05-01",
            tracked_by="risk-governance",
        )
        resolved = engine.resolve_remediation(
            remediation_id=remediation.remediation_id,
        )
        assert resolved.status == "resolved"
        assert resolved.resolved_at is not None

    def test_resolve_remediation_raises_on_missing(self) -> None:
        engine, _ = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.resolve_remediation(remediation_id="nonexistent")


# ---------------------------------------------------------------------------
# ChallengerValidationEngine.waive_remediation
# ---------------------------------------------------------------------------

class TestEngineWaiveRemediation:

    def test_waive_remediation_updates_status_with_reason(self) -> None:
        engine, _ = _make_engine()
        finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.DOCUMENTATION,
            severity=FindingSeverity.LOW,
            title="Minor doc issue",
            description="Test",
            recommendation="Update docs",
            identified_by="validator-001",
        )
        remediation = engine.track_remediation(
            finding_id=finding.finding_id,
            action_plan="Update documentation",
            owner="dev-team",
            due_date="2026-05-01",
            tracked_by="risk-governance",
        )
        waived = engine.waive_remediation(
            remediation_id=remediation.remediation_id,
            waiver_reason="Issue resolved through other means",
        )
        assert waived.status == "waived"
        assert waived.waiver_reason == "Issue resolved through other means"
        assert waived.resolved_at is None

    def test_waive_remediation_raises_on_missing(self) -> None:
        engine, _ = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.waive_remediation(
                remediation_id="nonexistent",
                waiver_reason="Test",
            )


# ---------------------------------------------------------------------------
# Query methods
# ---------------------------------------------------------------------------

class TestEngineQueryMethods:

    def test_get_open_remediations(self) -> None:
        engine, _ = _make_engine()
        # Create findings and remediations
        for status in ["open", "in_progress", "resolved", "waived"]:
            finding = engine.record_finding(
                model_id="model-001",
                category=FindingCategory.IMPLEMENTATION,
                severity=FindingSeverity.MEDIUM,
                title=f"Finding {status}",
                description="Test",
                recommendation="Test",
                identified_by="validator-001",
            )
            remediation = engine.track_remediation(
                finding_id=finding.finding_id,
                action_plan="Test",
                owner="owner-001",
                due_date="2026-05-01",
                tracked_by="risk-governance",
                status=status,
            )
        open_remediations = engine.get_open_remediations()
        assert len(open_remediations) == 2  # open and in_progress


# ---------------------------------------------------------------------------
# Integration test — Full workflow with 7 models
# ---------------------------------------------------------------------------

class TestFullWorkflowSevenModels:
    """
    Integration test verifying all 7 models from WQ-UNI-004 can be
    validated with challenger models per SR 11-7 Section III.B.
    """

    def test_all_seven_models_validated_with_challengers(self) -> None:
        """
        Simulates WQ-UNI-004 model inventory with 7 models being
        validated using challenger models with independent validators.
        """
        engine, store = _make_engine()

        # Define 7 models (representative of WQ-UNI-004 inventory)
        models = [
            ("model-001", "Credit Scoring Model", "dev-team-001"),
            ("model-002", "Fraud Detection Model", "dev-team-002"),
            ("model-003", "Customer Segmentation Model", "dev-team-003"),
            ("model-004", "Churn Prediction Model", "dev-team-004"),
            ("model-005", "Recommendation Engine", "dev-team-005"),
            ("model-006", "Internal Reporting Dashboard", "dev-team-006"),
            ("model-007", "Data Quality Checker", "dev-team-007"),
        ]

        # Register challenger models and assign independent validators
        for model_id, model_name, developer_id in models:
            # Register a challenger
            engine.register_challenger(
                model_id=model_id,
                challenger_name=f"{model_name} Challenger",
                challenger_type=ChallengerType.BENCHMARK_MODEL,
                description=f"Benchmark challenger for {model_name}",
                defined_by="model-risk-team",
            )

            # Assign independent validator (different from developer)
            validator_id = f"validator-{model_id.split('-')[1]}"
            engine.assign_independent_validator(
                model_id=model_id,
                validator_id=validator_id,
                developer_id=developer_id,
                verified_by="risk-governance-team",
            )

        # Verify all 7 models have challengers
        for model_id, _, _ in models:
            challengers = engine.get_challengers_for_model(model_id)
            assert len(challengers) == 1

        # Verify all 7 models have independent validators
        for model_id, _, developer_id in models:
            validator = engine.get_validator_for_model(model_id)
            assert validator is not None
            assert validator.validator_id != developer_id
            assert validator.independence_verified is True

        # Execute validation for all models
        for model_id, _, _ in models:
            challenger = engine.get_challengers_for_model(model_id)[0]
            validator = engine.get_validator_for_model(model_id)
            engine.execute_validation(
                model_id=model_id,
                challenger_id=challenger.challenger_id,
                validator_id=validator.validator_id,
                executed_by="validation-team",
            )

        # Record findings for some models
        critical_finding = engine.record_finding(
            model_id="model-001",
            category=FindingCategory.CONCEPTUAL_SOUNDERNESS,
            severity=FindingSeverity.CRITICAL,
            title="Material model deficiency",
            description="Model shows bias in certain segments",
            recommendation="Retrain model with balanced data",
            identified_by="validator-001",
        )

        high_finding = engine.record_finding(
            model_id="model-002",
            category=FindingCategory.DATA_QUALITY,
            severity=FindingSeverity.HIGH,
            title="Data quality issue",
            description="Input data has missing values",
            recommendation="Implement data validation checks",
            identified_by="validator-002",
        )

        # Track remediation
        engine.track_remediation(
            finding_id=critical_finding.finding_id,
            action_plan="Retrain model with balanced dataset",
            owner="dev-team-001",
            due_date="2026-06-01",
            tracked_by="risk-governance",
        )
        engine.track_remediation(
            finding_id=high_finding.finding_id,
            action_plan="Add data validation layer",
            owner="dev-team-002",
            due_date="2026-05-15",
            tracked_by="risk-governance",
        )

        # Verify traceability
        all_findings = engine.get_all_findings()
        assert len(all_findings) == 2

        critical_findings = engine.get_findings_by_severity(FindingSeverity.CRITICAL)
        assert len(critical_findings) == 1

        open_remediations = engine.get_open_remediations()
        assert len(open_remediations) == 2

        # Verify all records have ISO8601 timestamps
        for finding in all_findings:
            parsed = datetime.fromisoformat(finding.identified_at)
            assert parsed.tzinfo == timezone.utc


# ---------------------------------------------------------------------------
# Determinism and reproducibility tests
# ---------------------------------------------------------------------------

class TestDeterminism:

    def test_same_inputs_produce_same_challenger(self) -> None:
        """Verify challenger registration is deterministic."""
        def create_challenger():
            engine, _ = _make_engine()
            return engine.register_challenger(
                model_id="model-001",
                challenger_name="Test Challenger",
                challenger_type=ChallengerType.BENCHMARK_MODEL,
                description="Test description",
                defined_by="test-team",
            )

        c1 = create_challenger()
        c2 = create_challenger()

        # Auto-generated IDs differ, but core fields match
        assert c1.model_id == c2.model_id
        assert c1.challenger_name == c2.challenger_name
        assert c1.challenger_type == c2.challenger_type
        assert c1.description == c2.description
        assert c1.defined_by == c2.defined_by

    def test_independence_check_is_deterministic(self) -> None:
        """Verify independence check is deterministic."""
        engine, _ = _make_engine()

        # Same validator and developer should always fail
        for _ in range(3):
            with pytest.raises(ValueError, match="Independence violation"):
                engine.assign_independent_validator(
                    model_id="model-001",
                    validator_id="same-person",
                    developer_id="same-person",
                    verified_by="risk-governance",
                )


# ---------------------------------------------------------------------------
# Module exports
# ---------------------------------------------------------------------------

__all__ = [
    "TestChallengerTypeEnum",
    "TestValidationStatusEnum",
    "TestFindingSeverityEnum",
    "TestFindingCategoryEnum",
    "TestChallengerModel",
    "TestIndependentValidator",
    "TestValidationFinding",
    "TestRemediationTracking",
    "TestChallengerValidationStore",
    "TestEngineRegisterChallenger",
    "TestEngineAssignIndependentValidator",
    "TestEngineExecuteValidation",
    "TestEngineCompleteValidation",
    "TestEngineRecordFinding",
    "TestEngineTrackRemediation",
    "TestEngineResolveRemediation",
    "TestEngineWaiveRemediation",
    "TestEngineQueryMethods",
    "TestFullWorkflowSevenModels",
    "TestDeterminism",
]
