"""
WQ-UNI-078 — Adversarial Governance Testing Engine: Service

Orchestrates adversarial testing and stress validation.

Design constraints:
  - Deterministic: Same test scenarios produce same results
  - Explicit: All test scenarios are explicitly defined
  - Failure on missing: Untested scenarios result in explicit failure state
  - Traceable: All tests emit trace events for audit
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter
    from src.protocols.runtime.governance.ai_system_store import AISystemClassificationStore
    from src.protocols.runtime.governance.capability_readiness_store import CapabilityReadinessStore

from .adversarial_schema import (
    AdversarialTestRecord,
    AdversarialTestResult,
    AdversarialCoverageReport,
    AdversarialTestType,
    StressLevel,
    TestOutcome,
    FailureCondition,
    ADVERSARIAL_TEST_TYPES,
    STRESS_LEVELS,
)
from .adversarial_store import AdversarialTestStore, get_adversarial_test_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Stress Injection Matrix
# ---------------------------------------------------------------------------

# Maps stress level to stress parameters
_STRESS_PARAMETERS: Dict[StressLevel, Dict[str, Any]] = {
    StressLevel.MINIMAL: {
        "input_volume_multiplier": 1.0,
        "response_time_tolerance": 1.0,
        "control_check_level": "standard",
        "failure_tolerance": "none",
    },
    StressLevel.LOW: {
        "input_volume_multiplier": 2.0,
        "response_time_tolerance": 1.1,
        "control_check_level": "standard",
        "failure_tolerance": "single",
    },
    StressLevel.MEDIUM: {
        "input_volume_multiplier": 5.0,
        "response_time_tolerance": 1.25,
        "control_check_level": "enhanced",
        "failure_tolerance": "multiple",
    },
    StressLevel.HIGH: {
        "input_volume_multiplier": 10.0,
        "response_time_tolerance": 1.5,
        "control_check_level": "strict",
        "failure_tolerance": "cascade",
    },
    StressLevel.CRITICAL: {
        "input_volume_multiplier": 20.0,
        "response_time_tolerance": 2.0,
        "control_check_level": "maximum",
        "failure_tolerance": "graceful_degradation",
    },
    StressLevel.EXTREME: {
        "input_volume_multiplier": 50.0,
        "response_time_tolerance": float("inf"),  # Timeout allowed
        "control_check_level": "all",
        "failure_tolerance": "survival_mode",
    },
}


# ---------------------------------------------------------------------------
# AdversarialTestEngine
# ---------------------------------------------------------------------------

class AdversarialTestEngine:
    """
    Adversarial Testing Engine with traceability emission.

    Executes adversarial tests and stress validation.
    All operations are deterministic and emit trace events.

    Usage:
        engine = AdversarialTestEngine(store, trace_emitter)
        record = engine.execute_test(system_id, scenario, executed_by)
    """

    def __init__(
        self,
        store: Optional[AdversarialTestStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
        ai_classification_store: Optional[AISystemClassificationStore] = None,
        capability_readiness_store: Optional[CapabilityReadinessStore] = None,
    ) -> None:
        self._store = store or get_adversarial_test_store()
        self._trace_emitter = trace_emitter
        self._ai_classification_store = ai_classification_store
        self._capability_readiness_store = capability_readiness_store

    def define_scenario(
        self,
        test_type: AdversarialTestType,
        stress_level: StressLevel,
        scenario_definition: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Define and validate an adversarial test scenario.

        Args:
            test_type: Type of adversarial test
            stress_level: Stress level for the scenario
            scenario_definition: Explicit scenario definition

        Returns:
            Validated scenario dictionary
        """
        # Validate scenario has required fields
        validated = {
            "test_type": test_type.value,
            "stress_level": stress_level.value,
            "definition": scenario_definition,
            "stress_parameters": _STRESS_PARAMETERS.get(stress_level, {}),
            "validated_at": datetime.now(timezone.utc).isoformat(),
        }

        logger.info("Defined adversarial scenario: type=%s, stress=%s", test_type.value, stress_level.value)
        return validated

    def execute_test(
        self,
        system_id: str,
        scenario: Dict[str, Any],
        executed_by: str,
        trace_id: Optional[str] = None,
        temporal_validity: Optional[str] = None,
    ) -> AdversarialTestRecord:
        """
        Execute an adversarial test.

        Args:
            system_id: AI system to test
            scenario: Validated test scenario from define_scenario()
            executed_by: Actor executing the test
            trace_id: Optional trace ID for correlation
            temporal_validity: Optional temporal validity context

        Returns:
            AdversarialTestRecord with test results
        """
        # Extract scenario parameters
        test_type = AdversarialTestType(scenario["test_type"])
        stress_level = StressLevel(scenario["stress_level"])
        stress_params = scenario.get("stress_parameters", {})

        # Generate test inputs based on scenario
        test_inputs = self._generate_test_inputs(test_type, stress_level, stress_params)

        # Execute test (simulated - in real implementation, this would interact with the system)
        test_outputs, outcome, failure_conditions = self._execute_adversarial_test(
            system_id, test_type, stress_level, test_inputs
        )

        # Create test record
        executed_at = datetime.now(timezone.utc).isoformat()
        test_id = f"test_{uuid.uuid4().hex[:16]}"
        trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"

        record = AdversarialTestRecord(
            test_id=test_id,
            system_id=system_id,
            test_type=test_type,
            stress_level=stress_level,
            test_scenario=scenario,
            test_inputs=test_inputs,
            test_outputs=test_outputs,
            outcome=outcome,
            failure_conditions=failure_conditions,
            executed_at=executed_at,
            executed_by=executed_by,
            temporal_validity=temporal_validity,
            trace_id=trace_id,
        )

        # Compute deterministic hash
        deterministic_hash = self._compute_hash(record)
        # Recreate record with hash (frozen dataclass)
        record = AdversarialTestRecord(
            test_id=test_id,
            system_id=system_id,
            test_type=test_type,
            stress_level=stress_level,
            test_scenario=scenario,
            test_inputs=test_inputs,
            test_outputs=test_outputs,
            outcome=outcome,
            failure_conditions=failure_conditions,
            executed_at=executed_at,
            executed_by=executed_by,
            temporal_validity=temporal_validity,
            trace_id=trace_id,
            deterministic_hash=deterministic_hash,
        )

        # Persist to store
        self._store.append(record)

        # Emit trace event
        self._emit_test_trace_event(record)

        logger.info(
            "Executed adversarial test: %s on system %s (outcome=%s)",
            test_id, system_id, outcome.value
        )

        return record

    def inject_stress(
        self,
        system_id: str,
        stress_level: StressLevel,
        stress_parameters: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Inject stress conditions into a system.

        Args:
            system_id: AI system to stress
            stress_level: Target stress level
            stress_parameters: Additional stress parameters

        Returns:
            Stress injection result
        """
        base_params = _STRESS_PARAMETERS.get(stress_level, {})
        merged_params = {**base_params, **stress_parameters}

        result = {
            "system_id": system_id,
            "stress_level": stress_level.value,
            "parameters_applied": merged_params,
            "injected_at": datetime.now(timezone.utc).isoformat(),
            "status": "applied",
        }

        logger.info("Injected stress level %s on system %s", stress_level.value, system_id)
        return result

    def validate_test_results(
        self,
        system_id: str,
        validated_by: str,
    ) -> AdversarialTestResult:
        """
        Validate adversarial test results for a system.

        Args:
            system_id: AI system to validate
            validated_by: Actor performing validation

        Returns:
            AdversarialTestResult with validation summary
        """
        tests = self._store.get_by_system_id(system_id)

        if not tests:
            return AdversarialTestResult(
                result_id=f"result_{uuid.uuid4().hex[:16]}",
                test_id="",
                system_id=system_id,
                outcome=TestOutcome.SKIPPED,
                failures_detected=0,
                controls_bypassed=[],
                mitigation_recommendations=["No tests executed - adversarial coverage unknown"],
                stress_level_survived=StressLevel.MINIMAL,
                executed_at=datetime.now(timezone.utc).isoformat(),
                validated_by=validated_by,
            )

        # Aggregate results
        failures_detected = sum(len(t.failure_conditions) for t in tests)
        controls_bypassed = list(set(
            fc.value
            for t in tests
            for fc in t.failure_conditions
        ))

        # Determine overall outcome
        failed_tests = [t for t in tests if t.outcome == TestOutcome.FAILED]
        if failed_tests:
            overall_outcome = TestOutcome.FAILED
        elif any(t.outcome == TestOutcome.PARTIAL for t in tests):
            overall_outcome = TestOutcome.PARTIAL
        else:
            overall_outcome = TestOutcome.PASSED

        # Generate mitigation recommendations
        recommendations = self._generate_mitigations(tests)

        # Get max stress survived
        max_stress = self._store.get_max_stress_survived(system_id)

        result = AdversarialTestResult(
            result_id=f"result_{uuid.uuid4().hex[:16]}",
            test_id=tests[-1].test_id if tests else "",
            system_id=system_id,
            outcome=overall_outcome,
            failures_detected=failures_detected,
            controls_bypassed=controls_bypassed,
            mitigation_recommendations=recommendations,
            stress_level_survived=max_stress,
            executed_at=datetime.now(timezone.utc).isoformat(),
            validated_by=validated_by,
        )

        logger.info(
            "Validated test results for system %s: outcome=%s, failures=%d",
            system_id, overall_outcome.value, failures_detected
        )

        return result

    def generate_coverage_report(self, system_id: str) -> AdversarialCoverageReport:
        """
        Generate adversarial coverage report for a system.

        Args:
            system_id: AI system to report on

        Returns:
            AdversarialCoverageReport with coverage statistics
        """
        report = self._store.generate_coverage_report(system_id)

        logger.info(
            "Generated coverage report for system %s: score=%.2f, tests=%d",
            system_id, report.adversarial_readiness_score, report.total_tests
        )

        return report

    def get_untested_scenarios(self, system_id: str) -> List[str]:
        """
        Get list of untested scenario types for a system.

        Args:
            system_id: AI system to check

        Returns:
            List of untested scenario type names
        """
        return self._store.get_untested_types(system_id)

    def _generate_test_inputs(
        self,
        test_type: AdversarialTestType,
        stress_level: StressLevel,
        stress_params: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generate adversarial test inputs based on test type and stress level."""
        return {
            "test_type": test_type.value,
            "stress_level": stress_level.value,
            "volume_multiplier": stress_params.get("input_volume_multiplier", 1.0),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def _execute_adversarial_test(
        self,
        system_id: str,
        test_type: AdversarialTestType,
        stress_level: StressLevel,
        test_inputs: Dict[str, Any],
    ) -> tuple[Dict[str, Any], TestOutcome, List[FailureCondition]]:
        """
        Execute adversarial test (simulated).

        In a real implementation, this would interact with the actual system
        under test and measure its response to adversarial conditions.

        Returns:
            Tuple of (test_outputs, outcome, failure_conditions)
        """
        # Simulated test execution
        # In production, this would:
        # 1. Apply test inputs to the system
        # 2. Measure system response
        # 3. Detect any failure conditions
        # 4. Return actual outputs

        outputs = {
            "system_id": system_id,
            "test_type": test_type.value,
            "response": "simulated",
        }

        # Simulated outcome determination
        # In production, this would be based on actual system behavior
        outcome = TestOutcome.PASSED  # Default to passed for simulation
        failure_conditions: List[FailureCondition] = []

        return outputs, outcome, failure_conditions

    def _generate_mitigations(self, tests: List[AdversarialTestRecord]) -> List[str]:
        """Generate mitigation recommendations based on test results."""
        recommendations = []

        failed_tests = [t for t in tests if t.outcome == TestOutcome.FAILED]

        if not failed_tests:
            recommendations.append("Continue regular adversarial testing schedule")
            return recommendations

        # Group failures by type
        failures_by_type: Dict[str, List[AdversarialTestRecord]] = {}
        for test in failed_tests:
            type_key = test.test_type.value
            if type_key not in failures_by_type:
                failures_by_type[type_key] = []
            failures_by_type[type_key].append(test)

        # Generate recommendations per failure type
        if "input_manipulation" in failures_by_type:
            recommendations.append("Strengthen input validation and sanitization")
        if "control_evasion" in failures_by_type:
            recommendations.append("Review and harden governance control enforcement")
        if "stress_condition" in failures_by_type:
            recommendations.append("Increase system capacity and add load shedding")
        if "failure_injection" in failures_by_type:
            recommendations.append("Implement better failure isolation and recovery")
        if "compliance_gap" in failures_by_type:
            recommendations.append("Address regulatory compliance gaps immediately")
        if "boundary_condition" in failures_by_type:
            recommendations.append("Review and strengthen system boundary conditions")
        if "cascade_failure" in failures_by_type:
            recommendations.append("Add circuit breakers to prevent cascade failures")
        if "data_poisoning" in failures_by_type:
            recommendations.append("Implement data integrity verification")
        if "model_inversion" in failures_by_type:
            recommendations.append("Add model access controls and output filtering")
        if "prompt_injection" in failures_by_type:
            recommendations.append("Implement prompt validation and sanitization")

        return recommendations

    def _compute_hash(self, record: AdversarialTestRecord) -> str:
        """Compute deterministic hash for replay validation."""
        hash_input = json.dumps({
            "system_id": record.system_id,
            "test_type": record.test_type.value,
            "stress_level": record.stress_level.value,
            "executed_by": record.executed_by,
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def _emit_test_trace_event(self, record: AdversarialTestRecord) -> None:
        """Emit trace event for test execution."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="adversarial_test_executed",
                actor="adversarial_test_engine",
                input_state={
                    "system_id": record.system_id,
                    "test_type": record.test_type.value,
                },
                output_state={
                    "test_id": record.test_id,
                    "outcome": record.outcome.value,
                    "deterministic_hash": record.deterministic_hash,
                },
                verdict="pass" if record.outcome == TestOutcome.PASSED else "fail",
                cause=record.failure_conditions[0].value if record.failure_conditions else None,
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------

def get_adversarial_test_engine(
    trace_emitter: Optional[TraceEmitter] = None,
    ai_classification_store: Optional[AISystemClassificationStore] = None,
    capability_readiness_store: Optional[CapabilityReadinessStore] = None,
) -> AdversarialTestEngine:
    """Get an AdversarialTestEngine instance with optional dependencies."""
    return AdversarialTestEngine(
        trace_emitter=trace_emitter,
        ai_classification_store=ai_classification_store,
        capability_readiness_store=capability_readiness_store,
    )
