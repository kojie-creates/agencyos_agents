"""
WQ-UNI-049 — Governance Effectiveness Validation Engine: Test Suite

Tests for effectiveness_validation_schema.py, effectiveness_validation_store.py,
and effectiveness_validation_engine.py.
"""

from __future__ import annotations

import json
import pytest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import Mock

from src.protocols.runtime.governance.effectiveness_validation_schema import (
    EffectivenessState,
    ControlExecutionRecord,
    EffectivenessValidation,
    EffectivenessValidationReport,
    ControlOutcomeMapping,
    EFFECTIVENESS_STATES,
)
from src.protocols.runtime.governance.effectiveness_validation_store import (
    ControlExecutionStore,
    EffectivenessValidationStore,
    ControlOutcomeMappingStore,
    get_control_execution_store,
    get_effectiveness_validation_store,
    get_control_outcome_mapping_store,
)
from src.protocols.runtime.governance.effectiveness_validation_engine import (
    GovernanceEffectivenessEngine,
    EffectivenessValidationError,
    create_governance_effectiveness_engine,
)


# ---------------------------------------------------------------------------
# EffectivenessState tests
# ---------------------------------------------------------------------------

class TestEffectivenessState:
    def test_effectiveness_states_exist(self):
        """Verify all effectiveness states are defined."""
        assert EffectivenessState.EFFECTIVE == "effective"
        assert EffectivenessState.NOT_ENFORCED == "not_enforced"
        assert EffectivenessState.PARTIALLY_EFFECTIVE == "partially_effective"
        assert EffectivenessState.VALIDATION_MISSING == "validation_missing"
        assert EffectivenessState.ENFORCEMENT_FAILED == "enforcement_failed"
        assert EffectivenessState.UNEXPECTED_OUTCOME == "unexpected_outcome"

    def test_all_states_in_frozenset(self):
        """Verify all states are in the closed taxonomy."""
        assert EffectivenessState.EFFECTIVE in EFFECTIVENESS_STATES
        assert EffectivenessState.ENFORCEMENT_FAILED in EFFECTIVENESS_STATES

    def test_state_count(self):
        """Verify we have the expected number of states."""
        assert len(EFFECTIVENESS_STATES) == 6


# ---------------------------------------------------------------------------
# ControlExecutionRecord tests
# ---------------------------------------------------------------------------

class TestControlExecutionRecord:
    def test_record_creation(self):
        """Test basic execution record creation."""
        record = ControlExecutionRecord(
            record_id="rec_001",
            control_id="control_123",
            execution_id="exec_456",
            executed_at="2026-04-14T12:00:00Z",
            input_state={"user": "admin"},
            output_state={"allowed": True},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_001",
        )
        assert record.record_id == "rec_001"
        assert record.control_id == "control_123"
        assert record.execution_outcome == "success"

    def test_record_to_dict(self):
        """Test record serialization."""
        record = ControlExecutionRecord(
            record_id="rec_002",
            control_id="control_124",
            execution_id="exec_457",
            executed_at="2026-04-14T12:00:00Z",
            input_state={},
            output_state={},
            enforcement_action="block",
            execution_outcome="failure",
            trace_id="trace_002",
        )
        d = record.to_dict()
        assert d["record_id"] == "rec_002"
        assert d["execution_outcome"] == "failure"


# ---------------------------------------------------------------------------
# EffectivenessValidation tests
# ---------------------------------------------------------------------------

class TestEffectivenessValidation:
    def test_validation_creation(self):
        """Test validation creation."""
        validation = EffectivenessValidation(
            validation_id="val_001",
            control_id="control_123",
            effectiveness_state=EffectivenessState.EFFECTIVE,
            validation_method="execution_trace",
            execution_count=10,
            success_count=10,
            failure_count=0,
            validated_at="2026-04-14T12:00:00Z",
            validated_by="engine",
            deterministic_hash="abc123",
            evidence_refs=["rec_001", "rec_002"],
        )
        assert validation.effectiveness_state == EffectivenessState.EFFECTIVE
        assert len(validation.evidence_refs) == 2

    def test_validation_to_dict(self):
        """Test validation serialization."""
        validation = EffectivenessValidation(
            validation_id="val_002",
            control_id="control_124",
            effectiveness_state=EffectivenessState.ENFORCEMENT_FAILED,
            validation_method="outcome_analysis",
            execution_count=5,
            success_count=0,
            failure_count=5,
            validated_at="2026-04-14T12:00:00Z",
            validated_by="engine",
            deterministic_hash="def456",
            evidence_refs=[],
        )
        d = validation.to_dict()
        assert d["effectiveness_state"] == "enforcement_failed"


