"""
WQ-UNI-063 — When-Wrong Specification Engine: Service

Orchestrates failure detection, recovery action selection, and execution.

Design constraints:
  - Deterministic: Same failures produce same recovery actions
  - Explicit: All failure states are explicitly handled
  - Failure on missing: Missing data results in explicit failure record
  - Traceable: All failures and recoveries emit trace events for audit
  - Recovery orchestration: Automatic selection and execution of recovery actions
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

from .when_wrong_schema import (
    FailureRecord,
    FailureType,
    SeverityLevel,
    RecoveryAction,
    RecoveryStatus,
    RecoveryResult,
    FAILURE_TYPES,
    RECOVERY_ACTIONS,
    SEVERITY_LEVELS,
    RECOVERY_STATUSES,
)
from .failure_log_store import FailureLogStore, get_failure_log_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Recovery decision matrix
# ---------------------------------------------------------------------------

# Maps (failure_type, severity) -> default recovery action
_RECOVERY_DECISION_MATRIX: Dict[tuple[FailureType, SeverityLevel], RecoveryAction] = {
    # TOOL_EXECUTION_FAILURE: retry for low/medium, fallback for high, halt for critical
    (FailureType.TOOL_EXECUTION_FAILURE, SeverityLevel.LOW): RecoveryAction.RETRY,
    (FailureType.TOOL_EXECUTION_FAILURE, SeverityLevel.MEDIUM): RecoveryAction.RETRY,
    (FailureType.TOOL_EXECUTION_FAILURE, SeverityLevel.HIGH): RecoveryAction.FALLBACK,
    (FailureType.TOOL_EXECUTION_FAILURE, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # ROUTING_MISS: always escalate
    (FailureType.ROUTING_MISS, SeverityLevel.LOW): RecoveryAction.ESCALATE,
    (FailureType.ROUTING_MISS, SeverityLevel.MEDIUM): RecoveryAction.ESCALATE,
    (FailureType.ROUTING_MISS, SeverityLevel.HIGH): RecoveryAction.ESCALATE,
    (FailureType.ROUTING_MISS, SeverityLevel.CRITICAL): RecoveryAction.ESCALATE,

    # GATE_REJECTION: retry for low, fallback for medium/high, halt for critical
    (FailureType.GATE_REJECTION, SeverityLevel.LOW): RecoveryAction.RETRY,
    (FailureType.GATE_REJECTION, SeverityLevel.MEDIUM): RecoveryAction.FALLBACK,
    (FailureType.GATE_REJECTION, SeverityLevel.HIGH): RecoveryAction.FALLBACK,
    (FailureType.GATE_REJECTION, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # MISSING_OWNER: escalate
    (FailureType.MISSING_OWNER, SeverityLevel.LOW): RecoveryAction.ESCALATE,
    (FailureType.MISSING_OWNER, SeverityLevel.MEDIUM): RecoveryAction.ESCALATE,
    (FailureType.MISSING_OWNER, SeverityLevel.HIGH): RecoveryAction.ESCALATE,
    (FailureType.MISSING_OWNER, SeverityLevel.CRITICAL): RecoveryAction.ESCALATE,

    # INVALID_HANDOFF_PACKET: retry for low, rollback for high/critical
    (FailureType.INVALID_HANDOFF_PACKET, SeverityLevel.LOW): RecoveryAction.RETRY,
    (FailureType.INVALID_HANDOFF_PACKET, SeverityLevel.MEDIUM): RecoveryAction.ROLLBACK,
    (FailureType.INVALID_HANDOFF_PACKET, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.INVALID_HANDOFF_PACKET, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # VERIFIER_FAILURE: retry for low/medium, rollback for high, halt for critical
    (FailureType.VERIFIER_FAILURE, SeverityLevel.LOW): RecoveryAction.RETRY,
    (FailureType.VERIFIER_FAILURE, SeverityLevel.MEDIUM): RecoveryAction.RETRY,
    (FailureType.VERIFIER_FAILURE, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.VERIFIER_FAILURE, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # OUTCOME_BOUNDARY_FAILURE: compensate or rollback
    (FailureType.OUTCOME_BOUNDARY_FAILURE, SeverityLevel.LOW): RecoveryAction.COMPENSATE,
    (FailureType.OUTCOME_BOUNDARY_FAILURE, SeverityLevel.MEDIUM): RecoveryAction.COMPENSATE,
    (FailureType.OUTCOME_BOUNDARY_FAILURE, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.OUTCOME_BOUNDARY_FAILURE, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # DISPATCH_CHOKE: retry for low, fallback for medium/high, halt for critical
    (FailureType.DISPATCH_CHOKE, SeverityLevel.LOW): RecoveryAction.RETRY,
    (FailureType.DISPATCH_CHOKE, SeverityLevel.MEDIUM): RecoveryAction.FALLBACK,
    (FailureType.DISPATCH_CHOKE, SeverityLevel.HIGH): RecoveryAction.FALLBACK,
    (FailureType.DISPATCH_CHOKE, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # ATTESTATION_FAILURE: escalate
    (FailureType.ATTESTATION_FAILURE, SeverityLevel.LOW): RecoveryAction.ESCALATE,
    (FailureType.ATTESTATION_FAILURE, SeverityLevel.MEDIUM): RecoveryAction.ESCALATE,
    (FailureType.ATTESTATION_FAILURE, SeverityLevel.HIGH): RecoveryAction.ESCALATE,
    (FailureType.ATTESTATION_FAILURE, SeverityLevel.CRITICAL): RecoveryAction.ESCALATE,

    # SCHEMA_VIOLATION: rollback for high/critical, compensate for medium
    (FailureType.SCHEMA_VIOLATION, SeverityLevel.LOW): RecoveryAction.COMPENSATE,
    (FailureType.SCHEMA_VIOLATION, SeverityLevel.MEDIUM): RecoveryAction.COMPENSATE,
    (FailureType.SCHEMA_VIOLATION, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.SCHEMA_VIOLATION, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # DETERMINISM_VIOLATION: rollback or halt
    (FailureType.DETERMINISM_VIOLATION, SeverityLevel.LOW): RecoveryAction.ROLLBACK,
    (FailureType.DETERMINISM_VIOLATION, SeverityLevel.MEDIUM): RecoveryAction.ROLLBACK,
    (FailureType.DETERMINISM_VIOLATION, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.DETERMINISM_VIOLATION, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # IMPLICIT_STATE_DETECTED: compensate to make explicit
    (FailureType.IMPLICIT_STATE_DETECTED, SeverityLevel.LOW): RecoveryAction.COMPENSATE,
    (FailureType.IMPLICIT_STATE_DETECTED, SeverityLevel.MEDIUM): RecoveryAction.COMPENSATE,
    (FailureType.IMPLICIT_STATE_DETECTED, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.IMPLICIT_STATE_DETECTED, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # TEMPORAL_VALIDITY_MISSING: compensate by adding temporal context
    (FailureType.TEMPORAL_VALIDITY_MISSING, SeverityLevel.LOW): RecoveryAction.COMPENSATE,
    (FailureType.TEMPORAL_VALIDITY_MISSING, SeverityLevel.MEDIUM): RecoveryAction.COMPENSATE,
    (FailureType.TEMPORAL_VALIDITY_MISSING, SeverityLevel.HIGH): RecoveryAction.ROLLBACK,
    (FailureType.TEMPORAL_VALIDITY_MISSING, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # CROSS_SYSTEM_MISMATCH: compensate or escalate
    (FailureType.CROSS_SYSTEM_MISMATCH, SeverityLevel.LOW): RecoveryAction.COMPENSATE,
    (FailureType.CROSS_SYSTEM_MISMATCH, SeverityLevel.MEDIUM): RecoveryAction.COMPENSATE,
    (FailureType.CROSS_SYSTEM_MISMATCH, SeverityLevel.HIGH): RecoveryAction.ESCALATE,
    (FailureType.CROSS_SYSTEM_MISMATCH, SeverityLevel.CRITICAL): RecoveryAction.HALT,

    # ADMISSIBILITY_FAILED: halt or escalate
    (FailureType.ADMISSIBILITY_FAILED, SeverityLevel.LOW): RecoveryAction.ESCALATE,
    (FailureType.ADMISSIBILITY_FAILED, SeverityLevel.MEDIUM): RecoveryAction.ESCALATE,
    (FailureType.ADMISSIBILITY_FAILED, SeverityLevel.HIGH): RecoveryAction.HALT,
    (FailureType.ADMISSIBILITY_FAILED, SeverityLevel.CRITICAL): RecoveryAction.HALT,
}


# ---------------------------------------------------------------------------
# FailureHandler
# ---------------------------------------------------------------------------

class FailureHandler:
    """
    Failure Handler with traceability emission.

    Detects failures, classifies them, selects recovery actions, and executes recovery.
    All operations are deterministic and emit trace events.

    Usage:
        handler = FailureHandler(store, trace_emitter)
        result = handler.handle_failure(entity_id, error, context, detected_by, executed_by)
    """

    def __init__(
        self,
        store: Optional[FailureLogStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
    ) -> None:
        self._store = store or get_failure_log_store()
        self._trace_emitter = trace_emitter

    def detect_and_classify(
        self,
        entity_id: str,
        error: Exception,
        context: Dict[str, Any],
        detected_by: str,
        trace_id: Optional[str] = None,
    ) -> FailureRecord:
        """
        Detect and classify a failure.

        Args:
            entity_id: Identifier of the entity that failed
            error: The exception that was raised
            context: Execution context at time of failure
            detected_by: Actor or system that detected the failure
            trace_id: Optional trace ID for correlation

        Returns:
            FailureRecord with classified failure
        """
        # Determine failure type from error
        failure_type = self._classify_failure_type(error, context)

        # Determine severity
        severity = self._determine_severity(error, context)

        # Create failure record
        detected_at = datetime.now(timezone.utc).isoformat()
        failure_id = f"fail_{uuid.uuid4().hex[:16]}"

        # Build input snapshot for deterministic replay
        input_snapshot = {
            "entity_id": entity_id,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "context_keys": list(context.keys()),
        }

        # Extract stack trace if available
        stack_trace = None
        import traceback
        if hasattr(error, '__traceback__'):
            stack_trace = ''.join(traceback.format_exception(type(error), error, error.__traceback__))

        record = FailureRecord(
            failure_id=failure_id,
            entity_id=entity_id,
            failure_type=failure_type,
            severity=severity,
            detected_at=detected_at,
            detected_by=detected_by,
            input_snapshot=input_snapshot,
            stack_trace=stack_trace,
            recovery_action=None,  # Not yet selected
            recovery_status=RecoveryStatus.PENDING,
            temporal_context=context.get("temporal_context"),
            trace_id=trace_id or f"trace_{uuid.uuid4().hex[:16]}",
        )

        # Persist to store
        self._store.append(record)

        logger.warning(
            "Detected failure: %s on entity %s (type=%s, severity=%s)",
            failure_id, entity_id, failure_type.value, severity.value
        )

        return record

    def select_recovery_action(self, failure: FailureRecord) -> RecoveryAction:
        """
        Select appropriate recovery action for a failure.

        Uses the recovery decision matrix to determine the action.

        Args:
            failure: The FailureRecord to select recovery for

        Returns:
            RecoveryAction to execute
        """
        key = (failure.failure_type, failure.severity)
        recovery_action = _RECOVERY_DECISION_MATRIX.get(key)

        if recovery_action is None:
            # Default to escalate for unknown combinations
            logger.warning(
                "No recovery action defined for (%s, %s) — defaulting to ESCALATE",
                failure.failure_type.value, failure.severity.value
            )
            recovery_action = RecoveryAction.ESCALATE

        return recovery_action

    def execute_recovery(
        self,
        failure: FailureRecord,
        action: RecoveryAction,
        executed_by: str,
    ) -> RecoveryResult:
        """
        Execute a recovery action.

        Args:
            failure: The FailureRecord to recover
            action: The RecoveryAction to execute
            executed_by: Actor executing the recovery

        Returns:
            RecoveryResult with outcome details
        """
        executed_at = datetime.now(timezone.utc).isoformat()
        result_id = f"recovery_{uuid.uuid4().hex[:16]}"

        # Execute recovery based on action type
        success, outcome_details, next_action = self._execute_recovery_action(failure, action)

        # Create recovery result
        result = RecoveryResult(
            result_id=result_id,
            failure_id=failure.failure_id,
            recovery_action=action,
            success=success,
            executed_at=executed_at,
            executed_by=executed_by,
            outcome_details=outcome_details,
            next_action=next_action,
        )

        # Emit trace event
        self._emit_trace_event(failure, result)

        if success:
            logger.info("Recovery %s succeeded for failure %s", result_id, failure.failure_id)
        else:
            logger.warning("Recovery %s failed for failure %s: %s", result_id, failure.failure_id, outcome_details)

        return result

    def handle_failure(
        self,
        entity_id: str,
        error: Exception,
        context: Dict[str, Any],
        detected_by: str,
        executed_by: str,
        trace_id: Optional[str] = None,
    ) -> tuple[FailureRecord, RecoveryResult]:
        """
        Full failure handling workflow: detect → classify → select → execute.

        Args:
            entity_id: Identifier of the entity that failed
            error: The exception that was raised
            context: Execution context at time of failure
            detected_by: Actor or system that detected the failure
            executed_by: Actor executing the recovery
            trace_id: Optional trace ID for correlation

        Returns:
            Tuple of (FailureRecord, RecoveryResult)
        """
        # Step 1: Detect and classify
        failure = self.detect_and_classify(entity_id, error, context, detected_by, trace_id)

        # Step 2: Select recovery action
        recovery_action = self.select_recovery_action(failure)

        # Step 3: Execute recovery
        result = self.execute_recovery(failure, recovery_action, executed_by)

        return failure, result

    def _classify_failure_type(self, error: Exception, context: Dict[str, Any]) -> FailureType:
        """
        Classify failure type from error and context.

        Uses error type name and context hints to determine failure type.
        """
        error_type = type(error).__name__
        error_msg = str(error).lower()

        # Check context for explicit failure type hints
        if "failure_type" in context:
            ctx_type = context["failure_type"]
            if ctx_type in FAILURE_TYPES:
                return FailureType(ctx_type)

        # Map error types to failure types
        if "routing" in error_msg or "route" in error_msg:
            return FailureType.ROUTING_MISS

        if "gate" in error_msg or "admiss" in error_msg:
            return FailureType.GATE_REJECTION

        if "owner" in error_msg or "missing" in error_msg:
            return FailureType.MISSING_OWNER

        if "handoff" in error_msg or "packet" in error_msg:
            return FailureType.INVALID_HANDOFF_PACKET

        if "verif" in error_msg or "validation" in error_msg:
            return FailureType.VERIFIER_FAILURE

        if "tool" in error_msg or "execution" in error_msg:
            return FailureType.TOOL_EXECUTION_FAILURE

        if "outcome" in error_msg or "boundary" in error_msg:
            return FailureType.OUTCOME_BOUNDARY_FAILURE

        if "dispatch" in error_msg or "choke" in error_msg:
            return FailureType.DISPATCH_CHOKE

        if "attest" in error_msg:
            return FailureType.ATTESTATION_FAILURE

        if "schema" in error_msg:
            return FailureType.SCHEMA_VIOLATION

        if "determin" in error_msg:
            return FailureType.DETERMINISM_VIOLATION

        if "implicit" in error_msg:
            return FailureType.IMPLICIT_STATE_DETECTED

        if "temporal" in error_msg:
            return FailureType.TEMPORAL_VALIDITY_MISSING

        if "cross" in error_msg or "mismatch" in error_msg:
            return FailureType.CROSS_SYSTEM_MISMATCH

        # Default to tool execution failure for unknown errors
        return FailureType.TOOL_EXECUTION_FAILURE

    def _determine_severity(self, error: Exception, context: Dict[str, Any]) -> SeverityLevel:
        """
        Determine severity level from error and context.

        Uses context hints and error type to determine severity.
        """
        # Check context for explicit severity
        if "severity" in context:
            ctx_severity = context["severity"]
            if ctx_severity in SEVERITY_LEVELS:
                return SeverityLevel(ctx_severity)

        # Check for critical indicators
        error_msg = str(error).lower()
        if any(kw in error_msg for kw in ["critical", "fatal", "crash", "corrupt"]):
            return SeverityLevel.CRITICAL

        # Check for high severity indicators
        if any(kw in error_msg for kw in ["high", "severe", "major", "serious"]):
            return SeverityLevel.HIGH

        # Default to medium for unknown
        return SeverityLevel.MEDIUM

    def _execute_recovery_action(
        self,
        failure: FailureRecord,
        action: RecoveryAction,
    ) -> tuple[bool, Dict[str, Any], Optional[RecoveryAction]]:
        """
        Execute a recovery action.

        Returns:
            Tuple of (success, outcome_details, next_action)
        """
        # This is a placeholder implementation
        # Real implementation would execute the actual recovery logic

        outcome_details = {
            "action": action.value,
            "failure_type": failure.failure_type.value,
            "entity_id": failure.entity_id,
        }

        if action == RecoveryAction.RETRY:
            # Simulate retry logic
            outcome_details["retry_count"] = 1
            outcome_details["message"] = "Retry attempted"
            return True, outcome_details, None

        elif action == RecoveryAction.ESCALATE:
            # Escalate to human/higher-level handler
            outcome_details["escalation_target"] = "human_operator"
            outcome_details["message"] = "Escalated for human review"
            return True, outcome_details, None

        elif action == RecoveryAction.FALLBACK:
            # Use alternative path
            outcome_details["fallback_path"] = "degraded_mode"
            outcome_details["message"] = "Fallback to degraded mode"
            return True, outcome_details, None

        elif action == RecoveryAction.HALT:
            # Stop execution
            outcome_details["message"] = "Execution halted due to critical failure"
            return False, outcome_details, None

        elif action == RecoveryAction.ROLLBACK:
            # Revert to previous state
            outcome_details["rollback_point"] = "last_known_good"
            outcome_details["message"] = "Rolled back to last known good state"
            return True, outcome_details, None

        elif action == RecoveryAction.COMPENSATE:
            # Execute compensating action
            outcome_details["compensation"] = "applied"
            outcome_details["message"] = "Compensating action applied"
            return True, outcome_details, None

        # Unknown action
        return False, {"error": f"Unknown recovery action: {action}"}, None

    def _emit_trace_event(
        self,
        failure: FailureRecord,
        result: RecoveryResult,
    ) -> None:
        """Emit trace events for failure and recovery."""
        if self._trace_emitter is None:
            return

        try:
            # Emit failure recorded event
            self._trace_emitter.emit(
                event_type="failure_recorded",
                actor="failure_handler",
                input_state={
                    "entity_id": failure.entity_id,
                    "failure_type": failure.failure_type.value,
                    "severity": failure.severity.value,
                },
                output_state={
                    "failure_id": failure.failure_id,
                    "recovery_status": failure.recovery_status.value,
                },
                verdict="pass" if result.success else "fail",
                cause=failure.failure_type.value,
            )

            # Emit recovery executed event
            self._trace_emitter.emit(
                event_type="recovery_executed",
                actor="failure_handler",
                input_state={
                    "failure_id": failure.failure_id,
                    "recovery_action": failure.recovery_action.value if failure.recovery_action else None,
                },
                output_state={
                    "result_id": result.result_id,
                    "success": result.success,
                    "next_action": result.next_action.value if result.next_action else None,
                },
                verdict="pass" if result.success else "fail",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)

    def _compute_hash(self, failure: FailureRecord) -> str:
        """Compute deterministic hash for replay validation."""
        hash_input = json.dumps({
            "entity_id": failure.entity_id,
            "failure_type": failure.failure_type.value,
            "severity": failure.severity.value,
            "detected_by": failure.detected_by,
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------

def get_failure_handler(trace_emitter: Optional[TraceEmitter] = None) -> FailureHandler:
    """Get a FailureHandler instance with optional trace emitter."""
    return FailureHandler(trace_emitter=trace_emitter)
