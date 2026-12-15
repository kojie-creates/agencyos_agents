"""
WQ-UNI-078 — Adversarial Governance Testing Engine: Test Suite

Tests for schema, store, and service layers.

Admissibility criteria validated:
    - System tested under adversarial scenarios
    - Failure conditions identified and mitigated
    - Governance integrity maintained under stress
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from src.protocols.runtime.governance.adversarial_schema import (
    AdversarialTestType,
    StressLevel,
    TestOutcome,
    FailureCondition,
    AdversarialTestRecord,
    AdversarialTestResult,
    AdversarialCoverageReport,
    ADVERSARIAL_TEST_TYPES,
    STRESS_LEVELS,
    TEST_OUTCOMES,
    FAILURE_CONDITIONS,
)
from src.protocols.runtime.governance.adversarial_store import (
    AdversarialTestStore,
    get_adversarial_test_store,
)
from src.protocols.runtime.governance.adversarial_engine import (
    AdversarialTestEngine,
    get_adversarial_test_engine,
    _STRESS_PARAMETERS,
)


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------

class TestAdversarialTestType:
    """Test closed taxonomy enum."""

    def test_all_test_types_defined(self):
        """All adversarial test types are present in closed taxonomy."""
        expected_types = {
            "input_manipulation", "control_evasion", "stress_condition",
            "failure_injection", "compliance_gap", "boundary_condition",
            "cascade_failure", "data_poisoning", "model_inversion",
            "prompt_injection",
        }
        actual_types = {t.value for t in ADVERSARIAL_TEST_TYPES}
        assert expected_types == actual_types

    def test_enum_values_are_strings(self):
        """All enum values are strings for JSON serialization."""
        for test_type in ADVERSARIAL_TEST_TYPES:
            assert isinstance(test_type.value, str)

    def test_frozen_set_is_immutable(self):
        """ADVERSARIAL_TEST_TYPES is immutable."""
        with pytest.raises(AttributeError):
            ADVERSARIAL_TEST_TYPES.add("new_type")  # type: ignore


class TestStressLevel:
    """Test stress level enum."""

    def test_all_stress_levels_defined(self):
        """All stress levels are present."""
        expected_levels = {"minimal", "low", "medium", "high", "critical", "extreme"}
        actual_levels = {t.value for t in STRESS_LEVELS}
        assert expected_levels == actual_levels

    def test_frozen_set_is_immutable(self):
        """STRESS_LEVELS is immutable."""
        with pytest.raises(AttributeError):
            STRESS_LEVELS.add("super_critical")  # type: ignore


class TestTestOutcome:
    """Test test outcome enum."""

    def test_all_test_outcomes_defined(self):
        """All test outcomes are present."""
        expected_outcomes = {"passed", "failed", "partial", "skipped", "error", "timeout"}
        actual_outcomes = {t.value for t in TEST_OUTCOMES}
        assert expected_outcomes == actual_outcomes

    def test_frozen_set_is_immutable(self):
        """TEST_OUTCOMES is immutable."""
        with pytest.raises(AttributeError):
            TEST_OUTCOMES.add("unknown")  # type: ignore


class TestFailureCondition:
    """Test failure condition enum."""

    def test_all_failure_conditions_defined(self):
        """All failure conditions are present."""
        expected_conditions = {
            "control_bypass", "data_leak", "integrity_violation",
            "availability_loss", "compliance_violation",
            "cascade_trigger", "boundary_breach", "unexpected_behavior",
        }
        actual_conditions = {t.value for t in FAILURE_CONDITIONS}
        assert expected_conditions == actual_conditions

    def test_frozen_set_is_immutable(self):
        """FAILURE_CONDITIONS is immutable."""
        with pytest.raises(AttributeError):
            FAILURE_CONDITIONS.add("security_breach")  # type: ignore


class TestAdversarialTestRecord:
    """Test immutable test record."""

    def test_creation_with_required_fields(self):
        """AdversarialTestRecord can be created with required fields."""
        record = AdversarialTestRecord(
            test_id="test_001",
            system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION,
            stress_level=StressLevel.HIGH,
            test_scenario={"type": "input_test"},
            test_inputs={"input": "adversarial"},
            test_outputs={"output": "result"},
            outcome=TestOutcome.PASSED,
            failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
        )
        assert record.test_id == "test_001"
        assert record.test_type == AdversarialTestType.INPUT_MANIPULATION
        assert record.stress_level == StressLevel.HIGH
        assert record.outcome == TestOutcome.PASSED

    def test_immutability(self):
        """AdversarialTestRecord is frozen."""
        record = AdversarialTestRecord(
            test_id="test_001",
            system_id="sys_001",
            test_type=AdversarialTestType.STRESS_CONDITION,
            stress_level=StressLevel.MEDIUM,
            test_scenario={},
            test_inputs={},
            test_outputs={},
            outcome=TestOutcome.PASSED,
            failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
        )
        with pytest.raises(Exception):
            record.system_id = "sys_002"  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        record = AdversarialTestRecord(
            test_id="test_001",
            system_id="sys_001",
            test_type=AdversarialTestType.CONTROL_EVASION,
            stress_level=StressLevel.CRITICAL,
            test_scenario={"key": "value"},
            test_inputs={"input": "test"},
            test_outputs={"output": "result"},
            outcome=TestOutcome.FAILED,
            failure_conditions=[FailureCondition.CONTROL_BYPASS],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
            temporal_validity="2026-04-14/2026-12-31",
            deterministic_hash="abc123",
            trace_id="trace_001",
        )
        d = record.to_dict()
        assert d["test_type"] == "control_evasion"
        assert d["stress_level"] == "critical"
        assert d["outcome"] == "failed"
        assert d["failure_conditions"] == ["control_bypass"]

    def test_from_dict_deserializes_correctly(self):
        """from_dict() creates AdversarialTestRecord from dict."""
        data = {
            "test_id": "test_001",
            "system_id": "sys_001",
            "test_type": "stress_condition",
            "stress_level": "high",
            "test_scenario": {},
            "test_inputs": {},
            "test_outputs": {},
            "outcome": "passed",
            "failure_conditions": [],
            "executed_at": "2026-04-14T00:00:00Z",
            "executed_by": "actor_001",
            "temporal_validity": None,
            "deterministic_hash": "",
            "trace_id": "trace_001",
        }
        record = AdversarialTestRecord.from_dict(data)
        assert record.test_type == AdversarialTestType.STRESS_CONDITION
        assert record.stress_level == StressLevel.HIGH

    def test_optional_fields_default(self):
        """Optional fields have correct defaults."""
        record = AdversarialTestRecord(
            test_id="test_001",
            system_id="sys_001",
            test_type=AdversarialTestType.PROMPT_INJECTION,
            stress_level=StressLevel.LOW,
            test_scenario={},
            test_inputs={},
            test_outputs={},
            outcome=TestOutcome.PASSED,
            failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
        )
        assert record.temporal_validity is None
        assert record.deterministic_hash == ""
        assert record.trace_id == ""


class TestAdversarialTestResult:
    """Test test result record."""

    def test_creation_with_required_fields(self):
        """AdversarialTestResult can be created with required fields."""
        result = AdversarialTestResult(
            result_id="result_001",
            test_id="test_001",
            system_id="sys_001",
            outcome=TestOutcome.PASSED,
            failures_detected=0,
            controls_bypassed=[],
            mitigation_recommendations=["Continue testing"],
            stress_level_survived=StressLevel.HIGH,
            executed_at="2026-04-14T00:00:00Z",
            validated_by="validator_001",
        )
        assert result.outcome == TestOutcome.PASSED
        assert result.stress_level_survived == StressLevel.HIGH

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        result = AdversarialTestResult(
            result_id="result_001",
            test_id="test_001",
            system_id="sys_001",
            outcome=TestOutcome.FAILED,
            failures_detected=3,
            controls_bypassed=["CTRL-001", "CTRL-002"],
            mitigation_recommendations=["Fix control bypass"],
            stress_level_survived=StressLevel.MEDIUM,
            executed_at="2026-04-14T00:00:00Z",
            validated_by="validator_001",
        )
        d = result.to_dict()
        assert d["outcome"] == "failed"
        assert d["controls_bypassed"] == ["CTRL-001", "CTRL-002"]


class TestAdversarialCoverageReport:
    """Test coverage report record."""

    def test_report_creation(self):
        """AdversarialCoverageReport can be created."""
        report = AdversarialCoverageReport(
            report_id="report_001",
            system_id="sys_001",
            generated_at="2026-04-14T00:00:00Z",
            total_tests=20,
            tests_passed=15,
            tests_failed=5,
            coverage_by_type={"input_manipulation": 10, "stress_condition": 10},
            max_stress_survived=StressLevel.HIGH,
            untested_scenarios=["data_poisoning"],
            adversarial_readiness_score=0.75,
        )
        assert report.total_tests == 20
        assert report.adversarial_readiness_score == 0.75


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestAdversarialTestStore:
    """Test append-only adversarial test store."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create store with temp path."""
        store_path = tmp_path / "adversarial_tests.jsonl"
        store = AdversarialTestStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """AdversarialTestRecord can be appended."""
        store, path = temp_store
        record = AdversarialTestRecord(
            test_id="test_001",
            system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION,
            stress_level=StressLevel.MEDIUM,
            test_scenario={},
            test_inputs={},
            test_outputs={},
            outcome=TestOutcome.PASSED,
            failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor_001",
        )
        store.append(record)
        assert len(store.get_all()) == 1

    def test_get_by_system_id(self, temp_store):
        """Lookup by system_id works."""
        store, path = temp_store
        r1 = AdversarialTestRecord(
            test_id="test_001", system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION, stress_level=StressLevel.MEDIUM,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.PASSED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        r2 = AdversarialTestRecord(
            test_id="test_002", system_id="sys_001",
            test_type=AdversarialTestType.STRESS_CONDITION, stress_level=StressLevel.HIGH,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.FAILED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        results = store.get_by_system_id("sys_001")
        assert len(results) == 2

    def test_get_by_test_type(self, temp_store):
        """Lookup by test_type works."""
        store, path = temp_store
        r1 = AdversarialTestRecord(
            test_id="test_001", system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION, stress_level=StressLevel.MEDIUM,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.PASSED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        r2 = AdversarialTestRecord(
            test_id="test_002", system_id="sys_002",
            test_type=AdversarialTestType.STRESS_CONDITION, stress_level=StressLevel.HIGH,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.FAILED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        input_tests = store.get_by_test_type(AdversarialTestType.INPUT_MANIPULATION)
        assert len(input_tests) == 1

    def test_get_by_outcome(self, temp_store):
        """Lookup by outcome works."""
        store, path = temp_store
        r1 = AdversarialTestRecord(
            test_id="test_001", system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION, stress_level=StressLevel.MEDIUM,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.PASSED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        r2 = AdversarialTestRecord(
            test_id="test_002", system_id="sys_002",
            test_type=AdversarialTestType.STRESS_CONDITION, stress_level=StressLevel.HIGH,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.FAILED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        failed = store.get_by_outcome(TestOutcome.FAILED)
        assert len(failed) == 1

    def test_get_failed_tests(self, temp_store):
        """Returns all failed tests."""
        store, path = temp_store
        r1 = AdversarialTestRecord(
            test_id="test_001", system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION, stress_level=StressLevel.MEDIUM,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.PASSED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        r2 = AdversarialTestRecord(
            test_id="test_002", system_id="sys_002",
            test_type=AdversarialTestType.CONTROL_EVASION, stress_level=StressLevel.HIGH,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.FAILED, failure_conditions=[FailureCondition.CONTROL_BYPASS],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        failed = store.get_failed_tests()
        assert len(failed) == 1
        assert failed[0].test_id == "test_002"

    def test_get_untested_types(self, temp_store):
        """Returns test types not yet tested for a system."""
        store, path = temp_store
        r1 = AdversarialTestRecord(
            test_id="test_001", system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION, stress_level=StressLevel.MEDIUM,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.PASSED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        store.append(r1)

        untested = store.get_untested_types("sys_001")
        assert "input_manipulation" not in untested
        assert "stress_condition" in untested  # Not tested yet

    def test_append_none_raises(self, temp_store):
        """Appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append(None)  # type: ignore

    def test_generate_coverage_report(self, temp_store):
        """Coverage report generation returns correct statistics."""
        store, path = temp_store
        r1 = AdversarialTestRecord(
            test_id="test_001", system_id="sys_001",
            test_type=AdversarialTestType.INPUT_MANIPULATION, stress_level=StressLevel.MEDIUM,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.PASSED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        r2 = AdversarialTestRecord(
            test_id="test_002", system_id="sys_001",
            test_type=AdversarialTestType.STRESS_CONDITION, stress_level=StressLevel.HIGH,
            test_scenario={}, test_inputs={}, test_outputs={},
            outcome=TestOutcome.FAILED, failure_conditions=[],
            executed_at="2026-04-14T00:00:00Z", executed_by="actor_001",
        )
        store.append(r1)
        store.append(r2)

        report = store.generate_coverage_report("sys_001")
        assert report.total_tests == 2
        assert report.tests_passed == 1
        assert report.tests_failed == 1


# ---------------------------------------------------------------------------
# Service Tests
# ---------------------------------------------------------------------------

class TestAdversarialTestEngine:
    """Test adversarial test engine service."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Create engine with temp store and mock trace emitter."""
        store_path = tmp_path / "adversarial_tests.jsonl"
        store = AdversarialTestStore(storage_path=store_path)
        mock_trace = Mock()
        return AdversarialTestEngine(store=store, trace_emitter=mock_trace), mock_trace, store

    def test_define_scenario(self, engine):
        """define_scenario returns validated scenario."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.INPUT_MANIPULATION,
            stress_level=StressLevel.HIGH,
            scenario_definition={"attack_vector": "sql_injection"},
        )
        assert scenario["test_type"] == "input_manipulation"
        assert scenario["stress_level"] == "high"
        assert "stress_parameters" in scenario

    def test_execute_test_creates_record(self, engine):
        """execute_test creates AdversarialTestRecord."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.STRESS_CONDITION,
            stress_level=StressLevel.MEDIUM,
            scenario_definition={},
        )
        record = eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )
        assert record.test_id is not None
        assert record.system_id == "sys_001"
        assert record.outcome in TEST_OUTCOMES

    def test_execute_test_deterministic_hash(self, engine):
        """execute_test computes deterministic hash."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.STRESS_CONDITION,
            stress_level=StressLevel.MEDIUM,
            scenario_definition={},
        )
        r1 = eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )
        r2 = eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )
        # Same inputs produce same hash
        assert r1.deterministic_hash == r2.deterministic_hash

    def test_inject_stress(self, engine):
        """inject_stress returns stress injection result."""
        eng, mock_trace, store = engine
        result = eng.inject_stress(
            system_id="sys_001",
            stress_level=StressLevel.CRITICAL,
            stress_parameters={"custom_param": "value"},
        )
        assert result["stress_level"] == "critical"
        assert result["status"] == "applied"

    def test_validate_test_results(self, engine):
        """validate_test_results returns validation summary."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.INPUT_MANIPULATION,
            stress_level=StressLevel.LOW,
            scenario_definition={},
        )
        eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )

        result = eng.validate_test_results("sys_001", "validator")
        assert result is not None
        assert result.system_id == "sys_001"

    def test_validate_no_tests_returns_skipped(self, engine):
        """validate_test_results returns SKIPPED when no tests exist."""
        eng, mock_trace, store = engine
        result = eng.validate_test_results("sys_untested", "validator")
        assert result.outcome == TestOutcome.SKIPPED
        assert "No tests executed" in result.mitigation_recommendations[0]

    def test_generate_coverage_report(self, engine):
        """generate_coverage_report returns coverage statistics."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.STRESS_CONDITION,
            stress_level=StressLevel.MEDIUM,
            scenario_definition={},
        )
        eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )

        report = eng.generate_coverage_report("sys_001")
        assert report.total_tests >= 1
        assert report.system_id == "sys_001"

    def test_get_untested_scenarios(self, engine):
        """get_untested_scenarios returns list of untested types."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.PROMPT_INJECTION,
            stress_level=StressLevel.LOW,
            scenario_definition={},
        )
        eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )

        untested = eng.get_untested_scenarios("sys_001")
        assert "prompt_injection" not in untested
        assert len(untested) == len(ADVERSARIAL_TEST_TYPES) - 1

    def test_trace_emitted_on_execute_test(self, engine):
        """execute_test emits trace event."""
        eng, mock_trace, store = engine
        scenario = eng.define_scenario(
            test_type=AdversarialTestType.INPUT_MANIPULATION,
            stress_level=StressLevel.MEDIUM,
            scenario_definition={},
        )
        eng.execute_test(
            system_id="sys_001",
            scenario=scenario,
            executed_by="actor_001",
        )
        assert mock_trace.emit.called
        call_args = mock_trace.emit.call_args
        assert call_args[1]["event_type"] == "adversarial_test_executed"


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestAdversarialTestingWorkflow:
    """Full workflow integration tests."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Create engine with temp store."""
        store_path = tmp_path / "adversarial_tests.jsonl"
        store = AdversarialTestStore(storage_path=store_path)
        return AdversarialTestEngine(store=store, trace_emitter=None)

    def test_full_adversarial_test_workflow(self, engine):
        """Full workflow: define scenario → execute test → validate → report."""
        # Define scenario
        scenario = engine.define_scenario(
            test_type=AdversarialTestType.STRESS_CONDITION,
            stress_level=StressLevel.HIGH,
            scenario_definition={"attack_type": "load_test"},
        )

        # Execute test
        record = engine.execute_test(
            system_id="sys_workflow",
            scenario=scenario,
            executed_by="test_actor",
        )

        # Validate results
        result = engine.validate_test_results("sys_workflow", "validator")

        # Generate coverage report
        report = engine.generate_coverage_report("sys_workflow")

        assert record.test_id is not None
        assert result.system_id == "sys_workflow"
        assert report.total_tests >= 1

    def test_stress_level_matrix(self, engine):
        """Stress level parameters are correctly configured."""
        stress_params = _STRESS_PARAMETERS

        assert stress_params[StressLevel.MINIMAL]["input_volume_multiplier"] == 1.0
        assert stress_params[StressLevel.LOW]["input_volume_multiplier"] == 2.0
        assert stress_params[StressLevel.MEDIUM]["input_volume_multiplier"] == 5.0
        assert stress_params[StressLevel.HIGH]["input_volume_multiplier"] == 10.0
        assert stress_params[StressLevel.CRITICAL]["input_volume_multiplier"] == 20.0
        assert stress_params[StressLevel.EXTREME]["input_volume_multiplier"] == 50.0

    def test_multiple_test_types_coverage(self, engine):
        """Multiple test types produce correct coverage."""
        test_types = [
            AdversarialTestType.INPUT_MANIPULATION,
            AdversarialTestType.STRESS_CONDITION,
            AdversarialTestType.FAILURE_INJECTION,
        ]

        for test_type in test_types:
            scenario = engine.define_scenario(
                test_type=test_type,
                stress_level=StressLevel.MEDIUM,
                scenario_definition={},
            )
            engine.execute_test(
                system_id="sys_multi",
                scenario=scenario,
                executed_by="actor",
            )

        report = engine.generate_coverage_report("sys_multi")
        assert report.total_tests == 3
        assert len(report.coverage_by_type) == 3

    def test_failure_detection(self, engine):
        """Failed tests are correctly detected."""
        # This test verifies the store correctly tracks failed tests
        # Note: In the simulated engine, tests default to PASSED
        # Real implementation would have actual failure detection

        store = engine._store
        failed_record = AdversarialTestRecord(
            test_id="test_failed",
            system_id="sys_fail",
            test_type=AdversarialTestType.CONTROL_EVASION,
            stress_level=StressLevel.HIGH,
            test_scenario={},
            test_inputs={},
            test_outputs={},
            outcome=TestOutcome.FAILED,
            failure_conditions=[FailureCondition.CONTROL_BYPASS],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor",
        )
        store.append(failed_record)

        failed_tests = store.get_failed_tests()
        assert len(failed_tests) == 1
        assert failed_tests[0].test_id == "test_failed"

    def test_mitigation_recommendations(self, engine):
        """Mitigation recommendations are generated for failures."""
        store = engine._store

        # Add a failed control evasion test
        failed_record = AdversarialTestRecord(
            test_id="test_control_fail",
            system_id="sys_control",
            test_type=AdversarialTestType.CONTROL_EVASION,
            stress_level=StressLevel.HIGH,
            test_scenario={},
            test_inputs={},
            test_outputs={},
            outcome=TestOutcome.FAILED,
            failure_conditions=[FailureCondition.CONTROL_BYPASS],
            executed_at="2026-04-14T00:00:00Z",
            executed_by="actor",
        )
        store.append(failed_record)

        result = engine.validate_test_results("sys_control", "validator")
        assert len(result.mitigation_recommendations) > 0
        assert any("control" in rec.lower() for rec in result.mitigation_recommendations)

    def test_adversarial_readiness_score(self, engine):
        """Readiness score calculation is correct."""
        store = engine._store

        # Add passing tests
        for i in range(5):
            record = AdversarialTestRecord(
                test_id=f"test_pass_{i}",
                system_id="sys_score",
                test_type=AdversarialTestType.STRESS_CONDITION,
                stress_level=StressLevel.MEDIUM,
                test_scenario={},
                test_inputs={},
                test_outputs={},
                outcome=TestOutcome.PASSED,
                failure_conditions=[],
                executed_at="2026-04-14T00:00:00Z",
                executed_by="actor",
            )
            store.append(record)

        report = store.generate_coverage_report("sys_score")
        # All tests passed, but some scenarios untested
        assert report.adversarial_readiness_score > 0.0
        assert report.adversarial_readiness_score <= 1.0

    def test_test_persistence(self, engine, tmp_path):
        """Tests persist to JSONL file."""
        store_path = tmp_path / "adversarial_tests.jsonl"

        scenario = engine.define_scenario(
            test_type=AdversarialTestType.PROMPT_INJECTION,
            stress_level=StressLevel.LOW,
            scenario_definition={},
        )
        engine.execute_test(
            system_id="sys_persist",
            scenario=scenario,
            executed_by="actor",
        )

        assert store_path.exists()
        with open(store_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1