# ---------------------------------------------------------------------------
# EffectivenessValidationReport tests
# ---------------------------------------------------------------------------

class TestEffectivenessValidationReport:
    def test_report_creation(self):
        """Test report creation."""
        report = EffectivenessValidationReport(
            report_id="report_001",
            generated_at="2026-04-14T12:00:00Z",
            total_controls=10,
            effective_count=7,
            not_enforced_count=1,
            partially_effective_count=1,
            validation_missing_count=1,
            enforcement_failed_count=0,
            unexpected_outcome_count=0,
            control_validations=[],
            overall_effectiveness_score=0.75,
        )
        assert report.total_controls == 10
        assert report.overall_effectiveness_score == 0.75

    def test_report_to_dict(self):
        """Test report serialization."""
        report = EffectivenessValidationReport(
            report_id="report_002",
            generated_at="2026-04-14T12:00:00Z",
            total_controls=5,
            effective_count=3,
            not_enforced_count=0,
            partially_effective_count=1,
            validation_missing_count=1,
            enforcement_failed_count=0,
            unexpected_outcome_count=0,
            control_validations=[],
            overall_effectiveness_score=0.7,
        )
        d = report.to_dict()
        assert d["report_id"] == "report_002"
        assert d["overall_effectiveness_score"] == 0.7


# ---------------------------------------------------------------------------
# ControlOutcomeMapping tests
# ---------------------------------------------------------------------------

class TestControlOutcomeMapping:
    def test_mapping_creation(self):
        """Test outcome mapping creation."""
        mapping = ControlOutcomeMapping(
            mapping_id="map_001",
            control_id="control_123",
            outcome_id="outcome_456",
            contribution_weight=0.8,
            evidence_count=10,
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="system",
        )
        assert mapping.contribution_weight == 0.8
        assert mapping.evidence_count == 10

    def test_mapping_to_dict(self):
        """Test mapping serialization."""
        mapping = ControlOutcomeMapping(
            mapping_id="map_002",
            control_id="control_124",
            outcome_id="outcome_457",
            contribution_weight=0.5,
            evidence_count=5,
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="admin",
        )
        d = mapping.to_dict()
        assert d["contribution_weight"] == 0.5


# ---------------------------------------------------------------------------
# ControlExecutionStore tests
# ---------------------------------------------------------------------------

class TestControlExecutionStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_executions.jsonl"
        store = ControlExecutionStore(storage_path=store_path)
        return store, store_path

    def test_append_record(self, temp_store):
        """Test appending an execution record."""
        store, store_path = temp_store
        record = ControlExecutionRecord(
            record_id="rec_test_1",
            control_id="control_1",
            execution_id="exec_1",
            executed_at="2026-04-14T12:00:00Z",
            input_state={},
            output_state={},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_test_1",
        )
        store.append(record)

        all_records = store.get_all()
        assert len(all_records) == 1
        assert all_records[0].control_id == "control_1"

    def test_append_none_raises(self, temp_store):
        """Test that appending None raises ValueError."""
        store, _ = temp_store
        with pytest.raises(ValueError, match="record cannot be None"):
            store.append(None)

    def test_get_by_control(self, temp_store):
        """Test querying records by control."""
        store, _ = temp_store

        for i in range(3):
            store.append(ControlExecutionRecord(
                record_id=f"rec_{i}",
                control_id="control_1",
                execution_id=f"exec_{i}",
                executed_at="2026-04-14T12:00:00Z",
                input_state={},
                output_state={},
                enforcement_action="allow",
                execution_outcome="success",
                trace_id=f"trace_{i}",
            ))

        control_1_records = store.get_by_control("control_1")
        assert len(control_1_records) == 3

    def test_get_by_trace(self, temp_store):
        """Test querying record by trace."""
        store, _ = temp_store
        record = ControlExecutionRecord(
            record_id="rec_unique",
            control_id="control_2",
            execution_id="exec_2",
            executed_at="2026-04-14T12:00:00Z",
            input_state={},
            output_state={},
            enforcement_action="block",
            execution_outcome="failure",
            trace_id="unique_trace_999",
        )
        store.append(record)

        found = store.get_by_trace("unique_trace_999")
        assert found is not None
        assert found.record_id == "rec_unique"

    def test_get_execution_summary(self, temp_store):
        """Test execution summary generation."""
        store, _ = temp_store

        store.append(ControlExecutionRecord(
            record_id="rec_success",
            control_id="control_3",
            execution_id="exec_3",
            executed_at="2026-04-14T12:00:00Z",
            input_state={},
            output_state={},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_s",
        ))

        store.append(ControlExecutionRecord(
            record_id="rec_failure",
            control_id="control_3",
            execution_id="exec_4",
            executed_at="2026-04-14T12:00:00Z",
            input_state={},
            output_state={},
            enforcement_action="block",
            execution_outcome="failure",
            trace_id="trace_f",
        ))

        summary = store.get_execution_summary("control_3")
        assert summary["total_executions"] == 2
        assert summary["success_count"] == 1
        assert summary["failure_count"] == 1


