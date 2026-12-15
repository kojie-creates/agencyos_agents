"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Schema

Defines the schema for high-risk AI decision logging and oversight capture.

Design constraints:
  - Closed taxonomy: Risk levels cannot be extended without WQ item
  - Comprehensive logging: All high-risk decisions must be logged
  - Deterministic: All outputs are reproducible under identical conditions
  - Failure on missing: Missing logs result in failure state
  - API-level coverage: All API interactions are captured
  - Oversight integration: Human oversight explicitly recorded
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class RiskLevel(str, Enum):
    """
    Closed taxonomy of AI risk levels per EU AI Act.

    Cannot be extended without a new WQ item.
    """
    UNCLASSIFIED = "unclassified"       # Risk not yet evaluated
    MINIMAL = "minimal"                 # Minimal risk per EU AI Act
    LIMITED = "limited"                 # Limited risk per EU AI Act
    HIGH = "high"                       # High risk per EU AI Act Annex III
    UNACCEPTABLE = "unacceptable"       # Prohibited practices


RISK_LEVELS = frozenset({
    RiskLevel.UNCLASSIFIED,
    RiskLevel.MINIMAL,
    RiskLevel.LIMITED,
    RiskLevel.HIGH,
    RiskLevel.UNACCEPTABLE,
})


@dataclass(frozen=True)
class HighRiskDecisionRecord:
    """
    Immutable record of a high-risk AI decision.

    Fields:
        record_id: Unique identifier for this record
        system_id: Identifier of the AI system making decision
        decision_id: Unique decision identifier
        risk_level: Classified risk level (RiskLevel)
        decision_type: Type of decision (e.g., "credit_scoring", "hiring")
        input_data_hash: SHA256 of input data
        output_data_hash: SHA256 of output/decision
        timestamp: ISO8601 timestamp of decision
        api_endpoint: API endpoint that triggered decision
        user_id: User who initiated request (None for system-initiated)
        supervisor_id: Human supervisor ID (if oversight applied)
        oversight_applied: Whether human oversight was applied
        log_completeness: "complete", "incomplete", or "validated"
    """
    record_id: str
    system_id: str
    decision_id: str
    risk_level: RiskLevel
    decision_type: str
    input_data_hash: str
    output_data_hash: str
    timestamp: str
    api_endpoint: str
    user_id: Optional[str]
    supervisor_id: Optional[str]
    oversight_applied: bool
    log_completeness: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "record_id": self.record_id,
            "system_id": self.system_id,
            "decision_id": self.decision_id,
            "risk_level": self.risk_level.value,
            "decision_type": self.decision_type,
            "input_data_hash": self.input_data_hash,
            "output_data_hash": self.output_data_hash,
            "timestamp": self.timestamp,
            "api_endpoint": self.api_endpoint,
            "user_id": self.user_id,
            "supervisor_id": self.supervisor_id,
            "oversight_applied": self.oversight_applied,
            "log_completeness": self.log_completeness,
        }


@dataclass(frozen=True)
class OversightInteractionRecord:
    """
    Record of human oversight interaction with high-risk decision.

    Fields:
        interaction_id: Unique identifier for this interaction
        decision_record_id: References HighRiskDecisionRecord record_id
        supervisor_id: Human supervisor identifier
        interaction_type: "pre_approval", "post_review", or "intervention"
        decision_outcome: "approved", "rejected", "modified", or "no_action"
        rationale: Human-provided rationale
        timestamp: ISO8601 timestamp of interaction
        review_duration_seconds: Time spent reviewing
    """
    interaction_id: str
    decision_record_id: str
    supervisor_id: str
    interaction_type: str
    decision_outcome: str
    rationale: str
    timestamp: str
    review_duration_seconds: int

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "interaction_id": self.interaction_id,
            "decision_record_id": self.decision_record_id,
            "supervisor_id": self.supervisor_id,
            "interaction_type": self.interaction_type,
            "decision_outcome": self.decision_outcome,
            "rationale": self.rationale,
            "timestamp": self.timestamp,
            "review_duration_seconds": self.review_duration_seconds,
        }


@dataclass(frozen=True)
class LoggingComplianceReport:
    """
    EU AI Act compliance report for high-risk logging.

    Fields:
        report_id: Unique identifier for this report
        generated_at: ISO8601 timestamp of report generation
        reporting_period_start: ISO8601 start of reporting period
        reporting_period_end: ISO8601 end of reporting period
        total_decisions: Total number of high-risk decisions
        logged_decisions: Number with complete logs
        missing_logs: Number with incomplete/missing logs
        oversight_interactions: Number of human oversight interactions
        compliance_rate: logged_decisions / total_decisions (0.0 to 1.0)
        decision_details: List of HighRiskDecisionRecord for reference
    """
    report_id: str
    generated_at: str
    reporting_period_start: str
    reporting_period_end: str
    total_decisions: int
    logged_decisions: int
    missing_logs: int
    oversight_interactions: int
    compliance_rate: float
    decision_details: List[HighRiskDecisionRecord]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "reporting_period_start": self.reporting_period_start,
            "reporting_period_end": self.reporting_period_end,
            "total_decisions": self.total_decisions,
            "logged_decisions": self.logged_decisions,
            "missing_logs": self.missing_logs,
            "oversight_interactions": self.oversight_interactions,
            "compliance_rate": self.compliance_rate,
            "decision_details": [d.to_dict() for d in self.decision_details],
        }


@dataclass(frozen=True)
class LogCompletenessValidation:
    """
    Result of log completeness validation.

    Fields:
        validation_id: Unique identifier for this validation
        record_id: HighRiskDecisionRecord being validated
        is_complete: Whether all required fields are present
        missing_fields: List of missing field names (empty if complete)
        validated_at: ISO8601 timestamp of validation
        validated_by: Actor or system that performed validation
    """
    validation_id: str
    record_id: str
    is_complete: bool
    missing_fields: List[str]
    validated_at: str
    validated_by: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "record_id": self.record_id,
            "is_complete": self.is_complete,
            "missing_fields": self.missing_fields,
            "validated_at": self.validated_at,
            "validated_by": self.validated_by,
        }
