# coding: utf-8
"""
runtime/compliance/brazil/aia_schema.py -- WQ-BRA-003

Algorithmic Impact Assessment (AIA) Schema for Brazil PL-2338/2023.

Defines the complete schema for regulator-ready Algorithmic Impact Assessments
required for high-risk AI systems under Brazil's Artificial Intelligence Legal
Framework (PL-2338/2023).

Design constraints:
    - Regulator-ready output: structured for direct regulatory submission
    - Aggregation only: does NOT modify validation logic or source systems
    - Complete audit trail: all metrics and supervision logs traceable
    - Export-ready: JSON and PDF output formats supported
    - Temporal validity: all assessments carry validity context

Regulatory basis:
    - PL-2338/2023 (Brazilian AI Legal Framework)
    - Mandatory AIA for high-risk AI systems before deployment
    - Continuous validation and human oversight requirements
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# AIA Risk Level -- References Brazil closed taxonomy
# ---------------------------------------------------------------------------


class AIARiskLevel(str, Enum):
    """
    Risk level reference for AIA reports.

    Mirrors BrazilRiskLevel from schema.py for consistency.
    AIA is only required for HIGH risk systems.
    """
    HIGH = "high"

    @classmethod
    def is_aia_required(cls, risk_level: str) -> bool:
        """Check if AIA is required for given risk level."""
        return risk_level == cls.HIGH.value


# ---------------------------------------------------------------------------
# Validation Metrics Schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ValidationMetrics:
    """
    Aggregated validation metrics for high-risk AI system.

    These metrics are required for AIA submission under PL-2338/2023.
    Metrics are aggregated from the continuous validation layer.

    Fields:
        metric_id:          Unique identifier for this metrics snapshot.
        system_id:          AI system these metrics relate to.
        robustness_score:   Robustness score (0.0 to 1.0).
        accuracy_score:     Accuracy score (0.0 to 1.0).
        reliability_score:  Reliability score (0.0 to 1.0).
        coverage_score:     Coverage score (0.0 to 1.0).
        fairness_score:     Fairness/bias score (0.0 to 1.0).
        adversarial_score:  Adversarial robustness score (0.0 to 1.0).
        measurement_period_start: ISO8601 start of measurement period.
        measurement_period_end:   ISO8601 end of measurement period.
        sample_size:        Number of decisions/outputs measured.
        confidence_level:   Statistical confidence level (e.g., 0.95).
        data_source_refs:   References to source data/validation logs.
    """
    metric_id: str
    system_id: str
    robustness_score: float
    accuracy_score: float
    reliability_score: float
    coverage_score: float
    fairness_score: float
    adversarial_score: float
    measurement_period_start: str
    measurement_period_end: str
    sample_size: int
    confidence_level: float
    data_source_refs: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate metric ranges."""
        score_fields = [
            ("robustness_score", self.robustness_score),
            ("accuracy_score", self.accuracy_score),
            ("reliability_score", self.reliability_score),
            ("coverage_score", self.coverage_score),
            ("fairness_score", self.fairness_score),
            ("adversarial_score", self.adversarial_score),
        ]

        for name, value in score_fields:
            if not (0.0 <= value <= 1.0):
                raise ValueError(f"{name} must be between 0.0 and 1.0, got {value}")

        if self.confidence_level <= 0 or self.confidence_level > 1.0:
            raise ValueError(f"confidence_level must be in (0, 1], got {self.confidence_level}")

        if self.sample_size < 0:
            raise ValueError(f"sample_size must be non-negative, got {self.sample_size}")

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "metric_id": self.metric_id,
            "system_id": self.system_id,
            "robustness_score": round(self.robustness_score, 4),
            "accuracy_score": round(self.accuracy_score, 4),
            "reliability_score": round(self.reliability_score, 4),
            "coverage_score": round(self.coverage_score, 4),
            "fairness_score": round(self.fairness_score, 4),
            "adversarial_score": round(self.adversarial_score, 4),
            "measurement_period_start": self.measurement_period_start,
            "measurement_period_end": self.measurement_period_end,
            "sample_size": self.sample_size,
            "confidence_level": self.confidence_level,
            "data_source_refs": list(self.data_source_refs),
        }

    @property
    def composite_score(self) -> float:
        """Calculate composite validation score (mean of all metrics)."""
        scores = [
            self.robustness_score,
            self.accuracy_score,
            self.reliability_score,
            self.coverage_score,
            self.fairness_score,
            self.adversarial_score,
        ]
        return sum(scores) / len(scores)


