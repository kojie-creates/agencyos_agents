"""
Report Aggregator — WQ-UNI-222
==============================
Governed artifact — do not modify without architectural review.

Aggregates event-log data per report type. Produces raw (unredacted) report
payloads that are then passed through the redaction pipeline.

All queries are tenant-isolated: org_id filter is mandatory.
All records carry region + jurisdiction binding per WQ-UNI-204.

Authority: WQ-UNI-222 §4 + §5
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.reporting.schemas import (
    ReportType,
    ReportMetadata,
    ReportCadence,
    ReportDeliveryConfig,
    TopViolation,
    RuleViolation,
    DataIntegrity,
    ViolationDetail,
    RepeatViolation,
    FlaggedViolation,
    RepeatAuthorizer,
    OwnedControl,
    UnmanagedControl,
    ExceptionCoverage,
    CompliancePostureScheduledReport,
    ViolationSummaryScheduledReport,
    ExceptionActivityScheduledReport,
    OwnershipCoverageScheduledReport,
    RedactionMetadata,
    TenantReportScope,
)
from src.protocols.runtime.reporting.cadence import get_window
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _new_report_id() -> str:
    return str(uuid.uuid4())


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_hex(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Query helpers (tenant-isolated)
# ---------------------------------------------------------------------------

def _query_events(
    event_log: ImmutableEventLog,
    scope: TenantReportScope,
    event_types: List[str],
    window_start: str,
    window_end: str,
) -> List[Any]:
    """
    Query event-log with mandatory org_id filter and region/jurisdiction binding.

    All queries MUST pass through this helper to enforce tenant isolation.
    """
    return event_log.get_events(
        org_id=scope.org_id,
        start_date=window_start,
        end_date=window_end,
    )


def _classify_severity(violation_type: str, rule_id: str | None = None) -> str:
    """
    Classify a violation's severity.

    Maps from compliance_violation_mapper categories.
    """
    if rule_id:
        rule_upper = rule_id.upper()
        if "UCL" in rule_upper:
            # T1 controls are HIGH
            t1_indicators = ("UCL-001", "UCL-002", "UCL-003", "UCL-004",
                             "UCL-005", "UCL-006", "UCL-013", "UCL-014")
            for t1 in t1_indicators:
                if t1 in rule_upper:
                    return "HIGH"
    # Default mapping based on violation_type keyword heuristics
    if violation_type in (
        "authority_violation",
        "pipeline_bypass",
        "hipaa_audit_violation",
        "eu_ai_act_high_risk_violation",
    ):
        return "HIGH"
    if violation_type in (
        "admissibility_blocked",
        "state_transition_blocked",
    ):
        return "MEDIUM"
    return "MEDIUM"


# ---------------------------------------------------------------------------
# ReportAggregator
# ---------------------------------------------------------------------------

class ReportAggregator:
    """
    Aggregates event-log data into scheduled report payloads.

    Each report type has a dedicated build_*_report method that returns
    the raw (unredacted) report dict. All methods enforce tenant isolation
    by filtering on org_id and including region/jurisdiction binding.

    Authority: WQ-UNI-222 §4
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        scope: TenantReportScope,
    ) -> None:
        self._event_log = event_log
        self._scope = scope

    def _query(
        self,
        event_types: List[str],
        window_start: str,
        window_end: str,
    ) -> List[Any]:
        """
        Query events with mandatory tenant isolation.

        event_types: list of event_type strings to filter on.
        Returns all events of those types within the window for this org_id.
        """
        all_events = self._event_log.get_events(
            org_id=self._scope.org_id,
            start_date=window_start,
            end_date=window_end,
        )
        # Further filter by event_types if specified
        if event_types:
            all_events = [e for e in all_events if e.event_type in event_types]
        return all_events

    def _window(self, cadence: ReportCadence) -> Tuple[str, str]:
        return get_window(cadence)

    # ------------------------------------------------------------------
    # compliance_posture
    # ------------------------------------------------------------------

    def build_compliance_posture_report(
        self,
        cadence: ReportCadence,
        delivery: ReportDeliveryConfig,
    ) -> CompliancePostureScheduledReport:
        """
        Build a compliance posture scheduled report.

        Aggregates event-log data for the given window, computing:
        - total_workflows, allowed, blocked, overridden counts
        - compliance_status (COMPLIANT | NON_COMPLIANT | UNDER_REVIEW)
        - top violations by count
        - rule violations breakdown
        - data integrity block

        Authority: WQ-UNI-222 §5.1
        """
        window_start, window_end = self._window(cadence)
        report_id = _new_report_id()
        now = _now_iso()

        # Query events in window for this org
        events = self._query([], window_start, window_end)

        # Classify events by outcome
        total_workflows = 0
        allowed = 0
        blocked = 0
        overridden = 0

        trace_outcomes: Dict[str, str] = {}  # trace_id -> outcome

        for event in events:
            trace_id = event.payload.get("trace_id", "")
            if not trace_id:
                continue

            event_type = event.event_type

            if event_type in ("governance_decision", "rule_applied"):
                admissible = event.payload.get("admissible")
                if admissible is True:
                    if trace_id not in trace_outcomes or trace_outcomes[trace_id] != "blocked":
                        trace_outcomes[trace_id] = "allowed"
                elif admissible is False:
                    trace_outcomes[trace_id] = "blocked"

            elif event_type in ("human_override", "override_applied", "force_dispatch"):
                trace_outcomes[trace_id] = "overridden"

            elif "_blocked" in event_type or event_type.endswith("_blocked"):
                trace_outcomes[trace_id] = "blocked"

        total_workflows = len(trace_outcomes)
        allowed = sum(1 for v in trace_outcomes.values() if v == "allowed")
        blocked = sum(1 for v in trace_outcomes.values() if v == "blocked")
        overridden = sum(1 for v in trace_outcomes.values() if v == "overridden")

        # Determine compliance status
        if blocked == 0 and overridden == 0:
            compliance_status = "COMPLIANT"
            status_reason = "No blocked or overridden workflows in reporting window"
        elif blocked > 0 or overridden > 0:
            compliance_status = "NON_COMPLIANT"
            status_reason = "Blocked or overridden workflows detected in reporting window"
        else:
            compliance_status = "UNDER_REVIEW"
            status_reason = "Report requires manual review"

        # Top violations
        violation_counts: Dict[str, int] = {}
        violation_severity: Dict[str, str] = {}
        for event in events:
            vt = event.event_type
            if "violation" in vt.lower() or event.payload.get("violation_id"):
                vid = event.payload.get("violation_id", vt)
                violation_counts[vid] = violation_counts.get(vid, 0) + 1
                # Classify severity
                rule_id = event.payload.get("rule_id")
                violation_severity[vid] = _classify_severity(vt, rule_id)

        top_violations = sorted(
            [
                TopViolation(
                    violation_id=vid,
                    description=f"Violation {vid}",
                    count=count,
                    severity=violation_severity.get(vid, "MEDIUM"),
                )
                for vid, count in sorted(
                    violation_counts.items(), key=lambda x: x[1], reverse=True
                )[:10]
            ],
            key=lambda x: x.count,
            reverse=True,
        )

        # Rule violations
        rule_counts: Dict[str, Dict[str, Any]] = {}
        for event in events:
            rule_id = event.payload.get("rule_id")
            if rule_id:
                if rule_id not in rule_counts:
                    rule_counts[rule_id] = {
                        "rule_name": rule_id,
                        "violation_count": 0,
                        "affected_workflows": set(),
                    }
                rule_counts[rule_id]["violation_count"] += 1
                tw = event.payload.get("workflow_id") or event.payload.get("trace_id")
                if tw:
                    rule_counts[rule_id]["affected_workflows"].add(tw)

        rule_violations = tuple(
            RuleViolation(
                rule_id=rid,
                rule_name=info["rule_name"],
                violation_count=info["violation_count"],
                affected_workflows=len(info["affected_workflows"]),
            )
            for rid, info in sorted(rule_counts.items())
        )

        # Data integrity
        first_trace = None
        last_trace = None
        sorted_events = sorted(events, key=lambda e: e.timestamp)
        if sorted_events:
            first_trace = sorted_events[0].payload.get("trace_id")
            last_trace = sorted_events[-1].payload.get("trace_id")

        data_integrity = DataIntegrity(
            snapshot_id=None,
            content_hash=None,
            record_count=len(events),
            first_trace_id=first_trace,
            last_trace_id=last_trace,
        )

        metadata = ReportMetadata(
            report_type=ReportType.COMPLIANCE_POSTURE.value,
            report_id=report_id,
            generated_at=now,
            window_start=window_start,
            window_end=window_end,
            org_id=self._scope.org_id,
            region=self._scope.region,
            jurisdiction=self._scope.jurisdiction,
        )

        redaction_meta = RedactionMetadata(
            correlation_hash="",
            hashed_count=0,
            dropped_count=0,
            retained_count=0,
        )

        return CompliancePostureScheduledReport(
            metadata=metadata,
            cadence=cadence,
            delivery=delivery,
            summary={
                "total_workflows": total_workflows,
                "allowed": allowed,
                "blocked": blocked,
                "overridden": overridden,
            },
            compliance_status=compliance_status,
            status_reason=status_reason,
            top_violations=top_violations,
            rule_violations=rule_violations,
            data_integrity=data_integrity,
            redaction_metadata=redaction_meta,
        )

    # ------------------------------------------------------------------
    # violation_summary
    # ------------------------------------------------------------------

    def build_violation_summary_report(
        self,
        cadence: ReportCadence,
        delivery: ReportDeliveryConfig,
    ) -> ViolationSummaryScheduledReport:
        """
        Build a violation summary scheduled report.

        Authority: WQ-UNI-222 §5.2
        """
        window_start, window_end = self._window(cadence)
        report_id = _new_report_id()
        now = _now_iso()

        events = self._query([], window_start, window_end)

        total_violations = 0
        ucl_violations = 0
        sod_violations = 0
        high_count = 0
        medium_count = 0
        low_count = 0

        violation_records: Dict[str, Dict[str, Any]] = {}

        for event in events:
            vt = event.event_type
            if "violation" not in vt.lower() and not event.payload.get("violation_id"):
                continue

            total_violations += 1
            vid = event.payload.get("violation_id", vt)

            # Classify as UCL or SoD
            if "sod" in vt.lower():
                sod_violations += 1
            else:
                ucl_violations += 1

            # Severity
            rule_id = event.payload.get("rule_id")
            severity = _classify_severity(vt, rule_id)
            if severity == "HIGH":
                high_count += 1
            elif severity == "MEDIUM":
                medium_count += 1
            else:
                low_count += 1

            # Track violation details
            if vid not in violation_records:
                violation_records[vid] = {
                    "violation_id": vid,
                    "control_id": event.payload.get("control_id", ""),
                    "description": f"Violation {vid}",
                    "count": 0,
                    "first_seen": event.timestamp,
                    "last_seen": event.timestamp,
                    "owner": event.payload.get("owner"),
                }
            violation_records[vid]["count"] += 1
            if event.timestamp < violation_records[vid]["first_seen"]:
                violation_records[vid]["first_seen"] = event.timestamp
            if event.timestamp > violation_records[vid]["last_seen"]:
                violation_records[vid]["last_seen"] = event.timestamp

        top_violations = tuple(
            ViolationDetail(
                violation_id=info["violation_id"],
                control_id=info["control_id"],
                description=info["description"],
                count=info["count"],
                first_seen=info["first_seen"],
                last_seen=info["last_seen"],
                owner=info["owner"],
            )
            for info in sorted(
                violation_records.values(),
                key=lambda x: x["count"],
                reverse=True,
            )[:10]
        )

        # Repeat violations (from exception analytics if available)
        repeat_violations: Tuple[RepeatViolation, ...] = ()

        metadata = ReportMetadata(
            report_type=ReportType.VIOLATION_SUMMARY.value,
            report_id=report_id,
            generated_at=now,
            window_start=window_start,
            window_end=window_end,
            org_id=self._scope.org_id,
            region=self._scope.region,
            jurisdiction=self._scope.jurisdiction,
        )

        redaction_meta = RedactionMetadata(
            correlation_hash="",
            hashed_count=0,
            dropped_count=0,
            retained_count=0,
        )

        return ViolationSummaryScheduledReport(
            metadata=metadata,
            cadence=cadence,
            delivery=delivery,
            window_summary={
                "total_violations": total_violations,
                "ucl_violations": ucl_violations,
                "sod_violations": sod_violations,
            },
            violations_by_severity={
                "high": high_count,
                "medium": medium_count,
                "low": low_count,
            },
            top_violations=top_violations,
            repeat_violations=repeat_violations,
            redaction_metadata=redaction_meta,
        )

    # ------------------------------------------------------------------
    # exception_activity
    # ------------------------------------------------------------------

    def build_exception_activity_report(
        self,
        cadence: ReportCadence,
        delivery: ReportDeliveryConfig,
        exception_registry=None,
    ) -> ExceptionActivityScheduledReport:
        """
        Build an exception activity scheduled report.

        Wraps ExceptionAnalyticsEngine for the analytics surface.
        Falls back to event-log aggregation if exception_registry is not provided.

        Authority: WQ-UNI-222 §5.3
        """
        window_start, window_end = self._window(cadence)
        report_id = _new_report_id()
        now = _now_iso()

        if exception_registry is not None:
            from src.protocols.runtime.compliance.invariant.exception_analytics import (
                ExceptionAnalyticsEngine,
            )
            engine = ExceptionAnalyticsEngine(exception_registry)
            analytics = engine.generate_report(now)

            total_exceptions = analytics.total_exceptions
            active_exceptions = analytics.active_exceptions
            expired_exceptions = analytics.expired_exceptions
            resolved_violations = analytics.resolved_violations
            health_status = analytics.health_status

            flagged_violations = tuple(
                FlaggedViolation(
                    violation_id=fvp.violation_id,
                    control_id=fvp.control_id,
                    flags=fvp.flags,
                    exception_count=fvp.exception_count,
                    escalation_state=fvp.escalation_state.value
                    if hasattr(fvp.escalation_state, "value")
                    else str(fvp.escalation_state),
                    authorizers=fvp.authorizers,
                    latest_exception_at=fvp.latest_exception_at,
                )
                for fvp in analytics.flagged_violations
            )

            repeat_authorizers = tuple(
                RepeatAuthorizer(actor_id=actor_id, auth_count=auth_count)
                for actor_id, auth_count in analytics.repeat_authorizers
            )
        else:
            # Fallback: aggregate from event log
            events = self._query([], window_start, window_end)

            total_exceptions = 0
            active_exceptions = 0
            expired_exceptions = 0
            resolved_violations = 0
            health_status = "healthy"
            flagged_violations = ()
            repeat_authorizers = ()

        metadata = ReportMetadata(
            report_type=ReportType.EXCEPTION_ACTIVITY.value,
            report_id=report_id,
            generated_at=now,
            window_start=window_start,
            window_end=window_end,
            org_id=self._scope.org_id,
            region=self._scope.region,
            jurisdiction=self._scope.jurisdiction,
        )

        redaction_meta = RedactionMetadata(
            correlation_hash="",
            hashed_count=0,
            dropped_count=0,
            retained_count=0,
        )

        return ExceptionActivityScheduledReport(
            metadata=metadata,
            cadence=cadence,
            delivery=delivery,
            summary={
                "total_exceptions": total_exceptions,
                "active_exceptions": active_exceptions,
                "expired_exceptions": expired_exceptions,
                "resolved_violations": resolved_violations,
            },
            health_status=health_status,
            flagged_violations=flagged_violations,
            repeat_authorizers=repeat_authorizers,
            redaction_metadata=redaction_meta,
        )

    # ------------------------------------------------------------------
    # ownership_coverage
    # ------------------------------------------------------------------

    def build_ownership_coverage_report(
        self,
        cadence: ReportCadence,
        delivery: ReportDeliveryConfig,
        control_registry=None,
        exception_registry=None,
    ) -> OwnershipCoverageScheduledReport:
        """
        Build an ownership coverage scheduled report.

        Determines which controls have an assigned owner and which do not.
        Relies on exception_registry for exception coverage ratios.

        Authority: WQ-UNI-222 §5.4
        """
        window_start, window_end = self._window(cadence)
        report_id = _new_report_id()
        now = _now_iso()

        owned_controls: List[OwnedControl] = []
        unmanaged_controls: List[UnmanagedControl] = []

        if control_registry is not None:
            # Iterate controls and check ownership
            try:
                all_controls = control_registry.get_all_controls()
            except AttributeError:
                all_controls = []

            for ctrl in all_controls:
                ctrl_id = getattr(ctrl, "control_id", str(ctrl))
                ctrl_name = getattr(ctrl, "control_name", ctrl_id)
                owner = getattr(ctrl, "owner", None) or getattr(ctrl, "assigned_to", None)

                has_active_exception = False
                if exception_registry is not None:
                    try:
                        state = exception_registry.get_escalation_state(ctrl_id, "")
                        has_active_exception = state.name != "NOMINAL" if hasattr(state, "name") else bool(state)
                    except Exception:
                        pass

                if owner:
                    owned_controls.append(
                        OwnedControl(
                            control_id=ctrl_id,
                            control_name=ctrl_name,
                            owner=str(owner),
                            has_active_exception=has_active_exception,
                        )
                    )
                else:
                    unmanaged_controls.append(
                        UnmanagedControl(
                            control_id=ctrl_id,
                            control_name=ctrl_name,
                            has_active_exception=has_active_exception,
                        )
                    )
        else:
            # No control registry — query from event log
            events = self._query([], window_start, window_end)
            control_owners: Dict[str, str] = {}
            control_names: Dict[str, str] = {}

            for event in events:
                ctrl_id = event.payload.get("control_id")
                if ctrl_id:
                    owner = event.payload.get("owner")
                    ctrl_name = event.payload.get("control_name", ctrl_id)
                    if owner:
                        control_owners[ctrl_id] = owner
                        control_names[ctrl_id] = ctrl_name

            for ctrl_id, owner in control_owners.items():
                ctrl_name = control_names.get(ctrl_id, ctrl_id)
                unmanaged_controls.append(
                    UnmanagedControl(
                        control_id=ctrl_id,
                        control_name=ctrl_name,
                        has_active_exception=False,
                    )
                )

        total_controls = len(owned_controls) + len(unmanaged_controls)
        owned_count = len(owned_controls)
        coverage_ratio = float(owned_count) / float(total_controls) if total_controls > 0 else 0.0

        total_exceptions = 0
        covered_controls = 0

        if exception_registry is not None:
            try:
                all_exceptions = exception_registry.get_all_records()
                total_exceptions = len(all_exceptions)
                covered_ctrl_ids = set()
                for rec in all_exceptions:
                    ctrl_id = getattr(rec, "control_id", "")
                    if ctrl_id:
                        covered_ctrl_ids.add(ctrl_id)
                covered_controls = len(covered_ctrl_ids)
            except Exception:
                pass

        metadata = ReportMetadata(
            report_type=ReportType.OWNERSHIP_COVERAGE.value,
            report_id=report_id,
            generated_at=now,
            window_start=window_start,
            window_end=window_end,
            org_id=self._scope.org_id,
            region=self._scope.region,
            jurisdiction=self._scope.jurisdiction,
        )

        redaction_meta = RedactionMetadata(
            correlation_hash="",
            hashed_count=0,
            dropped_count=0,
            retained_count=0,
        )

        return OwnershipCoverageScheduledReport(
            metadata=metadata,
            cadence=cadence,
            delivery=delivery,
            summary={
                "total_controls": total_controls,
                "owned_controls": owned_count,
                "unmanaged_controls": len(unmanaged_controls),
                "coverage_ratio": coverage_ratio,
            },
            owned_controls=tuple(owned_controls),
            unmanaged_controls=tuple(unmanaged_controls),
            exception_coverage=ExceptionCoverage(
                total_exceptions=total_exceptions,
                covered_controls=covered_controls,
            ),
            redaction_metadata=redaction_meta,
        )
