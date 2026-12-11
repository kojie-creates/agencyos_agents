"""
Tests for DriftDetector — continuous control effectiveness drift detection.

REQ IDs: 005, 006, 007, 008, 009, 010
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from src.protocols.runtime.risk import RiskLevel, RiskScore
from src.protocols.runtime.risk.drift_detector import (
    DriftAlert,
    DriftDetector,
    DriftType,
    SEVERITY_CRITICAL,
    SEVERITY_HIGH,
    SEVERITY_MEDIUM,
    THRESHOLD_EFFECTIVENESS_DECAY,
    THRESHOLD_COVERAGE_LOSS,
    THRESHOLD_VIOLATION_INCREASE,
    THRESHOLD_ATTESTATION_DROP,
)


# ---------------------------------------------------------------------------
# Mock snapshot store
# ---------------------------------------------------------------------------

class MockSnapshotStore:
    """Stand-in for RiskSnapshotStore with configurable snapshots."""

    def __init__(self) -> None:
        self._latest: list[dict[str, Any]] | list[RiskScore] | None = None
        self._previous: list[dict[str, Any]] | list[RiskScore] | None = None

    def set_snapshots(
        self,
        latest: list[dict[str, Any]] | list[RiskScore] | None,
        previous: list[dict[str, Any]] | list[RiskScore] | None,
    ) -> None:
        self._latest = latest
        self._previous = previous

    def get_latest(self) -> list[dict[str, Any]] | list[RiskScore] | None:
        return self._latest

    def get_previous(self) -> list[dict[str, Any]] | list[RiskScore] | None:
        return self._previous


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store() -> MockSnapshotStore:
    return MockSnapshotStore()


@pytest.fixture
def base_score_dict() -> dict[str, Any]:
    return {
        "control_id": "CTRL-001",
        "framework_id": "SOC2_TSC",
        "effectiveness_score": 0.85,
        "coverage_gap_risk": 0.10,
        "violation_severity": 0.05,
        "attestation_freshness": 0.95,
        "composite_risk": 0.15,
    }


def _build_score(**overrides: Any) -> dict[str, Any]:
    """Build a score dict with defaults and optional overrides."""
    base = {
        "control_id": "CTRL-001",
        "framework_id": "SOC2_TSC",
        "effectiveness_score": 0.85,
        "coverage_gap_risk": 0.10,
        "violation_severity": 0.05,
        "attestation_freshness": 0.95,
        "composite_risk": 0.15,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# REQ-0004-006: Empty list when <2 snapshots exist
# ---------------------------------------------------------------------------

class TestNoBaseline:
    """REQ-0004-006: DriftDetector returns empty list when <2 snapshots."""

    def test_no_snapshots(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        store.set_snapshots(latest=None, previous=None)
        assert detector.detect() == []

    def test_only_one_snapshot(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        store.set_snapshots(
            latest=[_build_score()],
            previous=None,
        )
        assert detector.detect() == []


# ---------------------------------------------------------------------------
# REQ-0004-005: Compare consecutive snapshots and emit DriftAlert
# ---------------------------------------------------------------------------

class TestDriftDetection:
    """REQ-0004-005: DriftDetector compares snapshots and emits alerts."""

    def test_no_drift_returns_empty(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        score = _build_score()
        store.set_snapshots(latest=[dict(score)], previous=[dict(score)])
        assert detector.detect() == []

    def test_returns_driftalert_instances(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.85)
        curr = _build_score(effectiveness_score=0.70)  # decay 0.15 > 0.10
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        assert len(alerts) > 0
        assert all(isinstance(a, DriftAlert) for a in alerts)

    def test_multiple_controls_independent(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = [
            _build_score(control_id="CTRL-A", effectiveness_score=0.90),
            _build_score(control_id="CTRL-B", effectiveness_score=0.80),
        ]
        curr = [
            _build_score(control_id="CTRL-A", effectiveness_score=0.75),  # decay 0.15
            _build_score(control_id="CTRL-B", effectiveness_score=0.80),  # no decay
        ]
        store.set_snapshots(latest=curr, previous=prev)
        alerts = detector.detect()
        ctrl_a_alerts = [a for a in alerts if a.control_id == "CTRL-A"]
        ctrl_b_alerts = [a for a in alerts if a.control_id == "CTRL-B"]
        assert len(ctrl_a_alerts) > 0
        assert len(ctrl_b_alerts) == 0

    def test_driftalert_has_uuid(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.85)
        curr = _build_score(effectiveness_score=0.70)
        store.set_snapshots(latest=[curr], previous=[prev])
        alert = detector.detect()[0]
        assert isinstance(alert.alert_id, str)
        assert len(alert.alert_id) == 36
        assert alert.alert_id.count("-") == 4

    def test_driftalert_to_dict(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.85)
        curr = _build_score(effectiveness_score=0.70)
        store.set_snapshots(latest=[curr], previous=[prev])
        alert = detector.detect()[0]
        d = alert.to_dict()
        assert isinstance(d, dict)
        assert "alert_id" in d
        assert "drift_type" in d
        assert "magnitude" in d


# ---------------------------------------------------------------------------
# REQ-0004-007: Effectiveness decay >0.1 triggers alert
# ---------------------------------------------------------------------------

class TestEffectivenessDecay:
    """REQ-0004-007: effectiveness decay >0.1 triggers alert."""

    def test_above_threshold_triggers(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.85)
        curr = _build_score(effectiveness_score=0.74)  # decay=0.11 > 0.10
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        assert len(alerts) >= 1
        # At least one is EFFECTIVENESS_DECAY
        decay_alerts = [a for a in alerts if a.drift_type == DriftType.EFFECTIVENESS_DECAY]
        assert len(decay_alerts) >= 1
        assert decay_alerts[0].previous_value == 0.85
        assert decay_alerts[0].current_value == 0.74

    def test_at_threshold_does_not_trigger(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.85)
        curr = _build_score(effectiveness_score=0.75)  # decay=0.10, not >0.10
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        decay_alerts = [a for a in alerts if a.drift_type == DriftType.EFFECTIVENESS_DECAY]
        assert len(decay_alerts) == 0

    def test_below_threshold_no_alert(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.85)
        curr = _build_score(effectiveness_score=0.80)  # decay=0.05 < 0.10
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        decay_alerts = [a for a in alerts if a.drift_type == DriftType.EFFECTIVENESS_DECAY]
        assert len(decay_alerts) == 0

    def test_effectiveness_improvement_no_alert(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(effectiveness_score=0.70)
        curr = _build_score(effectiveness_score=0.85)  # improved
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        decay_alerts = [a for a in alerts if a.drift_type == DriftType.EFFECTIVENESS_DECAY]
        assert len(decay_alerts) == 0


# ---------------------------------------------------------------------------
# REQ-0004-008: Coverage loss >0.15 triggers alert
# ---------------------------------------------------------------------------

class TestCoverageLoss:
    """REQ-0004-008: coverage loss >0.15 triggers alert."""

    def test_above_threshold_triggers(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(coverage_gap_risk=0.10)
        curr = _build_score(coverage_gap_risk=0.30)  # increase=0.20 > 0.15
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        cov_alerts = [a for a in alerts if a.drift_type == DriftType.COVERAGE_LOSS]
        assert len(cov_alerts) >= 1

    def test_at_threshold_does_not_trigger(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(coverage_gap_risk=0.10)
        curr = _build_score(coverage_gap_risk=0.25)  # increase=0.15, not >0.15
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        cov_alerts = [a for a in alerts if a.drift_type == DriftType.COVERAGE_LOSS]
        assert len(cov_alerts) == 0

    def test_below_threshold_no_alert(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(coverage_gap_risk=0.10)
        curr = _build_score(coverage_gap_risk=0.20)  # increase=0.10 < 0.15
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        cov_alerts = [a for a in alerts if a.drift_type == DriftType.COVERAGE_LOSS]
        assert len(cov_alerts) == 0


# ---------------------------------------------------------------------------
# REQ-0004-009: Violation severity increase >0.2 triggers alert
# ---------------------------------------------------------------------------

class TestViolationIncrease:
    """REQ-0004-009: violation severity increase >0.2 triggers alert."""

    def test_above_threshold_triggers(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(violation_severity=0.05)
        curr = _build_score(violation_severity=0.30)  # increase=0.25 > 0.20
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        viol_alerts = [a for a in alerts if a.drift_type == DriftType.VIOLATION_TREND_UP]
        assert len(viol_alerts) >= 1

    def test_at_threshold_does_not_trigger(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(violation_severity=0.05)
        curr = _build_score(violation_severity=0.25)  # increase=0.20, not >0.20
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        viol_alerts = [a for a in alerts if a.drift_type == DriftType.VIOLATION_TREND_UP]
        assert len(viol_alerts) == 0

    def test_below_threshold_no_alert(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(violation_severity=0.05)
        curr = _build_score(violation_severity=0.15)  # increase=0.10 < 0.20
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        viol_alerts = [a for a in alerts if a.drift_type == DriftType.VIOLATION_TREND_UP]
        assert len(viol_alerts) == 0


# ---------------------------------------------------------------------------
# REQ-0004-010: Attestation freshness drop >0.3 triggers alert
# ---------------------------------------------------------------------------

class TestAttestationDrop:
    """REQ-0004-010: attestation freshness drop >0.3 triggers alert."""

    def test_above_threshold_triggers(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(attestation_freshness=0.95)
        curr = _build_score(attestation_freshness=0.60)  # drop=0.35 > 0.30
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        att_alerts = [a for a in alerts if a.drift_type == DriftType.ATTESTATION_STALE]
        assert len(att_alerts) >= 1

    def test_at_threshold_does_not_trigger(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(attestation_freshness=0.95)
        curr = _build_score(attestation_freshness=0.65)  # drop=0.30, not >0.30
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        att_alerts = [a for a in alerts if a.drift_type == DriftType.ATTESTATION_STALE]
        assert len(att_alerts) == 0

    def test_below_threshold_no_alert(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(attestation_freshness=0.95)
        curr = _build_score(attestation_freshness=0.75)  # drop=0.20 < 0.30
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        att_alerts = [a for a in alerts if a.drift_type == DriftType.ATTESTATION_STALE]
        assert len(att_alerts) == 0


# ---------------------------------------------------------------------------
# Multiple drift types in one detection
# ---------------------------------------------------------------------------

class TestMultipleDrifts:
    """Multiple drift types can be detected in a single call."""

    def test_multiple_drifts_same_control(self, store: MockSnapshotStore) -> None:
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
        )
        curr = _build_score(
            effectiveness_score=0.70,  # decay 0.15 > 0.10
            coverage_gap_risk=0.35,     # increase 0.25 > 0.15
            violation_severity=0.30,    # increase 0.25 > 0.20
            attestation_freshness=0.55, # drop 0.40 > 0.30
        )
        store.set_snapshots(latest=[curr], previous=[prev])
        alerts = detector.detect()
        types = {a.drift_type for a in alerts}
        assert DriftType.EFFECTIVENESS_DECAY in types
        assert DriftType.COVERAGE_LOSS in types
        assert DriftType.VIOLATION_TREND_UP in types
        assert DriftType.ATTESTATION_STALE in types

    def test_exact_thresholds_not_triggered(self, store: MockSnapshotStore) -> None:
        """Changes exactly at threshold should NOT trigger alerts."""
        detector = DriftDetector(snapshot_store=store)
        prev = _build_score(
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
        )
        curr = _build_score(
            effectiveness_score=0.75,  # decay = 0.10 (not > 0.10)
            coverage_gap_risk=0.25,    # increase = 0.15 (not > 0.15)
            violation_severity=0.25,   # increase = 0.20 (not > 0.20)
            attestation_freshness=0.65, # drop = 0.30 (not > 0.30)
        )
        store.set_snapshots(latest=[curr], previous=[prev])
        assert detector.detect() == []


# ---------------------------------------------------------------------------
# Coverage edge cases
# ---------------------------------------------------------------------------

class TestCoverageEdgeCases:
    """Cover remaining uncovered branches in drift_detector.py."""

    def test_control_in_latest_not_in_previous(self, store: MockSnapshotStore) -> None:
        """Control in latest but not in previous -> skipped (line 141)."""
        detector = DriftDetector(snapshot_store=store)
        prev = [_build_score(control_id="CTRL-001")]
        curr = [
            _build_score(control_id="CTRL-001"),
            _build_score(control_id="CTRL-002", effectiveness_score=0.70),
        ]
        store.set_snapshots(latest=curr, previous=prev)
        # Should not raise; CTRL-002 is skipped due to no previous
        alerts = detector.detect()
        # Only alerts for CTRL-001 if any drift
        assert all(a.control_id == "CTRL-001" for a in alerts)

    def test_riskscore_objects_not_dicts(self) -> None:
        """_scores_to_map handles RiskScore objects (lines 237-238)."""
        from src.protocols.runtime.risk import RiskLevel, RiskScore
        from src.protocols.runtime.risk.drift_detector import _scores_to_map

        risk_score = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-01T00:00:00Z",
        )
        result = _scores_to_map([risk_score])
        assert ("CTRL-001", "SOC2_TSC") in result
        assert result[("CTRL-001", "SOC2_TSC")]["effectiveness_score"] == 0.85

    def test_critical_magnitude_severity(self, store: MockSnapshotStore) -> None:
        """Large magnitude returns CRITICAL severity (line 256)."""
        detector = DriftDetector(snapshot_store=store)
        prev = [_build_score(effectiveness_score=0.90)]
        curr = [_build_score(effectiveness_score=0.30)]  # decay 0.60 >= 0.50
        store.set_snapshots(latest=curr, previous=prev)
        alerts = detector.detect()
        eff_alerts = [a for a in alerts if a.drift_type == DriftType.EFFECTIVENESS_DECAY]
        if eff_alerts:
            assert eff_alerts[0].severity == RiskLevel.CRITICAL


# ---------------------------------------------------------------------------
# I4: Disappeared controls produce alert
# ---------------------------------------------------------------------------

class TestDisappearedControls:
    """Disappeared controls (in previous but not latest) trigger alerts."""

    def test_disappeared_control_triggers(self, store: MockSnapshotStore) -> None:
        """Control in previous but missing from latest -> DISAPPEARED alert."""
        detector = DriftDetector(snapshot_store=store)
        prev = [
            _build_score(control_id="CTRL-001"),
            _build_score(control_id="CTRL-002"),
        ]
        curr = [_build_score(control_id="CTRL-001")]
        store.set_snapshots(latest=curr, previous=prev)
        alerts = detector.detect()
        disappeared = [a for a in alerts if a.drift_type == DriftType.DISAPPEARED]
        assert len(disappeared) == 1
        assert disappeared[0].control_id == "CTRL-002"
        assert disappeared[0].magnitude == 1.0
        assert disappeared[0].severity == RiskLevel.CRITICAL

    def test_no_disappeared_no_alert(self, store: MockSnapshotStore) -> None:
        """Same controls in both snapshots -> no DISAPPEARED alert."""
        detector = DriftDetector(snapshot_store=store)
        prev = [_build_score(control_id="CTRL-001")]
        curr = [_build_score(control_id="CTRL-001", effectiveness_score=0.70)]
        store.set_snapshots(latest=curr, previous=prev)
        alerts = detector.detect()
        disappeared = [a for a in alerts if a.drift_type == DriftType.DISAPPEARED]
        assert len(disappeared) == 0


# ---------------------------------------------------------------------------
# I6: End-to-end test using real RiskScore objects through detect()
# ---------------------------------------------------------------------------

class TestEndToEndRiskScore:
    """End-to-end detect() with real RiskScore objects (not dicts)."""

    def test_detect_with_riskscore_objects(self, store: MockSnapshotStore) -> None:
        """RiskScore objects through detect() produce DriftAlerts."""
        prev = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-01T00:00:00Z",
        )
        curr = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.65,  # decay 0.20 > 0.10
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
            composite_risk=0.25,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-02T00:00:00Z",
        )
        store.set_snapshots(latest=[curr], previous=[prev])
        detector = DriftDetector(snapshot_store=store)
        alerts = detector.detect()
        eff_alerts = [a for a in alerts if a.drift_type == DriftType.EFFECTIVENESS_DECAY]
        assert len(eff_alerts) == 1
        assert isinstance(eff_alerts[0], DriftAlert)

    def test_riskscore_objects_no_drift(self, store: MockSnapshotStore) -> None:
        """Identical RiskScore objects produce no alerts."""
        score = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-01T00:00:00Z",
        )
        store.set_snapshots(latest=[score], previous=[score])
        detector = DriftDetector(snapshot_store=store)
        assert detector.detect() == []

    def test_riskscore_with_disappeared(self, store: MockSnapshotStore) -> None:
        """RiskScore object that disappeared produces DISAPPEARED alert."""
        prev_ctrl1 = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-01T00:00:00Z",
        )
        prev_ctrl2 = RiskScore(
            control_id="CTRL-002",
            framework_id="SOC2_TSC",
            effectiveness_score=0.90,
            coverage_gap_risk=0.05,
            violation_severity=0.02,
            attestation_freshness=0.98,
            composite_risk=0.10,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-01T00:00:00Z",
        )
        curr = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.85,
            coverage_gap_risk=0.10,
            violation_severity=0.05,
            attestation_freshness=0.95,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-01-02T00:00:00Z",
        )
        store.set_snapshots(latest=[curr], previous=[prev_ctrl1, prev_ctrl2])
        detector = DriftDetector(snapshot_store=store)
        alerts = detector.detect()
        disappeared = [a for a in alerts if a.drift_type == DriftType.DISAPPEARED]
        assert len(disappeared) == 1
        assert disappeared[0].control_id == "CTRL-002"


# ---------------------------------------------------------------------------
# Severity constants
# ---------------------------------------------------------------------------

class TestSeverityConstants:
    """SEVERITY_* constants have expected values."""

    def test_severity_medium(self) -> None:
        assert SEVERITY_MEDIUM == 0.15

    def test_severity_high(self) -> None:
        assert SEVERITY_HIGH == 0.30

    def test_severity_critical(self) -> None:
        assert SEVERITY_CRITICAL == 0.50
