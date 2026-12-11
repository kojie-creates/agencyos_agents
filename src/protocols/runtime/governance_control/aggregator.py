"""
Governance Control Plane — State Aggregator — WQ-286.

Read-only aggregation layer that pulls state from existing runtime stores:
  - governance_monitor (MonitoringSnapshot, MonitoringAlert)
  - enforcement.outcome_store (ExecutionOutcomeRecord)
  - governance.override_store (OverrideRequest)
  - governance_change.change_store (ChangeProposal, VersionedChange)
  - sod.violation_log (SoDViolationRecord via event log)

This module introduces NO new governance logic. It only reads and folds
existing data into the GovernanceControlState schema.

Design constraints:
    - Constructor injection only — no module-level singletons.
    - All dependencies are wrapped behind interfaces that return plain Python types.
    - No I/O in this module (stores handle their own persistence).
    - Thread safety is the responsibility of the underlying stores.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

from ..governance.override_request import OverrideStatus
from ..governance_monitor.schema import AlertSeverity
from .schema import (
    ActiveOverride,
    ActiveViolation,
    GovernanceControlState,
    OrgPostureSummary,
    OrgRiskLevel,
    ViolationSeverity,
    WorkflowStateSummary,
)


# ---------------------------------------------------------------------------
# Store interfaces (constructor injection)
# ---------------------------------------------------------------------------

# Fetcher for monitoring snapshots: (org_id, workflow_name) -> MonitoringSnapshot or None
MonitoringSnapshotFetcher = Callable[[str, str], Optional[object]]
# Fetcher for monitoring alerts: org_id -> list[MonitoringAlert]
MonitoringAlertFetcher = Callable[[str], list[object]]
# Fetcher for execution outcomes: org_id -> list[ExecutionOutcomeRecord]
OutcomeFetcher = Callable[[str], list[object]]
# Fetcher for override requests: org_id -> list[OverrideRequest]
OverrideFetcher = Callable[[str], list[object]]
# Fetcher for governance change proposals: org_id -> list[ChangeProposal]
ProposalFetcher = Callable[[str], list[object]]
# Fetcher for SoD violations: org_id -> list[SoDViolationRecord]
SodViolationFetcher = Callable[[str], list[object]]
# Fetcher for org names: org_id -> str
OrgNameFetcher = Callable[[str], str]
# Fetcher for workflow names: org_id -> list[str]
WorkflowNamesFetcher = Callable[[str], list[str]]


# ---------------------------------------------------------------------------
# Risk computation helpers
# ---------------------------------------------------------------------------


def _compute_violation_severity(
    gap_labels: list[str],
    weight_delta: float,
    outcome_statuses: list[str],
) -> ViolationSeverity:
    """
    Compute the highest implied violation severity from available signals.

    Uses monitoring gap data and enforcement outcome data to compute
    a coarse severity level. This is a pure aggregation function — no
    governance logic.
    """
    # Count confirmed mismatches
    confirmed_count = sum(1 for s in outcome_statuses if s == "mismatch")
    critical_count = sum(1 for g in gap_labels if g in _CRITICAL_GAPS)

    if critical_count >= 3 or confirmed_count >= 5:
        return ViolationSeverity.CRITICAL
    if critical_count >= 1 or confirmed_count >= 3:
        return ViolationSeverity.HIGH
    if len(gap_labels) >= 3 or confirmed_count >= 1:
        return ViolationSeverity.MEDIUM
    return ViolationSeverity.LOW


# Known critical gap labels (loaded from audit.gap_taxonomy in WQ-268)
_CRITICAL_GAPS: set[str] = {
    "AUTHZ006",   # Critical: No authorization check
    "AUTHZ007",   # Critical: Privilege escalation
    "AUTHZ008",   # Critical: Unauthorized access to restricted resources
    "AUTHZ009",   # Critical: Authorization boundary violation
    "CTRL005",    # Critical: Uncontrolled state mutation
    "CTRL006",    # Critical: Shared mutable state without synchronization
    "CTRL007",    # Critical: Unchecked external state dependency
    "CTRL008",    # Critical: Time-of-check/time-of-use (TOCTOU) race condition
    "EVID002",    # Critical: No evidence of human approval
    "EVID005",    # Critical: No execution trace
    "EVID007",    # Critical: No decision audit trail
    "GOVN002",    # Critical: No governance rule defined
    "GOVN003",    # Critical: No override mechanism defined
    "GOVN004",    # Critical: No rollback mechanism defined
    "GOVN005",    # Critical: No governance exception handling
    "DATA001",    # Critical: Unencrypted data at rest
    "DATA003",    # Critical: No data retention policy defined
}


def _compute_org_risk_level(
    total_violations: int,
    critical_violations: int,
    high_violations: int,
    pending_overrides: int,
    active_overrides: int,
) -> OrgRiskLevel:
    """
    Compute the org risk level from violation counts.

    This is a pure aggregation function — no governance logic.
    """
    if critical_violations > 0:
        return OrgRiskLevel.HIGH
    if high_violations > 0:
        return OrgRiskLevel.MEDIUM
    if total_violations >= 3:
        return OrgRiskLevel.MEDIUM
    if total_violations >= 1:
        return OrgRiskLevel.LOW
    if pending_overrides > 0 or active_overrides > 0:
        # Org has active governance activity — still compliant if no violations
        return OrgRiskLevel.COMPLIANT
    return OrgRiskLevel.COMPLIANT


# ---------------------------------------------------------------------------
# Control Plane Aggregator
# ---------------------------------------------------------------------------


@dataclass
class GovernanceControlPlane:
    """
    Read-only aggregation layer for system-wide governance state.

    Reads from existing runtime stores and produces GovernanceControlState
    summaries for consumption by the control plane API.

    Constructor args:
        monitoring_snapshot_fetcher:  (org_id, workflow_name) -> MonitoringSnapshot|None
        monitoring_alert_fetcher:      org_id -> list[MonitoringAlert]
        outcome_fetcher:               org_id -> list[ExecutionOutcomeRecord]
        override_fetcher:             org_id -> list[OverrideRequest]
        proposal_fetcher:             org_id -> list[ChangeProposal]
        sod_violation_fetcher:         org_id -> list[SoDViolationRecord]
        org_name_fetcher:             org_id -> str
        workflow_names_fetcher:       org_id -> list[str]

    All fetchers are optional and default to returning empty results.
    """

    monitoring_snapshot_fetcher: MonitoringSnapshotFetcher = lambda _o, _w: None
    monitoring_alert_fetcher: MonitoringAlertFetcher = lambda _o: []
    outcome_fetcher: OutcomeFetcher = lambda _o: []
    override_fetcher: OverrideFetcher = lambda _o: []
    proposal_fetcher: ProposalFetcher = lambda _o: []
    sod_violation_fetcher: SodViolationFetcher = lambda _o: []
    org_name_fetcher: OrgNameFetcher = lambda _o: "unknown"
    workflow_names_fetcher: WorkflowNamesFetcher = lambda _o: []

    def _build_active_violations(
        self,
        org_id: str,
        workflow_names: list[str],
    ) -> list[ActiveViolation]:
        """
        Build the list of active violations for an org.

        Derives violations from:
        - MonitoringAlert records (severity >= HIGH)
        - ExecutionOutcomeRecord with verification_status == "mismatch"
        - SoD violations written to the event log
        """
        violations: list[ActiveViolation] = []
        seen_ids: set[str] = set()

        # From monitoring alerts
        for alert in self.monitoring_alert_fetcher(org_id):
            if alert.severity in (AlertSeverity.HIGH, AlertSeverity.CRITICAL):
                vid = f"mon_alert_{alert.alert_id}"
                if vid not in seen_ids:
                    seen_ids.add(vid)
                    violations.append(ActiveViolation(
                        violation_id=vid,
                        org_id=org_id,
                        workflow_id=alert.workflow_name,
                        rule_id="MONITORING",  # Monitoring rules don't map to a specific GOV-R
                        severity=ViolationSeverity(alert.severity.value),
                        message=alert.message,
                        detected_at=alert.triggered_at,
                        source_module="runtime.governance_monitor",
                    ))

        # From execution outcome mismatches
        for outcome in self.outcome_fetcher(org_id):
            if outcome.verification_status.value == "mismatch":
                vid = f"outcome_{outcome.outcome_id}"
                if vid not in seen_ids:
                    seen_ids.add(vid)
                    violations.append(ActiveViolation(
                        violation_id=vid,
                        org_id=org_id,
                        workflow_id=None,
                        rule_id="ENFORCEMENT",
                        severity=ViolationSeverity.HIGH,
                        message=f"Outcome mismatch: expected {outcome.expected_action}, got {outcome.actual_outcome}",
                        detected_at=outcome.received_at,
                        source_module="runtime.enforcement",
                    ))

        # From SoD violations
        for violation in self.sod_violation_fetcher(org_id):
            vid = f"sod_violation_{violation.attempted_at}"
            if vid not in seen_ids:
                seen_ids.add(vid)
                violations.append(ActiveViolation(
                    violation_id=vid,
                    org_id=org_id,
                    workflow_id=None,
                    rule_id="SOD",  # SoD violations are from src.protocols.runtime.sod
                    severity=ViolationSeverity.HIGH,
                    message=f"SoD violation: actor {violation.actor_id} attempted {violation.action} with conflicting role {violation.conflicting_role}",
                    detected_at=violation.attempted_at,
                    source_module="runtime.sod",
                ))

        return violations

    def _build_active_overrides(self, org_id: str) -> list[ActiveOverride]:
        """Build the list of active (APPROVED or APPLIED) overrides for an org."""
        overrides: list[ActiveOverride] = []
        for ovr in self.override_fetcher(org_id):
            if ovr.status not in (OverrideStatus.APPROVED, OverrideStatus.APPLIED):
                continue
            # Derive rule_id from target_state_id (approximation; not authoritative)
            rule_id = ovr.target_state_id or "UNKNOWN"
            overrides.append(ActiveOverride(
                override_id=ovr.override_id,
                org_id=org_id,
                workflow_id=ovr.target_workflow_id,
                rule_id=rule_id,
                status=ovr.status.value,
                requested_by=ovr.requesting_actor_id,
                approver=ovr.approver_context.actor_id if ovr.approver_context else None,
                reason=ovr.reason,
                expires_at=ovr.expires_at,
                applied_at=ovr.applied_at,
                governance_decision_id=ovr.governance_decision_id,
            ))
        return overrides

    def _build_workflow_summaries(
        self,
        org_id: str,
        workflow_names: list[str],
    ) -> list[WorkflowStateSummary]:
        """Build per-workflow governance state summaries."""
        summaries: list[WorkflowStateSummary] = []
        for wfname in workflow_names:
            snapshot = self.monitoring_snapshot_fetcher(org_id, wfname)
            alerts = [a for a in self.monitoring_alert_fetcher(org_id)
                      if getattr(a, 'workflow_name', None) == wfname]

            if snapshot:
                active_violations = sum(
                    1 for a in alerts
                    if a.severity in (AlertSeverity.HIGH, AlertSeverity.CRITICAL)
                )
            else:
                active_violations = 0

            pending_overrides = sum(
                1 for o in self.override_fetcher(org_id)
                if o.target_workflow_id == wfname
                and o.status == OverrideStatus.PENDING
            )
            active_overrides = sum(
                1 for o in self.override_fetcher(org_id)
                if o.target_workflow_id == wfname
                and o.status in (OverrideStatus.APPROVED, OverrideStatus.APPLIED)
            )

            summaries.append(WorkflowStateSummary(
                workflow_name=wfname,
                org_id=org_id,
                status="active",  # Workflows without special halt state default to active
                active_violations=active_violations,
                pending_overrides=pending_overrides,
                active_overrides=active_overrides,
                last_assessed_at=snapshot.assessed_at if snapshot else None,
                governance_weight=snapshot.total_weight if snapshot else 0.0,
                drift_detected=snapshot.drift_detected if snapshot else False,
            ))
        return summaries

    def _build_org_posture(
        self,
        org_id: str,
        org_name: str,
        workflow_names: list[str],
    ) -> OrgPostureSummary:
        """Build the per-org posture summary."""
        violations = self._build_active_violations(org_id, workflow_names)
        overrides = self.override_fetcher(org_id)
        active_overrides_list = self._build_active_overrides(org_id)

        total_violations = len(violations)
        critical_violations = sum(
            1 for v in violations if v.severity == ViolationSeverity.CRITICAL
        )
        high_violations = sum(
            1 for v in violations if v.severity == ViolationSeverity.HIGH
        )
        pending_overrides = sum(
            1 for o in overrides if o.status == OverrideStatus.PENDING
        )

        risk_level = _compute_org_risk_level(
            total_violations=total_violations,
            critical_violations=critical_violations,
            high_violations=high_violations,
            pending_overrides=pending_overrides,
            active_overrides=len(active_overrides_list),
        )

        workflow_summaries = self._build_workflow_summaries(org_id, workflow_names)
        halted = sum(1 for w in workflow_summaries if w.status == "halted")

        return OrgPostureSummary(
            org_id=org_id,
            org_name=org_name,
            risk_level=risk_level,
            total_workflows=len(workflow_names),
            active_workflows=len(workflow_names) - halted,
            halted_workflows=halted,
            total_violations=total_violations,
            critical_violations=critical_violations,
            high_violations=high_violations,
            pending_overrides=pending_overrides,
            active_overrides=len(active_overrides_list),
            last_full_assessment=None,
            computed_at=datetime.now(timezone.utc).isoformat(),
        )

    def get_system_state(self, org_ids: list[str]) -> GovernanceControlState:
        """
        Build the full system-wide governance control plane state.

        Args:
            org_ids: List of org IDs to include in the system state.

        Returns:
            GovernanceControlState with all orgs, violations, and overrides.
        """
        now = datetime.now(timezone.utc).isoformat()

        org_summaries: list[OrgPostureSummary] = []
        all_violations: list[ActiveViolation] = []
        all_overrides: list[ActiveOverride] = []
        critical_orgs: list[str] = []
        total_active = 0
        # Cache per-org computed values to avoid duplicate work
        _org_violations: dict[str, list[ActiveViolation]] = {}
        _org_overrides: dict[str, list[ActiveOverride]] = {}
        _org_workflow_summaries: dict[str, list[WorkflowStateSummary]] = {}

        for org_id in org_ids:
            org_name = self.org_name_fetcher(org_id)
            workflow_names = self.workflow_names_fetcher(org_id)

            posture = self._build_org_posture(org_id, org_name, workflow_names)
            org_summaries.append(posture)

            # Collect violations and overrides for this org
            # (posture built these internally — reuse via direct fetch to avoid duplication)
            org_violations = self._build_active_violations(org_id, workflow_names)
            org_overrides = self._build_active_overrides(org_id)
            org_workflow_summaries = self._build_workflow_summaries(org_id, workflow_names)
            _org_violations[org_id] = org_violations
            _org_overrides[org_id] = org_overrides
            _org_workflow_summaries[org_id] = org_workflow_summaries
            all_violations.extend(org_violations)
            all_overrides.extend(org_overrides)

            if posture.risk_level in (OrgRiskLevel.HIGH, OrgRiskLevel.MEDIUM):
                critical_orgs.append(org_id)

            total_active += posture.active_workflows

        system_drift = any(
            ws.drift_detected
            for wss in _org_workflow_summaries.values()
            for ws in wss
        )

        return GovernanceControlState(
            computed_at=now,
            total_orgs=len(org_ids),
            orgs=tuple(org_summaries),
            all_violations=tuple(all_violations),
            all_overrides=tuple(all_overrides),
            critical_risk_orgs=tuple(critical_orgs),
            total_active_workflows=total_active,
            system_drift_detected=system_drift,
        )
