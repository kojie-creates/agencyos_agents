# coding: utf-8
# WQ-UNI-210
"""
runtime/compliance/eu_ai_act/art72_post_market_monitoring.py -- WQ-UNI-210

EU AI Act Article 72 post-market monitoring + Article 73 serious-incident
reporting engine.

Surfaces:
    - Plan registration (Art 72(3))
    - Telemetry collection with adapters for:
        * exception_analytics (WQ-UNI-166)
        * drift_detection (WQ-UNI-041)
        * EVF verification
        * generic deployer feedback / field reports
    - Serious-incident report assembly with 15-day Art-73 deadline
    - Art-9 review-trigger feedback channel (WQ-UNI-206)
    - Regulator-readable export (ART72MonitoringPackage)

Design constraints:
    - All outputs derive strictly from validated caller inputs (no inference).
    - All state transitions are deterministic and reproducible.
    - ImmutableEventLog is the system of record for all Art-72 events.
    - WQ-UNI-204: every append_event carries region and jurisdiction.
    - WQ-UNI-194: TelemetryRecord carries only a non-PII summary and
      payload_hash; raw payloads are never stored here.
    - WQ-UNI-191: plans and incident reports are superseded, never deleted.
    - Thread-safe: internal state protected by threading.RLock.

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 72
    - Regulation (EU) 2024/1689 (EU AI Act), Article 73
"""

from __future__ import annotations

import hashlib
import threading
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, TYPE_CHECKING

