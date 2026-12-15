"""
WQ-UNI-059 — Non-Determinism Stability Engine: Schema

Defines the schema for stability validation records.

Stability validation ensures:
  - Outputs are deterministic where required and validated
  - System behavior is fully observable and auditable
  - No undefined or implicit states exist

Stability conditions:
  - VALID: Output is deterministic and fully validated
  - DRIFT_DETECTED: Output differs from expected baseline
  - NON_DETERMINISTIC: Multiple runs produce different outputs
  - IMPLICIT_STATE: Output relies on implicit/inferred data
  - MISSING_DATA: Required input data is missing
  - INVALID_STATE: State validation failed
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class StabilityCondition(str, Enum):
    """
    Closed taxonomy of stability conditions.

    VALID: Output is deterministic and fully validated
    DRIFT_DETECTED: Output differs from expected baseline
    NON_DETERMINISTIC: Multiple runs produce different outputs
    IMPLICIT_STATE: Output relies on implicit/inferred data
    MISSING_DATA: Required input data is missing
    INVALID_STATE: State validation failed explicit checks
    """
    VALID = "valid"
    DRIFT_DETECTED = "drift_detected"
    NON_DETERMINISTIC = "non_deterministic"
    IMPLICIT_STATE = "implicit_state"
    MISSING_DATA = "missing_data"
    INVALID_STATE = "invalid_state"


STABILITY_CONDITIONS = frozenset({
    StabilityCondition.VALID,
    StabilityCondition.DRIFT_DETECTED,
    StabilityCondition.NON_DETERMINISTIC,
    StabilityCondition.IMPLICIT_STATE,
    StabilityCondition.MISSING_DATA,
    StabilityCondition.INVALID_STATE,
})


@dataclass(frozen=True)
class StabilityValidation:
    """
    Immutable record of a stability validation.

    Every validation MUST have:
      - validation_id: Unique identifier
      - entity_id: What is being validated (trace, output, state)
      - entity_type: Type of entity (execution, output, state, schema)
      - condition: Stability condition from closed taxonomy
      - input_hash: SHA256 of inputs for determinism verification
      - output_hash: SHA256 of outputs for reproducibility verification
      - validation_basis: Evidence or criteria used for validation
      - validated_at: ISO8601 timestamp
      - validated_by: Actor performing validation

    Optional fields:
      - expected_hash: Expected output hash (for drift detection)
      - run_count: Number of identical runs performed
      - temporal_context: Temporal validity window if applicable
      - schema_contract: Expected schema identifier
      - failure_reason: Detailed reason if validation failed
    """
    validation_id: str
    entity_id: str
    entity_type: str
    condition: StabilityCondition
    input_hash: str
    output_hash: str
    validation_basis: str
    validated_at: str
    validated_by: str
    expected_hash: Optional[str] = None
    run_count: int = 1
    temporal_context: Optional[str] = None
    schema_contract: Optional[str] = None
    failure_reason: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "condition": self.condition.value,
            "input_hash": self.input_hash,
            "output_hash": self.output_hash,
            "validation_basis": self.validation_basis,
            "validated_at": self.validated_at,
            "validated_by": self.validated_by,
            "expected_hash": self.expected_hash,
            "run_count": self.run_count,
            "temporal_context": self.temporal_context,
            "schema_contract": self.schema_contract,
            "failure_reason": self.failure_reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StabilityValidation":
        """Create StabilityValidation from dict."""
        return cls(
            validation_id=data["validation_id"],
            entity_id=data["entity_id"],
            entity_type=data["entity_type"],
            condition=StabilityCondition(data["condition"]),
            input_hash=data["input_hash"],
            output_hash=data["output_hash"],
            validation_basis=data["validation_basis"],
            validated_at=data["validated_at"],
            validated_by=data["validated_by"],
            expected_hash=data.get("expected_hash"),
            run_count=data.get("run_count", 1),
            temporal_context=data.get("temporal_context"),
            schema_contract=data.get("schema_contract"),
            failure_reason=data.get("failure_reason"),
        )


@dataclass(frozen=True)
class StabilityReport:
    """
    Aggregated stability validation report.

    Fields:
        report_id: Unique identifier
        generated_at: ISO8601 timestamp
        total_validations: Total number of validations
        valid_count: Count with VALID condition
        drift_detected_count: Count with DRIFT_DETECTED
        non_deterministic_count: Count with NON_DETERMINISTIC
        implicit_state_count: Count with IMPLICIT_STATE
        missing_data_count: Count with MISSING_DATA
        invalid_state_count: Count with INVALID_STATE
        validations: List of individual validation records
        stability_rate: Ratio of valid validations (0.0 to 1.0)
    """
    report_id: str
    generated_at: str
    total_validations: int
    valid_count: int
    drift_detected_count: int
    non_deterministic_count: int
    implicit_state_count: int
    missing_data_count: int
    invalid_state_count: int
    validations: List[StabilityValidation]
    stability_rate: float

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_validations": self.total_validations,
            "valid_count": self.valid_count,
            "drift_detected_count": self.drift_detected_count,
            "non_deterministic_count": self.non_deterministic_count,
            "implicit_state_count": self.implicit_state_count,
            "missing_data_count": self.missing_data_count,
            "invalid_state_count": self.invalid_state_count,
            "validations": [v.to_dict() for v in self.validations],
            "stability_rate": self.stability_rate,
        }


@dataclass(frozen=True)
class DeterminismCheck:
    """
    Result of a determinism check (multiple identical runs).

    Fields:
        check_id: Unique identifier
        entity_id: What was checked
        run_count: Number of runs performed
        all_identical: True if all runs produced identical outputs
        output_hashes: List of output hashes from each run
        first_run_at: ISO8601 timestamp of first run
        last_run_at: ISO8601 timestamp of last run
        variance_detected: Details of any variance (if not identical)
    """
    check_id: str
    entity_id: str
    run_count: int
    all_identical: bool
    output_hashes: List[str]
    first_run_at: str
    last_run_at: str
    variance_detected: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "check_id": self.check_id,
            "entity_id": self.entity_id,
            "run_count": self.run_count,
            "all_identical": self.all_identical,
            "output_hashes": self.output_hashes,
            "first_run_at": self.first_run_at,
            "last_run_at": self.last_run_at,
            "variance_detected": self.variance_detected,
        }


@dataclass(frozen=True)
class SchemaContractValidation:
    """
    Validation of schema contract between producer/consumer.

    Fields:
        validation_id: Unique identifier
        producer_schema: Producer schema identifier
        consumer_schema: Consumer schema identifier
        contract_valid: True if schemas are compatible
        validated_at: ISO8601 timestamp
        mismatch_details: Details of any schema mismatch
    """
    validation_id: str
    producer_schema: str
    consumer_schema: str
    contract_valid: bool
    validated_at: str
    mismatch_details: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "producer_schema": self.producer_schema,
            "consumer_schema": self.consumer_schema,
            "contract_valid": self.contract_valid,
            "validated_at": self.validated_at,
            "mismatch_details": self.mismatch_details,
        }
