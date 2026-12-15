"""
WQ-UNI-058 — Societal & Workforce Impact Tracking: Test Suite

Comprehensive test coverage for integrity tracking system:
- Schema tests: Enum values, record creation, to_dict, invariants
- Store tests: Append, query, filters, replay, thread safety
- Service tests: Validation, trace emission, proof emission, error handling
- Integration tests: Full workflow with all 8 admissibility criteria
"""

from __future__ import annotations

import pytest
import threading
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import Mock, MagicMock
import json

from src.protocols.runtime.integrity.integrity_schema import (
    ValidationState,
    VALIDATION_STATES,
    IntegrityRecord,
    AdmissibilityCheck,
    ValidationResult,
    IntegrityViolation,
)
from src.protocols.runtime.integrity.integrity_store import (
    IntegrityRecordStore,
    IntegrityViolationStore,
    IntegrityResultStore,
)
from src.protocols.runtime.integrity.integrity_service import (
    IntegrityTracker,
    validate_integrity,
    ADMISSIBILITY_CRITERIA,
)


# =============================================================================
# Schema Tests
# =============================================================================

class TestValidationState:
    """Test ValidationState enum (closed taxonomy)."""

    def test_valid_state_exists(self):
        """Test VALID state value."""
        assert ValidationState.VALID == "valid"

    def test_invalid_state_exists(self):
        """Test INVALID state value."""
        assert ValidationState.INVALID == "invalid"

    def test_missing_data_state_exists(self):
        """Test MISSING_DATA state value."""
        assert ValidationState.MISSING_DATA == "missing_data"

    def test_non_deterministic_state_exists(self):
        """Test NON_DETERMINISTIC state value."""
        assert ValidationState.NON_DETERMINISTIC == "non_deterministic"

    def test_temporal_invalid_state_exists(self):
        """Test TEMPORAL_INVALID state value."""
        assert ValidationState.TEMPORAL_INVALID == "temporal_invalid"

    def test_schema_mismatch_state_exists(self):
        """Test SCHEMA_MISMATCH state value."""
        assert ValidationState.SCHEMA_MISMATCH == "schema_mismatch"

    def test_admissibility_failed_state_exists(self):
        """Test ADMISSIBILITY_FAILED state value."""
        assert ValidationState.ADMISSIBILITY_FAILED == "admissibility_failed"

    def test_cross_system_mismatch_state_exists(self):
        """Test CROSS_SYSTEM_MISMATCH state value."""
        assert ValidationState.CROSS_SYSTEM_MISMATCH == "cross_system_mismatch"

    def test_all_states_in_frozenset(self):
        """Test all states are in VALIDATION_STATES frozenset."""
        for state in ValidationState:
            assert state in VALIDATION_STATES

    def test_frozenset_is_immutable(self):
        """Test VALIDATION_STATES cannot be modified."""
        with pytest.raises(AttributeError):
            VALIDATION_STATES.add("new_state")


class TestIntegrityRecord:
    """Test IntegrityRecord dataclass."""

    def test_creation_with_required_fields(self):
        """Test creating record with required fields."""
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity="2026-04-14/2026-04-15",
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        assert record.record_id == "rec_001"
        assert record.entity_id == "entity_001"
        assert record.validation_state == ValidationState.VALID

    def test_to_dict(self):
        """Test to_dict serialization."""
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity="2026-04-14/2026-04-15",
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
            cross_system_validated=False,
        )
        d = record.to_dict()
        assert d["record_id"] == "rec_001"
        assert d["validation_state"] == "valid"
        assert d["input_hash"] == "abc123"

    def test_empty_record_id_raises(self):
        """Test empty record_id raises ValueError."""
        with pytest.raises(ValueError, match="record_id cannot be empty"):
            IntegrityRecord(
                record_id="",
                entity_id="entity_001",
                validation_state=ValidationState.VALID,
                timestamp="2026-04-14T00:00:00Z",
                temporal_validity=None,
                input_hash="abc123",
                output_hash="def456",
                admissibility_checked=True,
                schema_validated=True,
            )

    def test_empty_entity_id_raises(self):
        """Test empty entity_id raises ValueError."""
        with pytest.raises(ValueError, match="entity_id cannot be empty"):
            IntegrityRecord(
                record_id="rec_001",
                entity_id="",
                validation_state=ValidationState.VALID,
                timestamp="2026-04-14T00:00:00Z",
                temporal_validity=None,
                input_hash="abc123",
                output_hash="def456",
                admissibility_checked=True,
                schema_validated=True,
            )

    def test_empty_input_hash_raises(self):
        """Test empty input_hash raises ValueError."""
        with pytest.raises(ValueError, match="input_hash cannot be empty"):
            IntegrityRecord(
                record_id="rec_001",
                entity_id="entity_001",
                validation_state=ValidationState.VALID,
                timestamp="2026-04-14T00:00:00Z",
                temporal_validity=None,
                input_hash="",
                output_hash="def456",
                admissibility_checked=True,
                schema_validated=True,
            )

    def test_frozen(self):
        """Test record is immutable."""
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        with pytest.raises(Exception):  # frozen dataclass raises different errors on different Python versions
            record.record_id = "rec_002"


