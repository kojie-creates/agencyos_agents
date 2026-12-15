"""Tests for runtime/reflect/policy_feedback.py — PolicyFeedbackLoop."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.reflect.models import DriftSignal, IncidentRetrospective, PolicyFeedback
from src.protocols.runtime.reflect.policy_feedback import PolicyFeedbackLoop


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


def _make_incident(incident_id: str = "inc-001") -> IncidentRetrospective:
    return IncidentRetrospective(
        incident_id=incident_id,
        root_cause="test failure",
        contributing_factors=["high load"],
        corrective_actions=[{"action": "fix", "owner": "team"}],
        lessons_learned=["test"],
        created_by="tester",
        created_at=datetime.now(timezone.utc),
    )


# -- tests ------------------------------------------------------------------


class TestPolicyFeedbackLoop:
    def test_evaluate_returns_list(self):
        """Drift signals should produce PolicyFeedback artefacts."""
        loop = PolicyFeedbackLoop()
        signals = [_make_drift()]
        results = loop.evaluate("pol-001", signals, [])
        assert len(results) == 1
        assert isinstance(results[0], PolicyFeedback)
        assert results[0].policy_id == "pol-001"

    def test_evaluate_empty_signals_returns_empty(self):
        """No drift signals should return empty list."""
        loop = PolicyFeedbackLoop()
        results = loop.evaluate("pol-001", [], [])
        assert results == []

    def test_evaluate_with_incidents_adds_aggregate(self):
        """Incidents should trigger an additional aggregate feedback."""
        loop = PolicyFeedbackLoop()
        signals = [_make_drift()]
        incidents = [_make_incident()]
        results = loop.evaluate("pol-001", signals, incidents)
        # 1 per signal + 1 aggregate
        assert len(results) == 2
        # First is per-signal, second is aggregate
        assert results[0].policy_id == "pol-001"
        assert "incident_count" in results[1].observed_outcomes[0]

    def test_multiple_signals_each_produce_feedback(self):
        """Each drift signal should produce one feedback artefact."""
        loop = PolicyFeedbackLoop()
        signals = [
            _make_drift(dimension="action"),
            _make_drift(dimension="temporal"),
        ]
        results = loop.evaluate("pol-001", signals, [])
        assert len(results) == 2

    def test_suggest_amendments_action(self):
        """Action drift should return action-related amendments."""
        signal = _make_drift(dimension="action")
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("action boundary" in a.lower() for a in amends)

    def test_suggest_amendments_target(self):
        """Target drift should return target-related amendments."""
        signal = _make_drift(dimension="target")
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("target" in a.lower() for a in amends)

    def test_suggest_amendments_temporal(self):
        """Temporal drift should return temporal-related amendments."""
        signal = _make_drift(dimension="temporal")
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("scheduling" in a.lower() for a in amends)

    def test_suggest_amendments_outcome(self):
        """Outcome drift should return outcome-related amendments."""
        signal = _make_drift(dimension="outcome")
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("outcome" in a.lower() for a in amends)

    def test_suggest_amendments_semantic(self):
        """Semantic drift should return semantic-related amendments."""
        signal = _make_drift(dimension="semantic")
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("semantic" in a.lower() for a in amends)

    def test_suggest_amendments_unknown_dimension(self):
        """Unknown dimension should return fallback amendment."""
        signal = _make_drift(dimension="unknown")
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("manual" in a.lower() for a in amends)

    def test_suggest_amendments_high_severity_adds_escalation(self):
        """High severity should include escalation recommendation."""
        signal = _make_drift(dimension="action", severity=0.9)
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert any("escalate" in a.lower() for a in amends)

    def test_suggest_amendments_low_severity_no_escalation(self):
        """Low severity should not include escalation."""
        signal = _make_drift(dimension="action", severity=0.5)
        amends = PolicyFeedbackLoop.suggest_amendments(signal)
        assert not any("escalate" in a.lower() for a in amends)

    def test_custom_emit_called(self):
        """Custom emit callback should be invoked per artefact."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        loop = PolicyFeedbackLoop(emit=fake_emit)
        signals = [_make_drift()]
        results = loop.evaluate("pol-001", signals, [])
        assert len(emitted) == 1
        assert emitted[0][0] == "policy_feedback"
        assert emitted[0][1]["policy_id"] == "pol-001"

    def test_emit_called_for_aggregate(self):
        """Aggregate feedback should also trigger emit."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        loop = PolicyFeedbackLoop(emit=fake_emit)
        signals = [_make_drift()]
        incidents = [_make_incident()]
        loop.evaluate("pol-001", signals, incidents)
        assert len(emitted) == 2
        assert emitted[1][0] == "policy_feedback"

    def test_drift_signals_triggered_includes_incidents(self):
        """drift_signals_triggered should include incident IDs."""
        loop = PolicyFeedbackLoop()
        signals = [_make_drift()]
        incidents = [_make_incident("inc-999")]
        results = loop.evaluate("pol-001", signals, incidents)
        assert "inc-999" in results[0].drift_signals_triggered

    def test_observed_outcomes_contains_signal_data(self):
        """observed_outcomes should reflect signal dimension and severity."""
        loop = PolicyFeedbackLoop()
        signals = [_make_drift(dimension="target", severity=0.75)]
        results = loop.evaluate("pol-001", signals, [])
        outcome = results[0].observed_outcomes[0]
        assert outcome["dimension"] == "target"
        assert outcome["severity"] == 0.75
