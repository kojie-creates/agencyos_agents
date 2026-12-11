"""
WQ-UNI-049 — Governance Effectiveness Validation Engine: Service

Empirical validation of governance controls against real execution data.

Design constraints:
  - No policy-only validation: Must have runtime execution data
  - Empirical validation: All controls validated against execution traces
  - Deterministic replay: Same inputs always produce same outputs
  - Failure on missing: Missing validation results in failure state
  - Traceability: All outputs link to causal trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .effectiveness_validation_schema import (
    EffectivenessState,
    ControlExecutionRecord,
    EffectivenessValidation,
    EffectivenessValidationReport,
    ControlOutcomeMapping,
    EFFECTIVENESS_STATES,
)
from .effectiveness_validation_store import (
    ControlExecutionStore,
    EffectivenessValidationStore,
    ControlOutcomeMappingStore,
    get_control_execution_store,
    get_effectiveness_validation_store,
    get_control_outcome_mapping_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class EffectivenessValidationError(Exception):
    """Raised when effectiveness validation fails."""

    def __init__(self, reason: str, control_id: Optional[str] = None) -> None:
        self.reason = reason
        self.control_id = control_id
        super().__init__(f"Effectiveness validation failed: {reason}")


class GovernanceEffectivenessEngine:
    """
    Empirical governance effectiveness validation engine.

    Ensures:
      - All controls are validated against real execution data
      - Ineffective controls are identified
      - Governance outcomes are measurable
      - All outputs are deterministic and reproducible
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
        execution_store: Optional[ControlExecutionStore] = None,
        validation_store: Optional[EffectivenessValidationStore] = None,
        mapping_store: Optional[ControlOutcomeMappingStore] = None,
    ) -> None:
        """
        Initialize the engine.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
            execution_store: Optional store override (defaults to module singleton)
            validation_store: Optional store override (defaults to module singleton)
            mapping_store: Optional store override (defaults to module singleton)
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn
        self._execution_store = execution_store if execution_store is not None else get_control_execution_store()
        self._validation_store = validation_store if validation_store is not None else get_effectiveness_validation_store()
        self._mapping_store = mapping_store if mapping_store is not None else get_control_outcome_mapping_store()

    def record_execution(
        self,
        control_id: str,
        execution_id: str,
        input_state: Dict[str, Any],
        output_state: Dict[str, Any],
        enforcement_action: str,
        execution_outcome: str,
        trace_id: str,
    ) -> ControlExecutionRecord:
        """
        Record a control's execution in runtime.

        Args:
            control_id: Identifier of the governance control
            execution_id: Identifier of the execution context
            input_state: Input state that triggered control evaluation
            output_state: Output state after control enforcement
            enforcement_action: Action taken (block, allow, modify, alert)
            execution_outcome: Outcome (success, failure, skipped)
            trace_id: Correlation to causal trace

        Returns:
            Created ControlExecutionRecord

        Raises:
            EffectivenessValidationError: If execution outcome is invalid
        """
        valid_outcomes = {"success", "failure", "skipped"}
        if execution_outcome not in valid_outcomes:
            raise EffectivenessValidationError(
                reason=f"Invalid execution outcome: {execution_outcome}",
                control_id=control_id,
            )

        record = ControlExecutionRecord(
            record_id=str(uuid.uuid4()),
            control_id=control_id,
            execution_id=execution_id,
            executed_at=datetime.now(timezone.utc).isoformat(),
            input_state=input_state,
            output_state=output_state,
            enforcement_action=enforcement_action,
            execution_outcome=execution_outcome,
            trace_id=trace_id,
        )

        self._execution_store.append(record)
        self._emit_trace_event("control_execution_recorded", {
            "control_id": control_id,
            "outcome": execution_outcome,
        })

        logger.info("Control %s execution recorded: %s", control_id, execution_outcome)
        return record

    def validate_control_effectiveness(
        self,
        control_id: str,
        validation_method: str = "execution_trace",
    ) -> EffectivenessValidation:
        """
        Validate a control's effectiveness based on execution data.

        Args:
            control_id: Identifier of the control to validate
            validation_method: Method used (execution_trace, outcome_analysis)

        Returns:
            EffectivenessValidation result

        Raises:
            EffectivenessValidationError: If no execution data exists
        """
        # Get all execution records for this control
        records = self._execution_store.get_by_control(control_id)

        if not records:
            validation = EffectivenessValidation(
                validation_id=str(uuid.uuid4()),
                control_id=control_id,
                effectiveness_state=EffectivenessState.VALIDATION_MISSING,
                validation_method=validation_method,
                execution_count=0,
                success_count=0,
                failure_count=0,
                validated_at=datetime.now(timezone.utc).isoformat(),
                validated_by="governance_effectiveness_engine",
                deterministic_hash=self._compute_deterministic_hash(control_id, [], 0, 0),
                evidence_refs=[],
            )
            self._validation_store.append(validation)
            raise EffectivenessValidationError(
                reason=f"No execution data for control {control_id}",
                control_id=control_id,
            )

        # Count outcomes
        success_count = sum(1 for r in records if r.execution_outcome == "success")
        failure_count = sum(1 for r in records if r.execution_outcome == "failure")
        skipped_count = sum(1 for r in records if r.execution_outcome == "skipped")
        total = len(records)

        # Determine effectiveness state
        if failure_count == 0 and success_count == total:
            effectiveness_state = EffectivenessState.EFFECTIVE
        elif success_count == 0 and failure_count == total:
            effectiveness_state = EffectivenessState.ENFORCEMENT_FAILED
        elif success_count > 0 and failure_count > 0:
            effectiveness_state = EffectivenessState.PARTIALLY_EFFECTIVE
        elif skipped_count == total:
            effectiveness_state = EffectivenessState.NOT_ENFORCED
        else:
            # Check for unexpected outcomes
            unexpected = [r for r in records if r.enforcement_action == "unexpected"]
            if unexpected:
                effectiveness_state = EffectivenessState.UNEXPECTED_OUTCOME
            else:
                effectiveness_state = EffectivenessState.PARTIALLY_EFFECTIVE

        # Get evidence refs
        evidence_refs = [r.record_id for r in records]

        # Compute deterministic hash
        deterministic_hash = self._compute_deterministic_hash(
            control_id,
            [r.execution_outcome for r in records],
            success_count,
            failure_count,
        )

        validation = EffectivenessValidation(
            validation_id=str(uuid.uuid4()),
            control_id=control_id,
            effectiveness_state=effectiveness_state,
            validation_method=validation_method,
            execution_count=total,
            success_count=success_count,
            failure_count=failure_count,
            validated_at=datetime.now(timezone.utc).isoformat(),
            validated_by="governance_effectiveness_engine",
            deterministic_hash=deterministic_hash,
            evidence_refs=evidence_refs,
        )

        self._validation_store.append(validation)
        self._emit_trace_event("control_validated", {
            "control_id": control_id,
            "effectiveness_state": effectiveness_state.value,
        })

        return validation

    def validate_all_controls(
        self,
        control_ids: Optional[List[str]] = None,
    ) -> EffectivenessValidationReport:
        """
        Validate effectiveness of multiple controls.

        Args:
            control_ids: Optional list of control IDs to validate.
                        If None, validates all controls with execution data.

        Returns:
            EffectivenessValidationReport with aggregated results
        """
        if control_ids is None:
            # Get all unique control IDs from execution store
            control_ids = list(self._execution_store.get_all())
            control_ids = list(set(r.control_id for r in control_ids))

        validations = []
        counts = {state: 0 for state in EFFECTIVENESS_STATES}

        for control_id in control_ids:
            try:
                validation = self.validate_control_effectiveness(control_id)
                validations.append(validation)
                counts[validation.effectiveness_state] += 1
            except EffectivenessValidationError:
                counts[EffectivenessState.VALIDATION_MISSING] += 1

        # Calculate overall effectiveness score
        total = len(validations) + counts[EffectivenessState.VALIDATION_MISSING]
        effective_weight = counts[EffectivenessState.EFFECTIVE]
        partial_weight = counts[EffectivenessState.PARTIALLY_EFFECTIVE] * 0.5
        overall_score = (effective_weight + partial_weight) / total if total > 0 else 0.0

        report = EffectivenessValidationReport(
            report_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc).isoformat(),
            total_controls=len(control_ids),
            effective_count=counts[EffectivenessState.EFFECTIVE],
            not_enforced_count=counts[EffectivenessState.NOT_ENFORCED],
            partially_effective_count=counts[EffectivenessState.PARTIALLY_EFFECTIVE],
            validation_missing_count=counts[EffectivenessState.VALIDATION_MISSING],
            enforcement_failed_count=counts[EffectivenessState.ENFORCEMENT_FAILED],
            unexpected_outcome_count=counts[EffectivenessState.UNEXPECTED_OUTCOME],
            control_validations=validations,
            overall_effectiveness_score=overall_score,
        )

        self._emit_trace_event("all_controls_validated", {
            "total_controls": len(control_ids),
            "effective_count": counts[EffectivenessState.EFFECTIVE],
            "overall_score": overall_score,
        })

        return report

    def map_control_to_outcome(
        self,
        control_id: str,
        outcome_id: str,
        contribution_weight: float,
        mapped_by: str,
    ) -> ControlOutcomeMapping:
        """
        Map a control to its governance outcome.

        Args:
            control_id: Identifier of the control
            outcome_id: Identifier of the governance outcome
            contribution_weight: Weight of contribution (0.0 to 1.0)
            mapped_by: Actor creating the mapping

        Returns:
            Created ControlOutcomeMapping

        Raises:
            EffectivenessValidationError: If contribution weight is invalid
        """
        if not 0.0 <= contribution_weight <= 1.0:
            raise EffectivenessValidationError(
                reason=f"Invalid contribution weight: {contribution_weight}",
                control_id=control_id,
            )

        # Count evidence from execution records
        records = self._execution_store.get_by_control(control_id)
        evidence_count = len(records)

        mapping = ControlOutcomeMapping(
            mapping_id=str(uuid.uuid4()),
            control_id=control_id,
            outcome_id=outcome_id,
            contribution_weight=contribution_weight,
            evidence_count=evidence_count,
            mapped_at=datetime.now(timezone.utc).isoformat(),
            mapped_by=mapped_by,
        )

        self._mapping_store.append(mapping)
        self._emit_trace_event("control_mapped_to_outcome", {
            "control_id": control_id,
            "outcome_id": outcome_id,
        })

        return mapping

    def get_control_outcomes(self, control_id: str) -> List[ControlOutcomeMapping]:
        """
        Get all outcome mappings for a control.

        Args:
            control_id: Identifier of the control

        Returns:
            List of ControlOutcomeMapping
        """
        return self._mapping_store.get_by_control(control_id)

    def get_outcome_controls(self, outcome_id: str) -> List[ControlOutcomeMapping]:
        """
        Get all controls mapped to an outcome.

        Args:
            outcome_id: Identifier of the outcome

        Returns:
            List of ControlOutcomeMapping
        """
        return self._mapping_store.get_by_outcome(outcome_id)

    def replay_validation(
        self,
        control_id: str,
        deterministic_hash: str,
    ) -> Optional[EffectivenessValidation]:
        """
        Replay a previous validation by its deterministic hash.

        Args:
            control_id: Control identifier
            deterministic_hash: Hash from previous validation

        Returns:
            Previous EffectivenessValidation if found, None otherwise
        """
        validation = self._validation_store.get_by_hash(deterministic_hash)
        if validation and validation.control_id == control_id:
            self._emit_trace_event("validation_replayed", {
                "control_id": control_id,
                "hash": deterministic_hash,
            })
            return validation
        return None

    def get_execution_summary(self, control_id: str) -> Dict[str, Any]:
        """
        Get execution summary for a control.

        Args:
            control_id: Identifier of the control

        Returns:
            Dictionary with execution statistics
        """
        records = self._execution_store.get_by_control(control_id)
        if not records:
            return {
                "control_id": control_id,
                "total_executions": 0,
                "success_count": 0,
                "failure_count": 0,
                "skipped_count": 0,
                "success_rate": 0.0,
            }

        success_count = sum(1 for r in records if r.execution_outcome == "success")
        failure_count = sum(1 for r in records if r.execution_outcome == "failure")
        skipped_count = sum(1 for r in records if r.execution_outcome == "skipped")

        return {
            "control_id": control_id,
            "total_executions": len(records),
            "success_count": success_count,
            "failure_count": failure_count,
            "skipped_count": skipped_count,
            "success_rate": success_count / len(records) if records else 0.0,
        }

    def _compute_deterministic_hash(
        self,
        control_id: str,
        outcomes: List[str],
        success_count: int,
        failure_count: int,
    ) -> str:
        """Compute deterministic hash for replay validation."""
        payload = {
            "control_id": control_id,
            "outcomes": sorted(outcomes),
            "success_count": success_count,
            "failure_count": failure_count,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="effectiveness_validation_event",
                actor="governance_effectiveness_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def create_governance_effectiveness_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> GovernanceEffectivenessEngine:
    """Create a GovernanceEffectivenessEngine with optional integrations."""
    return GovernanceEffectivenessEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
    )
