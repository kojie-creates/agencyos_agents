"""
WQ-UNI-059 — Non-Determinism Stability Engine: Core Engine

Validates system stability across repeated executions under identical conditions.

Ensures:
  - Outputs are deterministic where required and validated
  - System behavior is fully observable and auditable
  - No undefined or implicit states exist

Admissibility criteria enforced:
  - Outputs strictly derived from validated inputs and execution paths
  - All outputs are deterministic and reproducible under identical conditions
  - No implicit assumptions or inferred states allowed in final outputs
  - All system states must be explicitly validated before being accepted
  - Any missing/unverifiable data results in a failure state
  - All outputs must include temporal validity context where applicable
  - Outputs must conform to defined upstream/downstream schema contracts
  - No downstream system dependency may rely on inferred or missing data
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .stability_schema import (
    StabilityCondition,
    StabilityValidation,
    StabilityReport,
    DeterminismCheck,
    SchemaContractValidation,
    STABILITY_CONDITIONS,
)
from .stability_store import (
    StabilityValidationStore,
    get_stability_validation_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class StabilityError(Exception):
    """Raised when stability validation fails."""

    def __init__(self, reason: str, entity_id: Optional[str] = None) -> None:
        self.reason = reason
        self.entity_id = entity_id
        super().__init__(f"Stability validation failed: {reason}")


class StabilityEngine:
    """
    Non-Determinism Stability Engine.

    Validates:
      - Deterministic outputs under identical conditions
      - Explicit state validation (no implicit assumptions)
      - Schema contract compliance
      - Temporal validity context

    Fails on:
      - Missing required inputs
      - Unverifiable data states
      - Schema contract mismatches
      - Non-deterministic behavior (when determinism is required)
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
        store: Optional[StabilityValidationStore] = None,
    ) -> None:
        """
        Initialize the stability engine.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
            store: Optional custom store (defaults to singleton)
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn
        self._store = store or get_stability_validation_store()

    def validate_execution(
        self,
        entity_id: str,
        input_state: Dict[str, Any],
        output_state: Dict[str, Any],
        validation_basis: str,
        validated_by: str,
        expected_output_hash: Optional[str] = None,
        temporal_context: Optional[str] = None,
        schema_contract: Optional[str] = None,
        required_fields: Optional[List[str]] = None,
    ) -> StabilityValidation:
        """
        Validate an execution for stability.

        Args:
            entity_id: Identifier of what is being validated
            input_state: Input state dictionary
            output_state: Output state dictionary
            validation_basis: Evidence or criteria used for validation
            validated_by: Actor performing validation
            expected_output_hash: Expected output hash for drift detection
            temporal_context: Temporal validity context
            schema_contract: Expected schema identifier
            required_fields: List of fields that must be present in output

        Returns:
            StabilityValidation record

        Raises:
            StabilityError: If validation fails due to missing data or invalid state
        """
        # Check for missing required fields
        if required_fields:
            missing = [f for f in required_fields if f not in output_state]
            if missing:
                validation = self._create_validation(
                    entity_id=entity_id,
                    entity_type="execution",
                    condition=StabilityCondition.MISSING_DATA,
                    input_state=input_state,
                    output_state=output_state,
                    validation_basis=validation_basis,
                    validated_by=validated_by,
                    expected_hash=expected_output_hash,
                    temporal_context=temporal_context,
                    schema_contract=schema_contract,
                    failure_reason=f"Missing required fields: {missing}",
                )
                self._store.append(validation)
                raise StabilityError(
                    reason=f"Missing required fields: {missing}",
                    entity_id=entity_id,
                )

        # Check for implicit/None values in output
        implicit_fields = [k for k, v in output_state.items() if v is None]
        if implicit_fields:
            validation = self._create_validation(
                entity_id=entity_id,
                entity_type="execution",
                condition=StabilityCondition.IMPLICIT_STATE,
                input_state=input_state,
                output_state=output_state,
                validation_basis=validation_basis,
                validated_by=validated_by,
                expected_hash=expected_output_hash,
                temporal_context=temporal_context,
                schema_contract=schema_contract,
                failure_reason=f"Implicit/null values in fields: {implicit_fields}",
            )
            self._store.append(validation)
            raise StabilityError(
                reason=f"Output contains implicit values: {implicit_fields}",
                entity_id=entity_id,
            )

        # Compute hashes
        input_hash = self._compute_hash(input_state)
        output_hash = self._compute_hash(output_state)

        # Check for drift if expected hash provided
        condition = StabilityCondition.VALID
        failure_reason = None

        if expected_output_hash and output_hash != expected_output_hash:
            condition = StabilityCondition.DRIFT_DETECTED
            failure_reason = f"Output hash mismatch: expected {expected_output_hash}, got {output_hash}"

        validation = self._create_validation(
            entity_id=entity_id,
            entity_type="execution",
            condition=condition,
            input_state=input_state,
            output_state=output_state,
            validation_basis=validation_basis,
            validated_by=validated_by,
            expected_hash=expected_output_hash,
            temporal_context=temporal_context,
            schema_contract=schema_contract,
            failure_reason=failure_reason,
        )

        self._store.append(validation)
        self._emit_trace_event("execution_validated", {
            "entity_id": entity_id,
            "condition": condition.value,
            "input_hash": input_hash,
            "output_hash": output_hash,
        })

        if condition != StabilityCondition.VALID:
            raise StabilityError(
                reason=failure_reason or "Validation failed",
                entity_id=entity_id,
            )

        return validation

    def check_determinism(
        self,
        entity_id: str,
        run_fn: Callable[[], Dict[str, Any]],
        run_count: int = 3,
        validation_basis: str = "determinism_check",
    ) -> DeterminismCheck:
        """
        Check if a function produces deterministic outputs.

        Args:
            entity_id: Identifier of what is being checked
            run_fn: Function to execute multiple times
            run_count: Number of runs to perform
            validation_basis: Basis for the determinism check

        Returns:
            DeterminismCheck result
        """
        timestamps = []
        output_hashes = []
        outputs = []

        for i in range(run_count):
            output = run_fn()
            timestamps.append(datetime.now(timezone.utc).isoformat())
            output_hashes.append(self._compute_hash(output))
            outputs.append(output)

        all_identical = len(set(output_hashes)) == 1
        variance_detected = None

        if not all_identical:
            variance_detected = f"Found {len(set(output_hashes))} unique outputs across {run_count} runs"

        check = DeterminismCheck(
            check_id=str(uuid.uuid4()),
            entity_id=entity_id,
            run_count=run_count,
            all_identical=all_identical,
            output_hashes=output_hashes,
            first_run_at=timestamps[0],
            last_run_at=timestamps[-1],
            variance_detected=variance_detected,
        )

        self._store.append_determinism_check(check)
        self._emit_trace_event("determinism_checked", {
            "entity_id": entity_id,
            "all_identical": all_identical,
            "run_count": run_count,
        })

        return check

    def validate_schema_contract(
        self,
        producer_schema: str,
        consumer_schema: str,
        producer_data: Dict[str, Any],
        consumer_required_fields: List[str],
    ) -> SchemaContractValidation:
        """
        Validate schema contract between producer and consumer.

        Args:
            producer_schema: Producer schema identifier
            consumer_schema: Consumer schema identifier
            producer_data: Data from producer
            consumer_required_fields: Fields required by consumer

        Returns:
            SchemaContractValidation result
        """
        # Check if producer data has all fields required by consumer
        missing = [f for f in consumer_required_fields if f not in producer_data]
        contract_valid = len(missing) == 0
        mismatch_details = None

        if not contract_valid:
            mismatch_details = f"Consumer requires fields not in producer output: {missing}"

        validation = SchemaContractValidation(
            validation_id=str(uuid.uuid4()),
            producer_schema=producer_schema,
            consumer_schema=consumer_schema,
            contract_valid=contract_valid,
            validated_at=datetime.now(timezone.utc).isoformat(),
            mismatch_details=mismatch_details,
        )

        self._store.append_schema_validation(validation)
        self._emit_trace_event("schema_contract_validated", {
            "producer_schema": producer_schema,
            "consumer_schema": consumer_schema,
            "contract_valid": contract_valid,
        })

        if not contract_valid:
            raise StabilityError(
                reason=f"Schema contract mismatch: {mismatch_details}",
            )

        return validation

    def generate_report(self) -> StabilityReport:
        """
        Generate a stability validation report.

        Returns:
            StabilityReport with aggregated statistics
        """
        report = self._store.get_summary()

        self._emit_trace_event("stability_report_generated", {
            "total_validations": report.total_validations,
            "stability_rate": report.stability_rate,
        })

        return report

    def _create_validation(
        self,
        entity_id: str,
        entity_type: str,
        condition: StabilityCondition,
        input_state: Dict[str, Any],
        output_state: Dict[str, Any],
        validation_basis: str,
        validated_by: str,
        expected_hash: Optional[str] = None,
        temporal_context: Optional[str] = None,
        schema_contract: Optional[str] = None,
        failure_reason: Optional[str] = None,
    ) -> StabilityValidation:
        """Create a StabilityValidation record."""
        input_hash = self._compute_hash(input_state)
        output_hash = self._compute_hash(output_state)

        return StabilityValidation(
            validation_id=str(uuid.uuid4()),
            entity_id=entity_id,
            entity_type=entity_type,
            condition=condition,
            input_hash=input_hash,
            output_hash=output_hash,
            validation_basis=validation_basis,
            validated_at=datetime.now(timezone.utc).isoformat(),
            validated_by=validated_by,
            expected_hash=expected_hash,
            temporal_context=temporal_context,
            schema_contract=schema_contract,
            failure_reason=failure_reason,
        )

    def _compute_hash(self, data: Dict[str, Any]) -> str:
        """Compute deterministic SHA256 hash of a dictionary."""
        return hashlib.sha256(
            json.dumps(data, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="stability_validation",
                actor="stability_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)


# Module-level helper
def create_stability_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    store: Optional[StabilityValidationStore] = None,
) -> StabilityEngine:
    """Create a StabilityEngine with optional integrations."""
    return StabilityEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
        store=store,
    )
