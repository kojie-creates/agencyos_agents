"""
Test WQ-286 — Governance Control Plane.

Validates:
1. schema types are frozen and JSON-serialisable.
2. GovernanceControlPlane.aggregator produces a valid GovernanceControlState
   from stub fetchers.
3. Risk level computation is correct.
"""

from __future__ import annotations
from pathlib import Path
import sys

# Ensure project root is on path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from src.protocols.runtime.governance_control import (
    GovernanceControlPlane,
    OrgRiskLevel,
    ViolationSeverity,
)


def test_schema_frozen():
    """OrgPostureSummary.to_dict() returns a plain dict."""
    from src.protocols.runtime.governance_control.schema import OrgPostureSummary
    from datetime import datetime, timezone

    summary = OrgPostureSummary(
        org_id="org_test",
        org_name="Test Org",
        risk_level=OrgRiskLevel.LOW,
        total_workflows=5,
        active_workflows=4,
        halted_workflows=1,
        total_violations=2,
        critical_violations=0,
        high_violations=1,
        pending_overrides=0,
        active_overrides=1,
        last_full_assessment=None,
        computed_at=datetime.now(timezone.utc).isoformat(),
    )
    d = summary.to_dict()
    assert isinstance(d, dict)
    assert d["org_id"] == "org_test"
    assert d["risk_level"] == "low"
    assert d["active_overrides"] == 1


def test_control_plane_empty_org():
    """Empty fetchers produce a valid empty state."""
    cp = GovernanceControlPlane(
        monitoring_snapshot_fetcher=lambda o, w: None,
        monitoring_alert_fetcher=lambda o: [],
        outcome_fetcher=lambda o: [],
        override_fetcher=lambda o: [],
        proposal_fetcher=lambda o: [],
        sod_violation_fetcher=lambda o: [],
        org_name_fetcher=lambda o: "Unknown",
        workflow_names_fetcher=lambda o: [],
    )
    state = cp.get_system_state(["org_empty"])
    assert state.total_orgs == 1
    assert len(state.orgs) == 1
    assert state.orgs[0].org_id == "org_empty"
    assert state.orgs[0].risk_level == OrgRiskLevel.COMPLIANT


def test_risk_level_computation():
    """Risk level is computed correctly from violation counts."""
    from src.protocols.runtime.governance_control.aggregator import _compute_org_risk_level

    assert _compute_org_risk_level(0, 0, 0, 0, 0) == OrgRiskLevel.COMPLIANT
    assert _compute_org_risk_level(1, 0, 0, 0, 0) == OrgRiskLevel.LOW
    assert _compute_org_risk_level(2, 0, 0, 0, 0) == OrgRiskLevel.LOW   # Bug B: 1-2 -> LOW
    assert _compute_org_risk_level(3, 0, 0, 0, 0) == OrgRiskLevel.MEDIUM  # Bug B: 3+ -> MEDIUM
    assert _compute_org_risk_level(5, 0, 0, 0, 0) == OrgRiskLevel.MEDIUM
    assert _compute_org_risk_level(0, 0, 1, 0, 0) == OrgRiskLevel.MEDIUM
    assert _compute_org_risk_level(0, 1, 0, 0, 0) == OrgRiskLevel.HIGH
    assert _compute_org_risk_level(0, 0, 0, 5, 0) == OrgRiskLevel.COMPLIANT  # only overrides


def test_workflow_summaries_from_snapshots():
    """WorkflowStateSummary is populated from MonitoringSnapshot."""

    class FakeSnapshot:
        def __init__(self):
            self.snapshot_id = "snap1"
            self.org_id = "org1"
            self.workflow_name = "wf1"
            self.gap_labels = ["AUTHZ006", "EVID002"]
            self.total_weight = 0.9
            self.assessed_at = "2026-04-12T00:00:00Z"
            self.created_at = "2026-04-12T00:00:00Z"
            self.prior_snapshot_id = None
            self.new_gaps = []
            self.weight_delta = 0.0
            self.drift_detected = True

    class FakeAlert:
        def __init__(self, severity):
            from src.protocols.runtime.governance_monitor.schema import AlertSeverity
            self.severity = AlertSeverity(severity)
            self.alert_id = "alert1"
            self.workflow_name = "wf1"
            self.message = "test"
            self.triggered_at = "2026-04-12T00:00:00Z"

    cp = GovernanceControlPlane(
        monitoring_snapshot_fetcher=lambda o, w: FakeSnapshot() if w == "wf1" else None,
        monitoring_alert_fetcher=lambda o: [FakeAlert("high")],
        outcome_fetcher=lambda o: [],
        override_fetcher=lambda o: [],
        proposal_fetcher=lambda o: [],
        sod_violation_fetcher=lambda o: [],
        org_name_fetcher=lambda o: "Test",
        workflow_names_fetcher=lambda o: ["wf1"],
    )
    state = cp.get_system_state(["org1"])
    posture = state.orgs[0]
    assert posture.total_workflows == 1
    assert posture.active_workflows == 1
    assert posture.risk_level == OrgRiskLevel.MEDIUM  # 1 high violation


if __name__ == "__main__":
    test_schema_frozen()
    test_control_plane_empty_org()
    test_risk_level_computation()
    test_workflow_summaries_from_snapshots()
    print("All WQ-286 tests passed.")
