"""Tests for runtime/reflect/incident_review.py — IncidentReview."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.reflect.incident_review import IncidentReview
from src.protocols.runtime.reflect.models import DriftSignal, IncidentRetrospective, ReviewerDriftSignal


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


# -- tests ------------------------------------------------------------------


class TestIncidentReview:
    def test_evaluate_above_threshold_returns_retrospective(self):
        """Severity above threshold should return an IncidentRetrospective."""
        review = IncidentReview(severity_threshold=0.5)
        signals = [_make_drift(severity=1.0)]
        result = review.evaluate("agent-001", signals, [])
        assert result is not None
        assert isinstance(result, IncidentRetrospective)
        assert result.created_by == "incident_review"
        assert "drift_action" in result.root_cause

    def test_evaluate_below_threshold_returns_none(self):
        """Severity below threshold should return None."""
        review = IncidentReview(severity_threshold=0.9)
        signals = [_make_drift(severity=0.5)]
        result = review.evaluate("agent-001", signals, [])
        assert result is None

    def test_evaluate_empty_signals_returns_none(self):
        """No signals should produce severity 0, returning None."""
        review = IncidentReview()
        result = review.evaluate("agent-001", [], [])
        assert result is None

    def test_evaluate_at_threshold_exact(self):
        """Severity exactly at threshold should return artefact."""
        review = IncidentReview(severity_threshold=0.5)
        signals = [_make_drift(severity=0.5)]
        # max=0.5, mean=0.5 -> 0.5*0.6 + 0.5*0.4 = 0.5 >= 0.5
        result = review.evaluate("agent-001", signals, [])
        assert result is not None

    def test_evaluate_mixed_signals(self):
        """Drift and reviewer signals together should produce artefact."""
        review = IncidentReview(severity_threshold=0.5)
        drift = [_make_drift(severity=0.8)]
        reviewer = [_make_reviewer(severity=0.3)]
        result = review.evaluate("agent-001", drift, reviewer)
        assert result is not None
        assert len(result.contributing_factors) == 2
        assert any("Drift" in f for f in result.contributing_factors)
        assert any("Reviewer" in f for f in result.contributing_factors)

    def test_triage_severity_mixed(self):
        """Weighted aggregate calculation with mixed signals."""
        drift = [_make_drift(severity=0.8)]
        reviewer = [_make_reviewer(severity=0.4)]
        sev = IncidentReview.triage_severity(drift, reviewer)
        # max=0.8, mean=(0.8+0.4)/2=0.6 -> 0.8*0.6 + 0.6*0.4 = 0.48+0.24 = 0.72
        assert sev == pytest.approx(0.72, rel=1e-6)

    def test_triage_severity_empty(self):
        """Empty signals should return 0.0."""
        assert IncidentReview.triage_severity([], []) == 0.0

    def test_triage_severity_only_drift(self):
        """Only drift signals should work."""
        drift = [_make_drift(severity=0.6)]
        sev = IncidentReview.triage_severity(drift, [])
        # max=0.6, mean=0.6 -> 0.6*0.6 + 0.6*0.4 = 0.36+0.24 = 0.6
        assert sev == pytest.approx(0.6, rel=1e-6)

    def test_triage_severity_only_reviewer(self):
        """Only reviewer signals should work."""
        reviewer = [_make_reviewer(severity=0.9)]
        sev = IncidentReview.triage_severity([], reviewer)
        # max=0.9, mean=0.9 -> 0.9*0.6 + 0.9*0.4 = 0.54+0.36 = 0.9
        assert sev == pytest.approx(0.9, rel=1e-6)

    def test_custom_emit_called(self):
        """Custom emit callback should be invoked with correct args."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        review = IncidentReview(severity_threshold=0.5, emit=fake_emit)
        signals = [_make_drift(severity=1.0)]
        result = review.evaluate("agent-001", signals, [])
        assert result is not None
        assert len(emitted) == 1
        assert emitted[0][0] == "incident_retrospective"
        assert emitted[0][1]["incident_id"] == result.incident_id

    def test_no_emit_when_below_threshold(self):
        """Emit should not be called when below threshold."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        review = IncidentReview(severity_threshold=0.9, emit=fake_emit)
        signals = [_make_drift(severity=0.5)]
        review.evaluate("agent-001", signals, [])
        assert len(emitted) == 0

    def test_root_cause_from_highest_severity(self):
        """Root cause should reflect the highest-severity signal."""
        review = IncidentReview(severity_threshold=0.3)
        drift = [
            _make_drift(severity=0.4, dimension="target"),
            _make_drift(severity=0.9, dimension="action"),
        ]
        result = review.evaluate("agent-001", drift, [])
        assert result is not None
        assert result.root_cause == "drift_action"

    def test_corrective_actions_generated(self):
        """Corrective actions should be generated per dimension."""
        review = IncidentReview(severity_threshold=0.5)
        drift = [
            _make_drift(severity=0.8, dimension="action"),
            _make_drift(severity=0.6, dimension="temporal"),
        ]
        result = review.evaluate("agent-001", drift, [])
        assert result is not None
        assert len(result.corrective_actions) == 2
        dims = {a["action"] for a in result.corrective_actions}
        assert "Investigate action drift" in dims
        assert "Investigate temporal drift" in dims

    def test_lessons_learned_empty_signals(self):
        """Lessons should say 'no drift signals' when none provided."""
        review = IncidentReview(severity_threshold=0.0)
        result = review.evaluate("agent-001", [], [])
        assert result is not None
        assert "No drift signals detected" in result.lessons_learned[0]