class TestAdmissibilityCheck:
    """Test AdmissibilityCheck dataclass."""

    def test_creation(self):
        """Test creating admissibility check."""
        check = AdmissibilityCheck(
            criterion_id="ADM-001",
            criterion_name="validated_inputs",
            passed=True,
            reason="All inputs validated",
            checked_at="2026-04-14T00:00:00Z",
            checked_by="integrity_tracker",
        )
        assert check.passed is True
        assert check.criterion_id == "ADM-001"

    def test_to_dict(self):
        """Test to_dict serialization."""
        check = AdmissibilityCheck(
            criterion_id="ADM-001",
            criterion_name="validated_inputs",
            passed=False,
            reason="Input is None",
            checked_at="2026-04-14T00:00:00Z",
            checked_by="integrity_tracker",
        )
        d = check.to_dict()
        assert d["passed"] is False
        assert d["reason"] == "Input is None"


class TestValidationResult:
    """Test ValidationResult dataclass."""

    def test_creation_valid(self):
        """Test creating valid result."""
        result = ValidationResult(
            result_id="res_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            checks_performed=["ADM-001", "ADM-002"],
            failures=[],
            temporal_validity="2026-04-14/2026-04-15",
            deterministic_hash="sha256_abc",
            trace_id="trace_001",
        )
        assert result.validation_state == ValidationState.VALID
        assert result.failures == []

    def test_creation_with_failures(self):
        """Test creating result with failures."""
        result = ValidationResult(
            result_id="res_001",
            entity_id="entity_001",
            validation_state=ValidationState.INVALID,
            checks_performed=["ADM-001"],
            failures=["Input is None"],
            temporal_validity=None,
            deterministic_hash="sha256_abc",
            trace_id="trace_001",
        )
        assert result.validation_state == ValidationState.INVALID
        assert "Input is None" in result.failures

    def test_valid_state_requires_empty_failures(self):
        """Test VALID state requires empty failures list."""
        with pytest.raises(ValueError, match="VALID state requires empty failures list"):
            ValidationResult(
                result_id="res_001",
                entity_id="entity_001",
                validation_state=ValidationState.VALID,
                checks_performed=["ADM-001"],
                failures=["Some failure"],
                temporal_validity=None,
                deterministic_hash="sha256_abc",
                trace_id="trace_001",
            )

    def test_to_dict(self):
        """Test to_dict serialization."""
        result = ValidationResult(
            result_id="res_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            checks_performed=["ADM-001"],
            failures=[],
            temporal_validity="2026-04-14/2026-04-15",
            deterministic_hash="sha256_abc",
            trace_id="trace_001",
            admissibility_checks=[],
            schema_validated=True,
        )
        d = result.to_dict()
        assert d["validation_state"] == "valid"
        assert d["schema_validated"] is True


class TestIntegrityViolation:
    """Test IntegrityViolation dataclass."""

    def test_creation(self):
        """Test creating violation."""
        violation = IntegrityViolation(
            violation_id="viol_001",
            entity_id="entity_001",
            violation_type="missing_data",
            validation_state=ValidationState.MISSING_DATA,
            reason="Input field 'name' is None",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="integrity_tracker",
            record_id="rec_001",
        )
        assert violation.violation_id == "viol_001"
        assert violation.record_id == "rec_001"

    def test_to_dict(self):
        """Test to_dict serialization."""
        violation = IntegrityViolation(
            violation_id="viol_001",
            entity_id="entity_001",
            violation_type="missing_data",
            validation_state=ValidationState.MISSING_DATA,
            reason="Input field 'name' is None",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="integrity_tracker",
        )
        d = violation.to_dict()
        assert d["validation_state"] == "missing_data"


# =============================================================================
# Store Tests
# =============================================================================

