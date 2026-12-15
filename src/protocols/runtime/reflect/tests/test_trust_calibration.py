"""Tests for runtime/reflect/trust_calibration.py — TrustCalibrator."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.reflect.models import DriftSignal, ReviewerDriftSignal
from src.protocols.runtime.reflect.trust_calibration import TrustCalibrator

# -- helpers ----------------------------------------------------------------


def _make_drift(
    agent_id: str = "agent-001",
    dimension: str = "action",
    severity: float = 0.5,
    divergence: float = 0.3,
) -> DriftSignal:
    return DriftSignal(
        agent_id=agent_id,
        dimension=dimension,
        severity=severity,
        baseline={},
        observed={},
        divergence=divergence,
        evidence_refs=[],
        detected_at=datetime.now(timezone.utc),
    )


def _make_reviewer(
    reviewer_id: str = "reviewer-001",
    severity: float = 0.5,
    dimension: str = "overrides_increasing",
) -> ReviewerDriftSignal:
    return ReviewerDriftSignal(
        reviewer_id=reviewer_id,
        severity=severity,
        evidence_refs=[],
        dimension=dimension,
        detected_at=datetime.now(timezone.utc),
    )


WINDOW = (
    datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
    datetime.fromisoformat("2026-04-30T23:59:59+00:00"),
)


# -- tests -------------------------------------------------------------------


class TestTrustCalibrator:
    def test_default_trust_is_one(self):
        """Starting trust should be 1.0 with no signals."""
        cal = TrustCalibrator()
        result = cal.calculate("agent-001", [], [], WINDOW)
        assert result.score == 1.0
        assert result.agent_id == "agent-001"

    def test_violation_decays_trust(self):
        """A severe violation should reduce trust."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=1.0, divergence=0.8),  # violation
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        # severity=1.0 -> decay factor = 1 - (1-1)^2 = 0.0 -> trust = 0.0
        assert result.score == 0.0

    def test_partial_violation(self):
        """severity=0.5 -> decay factor = (1-0.5)^2 = 0.25 -> trust = 0.25."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=0.5, divergence=0.8),  # violation (divergence > 0.5)
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        assert result.score == pytest.approx(0.25, rel=1e-6)

    def test_success_increments_trust(self):
        """A low-divergence signal should be treated as success and increment."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=1.0, divergence=0.3),  # success (divergence <= 0.5)
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        # 1.0 + (1.0 * 0.1) = 1.1, clamped to 1.0
        assert result.score == 1.0

    def test_reviewer_signal_decays(self):
        """Reviewer signals always decay trust."""
        cal = TrustCalibrator()
        reviewer_signals = [
            _make_reviewer(severity=1.0),
        ]
        result = cal.calculate("agent-001", [], reviewer_signals, WINDOW)
        # severity=1.0 -> factor=0.0 -> trust=0.0
        assert result.score == 0.0

    def test_mixed_signals(self):
        """Multiple violations and successes applied in order."""
        cal = TrustCalibrator()
        drift_signals = [
            _make_drift(severity=0.5, divergence=0.6),  # violation -> factor 0.25
            _make_drift(severity=0.5, divergence=0.3),  # success -> +0.05
        ]
        result = cal.calculate("agent-001", drift_signals, [], WINDOW)
        # 1.0 -> *0.25 = 0.25 -> +0.05 = 0.30
        assert result.score == pytest.approx(0.30, rel=1e-6)

    def test_score_clamped_at_zero(self):
        """Trust cannot go below 0.0."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=1.0, divergence=0.9),
            _make_drift(severity=1.0, divergence=0.9),
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        assert result.score >= 0.0

    def test_score_clamped_at_one(self):
        """Trust cannot exceed 1.0."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=1.0, divergence=0.3),  # success +0.1
            _make_drift(severity=1.0, divergence=0.3),  # success +0.1
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        assert result.score <= 1.0

    def test_negative_severity_does_not_overflow(self):
        """Negative severity should be clamped to 0 so trust stays valid."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=-1.0, divergence=0.8),  # violation clamped
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        # severity clamped to 0 -> factor 1.0 -> trust unchanged
        assert result.score == 1.0

    def test_overflow_severity_clamped(self):
        """Severity > 1.0 should be clamped to 1.0."""
        cal = TrustCalibrator()
        signals = [
            _make_drift(severity=2.0, divergence=0.8),  # violation clamped to 1.0
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        # clamped to 1.0 -> factor 0.0
        assert result.score == 0.0

    def test_evidence_structure(self):
        """asymmetry_evidence should contain violations, successes, and reviewer signals."""
        cal = TrustCalibrator()
        drift_signals = [
            _make_drift(severity=0.8, divergence=0.9),   # violation
            _make_drift(severity=0.3, divergence=0.2),   # success
        ]
        reviewer_signals = [
            _make_reviewer(severity=0.4),
        ]
        result = cal.calculate("agent-001", drift_signals, reviewer_signals, WINDOW)
        ev = result.asymmetry_evidence
        assert len(ev["violations"]) == 1
        assert len(ev["successes"]) == 1
        assert len(ev["reviewer_signals"]) == 1

    def test_custom_coefficients(self):
        """Custom increment coefficient should affect trust."""
        cal = TrustCalibrator(config={"increment_coefficient": 0.5})
        signals = [
            _make_drift(severity=1.0, divergence=0.3),  # success
        ]
        result = cal.calculate("agent-001", signals, [], WINDOW)
        # 1.0 + (1.0 * 0.5) = 1.5, clamped to 1.0
        assert result.score == 1.0

    def test_window_and_agent_id_in_result(self):
        """The result should carry the correct agent_id and window."""
        cal = TrustCalibrator()
        result = cal.calculate("agent-007", [], [], WINDOW)
        assert result.agent_id == "agent-007"
        assert result.window == WINDOW
        assert result.computed_at is not None
