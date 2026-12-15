"""
WQ-UNI-049 — Governance Effectiveness Validation Engine: Schema

Defines the schema for governance effectiveness validation.

Design constraints:
  - Closed taxonomy: Effectiveness states cannot be extended without WQ item
  - Empirical validation: All controls must be validated against real execution
  - No policy-only validation: Must have runtime execution data
  - Deterministic: All outputs are reproducible under identical conditions
  - Failure on missing: Missing validation results in failure state
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class EffectivenessState(str, Enum):
    """
    Closed taxonomy of control effectiveness states.

    Based on empirical execution data, not policy assertions.
    Cannot be extended without a new WQ item.
    """
    # Control is effective: execution data confirms enforcement
    EFFECTIVE = "effective"

    # Control exists but not enforced in runtime
    NOT_ENFORCED = "not_enforced"

    # Control partially enforced (some execution paths missing)
    PARTIALLY_EFFECTIVE = "partially_effective"

    # Control enforcement data missing/unavailable
    VALIDATION_MISSING = "validation_missing"

    # Control enforcement failed during execution
    ENFORCEMENT_FAILED = "enforcement_failed"

    # Control produced unexpected outcome
    UNEXPECTED_OUTCOME = "unexpected_outcome"


EFFECTIVENESS_STATES = frozenset({
    EffectivenessState.EFFECTIVE,
    EffectivenessState.NOT_ENFORCED,
    EffectivenessState.PARTIALLY_EFFECTIVE,
    EffectivenessState.VALIDATION_MISSING,
    EffectivenessState.ENFORCEMENT_FAILED,
    EffectivenessState.UNEXPECTED_OUTCOME,
})


@dataclass(frozen=True)
class ControlExecutionRecord:
    """
    Record of a control's execution in runtime.

    Fields:
        record_id: Unique identifier for this execution record
        control_id: Identifier of the governance control
        execution_id: Identifier of the execution context (workflow, agent, etc.)
        executed_at: ISO8601 timestamp of execution
        input_state: Input state that triggered control evaluation
        output_state: Output state after control enforcement
        enforcement_action: Action taken by control (block, allow, modify, alert)
        execution_outcome: Outcome of the execution (success, failure, skipped)
        trace_id: Correlation to causal trace
    """
    record_id: str
    control_id: str
    execution_id: str
    executed_at: str
    input_state: Dict[str, Any]
    output_state: Dict[str, Any]
    enforcement_action: str
    execution_outcome: str
    trace_id: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "record_id": self.record_id,
            "control_id": self.control_id,
            "execution_id": self.execution_id,
            "executed_at": self.executed_at,
            "input_state": self.input_state,
            "output_state": self.output_state,
            "enforcement_action": self.enforcement_action,
            "execution_outcome": self.execution_outcome,
            "trace_id": self.trace_id,
        }


@dataclass(frozen=True)
class EffectivenessValidation:
    """
    Validation result for a control's effectiveness.

    Fields:
        validation_id: Unique identifier for this validation
        control_id: Identifier of the control being validated
        effectiveness_state: Current effectiveness state
        validation_method: Method used for validation (execution_trace, outcome_analysis, etc.)
        execution_count: Number of executions analyzed
        success_count: Number of successful enforcements
        failure_count: Number of failed enforcements
        validated_at: ISO8601 timestamp of validation
        validated_by: Actor or system that performed validation
        deterministic_hash: Hash for replay validation
        evidence_refs: List of evidence record IDs supporting this validation
    """
    validation_id: str
    control_id: str
    effectiveness_state: EffectivenessState
    validation_method: str
    execution_count: int
    success_count: int
    failure_count: int
    validated_at: str
    validated_by: str
    deterministic_hash: str
    evidence_refs: List[str]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "control_id": self.control_id,
            "effectiveness_state": self.effectiveness_state.value,
            "validation_method": self.validation_method,
            "execution_count": self.execution_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "validated_at": self.validated_at,
            "validated_by": self.validated_by,
            "deterministic_hash": self.deterministic_hash,
            "evidence_refs": self.evidence_refs,
        }


@dataclass(frozen=True)
class EffectivenessValidationReport:
    """
    Aggregated report of control effectiveness across multiple controls.

    Fields:
        report_id: Unique identifier for this report
        generated_at: ISO8601 timestamp of report generation
        total_controls: Total number of controls evaluated
        effective_count: Number of controls with EFFECTIVE state
        not_enforced_count: Number of controls with NOT_ENFORCED state
        partially_effective_count: Number with PARTIALLY_EFFECTIVE state
        validation_missing_count: Number with VALIDATION_MISSING state
        enforcement_failed_count: Number with ENFORCEMENT_FAILED state
        unexpected_outcome_count: Number with UNEXPECTED_OUTCOME state
        control_validations: List of EffectivenessValidation for each control
        overall_effectiveness_score: Aggregate score (0.0 to 1.0)
    """
    report_id: str
    generated_at: str
    total_controls: int
    effective_count: int
    not_enforced_count: int
    partially_effective_count: int
    validation_missing_count: int
    enforcement_failed_count: int
    unexpected_outcome_count: int
    control_validations: List[EffectivenessValidation]
    overall_effectiveness_score: float

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_controls": self.total_controls,
            "effective_count": self.effective_count,
            "not_enforced_count": self.not_enforced_count,
            "partially_effective_count": self.partially_effective_count,
            "validation_missing_count": self.validation_missing_count,
            "enforcement_failed_count": self.enforcement_failed_count,
            "unexpected_outcome_count": self.unexpected_outcome_count,
            "control_validations": [v.to_dict() for v in self.control_validations],
            "overall_effectiveness_score": self.overall_effectiveness_score,
        }


@dataclass(frozen=True)
class ControlOutcomeMapping:
    """
    Mapping of a control to its governance outcomes.

    Fields:
        mapping_id: Unique identifier for this mapping
        control_id: Identifier of the control
        outcome_id: Identifier of the governance outcome
        contribution_weight: Weight of this control's contribution to outcome (0.0 to 1.0)
        evidence_count: Number of execution records supporting this mapping
        mapped_at: ISO8601 timestamp of mapping
        mapped_by: Actor or system that created the mapping
    """
    mapping_id: str
    control_id: str
    outcome_id: str
    contribution_weight: float
    evidence_count: int
    mapped_at: str
    mapped_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "mapping_id": self.mapping_id,
            "control_id": self.control_id,
            "outcome_id": self.outcome_id,
            "contribution_weight": self.contribution_weight,
            "evidence_count": self.evidence_count,
            "mapped_at": self.mapped_at,
            "mapped_by": self.mapped_by,
        }
