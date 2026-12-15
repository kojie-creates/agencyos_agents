"""
Governance Control Plane — Schema — WQ-286.

Frozen dataclasses representing the system-wide governance state.
This is a read-only aggregation layer — no governance logic lives here.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - to_dict() on each type returns a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - All fields are derived from existing runtime data stores.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class OrgRiskLevel(str, Enum):
    """Computed risk level for an org based on active violations and overrides."""

    COMPLIANT = "compliant"     # No active violations
    LOW = "low"                # 1-2 active violations, no critical
    MEDIUM = "medium"          # 3+ violations OR any HIGH severity
    HIGH = "high"             # Any CRITICAL severity violation
    UNKNOWN = "unknown"        # Cannot compute (insufficient data)


class ViolationSeverity(str, Enum):
    """Severity level for active violations."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ---------------------------------------------------------------------------
# Active Violation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ActiveViolation:
    """
    An active governance violation for a given org.

    Fields:
        violation_id:      Unique identifier for this violation.
        org_id:            Organisation this violation belongs to.
        workflow_id:       Workflow where the violation occurred (if known).
        rule_id:           The governance rule that was violated (e.g. "GOV-R004").
        severity:          ViolationSeverity level.
        message:           Human-readable description of the violation.
        detected_at:       ISO8601 UTC timestamp when violation was detected.
        source_module:     Runtime module that reported this violation
                           (e.g. "runtime.sod", "runtime.enforcement").
    """
    violation_id: str
    org_id: str
    workflow_id: Optional[str]
    rule_id: str
    severity: ViolationSeverity
    message: str
    detected_at: str
    source_module: str

    def to_dict(self) -> dict:
        return {
            "violation_id": self.violation_id,
            "org_id": self.org_id,
            "workflow_id": self.workflow_id,
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "message": self.message,
            "detected_at": self.detected_at,
            "source_module": self.source_module,
        }


# ---------------------------------------------------------------------------
# Active Override
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ActiveOverride:
    """
    An active (APPROVED or APPLIED) override for a given org.

    Fields:
        override_id:          OverrideRequest.override_id.
        org_id:               Organisation the override applies to.
        workflow_id:          Workflow being overridden.
        rule_id:              The rule being overridden (derived from target_state_id).
        status:               OverrideStatus value string: "approved" or "applied".
        requested_by:         Actor who requested the override.
        approver:             Actor who approved the override (if applicable).
        reason:               Human-readable justification.
        expires_at:           ISO8601 UTC expiration timestamp.
        applied_at:           ISO8601 UTC when override was applied (if applicable).
        governance_decision_id: The governance_decision_id this override supersedes.
    """
    override_id: str
    org_id: str
    workflow_id: str
    rule_id: str
    status: str
    requested_by: str
    approver: Optional[str]
    reason: str
    expires_at: str
    applied_at: Optional[str]
    governance_decision_id: Optional[str]

    def to_dict(self) -> dict:
        return {
            "override_id": self.override_id,
            "org_id": self.org_id,
            "workflow_id": self.workflow_id,
            "rule_id": self.rule_id,
            "status": self.status,
            "requested_by": self.requested_by,
            "approver": self.approver,
            "reason": self.reason,
            "expires_at": self.expires_at,
            "applied_at": self.applied_at,
            "governance_decision_id": self.governance_decision_id,
        }


# ---------------------------------------------------------------------------
# Workflow State Summary
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowStateSummary:
    """
    A snapshot of a workflow's current governance state.

    Fields:
        workflow_name:       Workflow identifier.
        org_id:              Organisation owning this workflow.
        status:              One of: "active", "halted", "unknown".
        active_violations:   Number of currently active violations.
        pending_overrides:   Number of pending override requests.
        active_overrides:    Number of active (approved/applied) overrides.
        last_assessed_at:    ISO8601 UTC timestamp of last governance assessment.
        governance_weight:   Total governance gap weight (0 = clean).
        drift_detected:      Whether drift was detected in last assessment.
    """
    workflow_name: str
    org_id: str
    status: str
    active_violations: int
    pending_overrides: int
    active_overrides: int
    last_assessed_at: Optional[str]
    governance_weight: float
    drift_detected: bool

    def to_dict(self) -> dict:
        return {
            "workflow_name": self.workflow_name,
            "org_id": self.org_id,
            "status": self.status,
            "active_violations": self.active_violations,
            "pending_overrides": self.pending_overrides,
            "active_overrides": self.active_overrides,
            "last_assessed_at": self.last_assessed_at,
            "governance_weight": self.governance_weight,
            "drift_detected": self.drift_detected,
        }


