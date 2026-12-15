"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Schema

Defines the schema for high-risk AI system logging and human oversight.

Design constraints:
  - Closed taxonomy: Log types and oversight levels cannot be extended without WQ item
  - Explicit validation: All high-risk decisions must be logged explicitly
  - Deterministic: All logs are reproducible under identical conditions
  - Temporal validity: All logs include temporal validity context
  - Failure on missing: Missing logs result in explicit failure state
  - Full auditability: All decisions and oversight actions are traceable
  - EU AI Act compliance: Meets high-risk system logging requirements
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class LogType(str, Enum):
    """
    Closed taxonomy of log types for high-risk AI system logging.

    Based on EU AI Act high-risk system logging requirements.
    Cannot be extended without a new WQ item.

    Each log type represents a distinct category of auditable event.
    """
    DECISION_LOG = "decision_log"              # AI system decision/output
    OVERSIGHT_INTERACTION = "oversight_interaction"  # Human-AI interaction
    API_CALL = "api_call"                      # API-level decision trace
    HUMAN_REVIEW = "human_review"              # Human review event
    AUTONOMOUS_ACTION = "autonomous_action"    # AI autonomous action
    EXCEPTION_LOG = "exception_log"            # Exception/error during operation
    SYSTEM_STATE = "system_state"              # System state snapshot
    DATA_INPUT = "data_input"                  # Input data received
    OUTPUT_GENERATED = "output_generated"      # Output generated
    RISK_ASSESSMENT = "risk_assessment"        # Risk assessment performed


LOG_TYPES = frozenset({
    LogType.DECISION_LOG,
    LogType.OVERSIGHT_INTERACTION,
    LogType.API_CALL,
    LogType.HUMAN_REVIEW,
    LogType.AUTONOMOUS_ACTION,
    LogType.EXCEPTION_LOG,
    LogType.SYSTEM_STATE,
    LogType.DATA_INPUT,
    LogType.OUTPUT_GENERATED,
    LogType.RISK_ASSESSMENT,
})


class OversightLevel(str, Enum):
    """
    Closed taxonomy of human oversight levels for high-risk AI systems.

    Based on EU AI Act oversight requirements.
    Cannot be extended without a new WQ item.

    Higher risk systems require higher oversight levels.
    """
    NONE = "none"                      # No human oversight required
    NOTIFICATION = "notification"      # Human notified, no action required
    REVIEW = "review"                  # Human review required
    APPROVAL_REQUIRED = "approval_required"  # Human approval required before action
    CONTINUOUS_SUPERVISION = "continuous_supervision"  # Continuous human supervision


OVERSIGHT_LEVELS = frozenset({
    OversightLevel.NONE,
    OversightLevel.NOTIFICATION,
    OversightLevel.REVIEW,
    OversightLevel.APPROVAL_REQUIRED,
    OversightLevel.CONTINUOUS_SUPERVISION,
})


class OversightType(str, Enum):
    """
    Closed taxonomy of oversight action types.

    Cannot be extended without a new WQ item.
    """
    REVIEW = "review"                  # Human reviewed the decision
    APPROVAL = "approval"              # Human approved the decision
    REJECTION = "rejection"            # Human rejected the decision
    MODIFICATION = "modification"      # Human modified the decision
    ESCALATION = "escalation"          # Human escalated to higher authority


OVERSIGHT_TYPES = frozenset({
    OversightType.REVIEW,
    OversightType.APPROVAL,
    OversightType.REJECTION,
    OversightType.MODIFICATION,
    OversightType.ESCALATION,
})


class ValidationStatus(str, Enum):
    """
    Closed taxonomy of logging validation statuses.

    Cannot be extended without a new WQ item.
    """
    COMPLETE = "complete"              # All logs present and valid
    INCOMPLETE = "incomplete"          # Some logs missing
    CRITICAL_GAP = "critical_gap"      # Critical logs missing (high-risk without oversight)


VALIDATION_STATUSES = frozenset({
    ValidationStatus.COMPLETE,
    ValidationStatus.INCOMPLETE,
    ValidationStatus.CRITICAL_GAP,
})


@dataclass(frozen=True)
class LogRecord:
    """
    Immutable record of a high-risk AI system log entry.

    Created by HighRiskLogger.log_decision() when a decision is logged.
    Stored in HighRiskLogStore for audit and compliance validation.

    Fields:
        log_id: Unique identifier for this log record
        system_id: Identifier of the AI system (links to WQ-UNI-048 classification)
        log_type: Type of log entry (closed taxonomy)
        oversight_level: Required oversight level for this log
        decision_data: Full decision inputs and outputs for traceability
        human_actor: Optional human actor ID (if oversight was performed)
        oversight_action: Optional oversight action taken
        logged_at: ISO8601 timestamp of logging
        logged_by: Actor or system that logged this entry
        temporal_validity: Optional temporal validity context
        deterministic_hash: SHA256 hash for replay validation
        trace_id: Correlation to causal trace for audit
    """
    log_id: str
    system_id: str
    log_type: LogType
    oversight_level: OversightLevel
    decision_data: Dict[str, Any]
    logged_at: str
    logged_by: str
    human_actor: Optional[str] = None
    oversight_action: Optional[str] = None
    temporal_validity: Optional[str] = None
    deterministic_hash: str = ""
    trace_id: str = ""

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "log_id": self.log_id,
            "system_id": self.system_id,
            "log_type": self.log_type.value,
            "oversight_level": self.oversight_level.value,
            "decision_data": self.decision_data,
            "human_actor": self.human_actor,
            "oversight_action": self.oversight_action,
            "logged_at": self.logged_at,
            "logged_by": self.logged_by,
            "temporal_validity": self.temporal_validity,
            "deterministic_hash": self.deterministic_hash,
            "trace_id": self.trace_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LogRecord":
        """Create LogRecord from dict."""
        return cls(
            log_id=data["log_id"],
            system_id=data["system_id"],
            log_type=LogType(data["log_type"]),
            oversight_level=OversightLevel(data["oversight_level"]),
            decision_data=data["decision_data"],
            logged_at=data["logged_at"],
            logged_by=data["logged_by"],
            human_actor=data.get("human_actor"),
            oversight_action=data.get("oversight_action"),
            temporal_validity=data.get("temporal_validity"),
            deterministic_hash=data.get("deterministic_hash", ""),
            trace_id=data.get("trace_id", ""),
        )