# ---------------------------------------------------------------------------
# Human Supervision Log Schema
# ---------------------------------------------------------------------------


class SupervisionType(str, Enum):
    """
    Types of human supervision under PL-2338/2023.

    Values:
        PRE_APPROVAL    -- Human must approve before system acts.
        POST_REVIEW     -- Human reviews after system acts.
        INTERVENTION    -- Human intervenes to stop/modify system action.
        OVERRIDE        -- Human overrides system decision.
        MONITORING      -- Passive human monitoring without intervention.
    """
    PRE_APPROVAL = "pre_approval"
    POST_REVIEW = "post_review"
    INTERVENTION = "intervention"
    OVERRIDE = "override"
    MONITORING = "monitoring"


@dataclass(frozen=True)
class HumanSupervisionLog:
    """
    Record of human supervision event for high-risk AI system.

    Required for AIA submission to demonstrate effective human oversight.

    Fields:
        log_id:           Unique identifier for this supervision event.
        system_id:        AI system under supervision.
        supervision_type: Type of supervision applied.
        supervisor_id:    Human supervisor identifier.
        decision_ref:     Reference to AI decision being supervised.
        action_taken:     Action taken by supervisor.
        rationale:        Human-provided rationale for supervision action.
        timestamp:        ISO8601 UTC timestamp of supervision event.
        duration_seconds: Time spent on supervision (if applicable).
        outcome:          Outcome of supervision: "approved", "rejected", "modified", "no_action".
        quality_flag:     Optional quality flag from decision quality monitor.
    """
    log_id: str
    system_id: str
    supervision_type: SupervisionType
    supervisor_id: str
    decision_ref: str
    action_taken: str
    rationale: str
    timestamp: str
    duration_seconds: Optional[int]
    outcome: str
    quality_flag: Optional[str]

    def __post_init__(self) -> None:
        """Validate supervision log invariants."""
        valid_outcomes = frozenset({"approved", "rejected", "modified", "no_action"})
        if self.outcome not in valid_outcomes:
            raise ValueError(f"outcome must be one of {valid_outcomes}, got '{self.outcome}'")

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "log_id": self.log_id,
            "system_id": self.system_id,
            "supervision_type": self.supervision_type.value,
            "supervisor_id": self.supervisor_id,
            "decision_ref": self.decision_ref,
            "action_taken": self.action_taken,
            "rationale": self.rationale,
            "timestamp": self.timestamp,
            "duration_seconds": self.duration_seconds,
            "outcome": self.outcome,
            "quality_flag": self.quality_flag,
        }


@dataclass(frozen=True)
class SupervisionSummary:
    """
    Aggregated summary of human supervision for AIA report.

    Fields:
        total_supervision_events: Total number of supervision events.
        by_type:              Count by SupervisionType.
        by_outcome:           Count by outcome.
        average_duration:     Average supervision duration (seconds).
        intervention_rate:    Rate of interventions (0.0 to 1.0).
        rejection_rate:       Rate of rejections (0.0 to 1.0).
        flagged_supervisors:  List of supervisor IDs with quality flags.
        period_start:         ISO8601 start of aggregation period.
        period_end:           ISO8601 end of aggregation period.
    """
    total_supervision_events: int
    by_type: Dict[str, int]
    by_outcome: Dict[str, int]
    average_duration: float
    intervention_rate: float
    rejection_rate: float
    flagged_supervisors: List[str]
    period_start: str
    period_end: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "total_supervision_events": self.total_supervision_events,
            "by_type": self.by_type,
            "by_outcome": self.by_outcome,
            "average_duration": round(self.average_duration, 2),
            "intervention_rate": round(self.intervention_rate, 4),
            "rejection_rate": round(self.rejection_rate, 4),
            "flagged_supervisors": self.flagged_supervisors,
            "period_start": self.period_start,
            "period_end": self.period_end,
        }


# ---------------------------------------------------------------------------
# AIA Report Schema
# ---------------------------------------------------------------------------