# ---------------------------------------------------------------------------
# EffectivenessValidationStore tests
# ---------------------------------------------------------------------------

class TestEffectivenessValidationStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_validations.jsonl"
        store = EffectivenessValidationStore(storage_path=store_path)
        return store, store_path

    def test_append_validation(self, temp_store):
        """Test appending a validation."""
        store, store_path = temp_store
        validation = EffectivenessValidation(
            validation_id="val_test_1",
            control_id="control_1",
            effectiveness_state=EffectivenessState.EFFECTIVE,
            validation_method="execution_trace",
            execution_count=10,
            success_count=10,
            failure_count=0,
            validated_at="2026-04-14T12:00:00Z",
            validated_by="test",
            deterministic_hash="hash_1",
            evidence_refs=[],
        )
        store.append(validation)

        all_validations = store.get_all()
        assert len(all_validations) == 1

    def test_get_by_hash(self, temp_store):
        """Test querying validation by hash."""
        store, _ = temp_store
        validation = EffectivenessValidation(
            validation_id="val_test_2",
            control_id="control_2",
            effectiveness_state=EffectivenessState.ENFORCEMENT_FAILED,
            validation_method="execution_trace",
            execution_count=5,
            success_count=0,
            failure_count=5,
            validated_at="2026-04-14T12:00:00Z",
            validated_by="test",
            deterministic_hash="unique_hash_123",
            evidence_refs=[],
        )
        store.append(validation)

        found = store.get_by_hash("unique_hash_123")
        assert found is not None
        assert found.validation_id == "val_test_2"

    def test_get_latest(self, temp_store):
        """Test getting latest validation for a control."""
        store, _ = temp_store

        store.append(EffectivenessValidation(
            validation_id="val_1",
            control_id="control_4",
            effectiveness_state=EffectivenessState.EFFECTIVE,
            validation_method="execution_trace",
            execution_count=5,
            success_count=5,
            failure_count=0,
            validated_at="2026-04-14T10:00:00Z",
            validated_by="test",
            deterministic_hash="hash_1",
            evidence_refs=[],
        ))

        store.append(EffectivenessValidation(
            validation_id="val_2",
            control_id="control_4",
            effectiveness_state=EffectivenessState.PARTIALLY_EFFECTIVE,
            validation_method="execution_trace",
            execution_count=10,
            success_count=8,
            failure_count=2,
            validated_at="2026-04-14T12:00:00Z",
            validated_by="test",
            deterministic_hash="hash_2",
            evidence_refs=[],
        ))

        latest = store.get_latest("control_4")
        assert latest is not None
        assert latest.validation_id == "val_2"


# ---------------------------------------------------------------------------
# ControlOutcomeMappingStore tests
# ---------------------------------------------------------------------------

class TestControlOutcomeMappingStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_mappings.jsonl"
        store = ControlOutcomeMappingStore(storage_path=store_path)
        return store, store_path

    def test_append_mapping(self, temp_store):
        """Test appending a mapping."""
        store, store_path = temp_store
        mapping = ControlOutcomeMapping(
            mapping_id="map_test_1",
            control_id="control_1",
            outcome_id="outcome_1",
            contribution_weight=0.8,
            evidence_count=10,
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="test",
        )
        store.append(mapping)

        all_mappings = store.get_all()
        assert len(all_mappings) == 1

    def test_get_by_control(self, temp_store):
        """Test querying mappings by control."""
        store, _ = temp_store

        store.append(ControlOutcomeMapping(
            mapping_id="map_1",
            control_id="control_1",
            outcome_id="outcome_1",
            contribution_weight=0.8,
            evidence_count=10,
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="test",
        ))

        store.append(ControlOutcomeMapping(
            mapping_id="map_2",
            control_id="control_1",
            outcome_id="outcome_2",
            contribution_weight=0.5,
            evidence_count=5,
            mapped_at="2026-04-14T12:00:00Z",
            mapped_by="test",
        ))

        control_1_mappings = store.get_by_control("control_1")
        assert len(control_1_mappings) == 2


# ---------------------------------------------------------------------------
# GovernanceEffectivenessEngine tests
# ---------------------------------------------------------------------------

