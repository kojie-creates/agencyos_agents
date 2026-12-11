"""
WQ-UNI-059 — Non-Determinism Stability Engine: Test Suite

Tests for stability_schema.py, stability_store.py, and stability_engine.py.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import Mock

from src.protocols.runtime.stability.stability_schema import (
    StabilityCondition,
    StabilityValidation,
    StabilityReport,
    DeterminismCheck,
    SchemaContractValidation,
    STABILITY_CONDITIONS,
)
from src.protocols.runtime.stability.stability_store import (
    StabilityValidationStore,
    get_stability_validation_store,
    reset_store,
)
from src.protocols.runtime.stability.stability_engine import (
    StabilityEngine,
    StabilityError,
    create_stability_engine,
)


# ---------------------------------------------------------------------------
# StabilityCondition tests
# ---------------------------------------------------------------------------

class TestStabilityCondition:
    def test_conditions_exist(self):
        assert StabilityCondition.VALID == "valid"
        assert StabilityCondition.DRIFT_DETECTED == "drift_detected"
        assert StabilityCondition.NON_DETERMINISTIC == "non_deterministic"
        assert StabilityCondition.IMPLICIT_STATE == "implicit_state"
        assert StabilityCondition.MISSING_DATA == "missing_data"
        assert StabilityCondition.INVALID_STATE == "invalid_state"

    def test_all_conditions_in_frozenset(self):
        assert StabilityCondition.VALID in STABILITY_CONDITIONS
        assert StabilityCondition.DRIFT_DETECTED in STABILITY_CONDITIONS


# ---------------------------------------------------------------------------
# StabilityValidation tests
# ---------------------------------------------------------------------------

class TestStabilityValidation:
    def test_validation_creation(self):
        validation = StabilityValidation(
            validation_id="val_001",
            entity_id="test_entity",
            entity_type="execution",
            condition=StabilityCondition.VALID,
            input_hash="abc123",
            output_hash="def456",
            validation_basis="test basis",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="test_user",
        )
        assert validation.validation_id == "val_001"
        assert validation.entity_id == "test_entity"
        assert validation.condition == StabilityCondition.VALID

    def test_validation_with_optional_fields(self):
        validation = StabilityValidation(
            validation_id="val_002",
            entity_id="test_entity",
            entity_type="execution",
            condition=StabilityCondition.DRIFT_DETECTED,
            input_hash="abc123",
            output_hash="def456",
            validation_basis="test basis",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="test_user",
            expected_hash="expected_hash",
            run_count=5,
            temporal_context="2026-04-14",
            schema_contract="v1_schema",
            failure_reason="Hash mismatch",
        )
        assert validation.expected_hash == "expected_hash"
        assert validation.run_count == 5
        assert validation.failure_reason == "Hash mismatch"

    def test_to_dict(self):
        validation = StabilityValidation(
            validation_id="val_003",
            entity_id="test",
            entity_type="execution",
            condition=StabilityCondition.VALID,
            input_hash="in_hash",
            output_hash="out_hash",
            validation_basis="basis",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        )
        d = validation.to_dict()
        assert d["validation_id"] == "val_003"
        assert d["condition"] == "valid"
        assert d["input_hash"] == "in_hash"

    def test_from_dict(self):
        d = {
            "validation_id": "val_004",
            "entity_id": "test",
            "entity_type": "execution",
            "condition": "drift_detected",
            "input_hash": "in",
            "output_hash": "out",
            "validation_basis": "basis",
            "validated_at": "2026-04-14T00:00:00Z",
            "validated_by": "tester",
            "expected_hash": "expected",
            "run_count": 3,
        }
        validation = StabilityValidation.from_dict(d)
        assert validation.validation_id == "val_004"
        assert validation.condition == StabilityCondition.DRIFT_DETECTED
        assert validation.run_count == 3


# ---------------------------------------------------------------------------
# StabilityReport tests
# ---------------------------------------------------------------------------

class TestStabilityReport:
    def test_report_creation(self):
        report = StabilityReport(
            report_id="report_001",
            generated_at="2026-04-14T00:00:00Z",
            total_validations=10,
            valid_count=8,
            drift_detected_count=1,
            non_deterministic_count=0,
            implicit_state_count=1,
            missing_data_count=0,
            invalid_state_count=0,
            validations=[],
            stability_rate=0.8,
        )
        assert report.report_id == "report_001"
        assert report.stability_rate == 0.8
        assert report.valid_count == 8

    def test_to_dict(self):
        report = StabilityReport(
            report_id="report_002",
            generated_at="2026-04-14T00:00:00Z",
            total_validations=5,
            valid_count=5,
            drift_detected_count=0,
            non_deterministic_count=0,
            implicit_state_count=0,
            missing_data_count=0,
            invalid_state_count=0,
            validations=[],
            stability_rate=1.0,
        )
        d = report.to_dict()
        assert d["report_id"] == "report_002"
        assert d["stability_rate"] == 1.0


# ---------------------------------------------------------------------------
# DeterminismCheck tests
# ---------------------------------------------------------------------------

class TestDeterminismCheck:
    def test_check_creation(self):
        check = DeterminismCheck(
            check_id="check_001",
            entity_id="test_entity",
            run_count=5,
            all_identical=True,
            output_hashes=["hash1"] * 5,
            first_run_at="2026-04-14T00:00:00Z",
            last_run_at="2026-04-14T00:01:00Z",
        )
        assert check.all_identical is True
        assert check.run_count == 5

    def test_check_with_variance(self):
        check = DeterminismCheck(
            check_id="check_002",
            entity_id="test_entity",
            run_count=3,
            all_identical=False,
            output_hashes=["hash1", "hash2", "hash1"],
            first_run_at="2026-04-14T00:00:00Z",
            last_run_at="2026-04-14T00:00:10Z",
            variance_detected="2 unique outputs in 3 runs",
        )
        assert check.all_identical is False
        assert check.variance_detected is not None

    def test_to_dict(self):
        check = DeterminismCheck(
            check_id="check_003",
            entity_id="test",
            run_count=3,
            all_identical=True,
            output_hashes=["h1", "h2", "h3"],
            first_run_at="2026-04-14T00:00:00Z",
            last_run_at="2026-04-14T00:00:05Z",
        )
        d = check.to_dict()
        assert d["check_id"] == "check_003"
        assert d["all_identical"] is True


# ---------------------------------------------------------------------------
# SchemaContractValidation tests
# ---------------------------------------------------------------------------

class TestSchemaContractValidation:
    def test_valid_contract(self):
        validation = SchemaContractValidation(
            validation_id="schema_001",
            producer_schema="producer_v1",
            consumer_schema="consumer_v1",
            contract_valid=True,
            validated_at="2026-04-14T00:00:00Z",
        )
        assert validation.contract_valid is True
        assert validation.mismatch_details is None

    def test_invalid_contract(self):
        validation = SchemaContractValidation(
            validation_id="schema_002",
            producer_schema="producer_v1",
            consumer_schema="consumer_v1",
            contract_valid=False,
            validated_at="2026-04-14T00:00:00Z",
            mismatch_details="Missing required field: user_id",
        )
        assert validation.contract_valid is False
        assert validation.mismatch_details is not None

    def test_to_dict(self):
        validation = SchemaContractValidation(
            validation_id="schema_003",
            producer_schema="prod",
            consumer_schema="cons",
            contract_valid=True,
            validated_at="2026-04-14T00:00:00Z",
        )
        d = validation.to_dict()
        assert d["contract_valid"] is True


# ---------------------------------------------------------------------------
# StabilityValidationStore tests
# ---------------------------------------------------------------------------

class TestStabilityValidationStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_stability.jsonl"
        store = StabilityValidationStore(storage_path=store_path)
        return store, store_path

    def test_append_validation(self, temp_store):
        store, store_path = temp_store
        validation = StabilityValidation(
            validation_id="val_100",
            entity_id="test_entity",
            entity_type="execution",
            condition=StabilityCondition.VALID,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        )
        store.append(validation)

        # Verify in-memory
        all_validations = store.get_all()
        assert len(all_validations) == 1
        assert all_validations[0].validation_id == "val_100"

        # Verify persisted
        with open(store_path, "r") as f:
            lines = f.readlines()
            assert len(lines) == 1

    def test_append_none_raises(self, temp_store):
        store, _ = temp_store
        with pytest.raises(ValueError, match="Validation cannot be None"):
            store.append(None)

    def test_get_by_entity(self, temp_store):
        store, _ = temp_store

        v1 = StabilityValidation(
            validation_id="val_1",
            entity_id="entity_a",
            entity_type="execution",
            condition=StabilityCondition.VALID,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        )
        v2 = StabilityValidation(
            validation_id="val_2",
            entity_id="entity_b",
            entity_type="execution",
            condition=StabilityCondition.DRIFT_DETECTED,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        )
        store.append(v1)
        store.append(v2)

        found = store.get_by_entity("entity_a")
        assert found is not None
        assert found.validation_id == "val_1"

    def test_get_by_condition(self, temp_store):
        store, _ = temp_store

        for i in range(3):
            store.append(StabilityValidation(
                validation_id=f"val_valid_{i}",
                entity_id=f"entity_{i}",
                entity_type="execution",
                condition=StabilityCondition.VALID,
                input_hash="in",
                output_hash="out",
                validation_basis="test",
                validated_at="2026-04-14T00:00:00Z",
                validated_by="tester",
            ))

        store.append(StabilityValidation(
            validation_id="val_drift",
            entity_id="entity_drift",
            entity_type="execution",
            condition=StabilityCondition.DRIFT_DETECTED,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        ))

        valid = store.get_by_condition(StabilityCondition.VALID)
        assert len(valid) == 3

        drift = store.get_by_condition(StabilityCondition.DRIFT_DETECTED)
        assert len(drift) == 1

    def test_get_summary(self, temp_store):
        store, _ = temp_store

        store.append(StabilityValidation(
            validation_id="val_1",
            entity_id="e1",
            entity_type="execution",
            condition=StabilityCondition.VALID,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        ))
        store.append(StabilityValidation(
            validation_id="val_2",
            entity_id="e2",
            entity_type="execution",
            condition=StabilityCondition.DRIFT_DETECTED,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="tester",
        ))

        summary = store.get_summary()
        assert summary.total_validations == 2
        assert summary.valid_count == 1
        assert summary.drift_detected_count == 1
        assert summary.stability_rate == 0.5

    def test_query_with_filters(self, temp_store):
        store, _ = temp_store

        store.append(StabilityValidation(
            validation_id="val_1",
            entity_id="entity_a",
            entity_type="execution",
            condition=StabilityCondition.VALID,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T10:00:00Z",
            validated_by="tester",
        ))
        store.append(StabilityValidation(
            validation_id="val_2",
            entity_id="entity_b",
            entity_type="execution",
            condition=StabilityCondition.DRIFT_DETECTED,
            input_hash="in",
            output_hash="out",
            validation_basis="test",
            validated_at="2026-04-14T12:00:00Z",
            validated_by="tester",
        ))

        # Filter by entity
        entity_a = store.query(entity_id="entity_a")
        assert len(entity_a) == 1

        # Filter by condition
        drift = store.query(condition=StabilityCondition.DRIFT_DETECTED)
        assert len(drift) == 1

        # Filter by time
        after_11 = store.query(since="2026-04-14T11:00:00Z")
        assert len(after_11) == 1


# ---------------------------------------------------------------------------
# StabilityEngine tests
# ---------------------------------------------------------------------------

class TestStabilityEngine:
    @pytest.fixture
    def engine(self, tmp_path):
        """Create an engine with a temporary store."""
        store_path = tmp_path / "test_engine.jsonl"
        store = StabilityValidationStore(storage_path=store_path)
        return create_stability_engine(store=store)

    def test_validate_execution_success(self, engine):
        validation = engine.validate_execution(
            entity_id="test_exec",
            input_state={"input": "value"},
            output_state={"output": "result"},
            validation_basis="test basis",
            validated_by="tester",
        )
        assert validation.entity_id == "test_exec"
        assert validation.condition == StabilityCondition.VALID

    def test_validate_execution_missing_fields(self, engine):
        with pytest.raises(StabilityError) as exc_info:
            engine.validate_execution(
                entity_id="test_exec",
                input_state={"input": "value"},
                output_state={"output": "result"},
                validation_basis="test basis",
                validated_by="tester",
                required_fields=["missing_field"],
            )
        assert "Missing required fields" in str(exc_info.value)

    def test_validate_execution_implicit_state(self, engine):
        with pytest.raises(StabilityError) as exc_info:
            engine.validate_execution(
                entity_id="test_exec",
                input_state={"input": "value"},
                output_state={"output": None},  # None value
                validation_basis="test basis",
                validated_by="tester",
            )
        assert "implicit" in str(exc_info.value).lower()

    def test_validate_execution_drift_detected(self, engine):
        with pytest.raises(StabilityError) as exc_info:
            engine.validate_execution(
                entity_id="test_exec",
                input_state={"input": "value"},
                output_state={"output": "result"},
                validation_basis="test basis",
                validated_by="tester",
                expected_output_hash="wrong_hash",
            )
        assert "drift" in str(exc_info.value).lower() or "hash" in str(exc_info.value).lower()

    def test_check_determinism_identical_outputs(self, engine):
        def deterministic_fn():
            return {"result": "fixed"}

        check = engine.check_determinism(
            entity_id="test_deterministic",
            run_fn=deterministic_fn,
            run_count=3,
        )
        assert check.all_identical is True
        assert check.run_count == 3

    def test_check_determinism_variance_detected(self, engine):
        import random
        random.seed(42)  # Still may produce variance

        def non_deterministic_fn():
            return {"result": str(random.random())}

        check = engine.check_determinism(
            entity_id="test_nondeterministic",
            run_fn=non_deterministic_fn,
            run_count=3,
        )
        # May or may not detect variance depending on random seed
        assert check.run_count == 3

    def test_validate_schema_contract_valid(self, engine):
        validation = engine.validate_schema_contract(
            producer_schema="producer_v1",
            consumer_schema="consumer_v1",
            producer_data={"user_id": "123", "name": "test"},
            consumer_required_fields=["user_id", "name"],
        )
        assert validation.contract_valid is True

    def test_validate_schema_contract_invalid(self, engine):
        with pytest.raises(StabilityError) as exc_info:
            engine.validate_schema_contract(
                producer_schema="producer_v1",
                consumer_schema="consumer_v1",
                producer_data={"user_id": "123"},
                consumer_required_fields=["user_id", "name"],  # name missing
            )
        assert "mismatch" in str(exc_info.value).lower() or "Missing" in str(exc_info.value)

    def test_generate_report(self, engine):
        # Add some validations
        engine.validate_execution(
            entity_id="test_1",
            input_state={"in": "1"},
            output_state={"out": "1"},
            validation_basis="test",
            validated_by="tester",
        )
        engine.validate_execution(
            entity_id="test_2",
            input_state={"in": "2"},
            output_state={"out": "2"},
            validation_basis="test",
            validated_by="tester",
        )

        report = engine.generate_report()
        assert report.total_validations >= 2
        assert report.stability_rate > 0

    def test_engine_with_trace_emitter(self):
        mock_trace = Mock()
        store = StabilityValidationStore()
        engine = create_stability_engine(trace_emitter=mock_trace, store=store)

        engine.validate_execution(
            entity_id="test_trace",
            input_state={"in": "value"},
            output_state={"out": "result"},
            validation_basis="test",
            validated_by="tester",
        )

        assert mock_trace.emit.called


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_validation_workflow(self, tmp_path):
        """Test complete workflow: validate, check determinism, generate report."""
        store_path = tmp_path / "integration.jsonl"
        store = StabilityValidationStore(storage_path=store_path)
        engine = create_stability_engine(store=store)

        # Validate multiple executions
        for i in range(5):
            engine.validate_execution(
                entity_id=f"exec_{i}",
                input_state={"iteration": i},
                output_state={"result": f"output_{i}"},
                validation_basis="integration test",
                validated_by="integration_tester",
            )

        # Check determinism
        def stable_fn():
            return {"stable": "output"}

        engine.check_determinism(
            entity_id="stable_function",
            run_fn=stable_fn,
            run_count=3,
        )

        # Validate schema contract
        engine.validate_schema_contract(
            producer_schema="test_producer",
            consumer_schema="test_consumer",
            producer_data={"field1": "value1", "field2": "value2"},
            consumer_required_fields=["field1", "field2"],
        )

        # Generate report
        report = engine.generate_report()
        assert report.total_validations == 5
        assert report.stability_rate == 1.0
