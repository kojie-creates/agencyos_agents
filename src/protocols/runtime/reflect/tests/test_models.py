"""Tests for runtime/reflect/models.py — dataclass construction and defaults."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.reflect.models import (
    DriftSignal,
    IncidentRetrospective,
    IntelligencePattern,
    ModelRefreshGovernanceEvent,
    PolicyFeedback,
    ReviewerDriftSignal,
    TrustScore,
    WitnessStreamReader,
)


class TestWitnessStreamReaderModel:
    def test_construction(self):
        t0 = datetime.now(timezone.utc)
        t1 = datetime.now(timezone.utc)
        obj = WitnessStreamReader(filter={"event_type": "test"}, time_range=(t0, t1))
        assert obj.filter == {"event_type": "test"}
        assert obj.time_range == (t0, t1)


class TestTrustScore:
    def test_construction(self):
        t0 = datetime.now(timezone.utc)
        t1 = datetime.now(timezone.utc)
        now = datetime.now(timezone.utc)
        obj = TrustScore(
            agent_id="agent-001",
            score=0.85,
            asymmetry_evidence={"violations": [], "successes": []},
            computed_at=now,
            window=(t0, t1),
        )
        assert obj.agent_id == "agent-001"
        assert obj.score == 0.85
        assert obj.window == (t0, t1)


class TestDriftSignal:
    def test_construction(self):
        now = datetime.now(timezone.utc)
        obj = DriftSignal(
            agent_id="agent-001",
            dimension="action",
            severity=0.75,
            baseline={"action_count": 10},
            observed={"action_count": 25},
            divergence=0.5,
            evidence_refs=["ev-1", "ev-2"],
            detected_at=now,
        )
        assert obj.agent_id == "agent-001"
        assert obj.dimension == "action"
        assert obj.severity == 0.75
        assert obj.evidence_refs == ["ev-1", "ev-2"]

    @pytest.mark.parametrize("dim", ["action", "target", "temporal", "outcome", "semantic"])
    def test_valid_dimensions(self, dim):
        now = datetime.now(timezone.utc)
        obj = DriftSignal(
            agent_id="a", dimension=dim, severity=0.5,
            baseline={}, observed={}, divergence=0.0,
            evidence_refs=[], detected_at=now,
        )
        assert obj.dimension == dim


class TestReviewerDriftSignal:
    def test_construction(self):
        now = datetime.now(timezone.utc)
        obj = ReviewerDriftSignal(
            reviewer_id="reviewer-001",
            severity=0.4,
            evidence_refs=["ev-1"],
            dimension="overrides_increasing",
            detected_at=now,
        )
        assert obj.reviewer_id == "reviewer-001"
        assert obj.dimension == "overrides_increasing"

    @pytest.mark.parametrize(
        "dim",
        ["overrides_increasing", "time_to_review", "consistency_score", "fatigue_indicator"],
    )
    def test_valid_dimensions(self, dim):
        now = datetime.now(timezone.utc)
        obj = ReviewerDriftSignal(
            reviewer_id="r", severity=0.5,
            evidence_refs=[], dimension=dim, detected_at=now,
        )
        assert obj.dimension == dim


class TestIncidentRetrospective:
    def test_construction(self):
        now = datetime.now(timezone.utc)
        obj = IncidentRetrospective(
            incident_id="inc-001",
            root_cause="missed boundary check",
            contributing_factors=["high load", "stale config"],
            corrective_actions=[{"action": "update validator", "owner": "team-a"}],
            lessons_learned=["always validate input"],
            created_by="system",
            created_at=now,
        )
        assert obj.incident_id == "inc-001"
        assert len(obj.contributing_factors) == 2


class TestPolicyFeedback:
    def test_construction(self):
        now = datetime.now(timezone.utc)
        obj = PolicyFeedback(
            policy_id="pol-001",
            observed_outcomes=[{"event": "test", "result": "pass"}],
            suggested_amendments=["tighten threshold"],
            drift_signals_triggered=["sig-001"],
            created_at=now,
        )
        assert obj.policy_id == "pol-001"
        assert obj.created_at == now


class TestModelRefreshGovernanceEvent:
    def test_construction(self):
        now = datetime.now(timezone.utc)
        obj = ModelRefreshGovernanceEvent(
            model_id="model-x",
            prior_hash="abc123",
            new_hash="def456",
            governance_attestation={"approved": True, "reviewer": "admin"},
            refresh_reason="accuracy degradation",
            performed_by="admin",
            performed_at=now,
        )
        assert obj.model_id == "model-x"
        assert obj.prior_hash == "abc123"
        assert obj.new_hash == "def456"


class TestIntelligencePattern:
    def test_construction(self):
        now = datetime.now(timezone.utc)
        obj = IntelligencePattern(
            pattern_id="pat-001",
            scope="agent-group-a",
            pattern_kind="drift_cluster",
            evidence_refs=["sig-001", "sig-002"],
            confidence=0.85,
            description="Agents A and B showing correlated action drift",
            recommendation="Review action distribution",
            detected_at=now,
        )
        assert obj.pattern_id == "pat-001"
        assert obj.pattern_kind == "drift_cluster"
        assert obj.recommendation == "Review action distribution"

    @pytest.mark.parametrize(
        "kind",
        ["escalation_pattern", "drift_cluster", "policy_ineffectiveness", "trust_correlation"],
    )
    def test_valid_kinds(self, kind):
        now = datetime.now(timezone.utc)
        obj = IntelligencePattern(
            pattern_id="p", scope="s", pattern_kind=kind,
            evidence_refs=[], confidence=0.5,
            description="test", recommendation=None,
            detected_at=now,
        )
        assert obj.pattern_kind == kind