class TestIntegrityRecordStore:
    """Test IntegrityRecordStore."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create temporary store for testing."""
        store_path = tmp_path / "test_records.jsonl"
        store = IntegrityRecordStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """Test appending a record."""
        store, path = temp_store
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record)
        assert len(store.get_all()) == 1

    def test_append_none_raises(self, temp_store):
        """Test appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="record cannot be None"):
            store.append(None)

    def test_get_by_entity(self, temp_store):
        """Test querying by entity_id."""
        store, path = temp_store
        record1 = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        record2 = IntegrityRecord(
            record_id="rec_002",
            entity_id="entity_002",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:01Z",
            temporal_validity=None,
            input_hash="abc124",
            output_hash="def457",
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record1)
        store.append(record2)

        results = store.get_by_entity("entity_001")
        assert len(results) == 1
        assert results[0].entity_id == "entity_001"

    def test_get_by_state(self, temp_store):
        """Test querying by validation state."""
        store, path = temp_store
        record1 = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        record2 = IntegrityRecord(
            record_id="rec_002",
            entity_id="entity_002",
            validation_state=ValidationState.INVALID,
            timestamp="2026-04-14T00:00:01Z",
            temporal_validity=None,
            input_hash="abc124",
            output_hash="def457",
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record1)
        store.append(record2)

        valid_results = store.get_by_state(ValidationState.VALID)
        invalid_results = store.get_by_state(ValidationState.INVALID)

        assert len(valid_results) == 1
        assert len(invalid_results) == 1

    def test_get_by_input_hash(self, temp_store):
        """Test querying by input hash for replay."""
        store, path = temp_store
        record1 = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="same_hash",
            output_hash="out1",
            admissibility_checked=True,
            schema_validated=True,
        )
        record2 = IntegrityRecord(
            record_id="rec_002",
            entity_id="entity_002",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:01Z",
            temporal_validity=None,
            input_hash="same_hash",  # Same input
            output_hash="out1",  # Same output (deterministic)
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record1)
        store.append(record2)

        results = store.get_by_input_hash("same_hash")
        assert len(results) == 2

    def test_replay_log(self, temp_store):
        """Test replay log retrieval."""
        store, path = temp_store
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="replay_hash",
            output_hash="out1",
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record)

        replay = store.get_replay_log("replay_hash")
        assert len(replay) == 1
        assert replay[0].input_hash == "replay_hash"

    def test_get_coverage_summary(self, temp_store):
        """Test coverage summary."""
        store, path = temp_store
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record)

        summary = store.get_coverage_summary()
        assert summary["total_records"] == 1
        assert summary["valid_count"] == 1

    def test_persistence(self, temp_store):
        """Test records persist to file."""
        store, path = temp_store
        record = IntegrityRecord(
            record_id="rec_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            timestamp="2026-04-14T00:00:00Z",
            temporal_validity=None,
            input_hash="abc123",
            output_hash="def456",
            admissibility_checked=True,
            schema_validated=True,
        )
        store.append(record)

        # Create new store from same file
        store2 = IntegrityRecordStore(storage_path=path)
        assert len(store2.get_all()) == 1


class TestIntegrityViolationStore:
    """Test IntegrityViolationStore."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create temporary store for testing."""
        store_path = tmp_path / "test_violations.jsonl"
        store = IntegrityViolationStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """Test appending a violation."""
        store, path = temp_store
        violation = IntegrityViolation(
            violation_id="viol_001",
            entity_id="entity_001",
            violation_type="missing_data",
            validation_state=ValidationState.MISSING_DATA,
            reason="Test violation",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="test",
        )
        store.append(violation)
        assert len(store.get_all()) == 1

    def test_append_none_raises(self, temp_store):
        """Test appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="violation cannot be None"):
            store.append(None)

    def test_get_by_entity(self, temp_store):
        """Test querying by entity_id."""
        store, path = temp_store
        v1 = IntegrityViolation(
            violation_id="viol_001",
            entity_id="entity_001",
            violation_type="missing_data",
            validation_state=ValidationState.MISSING_DATA,
            reason="Test",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="test",
        )
        v2 = IntegrityViolation(
            violation_id="viol_002",
            entity_id="entity_002",
            violation_type="schema_mismatch",
            validation_state=ValidationState.SCHEMA_MISMATCH,
            reason="Test",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="test",
        )
        store.append(v1)
        store.append(v2)

        results = store.get_by_entity("entity_001")
        assert len(results) == 1

    def test_get_by_type(self, temp_store):
        """Test querying by violation type."""
        store, path = temp_store
        v1 = IntegrityViolation(
            violation_id="viol_001",
            entity_id="entity_001",
            violation_type="missing_data",
            validation_state=ValidationState.MISSING_DATA,
            reason="Test",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="test",
        )
        v2 = IntegrityViolation(
            violation_id="viol_002",
            entity_id="entity_001",
            violation_type="schema_mismatch",
            validation_state=ValidationState.SCHEMA_MISMATCH,
            reason="Test",
            detected_at="2026-04-14T00:00:00Z",
            detected_by="test",
        )
        store.append(v1)
        store.append(v2)

        missing = store.get_by_type("missing_data")
        schema = store.get_by_type("schema_mismatch")

        assert len(missing) == 1
        assert len(schema) == 1


class TestIntegrityResultStore:
    """Test IntegrityResultStore."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create temporary store for testing."""
        store_path = tmp_path / "test_results.jsonl"
        store = IntegrityResultStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """Test appending a result."""
        store, path = temp_store
        result = ValidationResult(
            result_id="res_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            checks_performed=["ADM-001"],
            failures=[],
            temporal_validity="2026-04-14/2026-04-15",
            deterministic_hash="sha256_abc",
            trace_id="trace_001",
        )
        store.append(result)
        assert len(store.get_all()) == 1

    def test_get_by_hash(self, temp_store):
        """Test querying by deterministic hash."""
        store, path = temp_store
        result = ValidationResult(
            result_id="res_001",
            entity_id="entity_001",
            validation_state=ValidationState.VALID,
            checks_performed=["ADM-001"],
            failures=[],
            temporal_validity="2026-04-14/2026-04-15",
            deterministic_hash="unique_hash_123",
            trace_id="trace_001",
        )
        store.append(result)

        retrieved = store.get_by_hash("unique_hash_123")
        assert retrieved is not None
        assert retrieved.result_id == "res_001"