class AIAReportStatus(str, Enum):
    """
    Status of AIA report.

    Values:
        DRAFT       -- Report being prepared, not yet submitted.
        UNDER_REVIEW -- Report submitted, under regulatory review.
        APPROVED    -- Report approved by regulator.
        REJECTED    -- Report rejected, requires revision.
        EXPIRED     -- Report expired (validity period elapsed).
    """
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class AIAReportType(str, Enum):
    """
    Type of AIA report.

    Values:
        INITIAL     -- Initial AIA for new high-risk system.
        ANNUAL      -- Annual reassessment (required under PL-2338/2023).
        MATERIAL_CHANGE -- Triggered by material system changes.
        INCIDENT    -- Triggered by significant incident.
    """
    INITIAL = "initial"
    ANNUAL = "annual"
    MATERIAL_CHANGE = "material_change"
    INCIDENT = "incident"


@dataclass(frozen=True)
class AIAReport:
    """
    Complete Algorithmic Impact Assessment report for regulatory submission.

    This is the primary output artifact for WQ-BRA-003. The report is
    structured to meet PL-2338/2023 requirements for high-risk AI systems.

    Fields:
        report_id:            Unique report identifier.
        system_id:            AI system identifier.
        system_name:          Human-readable system name.
        system_description:   Description of system purpose and functionality.
        report_type:          AIAReportType (initial, annual, etc.).
        status:               AIAReportStatus.

        # Classification reference
        risk_classification:  Brazil risk level (must be HIGH for AIA).
        classification_ref:   Reference to classification record.

        # Validation metrics
        validation_metrics:   ValidationMetrics for the system.

        # Human supervision
        supervision_summary:  SupervisionSummary for oversight period.
        supervision_logs:     Individual supervision log entries.

        # Impact assessment
        rights_impact:        Assessment of impact on fundamental rights.
        affected_populations: Description of affected populations.
        geographic_scope:     Geographic deployment scope.

        # Risk mitigation
        risk_mitigation_measures: List of implemented mitigation measures.
        residual_risks:       Description of remaining risks after mitigation.

        # Transparency
        transparency_measures: List of transparency measures implemented.
        public_notice_url:    URL to public notice (if published).

        # Temporal context
        assessment_period_start: ISO8601 start of assessment period.
        assessment_period_end:   ISO8601 end of assessment period.
        assessed_at:          ISO8601 timestamp of assessment.
        assessed_by:          Entity/actor performing assessment.
        validity_until:       ISO8601 date when AIA expires.

        # Regulatory metadata
        regulatory_framework: Framework reference ("PL-2338/2023").
        submission_id:        Regulatory submission identifier (if submitted).

        # Attachments
        artifact_refs:        List of attached artifact references.
    """
    report_id: str
    system_id: str
    system_name: str
    system_description: str
    report_type: AIAReportType
    status: AIAReportStatus
    risk_classification: str
    classification_ref: str
    validation_metrics: ValidationMetrics
    supervision_summary: SupervisionSummary
    supervision_logs: Tuple[HumanSupervisionLog, ...]
    rights_impact: str
    affected_populations: str
    geographic_scope: str
    risk_mitigation_measures: Tuple[str, ...]
    residual_risks: str
    transparency_measures: Tuple[str, ...]
    public_notice_url: Optional[str]
    assessment_period_start: str
    assessment_period_end: str
    assessed_at: str
    assessed_by: str
    validity_until: str
    regulatory_framework: str
    submission_id: Optional[str]
    artifact_refs: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate AIA report invariants."""
        # AIA only for HIGH risk
        if self.risk_classification != "high":
            raise ValueError(
                f"AIA report only for HIGH risk systems, got '{self.risk_classification}'"
            )

        # Validation metrics sample size must be positive for submitted reports
        if self.status in (AIAReportStatus.UNDER_REVIEW, AIAReportStatus.APPROVED):
            if self.validation_metrics.sample_size <= 0:
                raise ValueError(
                    "Submitted AIA must have positive sample_size in validation_metrics"
                )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "report_id": self.report_id,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "system_description": self.system_description,
            "report_type": self.report_type.value,
            "status": self.status.value,
            "risk_classification": self.risk_classification,
            "classification_ref": self.classification_ref,
            "validation_metrics": self.validation_metrics.to_dict(),
            "supervision_summary": self.supervision_summary.to_dict(),
            "supervision_logs": [log.to_dict() for log in self.supervision_logs],
            "rights_impact": self.rights_impact,
            "affected_populations": self.affected_populations,
            "geographic_scope": self.geographic_scope,
            "risk_mitigation_measures": list(self.risk_mitigation_measures),
            "residual_risks": self.residual_risks,
            "transparency_measures": list(self.transparency_measures),
            "public_notice_url": self.public_notice_url,
            "assessment_period_start": self.assessment_period_start,
            "assessment_period_end": self.assessment_period_end,
            "assessed_at": self.assessed_at,
            "assessed_by": self.assessed_by,
            "validity_until": self.validity_until,
            "regulatory_framework": self.regulatory_framework,
            "submission_id": self.submission_id,
            "artifact_refs": list(self.artifact_refs),
        }


# ---------------------------------------------------------------------------
# AIA Export Schema
# ---------------------------------------------------------------------------


class ExportFormat(str, Enum):
    """
    Export format for AIA report.

    Values:
        JSON    -- JSON format for programmatic consumption.
        PDF     -- PDF format for regulatory submission.
    """
    JSON = "json"
    PDF = "pdf"


@dataclass(frozen=True)
class AIAExportResult:
    """
    Result of AIA export operation.

    Fields:
        export_id:      Unique export identifier.
        report_id:      Reference to exported AIAReport.
        format:         ExportFormat (JSON or PDF).
        file_path:      Path to exported file.
        file_hash:      SHA256 hash of exported file (for integrity).
        exported_at:    ISO8601 timestamp of export.
        exported_by:    Actor performing export.
        file_size_bytes: Size of exported file in bytes.
    """
    export_id: str
    report_id: str
    format: ExportFormat
    file_path: str
    file_hash: str
    exported_at: str
    exported_by: str
    file_size_bytes: int

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "export_id": self.export_id,
            "report_id": self.report_id,
            "format": self.format.value,
            "file_path": self.file_path,
            "file_hash": self.file_hash,
            "exported_at": self.exported_at,
            "exported_by": self.exported_by,
            "file_size_bytes": self.file_size_bytes,
        }


# ---------------------------------------------------------------------------
# AIA Submission Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIASubmissionRecord:
    """
    Record of AIA submission to regulator.

    Tracks the regulatory submission lifecycle for audit purposes.

    Fields:
        submission_id:        Unique submission identifier.
        report_id:            Reference to submitted AIAReport.
        system_id:            AI system identifier.
        submitted_at:         ISO8601 timestamp of submission.
        submitted_by:         Entity submitting AIA.
        regulatory_body:      Name of regulatory body (e.g., "ANPD").
        submission_channel:   Channel used: "portal", "email", "manual".
        acknowledgment_ref:   Regulator acknowledgment reference.
        review_status:        Current review status from regulator.
        reviewer_feedback:    Feedback from regulator (if any).
        decision:             Final decision: "approved", "rejected", "pending".
        decision_date:        ISO8601 date of decision (if decided).
    """
    submission_id: str
    report_id: str
    system_id: str
    submitted_at: str
    submitted_by: str
    regulatory_body: str
    submission_channel: str
    acknowledgment_ref: Optional[str]
    review_status: str
    reviewer_feedback: Optional[str]
    decision: Optional[str]
    decision_date: Optional[str]

    def __post_init__(self) -> None:
        """Validate submission record invariants."""
        valid_channels = frozenset({"portal", "email", "manual"})
        if self.submission_channel not in valid_channels:
            raise ValueError(
                f"submission_channel must be one of {valid_channels}, "
                f"got '{self.submission_channel}'"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "submission_id": self.submission_id,
            "report_id": self.report_id,
            "system_id": self.system_id,
            "submitted_at": self.submitted_at,
            "submitted_by": self.submitted_by,
            "regulatory_body": self.regulatory_body,
            "submission_channel": self.submission_channel,
            "acknowledgment_ref": self.acknowledgment_ref,
            "review_status": self.review_status,
            "reviewer_feedback": self.reviewer_feedback,
            "decision": self.decision,
            "decision_date": self.decision_date,
        }