class TestGovernanceEffectivenessEngine:
    @pytest.fixture
    def engine(self, tmp_path):
        """Create a fresh engine with isolated in-memory stores for each test."""
        from src.protocols.runtime.governance.effectiveness_validation_store import (
            ControlExecutionStore,
            EffectivenessValidationStore,
            ControlOutcomeMappingStore,
        )
        exec_store = ControlExecutionStore(storage_path=tmp_path / "exec.jsonl")
        val_store = EffectivenessValidationStore(storage_path=tmp_path / "val.jsonl")
        map_store = ControlOutcomeMappingStore(storage_path=tmp_path / "map.jsonl")
        return GovernanceEffectivenessEngine(
            execution_store=exec_store,
            validation_store=val_store,
            mapping_store=map_store,
        )

    def test_record_execution(self, engine):
        """Test recording a control execution."""
        record = engine.record_execution(
            control_id="control_001",
            execution_id="exec_001",
            input_state={"user": "admin"},
            output_state={"allowed": True},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_001",
        )
        assert record.control_id == "control_001"
        assert record.execution_outcome == "success"

    def test_record_invalid_outcome_raises(self, engine):
        """Test that invalid outcome raises error."""
        with pytest.raises(EffectivenessValidationError) as exc_info:
            engine.record_execution(
                control_id="control_002",
                execution_id="exec_002",
                input_state={},
                output_state={},
                enforcement_action="allow",
                execution_outcome="invalid",
                trace_id="trace_002",
            )
        assert "Invalid execution outcome" in exc_info.value.reason

    def test_validate_control_effective(self, engine):
        """Test validation when control is effective."""
        # Record successful executions
        for i in range(3):
            engine.record_execution(
                control_id="control_eff_003",
                execution_id=f"exec_eff_{i}",
                input_state={},
                output_state={},
                enforcement_action="allow",
                execution_outcome="success",
                trace_id=f"trace_eff_{i}",
            )

        validation = engine.validate_control_effectiveness("control_eff_003")
        assert validation.effectiveness_state == EffectivenessState.EFFECTIVE
        assert validation.execution_count == 3
        assert validation.success_count == 3

    def test_validate_control_failed(self, engine):
        """Test validation when control enforcement failed."""
        for i in range(3):
            engine.record_execution(
                control_id="control_004",
                execution_id=f"exec_{i}",
                input_state={},
                output_state={},
                enforcement_action="block",
                execution_outcome="failure",
                trace_id=f"trace_{i}",
            )

        validation = engine.validate_control_effectiveness("control_004")
        assert validation.effectiveness_state == EffectivenessState.ENFORCEMENT_FAILED

    def test_validate_control_partially_effective(self, engine):
        """Test validation when control is partially effective."""
        engine.record_execution(
            control_id="control_005",
            execution_id="exec_1",
            input_state={},
            output_state={},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_1",
        )

        engine.record_execution(
            control_id="control_005",
            execution_id="exec_2",
            input_state={},
            output_state={},
            enforcement_action="block",
            execution_outcome="failure",
            trace_id="trace_2",
        )

        validation = engine.validate_control_effectiveness("control_005")
        assert validation.effectiveness_state == EffectivenessState.PARTIALLY_EFFECTIVE

    def test_validate_control_missing(self, engine):
        """Test validation when no execution data exists."""
        with pytest.raises(EffectivenessValidationError) as exc_info:
            engine.validate_control_effectiveness("nonexistent_control")
        assert "No execution data" in exc_info.value.reason

    def test_validate_all_controls(self, engine):
        """Test validating all controls."""
        # Create some executions
        engine.record_execution(
            control_id="control_006",
            execution_id="exec_1",
            input_state={},
            output_state={},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_1",
        )

        report = engine.validate_all_controls(["control_006"])
        assert report.total_controls == 1
        assert report.effective_count >= 1

    def test_map_control_to_outcome(self, engine):
        """Test mapping control to outcome."""
        mapping = engine.map_control_to_outcome(
            control_id="control_007",
            outcome_id="outcome_001",
            contribution_weight=0.8,
            mapped_by="test",
        )
        assert mapping.control_id == "control_007"
        assert mapping.contribution_weight == 0.8

    def test_map_invalid_weight_raises(self, engine):
        """Test that invalid weight raises error."""
        with pytest.raises(EffectivenessValidationError):
            engine.map_control_to_outcome(
                control_id="control_008",
                outcome_id="outcome_001",
                contribution_weight=1.5,
                mapped_by="test",
            )

    def test_get_control_outcomes(self, engine):
        """Test getting control outcomes."""
        engine.map_control_to_outcome(
            control_id="control_out_009",
            outcome_id="outcome_out_1",
            contribution_weight=0.8,
            mapped_by="test",
        )

        outcomes = engine.get_control_outcomes("control_out_009")
        assert len(outcomes) == 1

    def test_replay_validation(self, engine):
        """Test replaying validation by hash."""
        # Record and validate
        engine.record_execution(
            control_id="control_010",
            execution_id="exec_1",
            input_state={},
            output_state={},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_1",
        )

        validation = engine.validate_control_effectiveness("control_010")

        # Replay
        replayed = engine.replay_validation("control_010", validation.deterministic_hash)
        assert replayed is not None
        assert replayed.validation_id == validation.validation_id

    def test_get_execution_summary(self, engine):
        """Test getting execution summary."""
        engine.record_execution(
            control_id="control_sum_011",
            execution_id="exec_sum_1",
            input_state={},
            output_state={},
            enforcement_action="allow",
            execution_outcome="success",
            trace_id="trace_sum_1",
        )

        engine.record_execution(
            control_id="control_sum_011",
            execution_id="exec_sum_2",
            input_state={},
            output_state={},
            enforcement_action="block",
            execution_outcome="failure",
            trace_id="trace_sum_2",
        )

        summary = engine.get_execution_summary("control_sum_011")
        assert summary["total_executions"] == 2
        assert summary["success_count"] == 1
        assert summary["failure_count"] == 1


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_workflow(self):
        """Test complete workflow: record, validate, report, replay."""
        mock_trace = Mock()
        mock_proof = Mock()

        engine = create_governance_effectiveness_engine(
            trace_emitter=mock_trace,
            proof_emit_fn=mock_proof,
        )

        # Use unique control IDs to avoid singleton store pollution
        controls = [
            ("control_int_A", "success", "success", "success"),
            ("control_int_B", "success", "failure", "success"),
            ("control_int_C", "failure", "failure", "failure"),
        ]

        for control_id, *outcomes in controls:
            for i, outcome in enumerate(outcomes):
                engine.record_execution(
                    control_id=control_id,
                    execution_id=f"exec_int_{control_id}_{i}",
                    input_state={},
                    output_state={},
                    enforcement_action="allow",
                    execution_outcome=outcome,
                    trace_id=f"trace_int_{control_id}_{i}",
                )

        # Validate all controls
        report = engine.validate_all_controls(["control_int_A", "control_int_B", "control_int_C"])

        # Verify report
        assert report.total_controls == 3
        assert report.effective_count == 1  # control_int_A
        assert report.partially_effective_count == 1  # control_int_B
        assert report.enforcement_failed_count == 1  # control_int_C

        # Map controls to outcomes
        engine.map_control_to_outcome("control_int_A", "outcome_int_1", 0.9, "test")
        engine.map_control_to_outcome("control_int_B", "outcome_int_1", 0.5, "test")
        engine.map_control_to_outcome("control_int_C", "outcome_int_2", 0.7, "test")

        # Verify mappings - check that our specific controls are mapped
        outcome_1_controls = engine.get_outcome_controls("outcome_int_1")
        control_ids = [m.control_id for m in outcome_1_controls]
        assert "control_int_A" in control_ids
        assert "control_int_B" in control_ids

        # Verify trace and proof called
        assert mock_trace.emit.call_count >= 3