# ---------------------------------------------------------------------------
# Org Posture Summary
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OrgPostureSummary:
    """
    Per-org governance posture summary.

    Fields:
        org_id:              Organisation identifier.
        org_name:            Human-readable org name.
        risk_level:          Computed OrgRiskLevel.
        total_workflows:     Total number of declared workflows.
        active_workflows:    Workflows with status "active".
        halted_workflows:    Workflows with status "halted".
        total_violations:    Total active violations across all workflows.
        critical_violations: Violations with severity CRITICAL.
        high_violations:     Violations with severity HIGH.
        pending_overrides:   Total pending override requests.
        active_overrides:    Total active overrides (approved/applied).
        last_full_assessment: ISO8601 UTC of last full org assessment (if tracked).
        computed_at:          ISO8601 UTC when this summary was computed.
    """
    org_id: str
    org_name: str
    risk_level: OrgRiskLevel
    total_workflows: int
    active_workflows: int
    halted_workflows: int
    total_violations: int
    critical_violations: int
    high_violations: int
    pending_overrides: int
    active_overrides: int
    last_full_assessment: Optional[str]
    computed_at: str

    def to_dict(self) -> dict:
        return {
            "org_id": self.org_id,
            "org_name": self.org_name,
            "risk_level": self.risk_level.value,
            "total_workflows": self.total_workflows,
            "active_workflows": self.active_workflows,
            "halted_workflows": self.halted_workflows,
            "total_violations": self.total_violations,
            "critical_violations": self.critical_violations,
            "high_violations": self.high_violations,
            "pending_overrides": self.pending_overrides,
            "active_overrides": self.active_overrides,
            "last_full_assessment": self.last_full_assessment,
            "computed_at": self.computed_at,
        }


# ---------------------------------------------------------------------------
# System-Wide Governance State
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GovernanceControlState:
    """
    System-wide governance control plane state.

    This is the root output of the control plane aggregation. It rolls up
    per-org posture summaries, active violations, and active overrides
    into a single system-wide view.

    Fields:
        computed_at:           ISO8601 UTC timestamp when this state was computed.
        total_orgs:            Total number of orgs tracked.
        orgs:                  List of OrgPostureSummary, one per org.
        all_violations:        Flat list of ActiveViolation across all orgs.
        all_overrides:         Flat list of ActiveOverride across all orgs.
        critical_risk_orgs:    Org IDs currently at risk level HIGH or CRITICAL.
        total_active_workflows: Count of workflows with status "active".
        system_drift_detected: True if any org has drift_detected == True.
    """
    computed_at: str
    total_orgs: int
    orgs: tuple[OrgPostureSummary, ...]
    all_violations: tuple[ActiveViolation, ...]
    all_overrides: tuple[ActiveOverride, ...]
    critical_risk_orgs: tuple[str, ...]
    total_active_workflows: int
    system_drift_detected: bool

    def to_dict(self) -> dict:
        return {
            "computed_at": self.computed_at,
            "total_orgs": self.total_orgs,
            "orgs": [o.to_dict() for o in self.orgs],
            "all_violations": [v.to_dict() for v in self.all_violations],
            "all_overrides": [o.to_dict() for o in self.all_overrides],
            "critical_risk_orgs": list(self.critical_risk_orgs),
            "total_active_workflows": self.total_active_workflows,
            "system_drift_detected": self.system_drift_detected,
        }
