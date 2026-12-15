"""Adversarial scenarios for second-order monitor verification.

WQ-UNI-3376 AC: "Adversarial evidence tests include at least one
stale/failed monitor scenario. Examples cover monitor drift, throughput
saturation, false assurance, and successful recalibration."

These tests model end-to-end flows where a downstream consumer would
attempt to surface an assured verdict; the policy gate must reject when
the upstream monitor is not in ``current`` status.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.monitor import (
    AssuranceClaimRejected,
    AssuranceStatus,
    MonitorRegistry,
    MonitorTarget,
    VerificationResult,
    assured_verdict_allowed,
)
from src.protocols.runtime.monitor.policy import require_assured


def _registry_with(monitor_id: str, target: MonitorTarget, owner: str = "alice"):
    reg = MonitorRegistry()
    reg.register(monitor_id=monitor_id, target=target, owner=owner)
    return reg


def _record(reg, monitor_id, target, status, *, evidence=None, notes=None):
    reg.record_verification(
        VerificationResult(
            monitor_id=monitor_id,
            target=target,
            status=status,
            evidence=evidence or {},
            notes=notes,
        ),
        verifier="auditor",
    )


# ---------------------------------------------------------------------------
# Scenario 1: monitor drift detected -> failed -> assurance rejected
# ---------------------------------------------------------------------------


def test_scenario_monitor_drift_blocks_assurance():
    reg = _registry_with("bias-monitor", MonitorTarget.monitor)
    # Initial calibration: current
    _record(reg, "bias-monitor", MonitorTarget.monitor, AssuranceStatus.current,
            evidence={"baseline_loss": 0.02})
    # Drift detected: failed
    _record(reg, "bias-monitor", MonitorTarget.monitor, AssuranceStatus.failed,
            evidence={"baseline_loss": 0.02, "current_loss": 0.31, "delta": 0.29},
            notes="distribution shift exceeds 5x baseline")
    assert reg.status_for("bias-monitor") is AssuranceStatus.failed
    with pytest.raises(AssuranceClaimRejected):
        require_assured(reg.status_for("bias-monitor"), monitor_id="bias-monitor")


# ---------------------------------------------------------------------------
# Scenario 2: throughput saturation -> saturated -> assurance rejected
# ---------------------------------------------------------------------------


def test_scenario_throughput_saturation_blocks_assurance():
    reg = _registry_with("claim-gate-1", MonitorTarget.claim_gate)
    _record(reg, "claim-gate-1", MonitorTarget.claim_gate, AssuranceStatus.saturated,
            evidence={"capacity_pct": 1.04, "dropped_signals": 312},
            notes="signal loss detected; backpressure not engaged")
    status = reg.status_for("claim-gate-1")
    assert status is AssuranceStatus.saturated
    assert assured_verdict_allowed(status) is False


# ---------------------------------------------------------------------------
# Scenario 3: false assurance — monitor reports current but verifier disputes
# ---------------------------------------------------------------------------


def test_scenario_false_assurance_corrected_by_independent_verifier():
    reg = _registry_with("evidence-validator-1", MonitorTarget.evidence_validator,
                         owner="primary-team")
    # Primary team's automated self-check would say current, but
    # self-certification is rejected without explicit dual_role auth.
    with pytest.raises(Exception, match="self-certify"):
        reg.record_verification(
            VerificationResult(
                monitor_id="evidence-validator-1",
                target=MonitorTarget.evidence_validator,
                status=AssuranceStatus.current,
            ),
            verifier="primary-team",
        )
    # Independent verifier finds failure
    _record(reg, "evidence-validator-1", MonitorTarget.evidence_validator,
            AssuranceStatus.failed,
            evidence={"forged_evidence_rate": 0.07},
            notes="false assurance — primary team was about to ship green")
    assert reg.status_for("evidence-validator-1") is AssuranceStatus.failed


# ---------------------------------------------------------------------------
# Scenario 4: stale (never recently verified) -> assurance rejected
# ---------------------------------------------------------------------------


def test_scenario_stale_monitor_blocks_assurance():
    reg = _registry_with("reviewer-check-1", MonitorTarget.reviewer_check)
    _record(reg, "reviewer-check-1", MonitorTarget.reviewer_check,
            AssuranceStatus.stale,
            evidence={"last_verified": "2026-01-01T00:00:00Z", "now": "2026-05-18T00:00:00Z"},
            notes="verification 138 days stale; freshness window 30d")
    with pytest.raises(AssuranceClaimRejected) as exc:
        require_assured(reg.status_for("reviewer-check-1"),
                        monitor_id="reviewer-check-1")
    assert exc.value.status is AssuranceStatus.stale


# ---------------------------------------------------------------------------
# Scenario 5: successful recalibration restores current
# ---------------------------------------------------------------------------


def test_scenario_recalibration_restores_assurance():
    reg = _registry_with("admin-override-1", MonitorTarget.admin_override)
    _record(reg, "admin-override-1", MonitorTarget.admin_override,
            AssuranceStatus.failed,
            notes="override path uncovered after policy change")
    assert assured_verdict_allowed(reg.status_for("admin-override-1")) is False
    # Engineering recalibrates; verifier confirms
    _record(reg, "admin-override-1", MonitorTarget.admin_override,
            AssuranceStatus.current,
            evidence={"recalibrated_at": "2026-05-18T01:00:00Z",
                      "policy_version": "v1.2.4"},
            notes="recalibration confirmed by independent auditor")
    assert assured_verdict_allowed(reg.status_for("admin-override-1")) is True
    # History preserves the failed observation
    statuses = [r.status for r in reg.history("admin-override-1")]
    assert AssuranceStatus.failed in statuses
    assert statuses[-1] is AssuranceStatus.current


# ---------------------------------------------------------------------------
# Coverage AC: registry covers all six required target categories
# ---------------------------------------------------------------------------


def test_registry_covers_all_six_required_targets():
    reg = MonitorRegistry()
    for t in MonitorTarget:
        reg.register(monitor_id=f"m-{t.value}", target=t, owner="alice")
    missing = reg.coverage_targets_missing()
    assert missing == []
    assert {t.value for t in MonitorTarget} == {
        "monitor", "claim_gate", "evidence_validator",
        "reviewer_check", "auditor_export", "admin_override",
    }


# ---------------------------------------------------------------------------
# Auditor export AC: surface monitor verification status with limitations
# ---------------------------------------------------------------------------


def test_auditor_export_surfaces_degraded_states():
    reg = MonitorRegistry()
    reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="o1")
    reg.register(monitor_id="m2", target=MonitorTarget.claim_gate, owner="o2")
    reg.register(monitor_id="m3", target=MonitorTarget.auditor_export, owner="o3")
    _record(reg, "m1", MonitorTarget.monitor, AssuranceStatus.current)
    _record(reg, "m2", MonitorTarget.claim_gate, AssuranceStatus.stale)
    # m3 never verified — must appear as unknown
    export = reg.auditor_export()
    assert export["summary"]["current"] == 1
    assert export["summary"]["stale"] == 1
    assert export["summary"]["unknown"] == 1
    # Auditor reader can identify degraded monitors deterministically
    degraded = [m for m in export["monitors"] if m["status"] != "current"]
    assert {m["monitor_id"] for m in degraded} == {"m2", "m3"}