@dataclass(frozen=True)
class OversightRecord:
    """
    Immutable record of a human oversight action.

    Created by HighRiskLogger.record_oversight() when oversight is performed.
    Linked to LogRecord via log_id for audit trail.

    Fields:
        oversight_id: Unique identifier for this oversight record
        log_id: Reference to the LogRecord being overseen
        oversight_type: Type of oversight action (closed taxonomy)
        oversight_outcome: Outcome of oversight (approved, rejected, modified, escalated)
        overseer_id: Human actor ID who performed oversight
        overseer_reason: Justification/reason for oversight decision
        oversight_timestamp: ISO8601 timestamp of oversight
        original_decision: Snapshot of original decision being overseen
        modified_decision: Optional modified decision (if oversight_type is modification)
    """
    oversight_id: str
    log_id: str
    oversight_type: OversightType
    oversight_outcome: str
    overseer_id: str
    overseer_reason: str
    oversight_timestamp: str
    original_decision: Dict[str, Any]
    modified_decision: Optional[Dict[str, Any]] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "oversight_id": self.oversight_id,
            "log_id": self.log_id,
            "oversight_type": self.oversight_type.value,
            "oversight_outcome": self.oversight_outcome,
            "overseer_id": self.overseer_id,
            "overseer_reason": self.overseer_reason,
            "oversight_timestamp": self.oversight_timestamp,
            "original_decision": self.original_decision,
            "modified_decision": self.modified_decision,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OversightRecord":
        """Create OversightRecord from dict."""
        return cls(
            oversight_id=data["oversight_id"],
            log_id=data["log_id"],
            oversight_type=OversightType(data["oversight_type"]),
            oversight_outcome=data["oversight_outcome"],
            overseer_id=data["overseer_id"],
            overseer_reason=data["overseer_reason"],
            oversight_timestamp=data["oversight_timestamp"],
            original_decision=data["original_decision"],
            modified_decision=data.get("modified_decision"),
        )


@dataclass(frozen=True)
class LogValidationResult:
    """
    Result of logging compliance validation.

    Created by HighRiskLogger.validate_logging_compliance().
    Provides audit report on logging gaps and oversight coverage.

    Fields:
        validation_id: Unique identifier for this validation
        system_id: AI system that was validated
        logs_validated: Total number of logs validated
        logs_missing: Number of expected logs that are missing
        oversight_gaps: Number of high-risk logs without required oversight
        validation_status: Overall validation status (closed taxonomy)
        missing_log_types: List of log types that are missing
        validated_at: ISO8601 timestamp of validation
        validated_by: Actor who performed validation
    """
    validation_id: str
    system_id: str
    logs_validated: int
    logs_missing: int
    oversight_gaps: int
    validation_status: ValidationStatus
    missing_log_types: List[str]
    validated_at: str
    validated_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "system_id": self.system_id,
            "logs_validated": self.logs_validated,
            "logs_missing": self.logs_missing,
            "oversight_gaps": self.oversight_gaps,
            "validation_status": self.validation_status.value,
            "missing_log_types": self.missing_log_types,
            "validated_at": self.validated_at,
            "validated_by": self.validated_by,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LogValidationResult":
        """Create LogValidationResult from dict."""
        return cls(
            validation_id=data["validation_id"],
            system_id=data["system_id"],
            logs_validated=data["logs_validated"],
            logs_missing=data["logs_missing"],
            oversight_gaps=data["oversight_gaps"],
            validation_status=ValidationStatus(data["validation_status"]),
            missing_log_types=data["missing_log_types"],
            validated_at=data["validated_at"],
            validated_by=data["validated_by"],
        )


@dataclass(frozen=True)
class LoggingSummary:
    """
    Aggregated summary of logging activity for a system or period.

    Provides high-level view for governance dashboards and audits.

    Fields:
        summary_id: Unique identifier for this summary
        system_id: AI system being summarized
        generated_at: ISO8601 timestamp of summary generation
        total_logs: Total number of logs
        by_type: Count by log type
        by_oversight_level: Count by oversight level
        oversight_completed: Count with oversight completed
        oversight_pending: Count awaiting oversight
        deterministic_hash: Hash for replay validation
    """
    summary_id: str
    system_id: str
    generated_at: str
    total_logs: int
    by_type: Dict[str, int]
    by_oversight_level: Dict[str, int]
    oversight_completed: int
    oversight_pending: int
    deterministic_hash: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "summary_id": self.summary_id,
            "system_id": self.system_id,
            "generated_at": self.generated_at,
            "total_logs": self.total_logs,
            "by_type": self.by_type,
            "by_oversight_level": self.by_oversight_level,
            "oversight_completed": self.oversight_completed,
            "oversight_pending": self.oversight_pending,
            "deterministic_hash": self.deterministic_hash,
        }
