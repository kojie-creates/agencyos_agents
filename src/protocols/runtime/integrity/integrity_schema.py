"""
WQ-UNI-058 — Societal & Workforce Impact Tracking: Schema

Defines the schema for system integrity tracking with full traceability,
deterministic outputs, and explicit validation of all states.

Design constraints:
  - Closed taxonomy: Validation states cannot be extended without WQ item
  - Explicit validation: No implicit assumptions or inferred states
  - Deterministic: All outputs are reproducible under identical conditions
  - Temporal validity: All outputs include temporal validity context
  - Failure on missing: Any missing/unverifiable data results in failure state
  - Schema contracts: Outputs conform to defined upstream/downstream contracts
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ValidationState(str, Enum):
    """
    Closed taxonomy of validation states for integrity tracking.

    Cannot be extended without a new WQ item.
    Each state represents an explicit, validated condition.
    """
    # Successful states
    VALID = "valid"
    VERIFIED = "verified"

    # Failure states
    INVALID = "invalid"
    MISSING_DATA = "missing_data"
    NON_DETERMINISTIC = "non_deterministic"
    TEMPORAL_INVALID = "temporal_invalid"
    SCHEMA_MISMATCH = "schema_mismatch"
    ADMISSIBILITY_FAILED = "admissibility_failed"
    CROSS_SYSTEM_MISMATCH = "cross_system_mismatch"

    # Transitional states
    PENDING = "pending"
    UNKNOWN = "unknown"


VALIDATION_STATES = frozenset({
    ValidationState.VALID,
    ValidationState.VERIFIED,
    ValidationState.INVALID,
    ValidationState.MISSING_DATA,
    ValidationState.NON_DETERMINISTIC,
    ValidationState.TEMPORAL_INVALID,
    ValidationState.SCHEMA_MISMATCH,
    ValidationState.ADMISSIBILITY_FAILED,
    ValidationState.CROSS_SYSTEM_MISMATCH,
    ValidationState.PENDING,
    ValidationState.UNKNOWN,
})


@dataclass(frozen=True)
class IntegrityRecord:
    """
    Immutable record for system integrity tracking.

    Fields:
        record_id: Unique identifier for this integrity record
        entity_id: Identifier of the entity being tracked
        validation_state: Current validation state (closed taxonomy)
        timestamp: ISO8601 timestamp of record creation
        temporal_validity: Temporal validity context (ISO8601 duration or range)
        input_hash: Hash of input state for deterministic replay
        output_hash: Hash of output state for deterministic replay
        admissibility_checked: Whether admissibility criteria were checked
        schema_validated: Whether schema contract was validated
        cross_system_validated: Whether cross-system contracts were validated

    Invariants:
        - record_id must be non-empty
        - entity_id must be non-empty
        - input_hash and output_hash enable deterministic replay
        - admissibility_checked=True required for VALID state
        - schema_validated=True required for VALID state
    """
    record_id: str
    entity_id: str
    validation_state: ValidationState
    timestamp: str
    temporal_validity: Optional[str]
    input_hash: str
    output_hash: str
    admissibility_checked: bool
    schema_validated: bool
    cross_system_validated: bool = False

    def __post_init__(self) -> None:
        """Validate invariants after initialization."""
        if not self.record_id:
            raise ValueError("record_id cannot be empty")
        if not self.entity_id:
            raise ValueError("entity_id cannot be empty")
        if not self.input_hash:
            raise ValueError("input_hash cannot be empty")
        if not self.output_hash:
            raise ValueError("output_hash cannot be empty")

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "record_id": self.record_id,
            "entity_id": self.entity_id,
            "validation_state": self.validation_state.value,
            "timestamp": self.timestamp,
            "temporal_validity": self.temporal_validity,
            "input_hash": self.input_hash,
            "output_hash": self.output_hash,
            "admissibility_checked": self.admissibility_checked,
            "schema_validated": self.schema_validated,
            "cross_system_validated": self.cross_system_validated,
        }


@dataclass(frozen=True)
class AdmissibilityCheck:
    """
    Result of a single admissibility criterion check.

    Fields:
        criterion_id: Identifier of the criterion being checked
        criterion_name: Human-readable name
        passed: Whether the criterion passed
        reason: Explanation of pass/fail
        checked_at: ISO8601 timestamp of check
        checked_by: Actor or system that performed the check
    """
    criterion_id: str
    criterion_name: str
    passed: bool
    reason: str
    checked_at: str
    checked_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "criterion_id": self.criterion_id,
            "criterion_name": self.criterion_name,
            "passed": self.passed,
            "reason": self.reason,
            "checked_at": self.checked_at,
            "checked_by": self.checked_by,
        }


@dataclass(frozen=True)
class ValidationResult:
    """
    Result of integrity validation evaluation.

    Fields:
        result_id: Unique identifier for this result
        entity_id: Entity that was evaluated
        validation_state: Final validation state (closed taxonomy)
        checks_performed: List of check identifiers performed
        failures: List of failure reasons (empty if valid)
        temporal_validity: Temporal validity context
        deterministic_hash: Hash for deterministic replay validation
        trace_id: Correlation to causal trace
        admissibility_checks: List of admissibility check results
        schema_validated: Whether schema contract was validated
        cross_system_validated: Whether cross-system contracts validated

    Invariants:
        - If validation_state is VALID, failures must be empty
        - If validation_state is VALID, admissibility_checks must all pass
        - deterministic_hash enables replay validation
    """
    result_id: str
    entity_id: str
    validation_state: ValidationState
    checks_performed: List[str]
    failures: List[str]
    temporal_validity: Optional[str]
    deterministic_hash: str
    trace_id: str
    admissibility_checks: List[AdmissibilityCheck] = field(default_factory=list)
    schema_validated: bool = False
    cross_system_validated: bool = False

    def __post_init__(self) -> None:
        """Validate invariants after initialization."""
        if not self.result_id:
            raise ValueError("result_id cannot be empty")
        if not self.entity_id:
            raise ValueError("entity_id cannot be empty")
        if not self.deterministic_hash:
            raise ValueError("deterministic_hash cannot be empty")
        if not self.trace_id:
            raise ValueError("trace_id cannot be empty")
        # VALID state requires no failures
        if self.validation_state == ValidationState.VALID and self.failures:
            raise ValueError("VALID state requires empty failures list")

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "result_id": self.result_id,
            "entity_id": self.entity_id,
            "validation_state": self.validation_state.value,
            "checks_performed": self.checks_performed,
            "failures": self.failures,
            "temporal_validity": self.temporal_validity,
            "deterministic_hash": self.deterministic_hash,
            "trace_id": self.trace_id,
            "admissibility_checks": [c.to_dict() for c in self.admissibility_checks],
            "schema_validated": self.schema_validated,
            "cross_system_validated": self.cross_system_validated,
        }


@dataclass(frozen=True)
class IntegrityViolation:
    """
    Violation raised when integrity check fails.

    Fields:
        violation_id: Unique identifier for this violation
        entity_id: Entity that triggered the violation
        violation_type: Type of violation
        validation_state: The failing validation state
        reason: Human-readable explanation
        detected_at: ISO8601 timestamp of detection
        detected_by: Actor or system that detected the violation
        record_id: Reference to the integrity record (if any)
    """
    violation_id: str
    entity_id: str
    violation_type: str
    validation_state: ValidationState
    reason: str
    detected_at: str
    detected_by: str
    record_id: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "violation_id": self.violation_id,
            "entity_id": self.entity_id,
            "violation_type": self.violation_type,
            "validation_state": self.validation_state.value,
            "reason": self.reason,
            "detected_at": self.detected_at,
            "detected_by": self.detected_by,
            "record_id": self.record_id,
        }