# =============================================================================
# Service Tests
# =============================================================================

class TestIntegrityTracker:
    """Test IntegrityTracker service."""

    @pytest.fixture
    def tracker(self, tmp_path):
        """Create tracker with temporary stores."""
        record_store = IntegrityRecordStore(storage_path=tmp_path / "records.jsonl")
        violation_store = IntegrityViolationStore(storage_path=tmp_path / "violations.jsonl")
        result_store = IntegrityResultStore(storage_path=tmp_path / "results.jsonl")
        return IntegrityTracker(
            record_store=record_store,
            violation_store=violation_store,
            result_store=result_store,
        )

    def test_validate_valid_input(self, tracker):
        """Test validation with valid input."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )
        assert result.entity_id == "workflow_001"
        assert result.validation_state == ValidationState.VALID
        assert result.failures == []

    def test_validate_none_input_raises(self, tracker):
        """Test validation with None input raises ValueError."""
        with pytest.raises(ValueError, match="input_state must be a non-empty dict"):
            tracker.validate(
                entity_id="workflow_001",
                input_state=None,
                output_state={"result": "output"},
            )

    def test_validate_none_output_raises(self, tracker):
        """Test validation with None output raises ValueError."""
        with pytest.raises(ValueError, match="output_state must be a non-empty dict"):
            tracker.validate(
                entity_id="workflow_001",
                input_state={"data": "value"},
                output_state=None,
            )

    def test_validate_missing_temporal_validity(self, tracker):
        """Test validation fails without temporal validity."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity=None,
        )
        # Temporal validity check fails - state should reflect this
        assert result.validation_state != ValidationState.VALID
        # Check that temporal validity failure is in the failures list
        assert any("temporal" in f.lower() for f in result.failures)

    def test_validate_missing_input_validation_marker(self, tracker):
        """Test validation fails without explicit validation marker."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value"},  # No "validated" key
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )
        assert result.validation_state in [
            ValidationState.ADMISSIBILITY_FAILED,
            ValidationState.INVALID,
        ]

    def test_validate_missing_schema_type(self, tracker):
        """Test validation fails without schema type."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output"},  # No "type" or "_type" key
            temporal_validity="2026-04-14/2026-04-15",
        )
        assert result.validation_state == ValidationState.SCHEMA_MISMATCH

    def test_validate_deterministic_replay(self, tracker):
        """Test deterministic replay validation."""
        # First validation
        result1 = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        # Second validation with same input but different output (non-deterministic)
        result2 = tracker.validate(
            entity_id="workflow_002",
            input_state={"data": "value", "validated": True},  # Same input hash
            output_state={"result": "different_output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        assert result2.validation_state == ValidationState.NON_DETERMINISTIC

    def test_validate_with_trace_emitter(self, tmp_path):
        """Test trace emission."""
        mock_trace_emitter = Mock()

        record_store = IntegrityRecordStore(storage_path=tmp_path / "records.jsonl")
        violation_store = IntegrityViolationStore(storage_path=tmp_path / "violations.jsonl")
        result_store = IntegrityResultStore(storage_path=tmp_path / "results.jsonl")

        tracker = IntegrityTracker(
            record_store=record_store,
            violation_store=violation_store,
            result_store=result_store,
            trace_emitter=mock_trace_emitter,
        )

        tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        assert mock_trace_emitter.emit.called

    def test_validate_with_proof_emit(self, tmp_path):
        """Test proof emission."""
        mock_proof_emit = Mock()

        record_store = IntegrityRecordStore(storage_path=tmp_path / "records.jsonl")
        violation_store = IntegrityViolationStore(storage_path=tmp_path / "violations.jsonl")
        result_store = IntegrityResultStore(storage_path=tmp_path / "results.jsonl")

        tracker = IntegrityTracker(
            record_store=record_store,
            violation_store=violation_store,
            result_store=result_store,
            proof_emit_fn=mock_proof_emit,
        )

        tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        assert mock_proof_emit.called

    def test_violations_recorded_on_failure(self, tracker):
        """Test violations are recorded on failure."""
        # Use valid input that will fail admissibility checks (not raise ValueError)
        tracker.validate(
            entity_id="workflow_001",
            input_state={"data": None},  # Will fail: None value in input
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        # Violations should be recorded for failed checks
        violations = tracker._violation_store.get_all()
        assert len(violations) > 0

    def test_all_admissibility_criteria_exist(self):
        """Test all 8 admissibility criteria are defined."""
        assert len(ADMISSIBILITY_CRITERIA) == 8

        # Check each criterion has ID, name, description
        for criterion in ADMISSIBILITY_CRITERIA:
            assert len(criterion) == 3
            assert criterion[0].startswith("ADM-")


# =============================================================================
# Integration Tests
# =============================================================================

class TestFullWorkflow:
    """Test full integrity workflow."""

    @pytest.fixture
    def tracker(self, tmp_path):
        """Create tracker with temporary stores."""
        record_store = IntegrityRecordStore(storage_path=tmp_path / "records.jsonl")
        violation_store = IntegrityViolationStore(storage_path=tmp_path / "violations.jsonl")
        result_store = IntegrityResultStore(storage_path=tmp_path / "results.jsonl")
        return IntegrityTracker(
            record_store=record_store,
            violation_store=violation_store,
            result_store=result_store,
        )

    def test_full_valid_workflow(self, tracker):
        """Test complete valid workflow."""
        # Validate
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        # Verify result
        assert result.validation_state == ValidationState.VALID
        assert len(result.failures) == 0
        assert len(result.checks_performed) == 8

        # Verify stores
        records = tracker._record_store.get_all()
        assert len(records) == 1
        assert records[0].entity_id == "workflow_001"

        results = tracker._result_store.get_all()
        assert len(results) == 1

    def test_full_invalid_workflow(self, tracker):
        """Test complete invalid workflow."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": None},  # Invalid: None value
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        # Verify result shows failure
        assert result.validation_state != ValidationState.VALID
        assert len(result.failures) > 0

    def test_all_eight_admissibility_checks_performed(self, tracker):
        """Test all 8 admissibility criteria are checked."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        # All 8 checks should be performed
        assert len(result.admissibility_checks) == 8
        assert len(result.checks_performed) == 8

        # Check all criterion IDs are present
        criterion_ids = [c.criterion_id for c in result.admissibility_checks]
        expected_ids = ["ADM-001", "ADM-002", "ADM-003", "ADM-004",
                        "ADM-005", "ADM-006", "ADM-007", "ADM-008"]
        assert sorted(criterion_ids) == sorted(expected_ids)

    def test_deterministic_hash_enables_replay(self, tracker):
        """Test deterministic hash enables replay validation."""
        result1 = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        result2 = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        # Same inputs should produce same deterministic hash
        assert result1.deterministic_hash == result2.deterministic_hash

    def test_trace_id_correlation(self, tracker):
        """Test trace ID enables correlation to causal trace."""
        result = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )

        assert result.trace_id.startswith("integrity_")
        assert len(result.trace_id) > len("integrity_")

    def test_temporal_validity_formats(self, tracker):
        """Test various temporal validity formats."""
        # ISO8601 range
        result1 = tracker.validate(
            entity_id="workflow_001",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14T00:00:00Z/2026-04-15T00:00:00Z",
        )
        assert result1.temporal_validity == "2026-04-14T00:00:00Z/2026-04-15T00:00:00Z"

        # Simple date range
        result2 = tracker.validate(
            entity_id="workflow_002",
            input_state={"data": "value", "validated": True},
            output_state={"result": "output", "type": "workflow_result"},
            temporal_validity="2026-04-14/2026-04-15",
        )
        assert result2.temporal_validity == "2026-04-14/2026-04-15"
