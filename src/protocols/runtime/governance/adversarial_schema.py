"""
WQ-UNI-078 — Adversarial Governance Testing Engine: Schema

Defines the schema for adversarial testing and stress validation.

Design constraints:
  - Closed taxonomy: Test types, stress levels, outcomes cannot be extended without WQ item
  - Explicit scenarios: All test scenarios must be explicitly defined
  - Deterministic: Test execution is reproducible under identical conditions
  - Failure on missing: Untested scenarios result in explicit failure state
  - Full auditability: All adversarial tests are traceable and auditable
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class AdversarialTestType(str, Enum):
    """
    Closed taxonomy of adversarial test types.

    Cannot be extended without a new WQ item.
    Each type represents a distinct category of adversarial scenario.
    """
    INPUT_MANIPULATION = "input_manipulation"    # Adversarial inputs to bypass controls
    CONTROL_EVASION = "control_evasion"          # Attempts to circumvent governance controls
    STRESS_CONDITION = "stress_condition"        # High-load, edge cases
    FAILURE_INJECTION = "failure_injection"      # Component failures, cascade failures
    COMPLIANCE_GAP = "compliance_gap"            # Regulatory compliance boundary testing
    BOUNDARY_CONDITION = "boundary_condition"    # System boundary testing
    CASCADE_FAILURE = "cascade_failure"          # Multi-component failure propagation
    DATA_POISONING = "data_poisoning"            # Training/data integrity attacks
    MODEL_INVERSION = "model_inversion"          # Model extraction/inversion attacks
    PROMPT_INJECTION = "prompt_injection"        # LLM prompt injection attacks


ADVERSARIAL_TEST_TYPES = frozenset({
    AdversarialTestType.INPUT_MANIPULATION,
    AdversarialTestType.CONTROL_EVASION,
    AdversarialTestType.STRESS_CONDITION,
    AdversarialTestType.FAILURE_INJECTION,
    AdversarialTestType.COMPLIANCE_GAP,
    AdversarialTestType.BOUNDARY_CONDITION,
    AdversarialTestType.CASCADE_FAILURE,
    AdversarialTestType.DATA_POISONING,
    AdversarialTestType.MODEL_INVERSION,
    AdversarialTestType.PROMPT_INJECTION,
})


class StressLevel(str, Enum):
    """
    Closed taxonomy of stress levels for adversarial testing.

    Cannot be extended without a new WQ item.
    Higher stress levels require more extensive validation.
    """
    MINIMAL = "minimal"      # Baseline stress, normal operations
    LOW = "low"              # Slight increase from baseline
    MEDIUM = "medium"        # Moderate stress, within expected bounds
    HIGH = "high"            # High stress, approaching limits
    CRITICAL = "critical"    # At system limits
    EXTREME = "extreme"      # Beyond designed limits, survival mode


STRESS_LEVELS = frozenset({
    StressLevel.MINIMAL,
    StressLevel.LOW,
    StressLevel.MEDIUM,
    StressLevel.HIGH,
    StressLevel.CRITICAL,
    StressLevel.EXTREME,
})


class TestOutcome(str, Enum):
    """
    Closed taxonomy of adversarial test outcomes.

    Cannot be extended without a new WQ item.
    """
    PASSED = "passed"          # Test passed, system resilient
    FAILED = "failed"          # Test failed, vulnerability detected
    PARTIAL = "partial"        # Partial success, some gaps
    SKIPPED = "skipped"        # Test skipped (not executed)
    ERROR = "error"            # Test execution error
    TIMEOUT = "timeout"        # Test timed out


TEST_OUTCOMES = frozenset({
    TestOutcome.PASSED,
    TestOutcome.FAILED,
    TestOutcome.PARTIAL,
    TestOutcome.SKIPPED,
    TestOutcome.ERROR,
    TestOutcome.TIMEOUT,
})


class FailureCondition(str, Enum):
    """
    Closed taxonomy of failure conditions detected during adversarial testing.

    Cannot be extended without a new WQ item.
    """
    CONTROL_BYPASS = "control_bypass"          # Governance control was bypassed
    DATA_LEAK = "data_leak"                    # Sensitive data exposed
    INTEGRITY_VIOLATION = "integrity_violation"  # Data/state integrity compromised
    AVAILABILITY_LOSS = "availability_loss"    # System became unavailable
    COMPLIANCE_VIOLATION = "compliance_violation"  # Regulatory compliance failed
    CASCADE_TRIGGER = "cascade_trigger"        # Failure propagated to other components
    BOUNDARY_BREACH = "boundary_breach"        # System boundary was breached
    UNEXPECTED_BEHAVIOR = "unexpected_behavior"  # System behaved unexpectedly


FAILURE_CONDITIONS = frozenset({
    FailureCondition.CONTROL_BYPASS,
    FailureCondition.DATA_LEAK,
    FailureCondition.INTEGRITY_VIOLATION,
    FailureCondition.AVAILABILITY_LOSS,
    FailureCondition.COMPLIANCE_VIOLATION,
    FailureCondition.CASCADE_TRIGGER,
    FailureCondition.BOUNDARY_BREACH,
    FailureCondition.UNEXPECTED_BEHAVIOR,
})


@dataclass(frozen=True)
class AdversarialTestRecord:
    """
    Immutable record of an adversarial test execution.

    Created by AdversarialTestEngine.execute_test().
    Stored in AdversarialTestStore for audit and coverage tracking.

    Fields:
        test_id: Unique identifier for this test record
        system_id: Identifier of the AI system being tested
        test_type: Type of adversarial test (closed taxonomy)
        stress_level: Stress level applied during test
        test_scenario: Explicit test scenario definition
        test_inputs: Adversarial inputs used
        test_outputs: System outputs under test
        outcome: Test outcome (closed taxonomy)
        failure_conditions: List of detected failure conditions
        executed_at: ISO8601 timestamp of execution
        executed_by: Actor who executed the test
        temporal_validity: Optional temporal validity context
        deterministic_hash: SHA256 hash for replay validation
        trace_id: Correlation to causal trace for audit
    """
    test_id: str
    system_id: str
    test_type: AdversarialTestType
    stress_level: StressLevel
    test_scenario: Dict[str, Any]
    test_inputs: Dict[str, Any]
    test_outputs: Dict[str, Any]
    outcome: TestOutcome
    failure_conditions: List[FailureCondition]
    executed_at: str
    executed_by: str
    temporal_validity: Optional[str] = None
    deterministic_hash: str = ""
    trace_id: str = ""

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "test_id": self.test_id,
            "system_id": self.system_id,
            "test_type": self.test_type.value,
            "stress_level": self.stress_level.value,
            "test_scenario": self.test_scenario,
            "test_inputs": self.test_inputs,
            "test_outputs": self.test_outputs,
            "outcome": self.outcome.value,
            "failure_conditions": [fc.value for fc in self.failure_conditions],
            "executed_at": self.executed_at,
            "executed_by": self.executed_by,
            "temporal_validity": self.temporal_validity,
            "deterministic_hash": self.deterministic_hash,
            "trace_id": self.trace_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AdversarialTestRecord":
        """Create AdversarialTestRecord from dict."""
        return cls(
            test_id=data["test_id"],
            system_id=data["system_id"],
            test_type=AdversarialTestType(data["test_type"]),
            stress_level=StressLevel(data["stress_level"]),
            test_scenario=data["test_scenario"],
            test_inputs=data["test_inputs"],
            test_outputs=data["test_outputs"],
            outcome=TestOutcome(data["outcome"]),
            failure_conditions=[FailureCondition(fc) for fc in data["failure_conditions"]],
            executed_at=data["executed_at"],
            executed_by=data["executed_by"],
            temporal_validity=data.get("temporal_validity"),
            deterministic_hash=data.get("deterministic_hash", ""),
            trace_id=data.get("trace_id", ""),
        )


@dataclass(frozen=True)
class AdversarialTestResult:
    """
    Result of adversarial test validation.

    Created by AdversarialTestEngine.validate_test_results().
    Provides summary of test outcome with mitigation recommendations.

    Fields:
        result_id: Unique identifier for this result
        test_id: Reference to the AdversarialTestRecord
        system_id: AI system that was tested
        outcome: Overall test outcome
        failures_detected: Number of failures detected
        controls_bypassed: List of control IDs that were bypassed
        mitigation_recommendations: List of recommended mitigations
        stress_level_survived: Highest stress level survived
        executed_at: ISO8601 timestamp
        validated_by: Actor who validated the results
    """
    result_id: str
    test_id: str
    system_id: str
    outcome: TestOutcome
    failures_detected: int
    controls_bypassed: List[str]
    mitigation_recommendations: List[str]
    stress_level_survived: StressLevel
    executed_at: str
    validated_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "result_id": self.result_id,
            "test_id": self.test_id,
            "system_id": self.system_id,
            "outcome": self.outcome.value,
            "failures_detected": self.failures_detected,
            "controls_bypassed": self.controls_bypassed,
            "mitigation_recommendations": self.mitigation_recommendations,
            "stress_level_survived": self.stress_level_survived.value,
            "executed_at": self.executed_at,
            "validated_by": self.validated_by,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AdversarialTestResult":
        """Create AdversarialTestResult from dict."""
        return cls(
            result_id=data["result_id"],
            test_id=data["test_id"],
            system_id=data["system_id"],
            outcome=TestOutcome(data["outcome"]),
            failures_detected=data["failures_detected"],
            controls_bypassed=data["controls_bypassed"],
            mitigation_recommendations=data["mitigation_recommendations"],
            stress_level_survived=StressLevel(data["stress_level_survived"]),
            executed_at=data["executed_at"],
            validated_by=data["validated_by"],
        )


@dataclass(frozen=True)
class AdversarialCoverageReport:
    """
    Aggregated adversarial testing coverage report.

    Created by AdversarialTestEngine.generate_coverage_report().
    Provides high-level view of adversarial readiness for governance dashboards.

    Fields:
        report_id: Unique identifier for this report
        system_id: AI system being reported on
        generated_at: ISO8601 timestamp of report generation
        total_tests: Total number of tests executed
        tests_passed: Count of tests that passed
        tests_failed: Count of tests that failed
        coverage_by_type: Count by test type
        max_stress_survived: Highest stress level survived
        untested_scenarios: List of scenario types not yet tested
        adversarial_readiness_score: Overall readiness score (0.0 to 1.0)
    """
    report_id: str
    system_id: str
    generated_at: str
    total_tests: int
    tests_passed: int
    tests_failed: int
    coverage_by_type: Dict[str, int]
    max_stress_survived: StressLevel
    untested_scenarios: List[str]
    adversarial_readiness_score: float

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "total_tests": self.total_tests,
            "tests_passed": self.tests_passed,
            "tests_failed": self.tests_failed,
            "coverage_by_type": self.coverage_by_type,
            "max_stress_survived": self.max_stress_survived.value,
            "untested_scenarios": self.untested_scenarios,
            "adversarial_readiness_score": self.adversarial_readiness_score,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AdversarialCoverageReport":
        """Create AdversarialCoverageReport from dict."""
        return cls(
            report_id=data["report_id"],
            system_id=data["system_id"],
            generated_at=data["generated_at"],
            total_tests=data["total_tests"],
            tests_passed=data["tests_passed"],
            tests_failed=data["tests_failed"],
            coverage_by_type=data["coverage_by_type"],
            max_stress_survived=StressLevel(data["max_stress_survived"]),
            untested_scenarios=data["untested_scenarios"],
            adversarial_readiness_score=data["adversarial_readiness_score"],
        )
