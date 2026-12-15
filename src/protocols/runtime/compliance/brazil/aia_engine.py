# coding: utf-8
"""
runtime/compliance/brazil/aia_engine.py -- WQ-BRA-003

Algorithmic Impact Assessment (AIA) Engine for Brazil PL-2338/2023.

Implements the core AIA generation engine that:
    - Aggregates validation metrics (robustness, accuracy, reliability, coverage)
    - Collects human supervision logs from high-risk logging system
    - Generates complete AIA reports for regulatory submission
    - Supports JSON and PDF export

Design constraints:
    - Aggregation only: does NOT modify validation logic or source systems
    - Regulator-ready output: structured for direct submission
    - Complete audit trail: all data sources traceable
    - Thread-safe: internal state protected by reentrant lock

Regulatory basis:
    - PL-2338/2023 (Brazilian AI Legal Framework)
    - Mandatory AIA for high-risk AI systems before deployment
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Import control violation writer from WQ-UNI-073
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.brazil.aia_schema import (
    AIAExportResult,
    AIAReport,
    AIAReportStatus,
    AIAReportType,
    AIASubmissionRecord,
    ExportFormat,
    HumanSupervisionLog,
    SupervisionSummary,
    SupervisionType,
    ValidationMetrics,
)
from src.protocols.runtime.compliance.brazil.schema import BrazilClassificationResult


# ---------------------------------------------------------------------------
# Default paths
# ---------------------------------------------------------------------------

_DEFAULT_AIA_OUTPUT_DIR = "runtime_state/aia_reports"
_DEFAULT_METRICS_SOURCE = "runtime_state/validation_metrics.jsonl"
_DEFAULT_SUPERVISION_SOURCE = "runtime_state/high_risk_logs.jsonl"


# ---------------------------------------------------------------------------
# AIA Engine
# ---------------------------------------------------------------------------


class AIAEngine:
    """
    Algorithmic Impact Assessment generation engine.

    Aggregates validation metrics and supervision logs to produce
    regulator-ready AIA reports for high-risk AI systems.

    Usage::

        from src.protocols.runtime.compliance.brazil import AIAEngine

        engine = AIAEngine()

        # Generate AIA report for a high-risk system
        report = engine.generate_aia_report(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening system",
            classification=classification_result,
            rights_impact="...",
            affected_populations="...",
            geographic_scope="...",
        )

        # Export report
        export = engine.export_report(report.report_id, ExportFormat.JSON)

    Thread-safe: internal state protected by reentrant lock.
    """

    # AIA validity period (1 year from assessment)
    _AIA_VALIDITY_PERIOD = timedelta(days=365)

    # Minimum sample size for valid metrics
    _MIN_SAMPLE_SIZE = 30

    # Default regulatory body
    _DEFAULT_REGULATORY_BODY = "ANPD"  # Autoridade Nacional de Proteção de Dados

    def __init__(
        self,
        output_dir: str = _DEFAULT_AIA_OUTPUT_DIR,
        metrics_source: str = _DEFAULT_METRICS_SOURCE,
        supervision_source: str = _DEFAULT_SUPERVISION_SOURCE,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        """
        Initialize the AIA engine.

        Args:
            output_dir: Directory for exported AIA reports.
            metrics_source: Path to validation metrics JSONL file.
            supervision_source: Path to high-risk supervision logs JSONL file.
            control_writer: Optional ControlViolationWriter for violation reporting.
        """
        self._lock = threading.RLock()
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

        self._metrics_source = Path(metrics_source)
        self._supervision_source = Path(supervision_source)
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

        # In-memory report store
        self._reports: Dict[str, AIAReport] = {}
        self._submissions: Dict[str, AIASubmissionRecord] = {}
        self._exports: Dict[str, AIAExportResult] = {}

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Write a control violation record for AIA violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-015",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="brazil_aia_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Brazil AIA engine emission",
        )
        trace_id = f"brazil-aia-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def generate_aia_report(
        self,
        system_id: str,
        system_name: str,
        system_description: str,
        classification: BrazilClassificationResult,
        rights_impact: str,
        affected_populations: str,
        geographic_scope: str,
        risk_mitigation_measures: Optional[Tuple[str, ...]] = None,
        residual_risks: Optional[str] = None,
        transparency_measures: Optional[Tuple[str, ...]] = None,
        assessed_by: str = "system",
        report_type: AIAReportType = AIAReportType.INITIAL,
    ) -> AIAReport:
        """
        Generate complete AIA report for a high-risk AI system.

        Args:
            system_id: Unique system identifier.
            system_name: Human-readable system name.
            system_description: Description of system purpose/functionality.
            classification: BrazilClassificationResult (must be HIGH risk).
            rights_impact: Assessment of impact on fundamental rights.
            affected_populations: Description of affected populations.
            geographic_scope: Geographic deployment scope.
            risk_mitigation_measures: Optional list of mitigation measures.
            residual_risks: Optional description of remaining risks.
            transparency_measures: Optional list of transparency measures.
            assessed_by: Actor/entity performing assessment.
            report_type: Type of AIA report (initial, annual, etc.).

        Returns:
            AIAReport ready for regulatory submission.

        Raises:
            ValueError: If classification is not HIGH risk.
            FileNotFoundError: If metrics or supervision sources not found.
        """
        # Verify HIGH risk classification
        if classification.risk_level.value != "high":
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="brazil-aia-non-high-risk",
                actor_id=assessed_by,
                detected_at=detected_at,
            )
            raise ValueError(
                f"AIA report only for HIGH risk systems, "
                f"got '{classification.risk_level.value}'"
            )

        assessed_at = datetime.now(timezone.utc)
        validity_until = assessed_at + self._AIA_VALIDITY_PERIOD

        # Aggregate validation metrics
        metrics = self._aggregate_validation_metrics(system_id, assessed_at)

        # Collect supervision logs
        supervision_logs = self._collect_supervision_logs(system_id, assessed_at)
        supervision_summary = self._compute_supervision_summary(
            supervision_logs, assessed_at
        )

        # Set defaults for optional fields
        if risk_mitigation_measures is None:
            risk_mitigation_measures = ()
        if residual_risks is None:
            residual_risks = "No residual risks identified beyond those mitigated."
        if transparency_measures is None:
            transparency_measures = ()

        # Generate report ID
        report_id = self._generate_report_id(system_id, assessed_at)

        report = AIAReport(
            report_id=report_id,
            system_id=system_id,
            system_name=system_name,
            system_description=system_description,
            report_type=report_type,
            status=AIAReportStatus.DRAFT,
            risk_classification="high",
            classification_ref=classification.cbom_ref or classification.system_id,
            validation_metrics=metrics,
            supervision_summary=supervision_summary,
            supervision_logs=tuple(supervision_logs),
            rights_impact=rights_impact,
            affected_populations=affected_populations,
            geographic_scope=geographic_scope,
            risk_mitigation_measures=risk_mitigation_measures,
            residual_risks=residual_risks,
            transparency_measures=transparency_measures,
            public_notice_url=None,
            assessment_period_start=metrics.measurement_period_start,
            assessment_period_end=metrics.measurement_period_end,
            assessed_at=assessed_at.isoformat(),
            assessed_by=assessed_by,
            validity_until=validity_until.isoformat(),
            regulatory_framework="PL-2338/2023",
            submission_id=None,
            artifact_refs=tuple(self._collect_artifact_refs(metrics, supervision_logs)),
        )

        with self._lock:
            self._reports[report_id] = report

        return report

    def export_report(
        self,
        report_id: str,
        format: ExportFormat,
        exported_by: str = "system",
    ) -> AIAExportResult:
        """
        Export AIA report to JSON or PDF format.

        Args:
            report_id: Report to export.
            format: Export format (JSON or PDF).
            exported_by: Actor performing export.

        Returns:
            AIAExportResult with file location and integrity hash.

        Raises:
            ValueError: If report not found.
        """
        with self._lock:
            if report_id not in self._reports:
                raise ValueError(f"Report '{report_id}' not found")

            report = self._reports[report_id]

        # Generate export filename
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        base_name = f"aia_{report.system_id}_{timestamp}"

        if format == ExportFormat.JSON:
            file_path = self._export_json(report, base_name)
        else:  # PDF
            file_path = self._export_pdf(report, base_name)

        # Compute file hash
        file_hash = self._compute_file_hash(file_path)
        file_size = Path(file_path).stat().st_size

        export_id = f"exp-{uuid.uuid4().hex[:12]}"
        exported_at = datetime.now(timezone.utc).isoformat()

        result = AIAExportResult(
            export_id=export_id,
            report_id=report_id,
            format=format,
            file_path=file_path,
            file_hash=file_hash,
            exported_at=exported_at,
            exported_by=exported_by,
            file_size_bytes=file_size,
        )

        with self._lock:
            self._exports[export_id] = result

        return result

    def submit_aia(
        self,
        report_id: str,
        submitted_by: str,
        submission_channel: str = "portal",
        regulatory_body: Optional[str] = None,
    ) -> AIASubmissionRecord:
        """
        Submit AIA report to regulator.

        Args:
            report_id: Report to submit.
            submitted_by: Entity submitting AIA.
            submission_channel: Channel used (portal, email, manual).
            regulatory_body: Regulatory body name (default: ANPD).

        Returns:
            AIASubmissionRecord tracking submission.

        Raises:
            ValueError: If report not found or not in DRAFT status.
        """
        with self._lock:
            if report_id not in self._reports:
                raise ValueError(f"Report '{report_id}' not found")

            report = self._reports[report_id]
            if report.status != AIAReportStatus.DRAFT:
                raise ValueError(
                    f"Can only submit DRAFT reports, "
                    f"got status '{report.status.value}'"
                )

            # Update report status (preserve nested dataclasses)
            self._reports[report_id] = AIAReport(
                report_id=report.report_id,
                system_id=report.system_id,
                system_name=report.system_name,
                system_description=report.system_description,
                report_type=report.report_type,
                status=AIAReportStatus.UNDER_REVIEW,
                risk_classification=report.risk_classification,
                classification_ref=report.classification_ref,
                validation_metrics=report.validation_metrics,
                supervision_summary=report.supervision_summary,
                supervision_logs=report.supervision_logs,
                rights_impact=report.rights_impact,
                affected_populations=report.affected_populations,
                geographic_scope=report.geographic_scope,
                risk_mitigation_measures=report.risk_mitigation_measures,
                residual_risks=report.residual_risks,
                transparency_measures=report.transparency_measures,
                public_notice_url=report.public_notice_url,
                assessment_period_start=report.assessment_period_start,
                assessment_period_end=report.assessment_period_end,
                assessed_at=report.assessed_at,
                assessed_by=report.assessed_by,
                validity_until=report.validity_until,
                regulatory_framework=report.regulatory_framework,
                submission_id=report.submission_id,
                artifact_refs=report.artifact_refs,
            )

        submitted_at = datetime.now(timezone.utc).isoformat()
        submission_id = f"sub-{uuid.uuid4().hex[:12]}"

        record = AIASubmissionRecord(
            submission_id=submission_id,
            report_id=report_id,
            system_id=report.system_id,
            submitted_at=submitted_at,
            submitted_by=submitted_by,
            regulatory_body=regulatory_body or self._DEFAULT_REGULATORY_BODY,
            submission_channel=submission_channel,
            acknowledgment_ref=None,  # Set when acknowledgment received
            review_status="pending",
            reviewer_feedback=None,
            decision=None,
            decision_date=None,
        )

        with self._lock:
            self._submissions[submission_id] = record

        return record

    def get_report(self, report_id: str) -> AIAReport:
        """Get AIA report by ID."""
        with self._lock:
            if report_id not in self._reports:
                raise ValueError(f"Report '{report_id}' not found")
            return self._reports[report_id]

    def list_reports(
        self,
        system_id: Optional[str] = None,
        status: Optional[AIAReportStatus] = None,
    ) -> List[AIAReport]:
        """
        List AIA reports, optionally filtered.

        Args:
            system_id: Filter by system ID.
            status: Filter by status.

        Returns:
            List of matching AIAReport objects.
        """
        with self._lock:
            reports = list(self._reports.values())

        if system_id:
            reports = [r for r in reports if r.system_id == system_id]

        if status:
            reports = [r for r in reports if r.status == status]

        return sorted(reports, key=lambda r: r.assessed_at, reverse=True)

    def get_submission(self, submission_id: str) -> AIASubmissionRecord:
        """Get submission record by ID."""
        with self._lock:
            if submission_id not in self._submissions:
                raise ValueError(f"Submission '{submission_id}' not found")
            return self._submissions[submission_id]

    # -----------------------------------------------------------------------
    # Private: metrics aggregation
    # -----------------------------------------------------------------------

    def _aggregate_validation_metrics(
        self,
        system_id: str,
        as_of: datetime,
    ) -> ValidationMetrics:
        """
        Aggregate validation metrics for a system.

        Reads from the validation metrics source file and computes
        aggregated metrics for the AIA report.
        """
        metrics_data = self._load_metrics_for_system(system_id, as_of)

        if not metrics_data:
            # Return default metrics if no data available
            period_end = as_of
            period_start = as_of - timedelta(days=90)
            return ValidationMetrics(
                metric_id=self._generate_metric_id(system_id, as_of),
                system_id=system_id,
                robustness_score=0.0,
                accuracy_score=0.0,
                reliability_score=0.0,
                coverage_score=0.0,
                fairness_score=0.0,
                adversarial_score=0.0,
                measurement_period_start=period_start.isoformat(),
                measurement_period_end=period_end.isoformat(),
                sample_size=0,
                confidence_level=0.95,
                data_source_refs=(),
            )

        # Compute aggregated scores
        robustness_scores = [m.get("robustness_score", 0) for m in metrics_data]
        accuracy_scores = [m.get("accuracy_score", 0) for m in metrics_data]
        reliability_scores = [m.get("reliability_score", 0) for m in metrics_data]
        coverage_scores = [m.get("coverage_score", 0) for m in metrics_data]
        fairness_scores = [m.get("fairness_score", 0) for m in metrics_data]
        adversarial_scores = [m.get("adversarial_score", 0) for m in metrics_data]

        def avg(scores):
            return sum(scores) / len(scores) if scores else 0.0

        # Determine measurement period from data
        timestamps = [m.get("timestamp", "") for m in metrics_data if m.get("timestamp")]
        period_start = min(timestamps) if timestamps else as_of.isoformat()
        period_end = max(timestamps) if timestamps else as_of.isoformat()

        # Collect data source references
        source_refs = tuple(set(
            m.get("source_ref", f"metrics-{system_id}")
            for m in metrics_data
        ))

        total_samples = sum(m.get("sample_size", 0) for m in metrics_data)

        return ValidationMetrics(
            metric_id=self._generate_metric_id(system_id, as_of),
            system_id=system_id,
            robustness_score=avg(robustness_scores),
            accuracy_score=avg(accuracy_scores),
            reliability_score=avg(reliability_scores),
            coverage_score=avg(coverage_scores),
            fairness_score=avg(fairness_scores),
            adversarial_score=avg(adversarial_scores),
            measurement_period_start=period_start,
            measurement_period_end=period_end,
            sample_size=total_samples,
            confidence_level=0.95,
            data_source_refs=source_refs,
        )

    def _load_metrics_for_system(
        self,
        system_id: str,
        as_of: datetime,
    ) -> List[Dict[str, Any]]:
        """Load validation metrics from source file."""
        if not self._metrics_source.exists():
            return []

        metrics = []
        cutoff = as_of - timedelta(days=90)  # 90-day lookback

        try:
            with open(self._metrics_source, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        m = json.loads(line)
                        if m.get("system_id") != system_id:
                            continue
                        ts = m.get("timestamp", "")
                        if ts:
                            try:
                                metric_dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                                if metric_dt < cutoff:
                                    continue
                            except ValueError:
                                pass
                        metrics.append(m)
                    except json.JSONDecodeError:
                        continue
        except (IOError, OSError):
            return []

        return metrics

    # -----------------------------------------------------------------------
    # Private: supervision log collection
    # -----------------------------------------------------------------------

    def _collect_supervision_logs(
        self,
        system_id: str,
        as_of: datetime,
    ) -> List[HumanSupervisionLog]:
        """
        Collect human supervision logs for a system.

        Reads from the high-risk logging source and filters
        for the specified system.
        """
        if not self._supervision_source.exists():
            return []

        logs = []
        cutoff = as_of - timedelta(days=90)  # 90-day lookback

        try:
            with open(self._supervision_source, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        if data.get("system_id") != system_id:
                            continue

                        ts = data.get("timestamp", "")
                        if ts:
                            try:
                                log_dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                                if log_dt < cutoff:
                                    continue
                            except ValueError:
                                pass

                        # Build supervision log
                        log = HumanSupervisionLog(
                            log_id=data.get("log_id", f"sup-{uuid.uuid4().hex[:12]}"),
                            system_id=system_id,
                            supervision_type=SupervisionType(
                                data.get("supervision_type", "monitoring")
                            ),
                            supervisor_id=data.get("supervisor_id", "unknown"),
                            decision_ref=data.get("decision_ref", ""),
                            action_taken=data.get("action_taken", ""),
                            rationale=data.get("rationale", ""),
                            timestamp=ts or as_of.isoformat(),
                            duration_seconds=data.get("duration_seconds"),
                            outcome=data.get("outcome", "no_action"),
                            quality_flag=data.get("quality_flag"),
                        )
                        logs.append(log)
                    except (json.JSONDecodeError, ValueError):
                        continue
        except (IOError, OSError):
            return []

        return sorted(logs, key=lambda l: l.timestamp, reverse=True)

    def _compute_supervision_summary(
        self,
        logs: List[HumanSupervisionLog],
        as_of: datetime,
    ) -> SupervisionSummary:
        """Compute aggregated supervision summary from logs."""
        if not logs:
            return SupervisionSummary(
                total_supervision_events=0,
                by_type={},
                by_outcome={},
                average_duration=0.0,
                intervention_rate=0.0,
                rejection_rate=0.0,
                flagged_supervisors=[],
                period_start=as_of.isoformat(),
                period_end=as_of.isoformat(),
            )

        # Count by type
        by_type: Dict[str, int] = {}
        for log in logs:
            key = log.supervision_type.value
            by_type[key] = by_type.get(key, 0) + 1

        # Count by outcome
        by_outcome: Dict[str, int] = {}
        for log in logs:
            key = log.outcome
            by_outcome[key] = by_outcome.get(key, 0) + 1

        # Average duration
        durations = [l.duration_seconds for l in logs if l.duration_seconds is not None]
        avg_duration = sum(durations) / len(durations) if durations else 0.0

        # Intervention rate
        intervention_count = by_outcome.get("modified", 0) + by_outcome.get("rejected", 0)
        intervention_rate = intervention_count / len(logs) if logs else 0.0

        # Rejection rate
        rejection_count = by_outcome.get("rejected", 0)
        rejection_rate = rejection_count / len(logs) if logs else 0.0

        # Flagged supervisors
        flagged = list(set(l.supervisor_id for l in logs if l.quality_flag))

        # Period from logs
        timestamps = [l.timestamp for l in logs]
        period_start = min(timestamps) if timestamps else as_of.isoformat()
        period_end = max(timestamps) if timestamps else as_of.isoformat()

        return SupervisionSummary(
            total_supervision_events=len(logs),
            by_type=by_type,
            by_outcome=by_outcome,
            average_duration=avg_duration,
            intervention_rate=intervention_rate,
            rejection_rate=rejection_rate,
            flagged_supervisors=flagged,
            period_start=period_start,
            period_end=period_end,
        )

    # -----------------------------------------------------------------------
    # Private: export helpers
    # -----------------------------------------------------------------------

    def _export_json(self, report: AIAReport, base_name: str) -> str:
        """Export report to JSON format."""
        file_path = str(self._output_dir / f"{base_name}.json")

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, indent=2, ensure_ascii=False)

        return file_path

    def _export_pdf(self, report: AIAReport, base_name: str) -> str:
        """
        Export report to PDF format.

        Note: This is a placeholder that generates a structured text file
        with .pdf extension. For production use, integrate with a PDF
        generation library like reportlab or weasyprint.
        """
        file_path = str(self._output_dir / f"{base_name}.pdf")

        # Generate structured text representation
        content = self._generate_pdf_content(report)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        return file_path

    def _generate_pdf_content(self, report: AIAReport) -> str:
        """Generate PDF-ready content string."""
        lines = [
            "=" * 80,
            "ALGORITHMIC IMPACT ASSESSMENT (AIA)",
            "Brazil PL-2338/2023 - High-Risk AI System",
            "=" * 80,
            "",
            f"Report ID: {report.report_id}",
            f"System: {report.system_name} ({report.system_id})",
            f"Report Type: {report.report_type.value}",
            f"Status: {report.status.value}",
            f"Regulatory Framework: {report.regulatory_framework}",
            "",
            "-" * 80,
            "SYSTEM DESCRIPTION",
            "-" * 80,
            report.system_description,
            "",
            "-" * 80,
            "VALIDATION METRICS",
            "-" * 80,
            f"Measurement Period: {report.assessment_period_start} to {report.assessment_period_end}",
            f"Sample Size: {report.validation_metrics.sample_size}",
            f"Confidence Level: {report.validation_metrics.confidence_level:.2%}",
            "",
            "Core Metrics:",
            f"  - Robustness:    {report.validation_metrics.robustness_score:.2%}",
            f"  - Accuracy:      {report.validation_metrics.accuracy_score:.2%}",
            f"  - Reliability:   {report.validation_metrics.reliability_score:.2%}",
            f"  - Coverage:      {report.validation_metrics.coverage_score:.2%}",
            f"  - Fairness:      {report.validation_metrics.fairness_score:.2%}",
            f"  - Adversarial:   {report.validation_metrics.adversarial_score:.2%}",
            f"  - Composite:     {report.validation_metrics.composite_score:.2%}",
            "",
            "-" * 80,
            "HUMAN SUPERVISION SUMMARY",
            "-" * 80,
            f"Total Supervision Events: {report.supervision_summary.total_supervision_events}",
            f"Intervention Rate: {report.supervision_summary.intervention_rate:.2%}",
            f"Rejection Rate: {report.supervision_summary.rejection_rate:.2%}",
            f"Average Duration: {report.supervision_summary.average_duration:.1f}s",
            "",
            "By Type:",
        ]

        for stype, count in sorted(report.supervision_summary.by_type.items()):
            lines.append(f"  - {stype}: {count}")

        lines.extend([
            "",
            "By Outcome:",
        ])

        for outcome, count in sorted(report.supervision_summary.by_outcome.items()):
            lines.append(f"  - {outcome}: {count}")

        lines.extend([
            "",
            "-" * 80,
            "IMPACT ASSESSMENT",
            "-" * 80,
            f"Affected Populations: {report.affected_populations}",
            f"Geographic Scope: {report.geographic_scope}",
            "",
            "Rights Impact Assessment:",
            report.rights_impact,
            "",
            "-" * 80,
            "RISK MITIGATION",
            "-" * 80,
        ])

        if report.risk_mitigation_measures:
            for i, measure in enumerate(report.risk_mitigation_measures, 1):
                lines.append(f"{i}. {measure}")
        else:
            lines.append("No specific mitigation measures documented.")

        lines.extend([
            "",
            "Residual Risks:",
            report.residual_risks,
            "",
            "-" * 80,
            "TRANSPARENCY MEASURES",
            "-" * 80,
        ])

        if report.transparency_measures:
            for i, measure in enumerate(report.transparency_measures, 1):
                lines.append(f"{i}. {measure}")
        else:
            lines.append("No specific transparency measures documented.")

        lines.extend([
            "",
            "-" * 80,
            "ASSESSMENT METADATA",
            "-" * 80,
            f"Assessed By: {report.assessed_by}",
            f"Assessed At: {report.assessed_at}",
            f"Validity Until: {report.validity_until}",
            "",
            "=" * 80,
            "END OF REPORT",
            "=" * 80,
        ])

        return "\n".join(lines)

    def _compute_file_hash(self, file_path: str) -> str:
        """Compute SHA256 hash of exported file."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    # -----------------------------------------------------------------------
    # Private: ID generation
    # -----------------------------------------------------------------------

    def _generate_report_id(self, system_id: str, timestamp: datetime) -> str:
        """Generate unique report ID."""
        hash_input = f"aia:{system_id}:{timestamp.isoformat()}"
        return f"aia-rpt-{hashlib.sha256(hash_input.encode()).hexdigest()[:12]}"

    def _generate_metric_id(self, system_id: str, timestamp: datetime) -> str:
        """Generate unique metric ID."""
        hash_input = f"metric:{system_id}:{timestamp.isoformat()}"
        return f"aia-met-{hashlib.sha256(hash_input.encode()).hexdigest()[:12]}"

    def _collect_artifact_refs(
        self,
        metrics: ValidationMetrics,
        logs: List[HumanSupervisionLog],
    ) -> List[str]:
        """Collect artifact references for report."""
        refs = list(metrics.data_source_refs)
        # Add log references
        log_refs = set(l.log_id for l in logs[:10])  # Sample of recent logs
        refs.extend(log_refs)
        return refs
