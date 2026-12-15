"""
WQ-UNI-063 — When-Wrong Specification Engine: Schema

Defines the schema for failure detection, recovery orchestration, and accountability.

Design constraints:
  - Closed taxonomy: Failure types and recovery actions cannot be extended without WQ item
  - Explicit validation: All failure states are explicitly detected and recorded
  - Deterministic: Recovery actions are reproducible under identical conditions
  - Temporal validity: All records include temporal validity context
  - Failure on missing: Any missing/unverifiable data results in explicit failure state
  - Full auditability: All failures and recoveries are traceable and auditable
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class FailureType(str, Enum):
    """
    Closed taxonomy of failure types for the When-Wrong Specification Engine.

    Extends causal_trace.py FAILURE_CAUSES with recovery-oriented types.
    Cannot be extended without a new WQ item.

    Each failure type maps to specific recovery actions.
    """
    # Inherited from causal_trace.py FAILURE_CAUSES
    ROUTING_MISS = "routing_miss"
    GATE_REJECTION = "gate_rejection"
    MISSING_OWNER = "missing_owner"
    INVALID_HANDOFF_PACKET = "invalid_handoff_packet"
    VERIFIER_FAILURE = "verifier_failure"
    TOOL_EXECUTION_FAILURE = "tool_execution_failure"
    OUTCOME_BOUNDARY_FAILURE = "outcome_boundary_failure"
    DISPATCH_CHOKE = "dispatch_choke"
    ATTESTATION_FAILURE = "attestation_failure"

    # Additional failure types for specification integrity
    SCHEMA_VIOLATION = "schema_violation"
    DETERMINISM_VIOLATION = "determinism_violation"
    IMPLICIT_STATE_DETECTED = "implicit_state_detected"
    TEMPORAL_VALIDITY_MISSING = "temporal_validity_missing"
    CROSS_SYSTEM_MISMATCH = "cross_system_mismatch"
    ADMISSIBILITY_FAILED = "admissibility_failed"


FAILURE_TYPES = frozenset({
    FailureType.ROUTING_MISS,
    FailureType.GATE_REJECTION,
    FailureType.MISSING_OWNER,
    FailureType.INVALID_HANDOFF_PACKET,
    FailureType.VERIFIER_FAILURE,
    FailureType.TOOL_EXECUTION_FAILURE,
    FailureType.OUTCOME_BOUNDARY_FAILURE,
    FailureType.DISPATCH_CHOKE,
    FailureType.ATTESTATION_FAILURE,
    FailureType.SCHEMA_VIOLATION,
    FailureType.DETERMINISM_VIOLATION,
    FailureType.IMPLICIT_STATE_DETECTED,
    FailureType.TEMPORAL_VALIDITY_MISSING,
    FailureType.CROSS_SYSTEM_MISMATCH,
    FailureType.ADMISSIBILITY_FAILED,
})


class RecoveryAction(str, Enum):
    """
    Closed taxonomy of recovery actions for failure handling.

    Cannot be extended without a new WQ item.
    Each action represents a distinct recovery strategy.
    """
    RETRY = "retry"                  # Transient failure, retry with same inputs
    ESCALATE = "escalate"            # Requires human intervention or higher-level handler
    FALLBACK = "fallback"            # Use alternative path or degraded mode
    HALT = "halt"                    # Critical failure, stop execution immediately
    ROLLBACK = "rollback"            # Revert to previous known-good state
    COMPENSATE = "compensate"        # Execute compensating action to restore consistency


RECOVERY_ACTIONS = frozenset({
    RecoveryAction.RETRY,
    RecoveryAction.ESCALATE,
    RecoveryAction.FALLBACK,
    RecoveryAction.HALT,
    RecoveryAction.ROLLBACK,
    RecoveryAction.COMPENSATE,
})


class SeverityLevel(str, Enum):
    """
    Closed taxonomy of failure severity levels.

    Determines urgency and scope of recovery response.
    """
    CRITICAL = "critical"    # System integrity compromised, immediate action required
    HIGH = "high"            # Significant impact, requires prompt attention
    MEDIUM = "medium"        # Moderate impact, can be handled with standard recovery
    LOW = "low"              # Minimal impact, routine handling sufficient


SEVERITY_LEVELS = frozenset({
    SeverityLevel.CRITICAL,
    SeverityLevel.HIGH,
    SeverityLevel.MEDIUM,
    SeverityLevel.LOW,
})


class RecoveryStatus(str, Enum):
    """
    Closed taxonomy of recovery status states.

    Tracks the lifecycle of recovery from detection to resolution.
    """
    PENDING = "pending"          # Recovery action selected but not yet executed
    IN_PROGRESS = "in_progress"  # Recovery action is being executed
    COMPLETED = "completed"      # Recovery successfully completed
    FAILED = "failed"            # Recovery action failed


RECOVERY_STATUSES = frozenset({
    RecoveryStatus.PENDING,
    RecoveryStatus.IN_PROGRESS,
    RecoveryStatus.COMPLETED,
    RecoveryStatus.FAILED,
})


@dataclass(frozen=True)
class FailureRecord:
    """
    Immutable record of a detected failure.

    Created by FailureHandler.detect_and_classify() when a failure is detected.
    Stored in FailureLogStore for audit and recovery tracking.

    Fields:
        failure_id: Unique identifier for this failure record
        entity_id: Identifier of the entity that failed
        failure_type: Type of failure (closed taxonomy)
        severity: Severity level of the failure
        detected_at: ISO8601 timestamp of detection
        detected_by: Actor or system that detected the failure
        input_snapshot: Snapshot of input state for deterministic replay
        stack_trace: Optional stack trace or error details
        recovery_action: Optional recovery action selected (None if not yet selected)
        recovery_status: Current recovery status
        temporal_context: Optional temporal validity context (ISO8601 duration or range)
        trace_id: Correlation to causal trace for audit
    """
    failure_id: str
    entity_id: str
    failure_type: FailureType
    severity: SeverityLevel
    detected_at: str
    detected_by: str
    input_snapshot: Dict[str, Any]
    stack_trace: Optional[str]
    recovery_action: Optional[RecoveryAction]
    recovery_status: RecoveryStatus
    temporal_context: Optional[str]
    trace_id: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "failure_id": self.failure_id,
            "entity_id": self.entity_id,
            "failure_type": self.failure_type.value,
            "severity": self.severity.value,
            "detected_at": self.detected_at,
            "detected_by": self.detected_by,
            "input_snapshot": self.input_snapshot,
            "stack_trace": self.stack_trace,
            "recovery_action": self.recovery_action.value if self.recovery_action else None,
            "recovery_status": self.recovery_status.value,
            "temporal_context": self.temporal_context,
            "trace_id": self.trace_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FailureRecord":
        """Create FailureRecord from dict."""
        return cls(
            failure_id=data["failure_id"],
            entity_id=data["entity_id"],
            failure_type=FailureType(data["failure_type"]),
            severity=SeverityLevel(data["severity"]),
            detected_at=data["detected_at"],
            detected_by=data["detected_by"],
            input_snapshot=data["input_snapshot"],
            stack_trace=data.get("stack_trace"),
            recovery_action=RecoveryAction(data["recovery_action"]) if data.get("recovery_action") else None,
            recovery_status=RecoveryStatus(data["recovery_status"]),
            temporal_context=data.get("temporal_context"),
            trace_id=data["trace_id"],
        )


@dataclass(frozen=True)
class RecoveryResult:
    """
    Result of a recovery action execution.

    Created by FailureHandler.execute_recovery() after recovery execution.
    Linked to FailureRecord via failure_id for audit trail.

    Fields:
        result_id: Unique identifier for this recovery result
        failure_id: Reference to the FailureRecord being recovered
        recovery_action: The recovery action that was executed
        success: Whether the recovery was successful
        executed_at: ISO8601 timestamp of execution
        executed_by: Actor or system that executed the recovery
        outcome_details: Details of the recovery outcome
        next_action: Optional chained recovery action if needed
    """
    result_id: str
    failure_id: str
    recovery_action: RecoveryAction
    success: bool
    executed_at: str
    executed_by: str
    outcome_details: Dict[str, Any]
    next_action: Optional[RecoveryAction]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "result_id": self.result_id,
            "failure_id": self.failure_id,
            "recovery_action": self.recovery_action.value,
            "success": self.success,
            "executed_at": self.executed_at,
            "executed_by": self.executed_by,
            "outcome_details": self.outcome_details,
            "next_action": self.next_action.value if self.next_action else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "RecoveryResult":
        """Create RecoveryResult from dict."""
        return cls(
            result_id=data["result_id"],
            failure_id=data["failure_id"],
            recovery_action=RecoveryAction(data["recovery_action"]),
            success=data["success"],
            executed_at=data["executed_at"],
            executed_by=data["executed_by"],
            outcome_details=data["outcome_details"],
            next_action=RecoveryAction(data["next_action"]) if data.get("next_action") else None,
        )


@dataclass(frozen=True)
class FailureSummary:
    """
    Aggregated summary of failure records for reporting and dashboards.

    Provides high-level view of failure patterns and recovery effectiveness.

    Fields:
        summary_id: Unique identifier for this summary
        generated_at: ISO8601 timestamp of summary generation
        total_failures: Total number of failures in the summary period
        by_type: Count by failure type
        by_severity: Count by severity level
        by_recovery_status: Count by recovery status
        recovery_success_rate: Ratio of successful recoveries (0.0 to 1.0)
        critical_failures: List of critical failure IDs requiring attention
    """
    summary_id: str
    generated_at: str
    total_failures: int
    by_type: Dict[str, int]
    by_severity: Dict[str, int]
    by_recovery_status: Dict[str, int]
    recovery_success_rate: float
    critical_failures: List[str]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "summary_id": self.summary_id,
            "generated_at": self.generated_at,
            "total_failures": self.total_failures,
            "by_type": self.by_type,
            "by_severity": self.by_severity,
            "by_recovery_status": self.by_recovery_status,
            "recovery_success_rate": self.recovery_success_rate,
            "critical_failures": self.critical_failures,
        }