from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring_schema import (
    ART72MonitoringPackage,
    IncidentSeverity,
    MonitoringPlan,
    REPORTABLE_SEVERITIES,
    SeriousIncidentReport,
    TelemetryRecord,
    TelemetrySourceKind,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management import (
        ART9RiskManagementEngine,
    )
    from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management_schema import (
        RiskEntry,
    )
    from src.protocols.runtime.compliance.invariant.exception_analytics import ViolationPattern
    from src.protocols.runtime.diagnostics.drift_events import DriftReport

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


ART73_REPORTING_WINDOW_DAYS: int = 15


class ART72PostMarketMonitoringEngine:
    """
    EU AI Act Article 72 post-market monitoring engine.

    Responsibilities:
        register_monitoring_plan    Record (and supersede) Art 72(3) plan
        collect_telemetry           Base telemetry collector
        observe_exception_pattern   Adapter: WQ-UNI-166 ViolationPattern
        observe_drift               Adapter: WQ-UNI-041 DriftReport
        observe_evf_signal          Adapter: EVF deployability signals
        assemble_incident_report    Build Art-73 report with 15-day deadline
        supersede_incident_report   Apply WQ-UNI-191 supersede semantics
        mark_authority_notified     Record Art-73 notification
        trigger_art9_review         Fire Art-9 review trigger through hook
        generate_package            Regulator-readable export
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        provider_name: str,
        system_id: str,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        art9_engine: "ART9RiskManagementEngine | None" = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the Art-72 engine.

        Args:
            event_log:      ImmutableEventLog used for UCL event emission.
            provider_name:  Legal name of the AI system provider.
            system_id:      Identifier of the AI system under monitoring.
            region:         WQ-UNI-204 region binding (default "EU").
            jurisdiction:   WQ-UNI-204 jurisdiction binding (default "EU").
            art9_engine:    Optional Art-9 engine for review-trigger feedback.
            control_writer: Optional ControlViolationWriter for emitting violations.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
        """
        self._event_log = event_log
        self._provider_name = provider_name
        self._system_id = system_id
        self._region = region
        self._jurisdiction = jurisdiction
        self._art9_engine = art9_engine
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

        self._plans: list[MonitoringPlan] = []
        self._telemetry: list[TelemetryRecord] = []
        self._incidents: list[SeriousIncidentReport] = []
        self._review_triggers_fired: int = 0
        self._lock = threading.RLock()

    # -----------------------------------------------------------------------
    # Plan registration
    # -----------------------------------------------------------------------

    def register_monitoring_plan(
        self,
        data_collection_sources: tuple[TelemetrySourceKind, ...],
        collection_cadence: str,
        performance_metrics: tuple[str, ...],
        thresholds: tuple[tuple[str, float], ...],
        reportable_incident_types: tuple[str, ...],
        art9_feedback_channel: bool,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> MonitoringPlan:
        """
        Register (or supersede) the Art 72(3) post-market monitoring plan.

        If a plan is already active, the new plan supersedes it and the old
        entry is marked with `superseded_by`.

        Returns:
            The newly registered MonitoringPlan.
        """
        plan_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        plan = MonitoringPlan(
            plan_id=plan_id,
            ai_system_id=self._system_id,
            provider_name=self._provider_name,
            data_collection_sources=tuple(data_collection_sources),
            collection_cadence=collection_cadence,
            performance_metrics=tuple(performance_metrics),
            thresholds=tuple(thresholds),
            reportable_incident_types=tuple(reportable_incident_types),
            art9_feedback_channel=art9_feedback_channel,
            created_at=created_at,
            superseded_by=None,
            entry_hash="",
        )
        plan = replace(plan, entry_hash=_hash_dataclass(plan))

        with self._lock:
            # Supersede the currently-active plan, if any
            for i, existing in enumerate(self._plans):
                if existing.superseded_by is None:
                    self._plans[i] = replace(existing, superseded_by=plan_id)
                    break
            self._plans.append(plan)

        self._emit_ucl_event(
            event_type="art72_plan_registered",
            payload={
                "plan_id": plan_id,
                "sources": [s.value for s in plan.data_collection_sources],
                "cadence": collection_cadence,
                "metrics": list(plan.performance_metrics),
                "art9_feedback_channel": art9_feedback_channel,
                "entry_hash": plan.entry_hash,
            },
            trace_id=trace_id or f"art72-plan-{plan_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return plan

    # -----------------------------------------------------------------------
    # Telemetry collection
    # -----------------------------------------------------------------------

    def collect_telemetry(
        self,
        source: TelemetrySourceKind,
        summary: str,
        severity: float,
        payload_hash: str,
        trace_id: str,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> TelemetryRecord:
        """
        Collect a single telemetry record.

        Args:
            source:        TelemetrySourceKind producing the record.
            summary:       Non-PII summary string (WQ-UNI-194).
            severity:      Normalized severity in [0.0, 1.0].
            payload_hash:  SHA-256 hex anchor to external payload store.
            trace_id:      Causal trace id.
            turn_number:   Turn number for UCL event emission.
            sequence:      Sequence number for UCL event emission.

        Returns:
            The newly created TelemetryRecord.

        Raises:
            ValueError: on empty summary, empty payload_hash, severity outside
                [0.0, 1.0], or empty trace_id.
        """
        if not summary:
            raise ValueError("TelemetryRecord.summary must be non-empty")
        if not payload_hash:
            raise ValueError("TelemetryRecord.payload_hash must be non-empty")
        if not trace_id:
            raise ValueError("TelemetryRecord.trace_id must be non-empty")
        if not 0.0 <= severity <= 1.0:
            raise ValueError(
                f"TelemetryRecord.severity must be in [0.0, 1.0], got {severity}"
            )

        record_id = str(uuid.uuid4())
        observed_at = datetime.now(timezone.utc).isoformat()

        record = TelemetryRecord(
            record_id=record_id,
            source=source,
            observed_at=observed_at,
            summary=summary,
            severity=severity,
            payload_hash=payload_hash,
            trace_id=trace_id,
            entry_hash="",
        )
        record = replace(record, entry_hash=_hash_dataclass(record))

        with self._lock:
            self._telemetry.append(record)

        self._emit_ucl_event(
            event_type="art72_telemetry_collected",
            payload={
                "record_id": record_id,
                "source": source.value,
                "severity": severity,
                "payload_hash": payload_hash,
                "entry_hash": record.entry_hash,
            },
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        return record

    # -----------------------------------------------------------------------
    # Adapters -- external-surface observers
    # -----------------------------------------------------------------------

    def observe_exception_pattern(
        self,
        pattern: "ViolationPattern",
        trace_id: str,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> TelemetryRecord:
        """
        Adapter: convert a WQ-UNI-166 ViolationPattern into a TelemetryRecord.

        Severity is derived from the pattern's escalation state:
            EXHAUSTED        -> 1.0
            ELEVATED / flags -> 0.6
            otherwise        -> 0.3
        """
        flags = tuple(pattern.flags) if pattern.flags else ()
        escalation_name = str(getattr(pattern.escalation_state, "name", "")).upper()
        if escalation_name == "EXHAUSTED":
            severity = 1.0
        elif escalation_name == "ELEVATED" or flags:
            severity = 0.6
        else:
            severity = 0.3

        summary = (
            f"exception_pattern control={pattern.control_id} "
            f"violation={pattern.violation_id} "
            f"count={pattern.exception_count} flags={list(flags)}"
        )
        payload_hash = hashlib.sha256(summary.encode("utf-8")).hexdigest()

        return self.collect_telemetry(
            source=TelemetrySourceKind.EXCEPTION_ANALYTICS,
            summary=summary,
            severity=severity,
            payload_hash=payload_hash,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

    def observe_drift(
        self,
        drift_report: "DriftReport",
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> TelemetryRecord:
        """
        Adapter: convert a WQ-UNI-041 DriftReport into a TelemetryRecord.

        Severity: 0.8 if drift_detected else 0.1.
        """
        severity = 0.8 if drift_report.drift_detected else 0.1
        summary = (
            f"drift_report report_id={drift_report.report_id} "
            f"baseline_id={drift_report.baseline_id} "
            f"detected={drift_report.drift_detected} "
            f"events={len(drift_report.drift_events)}"
        )
        payload_hash = hashlib.sha256(summary.encode("utf-8")).hexdigest()

        return self.collect_telemetry(
            source=TelemetrySourceKind.DRIFT_DETECTION,
            summary=summary,
            severity=severity,
            payload_hash=payload_hash,
            trace_id=trace_id or drift_report.trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

    def observe_evf_signal(
        self,
        verification_status: str,
        severity: float,
        trace_id: str,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> TelemetryRecord:
        """
        Adapter: record an EVF verification signal as a TelemetryRecord.

        Args:
            verification_status: Short status label (e.g. "passed", "degraded",
                                 "failed"). Caller-provided, no inference.
            severity:            0.0 - 1.0 severity.
            trace_id:            Causal trace id.
        """
        summary = f"evf_verification status={verification_status}"
        payload_hash = hashlib.sha256(summary.encode("utf-8")).hexdigest()

        return self.collect_telemetry(
            source=TelemetrySourceKind.EVF_VERIFICATION,
            summary=summary,
            severity=severity,
            payload_hash=payload_hash,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

    # -----------------------------------------------------------------------
    # Incident report assembly (Art 73)
    # -----------------------------------------------------------------------

    def assemble_incident_report(
        self,
        incident_type: str,
        description: str,
        circumstances: str,
        corrective_actions: str,
        severity: IncidentSeverity,
        detected_at: str | None = None,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> SeriousIncidentReport:
        """
        Assemble an Art-73 serious-incident report.

        The reportable_deadline is computed as detected_at + 15 days
        (ART73_REPORTING_WINDOW_DAYS) when severity is in
        REPORTABLE_SEVERITIES; otherwise it is the empty string.

        Args:
            incident_type:        Short canonical incident category label.
            description:          Human-readable description.
            circumstances:        Circumstances in which the incident occurred.
            corrective_actions:   Corrective actions taken (may be "" initially).
            severity:             IncidentSeverity classification.
            detected_at:          Optional caller-supplied ISO8601 UTC detection
                                  timestamp. Defaults to now(UTC) for determinism
                                  only when the caller does not supply one.
            trace_id:             Optional causal trace id.

        Returns:
            The newly assembled SeriousIncidentReport.

        Raises:
            ValueError: on empty incident_type, description, or circumstances.
        """
        if not incident_type:
            raise ValueError("incident_type must be non-empty")
        if not description:
            raise ValueError("description must be non-empty")
        if not circumstances:
            raise ValueError("circumstances must be non-empty")

        report_id = str(uuid.uuid4())
        detected = detected_at or datetime.now(timezone.utc).isoformat()

        if severity in REPORTABLE_SEVERITIES:
            deadline = _compute_reportable_deadline(detected)
        else:
            deadline = ""

        report = SeriousIncidentReport(
            report_id=report_id,
            ai_system_id=self._system_id,
            provider_name=self._provider_name,
            incident_type=incident_type,
            description=description,
            circumstances=circumstances,
            corrective_actions=corrective_actions,
            severity=severity,
            detected_at=detected,
            reportable_deadline=deadline,
            notified_authority=False,
            superseded_by=None,
            entry_hash="",
        )
        report = replace(report, entry_hash=_hash_dataclass(report))

        with self._lock:
            self._incidents.append(report)

        self._emit_ucl_event(
            event_type="art73_incident_reported",
            payload={
                "report_id": report_id,
                "incident_type": incident_type,
                "severity": severity.value,
                "detected_at": detected,
                "reportable_deadline": deadline,
                "entry_hash": report.entry_hash,
            },
            trace_id=trace_id or f"art73-incident-{report_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        # Emit violation when incident is reportable (serious incident)
        if severity in REPORTABLE_SEVERITIES and self._control_writer:
            self._emit_violation(report_id, incident_type, severity, detected)

        return report

    def supersede_incident_report(
        self,
        old_report_id: str,
        *,
        corrective_actions: str | None = None,
        severity: IncidentSeverity | None = None,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> SeriousIncidentReport:
        """
        Supersede an incident report (WQ-UNI-191). The old entry is marked
        with `superseded_by`; a new entry carries the updated fields.

        Only `corrective_actions` and `severity` are updatable. All other
        fields are copied from the old entry.

        Raises:
            ValueError: if old_report_id is not found or already superseded.
        """
        old = self._find_active_incident(old_report_id)
        new_id = str(uuid.uuid4())

        new_severity = severity if severity is not None else old.severity
        new_corrective = (
            corrective_actions if corrective_actions is not None else old.corrective_actions
        )
        # If severity crossed into REPORTABLE_SEVERITIES we recompute the
        # deadline from the (unchanged) detected_at. If it dropped out, we
        # clear it.
        if new_severity in REPORTABLE_SEVERITIES:
            deadline = old.reportable_deadline or _compute_reportable_deadline(
                old.detected_at
            )
        else:
            deadline = ""

        new_report = replace(
            old,
            report_id=new_id,
            corrective_actions=new_corrective,
            severity=new_severity,
            reportable_deadline=deadline,
            superseded_by=None,
            entry_hash="",
        )
        new_report = replace(new_report, entry_hash=_hash_dataclass(new_report))

        with self._lock:
            for i, existing in enumerate(self._incidents):
                if existing.report_id == old_report_id and existing.superseded_by is None:
                    self._incidents[i] = replace(existing, superseded_by=new_id)
                    break
            self._incidents.append(new_report)

        self._emit_ucl_event(
            event_type="art72_incident_superseded",
            payload={
                "old_report_id": old_report_id,
                "new_report_id": new_id,
                "severity": new_severity.value,
                "reportable_deadline": deadline,
                "entry_hash": new_report.entry_hash,
            },
            trace_id=trace_id or f"art72-supersede-{new_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return new_report

    def mark_authority_notified(
        self,
        report_id: str,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> SeriousIncidentReport:
        """
        Record that the competent market-surveillance authority has been
        notified. Supersedes the current entry and sets
        `notified_authority=True` on the successor.
        """
        old = self._find_active_incident(report_id)
        new_id = str(uuid.uuid4())

        new_report = replace(
            old,
            report_id=new_id,
            notified_authority=True,
            superseded_by=None,
            entry_hash="",
        )
        new_report = replace(new_report, entry_hash=_hash_dataclass(new_report))

        with self._lock:
            for i, existing in enumerate(self._incidents):
                if existing.report_id == report_id and existing.superseded_by is None:
                    self._incidents[i] = replace(existing, superseded_by=new_id)
                    break
            self._incidents.append(new_report)

        self._emit_ucl_event(
            event_type="art72_authority_notified",
            payload={
                "old_report_id": report_id,
                "new_report_id": new_id,
                "entry_hash": new_report.entry_hash,
            },
            trace_id=trace_id or f"art72-notified-{new_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return new_report

    # -----------------------------------------------------------------------
    # Art-9 review trigger feedback channel
    # -----------------------------------------------------------------------

    def trigger_art9_review(
        self,
        signal_type: str,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> "RiskEntry | None":
        """
        Fire an Art-9 review trigger via the registered callback.

        Returns the RiskEntry produced by the Art-9 callback, or None if no
        Art-9 engine is wired or the callback returned None.

        Every fire is ownership-bound: a UCL event is emitted regardless of
        callback outcome.
        """
        with self._lock:
            self._review_triggers_fired += 1

        result = None
        if self._art9_engine is not None:
            result = self._art9_engine.trigger_review(
                signal_type=signal_type,
                trace_id=trace_id or f"art72-to-art9-{signal_type}",
                turn_number=turn_number,
                sequence=sequence,
            )

        self._emit_ucl_event(
            event_type="art9_review_triggered_from_art72",
            payload={
                "signal_type": signal_type,
                "risk_entry_created": result is not None,
                "risk_id": result.risk_id if result is not None else "",
            },
            trace_id=trace_id or f"art72-to-art9-{signal_type}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return result

    # -----------------------------------------------------------------------
    # Package generation
    # -----------------------------------------------------------------------

    def generate_package(
        self,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> ART72MonitoringPackage:
        """
        Produce a regulator-readable ART72MonitoringPackage snapshot.
        """
        with self._lock:
            active_plan: Optional[MonitoringPlan] = None
            for plan in reversed(self._plans):
                if plan.superseded_by is None:
                    active_plan = plan
                    break

            active_incidents = tuple(
                i for i in self._incidents if i.superseded_by is None
            )

            # Tally telemetry by source label
            counts: dict[str, int] = {}
            for rec in self._telemetry:
                counts[rec.source.value] = counts.get(rec.source.value, 0) + 1
            telemetry_summary = tuple(sorted(counts.items()))

            review_fired = self._review_triggers_fired

        package = ART72MonitoringPackage(
            package_id=str(uuid.uuid4()),
            provider_name=self._provider_name,
            system_id=self._system_id,
            monitoring_plan=active_plan,
            telemetry_summary=telemetry_summary,
            active_incidents=active_incidents,
            review_triggers_fired=review_fired,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

        self._emit_ucl_event(
            event_type="art72_package_generated",
            payload={
                "package_id": package.package_id,
                "active_incidents": len(active_incidents),
                "telemetry_sources": [s for s, _ in telemetry_summary],
                "review_triggers_fired": review_fired,
            },
            trace_id=trace_id or f"art72-package-{self._system_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return package

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _find_active_incident(self, report_id: str) -> SeriousIncidentReport:
        with self._lock:
            for report in reversed(self._incidents):
                if report.report_id == report_id and report.superseded_by is None:
                    return report
        raise ValueError(
            f"Incident report {report_id} not found or already superseded"
        )

    def _emit_violation(
        self,
        report_id: str,
        incident_type: str,
        severity: IncidentSeverity,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 72 reportable incident."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-030",
            rule_id="art72-reportable-incident",
            actor_id=self._system_id,
            violation_type="art72_post_market_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-72 engine emission",
        )
        trace_id = f"art72-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def _emit_ucl_event(
        self,
        event_type: str,
        payload: dict,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> None:
        enriched = {
            "event_family": "art72_post_market_monitoring",
            "system_id": self._system_id,
            "provider_name": self._provider_name,
        }
        enriched.update(payload)

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=enriched,
            region=self._region,
            jurisdiction=self._jurisdiction,
        )


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _compute_reportable_deadline(detected_at_iso: str) -> str:
    """
    Compute the Art-73 reportable deadline = detected_at + 15 days (UTC).

    Expects ISO8601 UTC input; returns ISO8601 UTC.
    """
    detected = datetime.fromisoformat(detected_at_iso)
    if detected.tzinfo is None:
        detected = detected.replace(tzinfo=timezone.utc)
    deadline = detected + timedelta(days=ART73_REPORTING_WINDOW_DAYS)
    return deadline.isoformat()


def _hash_dataclass(obj: object) -> str:
    """SHA-256 hex of str(obj) for tamper-evidence."""
    return hashlib.sha256(str(obj).encode("utf-8")).hexdigest()
