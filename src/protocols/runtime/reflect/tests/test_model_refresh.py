"""Tests for runtime/reflect/model_refresh.py — ModelRefreshGovernance."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.reflect.models import (
    DriftSignal,
    IncidentRetrospective,
    ModelRefreshGovernanceEvent,
)
from src.protocols.runtime.reflect.model_refresh import ModelRefreshGovernance


# -- helpers ----------------------------------------------------------------


def _make_drift(
    agent_id: str = "agent-001",
    dimension: str = "action",
    severity: float = 0.5,
) -> DriftSignal:
    return DriftSignal(
        agent_id=agent_id,
        dimension=dimension,
        severity=severity,
        baseline={},
        observed={},
        divergence=0.3,
        evidence_refs=[],
        detected_at=datetime.now(timezone.utc),
    )


def _make_incident() -> IncidentRetrospective:
    return IncidentRetrospective(
        incident_id="inc-001",
        root_cause="test",
        contributing_factors=[],
        corrective_actions=[],
        lessons_learned=[],
        created_by="test",
        created_at=datetime.now(timezone.utc),
    )


# -- tests ------------------------------------------------------------------


class TestModelRefreshGovernance:
    def test_attest_returns_event(self):
        """attest should create and return a ModelRefreshGovernanceEvent."""
        gov = ModelRefreshGovernance()
        result = gov.attest(
            model_id="model-x",
            prior_hash="abc",
            new_hash="def",
            refresh_reason="accuracy degradation",
            performed_by="admin",
        )
        assert isinstance(result, ModelRefreshGovernanceEvent)
        assert result.model_id == "model-x"
        assert result.prior_hash == "abc"
        assert result.new_hash == "def"
        assert result.refresh_reason == "accuracy degradation"
        assert result.performed_by == "admin"

    def test_attest_with_governance_evidence(self):
        """governance_evidence should be stored in the artefact."""
        gov = ModelRefreshGovernance()
        evidence = {"approved": True, "reviewer": "alice"}
        result = gov.attest(
            model_id="model-y",
            prior_hash="old",
            new_hash="new",
            refresh_reason="drift detected",
            performed_by="bob",
            governance_evidence=evidence,
        )
        assert result.governance_attestation == evidence

    def test_attest_default_governance_evidence(self):
        """Missing governance_evidence should default to empty dict."""
        gov = ModelRefreshGovernance()
        result = gov.attest(
            model_id="model-z",
            prior_hash="aaa",
            new_hash="bbb",
            refresh_reason="scheduled",
            performed_by="system",
        )
        assert result.governance_attestation == {}

    def test_should_refresh_high_severity(self):
        """Drift signals above 0.7 should trigger refresh."""
        signals = [_make_drift(severity=0.8)]
        assert ModelRefreshGovernance.should_refresh(signals, []) is True

    def test_should_refresh_with_incidents(self):
        """Incidents alone should trigger refresh."""
        assert ModelRefreshGovernance.should_refresh([], [_make_incident()]) is True

    def test_should_refresh_both(self):
        """Both high severity and incidents should trigger refresh."""
        signals = [_make_drift(severity=0.9)]
        incidents = [_make_incident()]
        assert ModelRefreshGovernance.should_refresh(signals, incidents) is True

    def test_should_not_refresh_low_severity(self):
        """Low severity signals with no incidents should not trigger refresh."""
        signals = [_make_drift(severity=0.5)]
        assert ModelRefreshGovernance.should_refresh(signals, []) is False

    def test_should_not_refresh_empty(self):
        """No signals and no incidents should not trigger refresh."""
        assert ModelRefreshGovernance.should_refresh([], []) is False

    def test_should_refresh_at_threshold(self):
        """Severity exactly at 0.7 should NOT trigger refresh (strictly greater)."""
        signals = [_make_drift(severity=0.7)]
        assert ModelRefreshGovernance.should_refresh(signals, []) is False

    def test_should_refresh_just_above_threshold(self):
        """Severity just above 0.7 should trigger refresh."""
        signals = [_make_drift(severity=0.7001)]
        assert ModelRefreshGovernance.should_refresh(signals, []) is True

    def test_should_refresh_multiple_signals_none_high(self):
        """Multiple low signals should NOT trigger refresh."""
        signals = [
            _make_drift(severity=0.3),
            _make_drift(severity=0.5),
            _make_drift(severity=0.6),
        ]
        assert ModelRefreshGovernance.should_refresh(signals, []) is False

    def test_attest_timestamp_set(self):
        """performed_at should be set to a valid datetime."""
        gov = ModelRefreshGovernance()
        result = gov.attest(
            model_id="model-ts",
            prior_hash="a",
            new_hash="b",
            refresh_reason="test",
            performed_by="test",
        )
        assert isinstance(result.performed_at, datetime)

    # WQ-UNI-3151 -- single-source-of-truth integration
    def test_attest_writes_inventory_when_supplied(self):
        from src.protocols.runtime.model_inventory.schema import (
            ModelRecord,
            ModelStatus,
            RiskTier,
        )
        from src.protocols.runtime.model_inventory.store import ModelInventoryStore
        from src.protocols.runtime.model_inventory.version_tracker import ModelVersionTracker

        store = ModelInventoryStore()
        tracker = ModelVersionTracker()
        store.register(ModelRecord(
            model_id="model-int",
            name="m",
            provider="p",
            version="1",
            registered_at="2026-01-01T00:00:00Z",
            risk_tier=RiskTier.LOW,
            frameworks=[],
            status=ModelStatus.ACTIVE,
            version_hash="prior_h",
        ))
        gov = ModelRefreshGovernance(
            emit=lambda *a, **k: None,
            inventory_store=store,
            version_tracker=tracker,
        )
        gov.attest(
            model_id="model-int",
            prior_hash="prior_h",
            new_hash="new_h",
            refresh_reason="r",
            performed_by="u",
        )
        assert store.get("model-int").version_hash == "new_h"
        assert tracker.is_current_hash("model-int", "new_h") is True

    def test_attest_no_inventory_write_when_model_absent(self):
        from src.protocols.runtime.model_inventory.store import ModelInventoryStore
        from src.protocols.runtime.model_inventory.version_tracker import ModelVersionTracker

        store = ModelInventoryStore()
        tracker = ModelVersionTracker()
        gov = ModelRefreshGovernance(
            emit=lambda *a, **k: None,
            inventory_store=store,
            version_tracker=tracker,
        )
        # Model is not registered -> store is not mutated, but tracker still records.
        gov.attest(
            model_id="ghost",
            prior_hash="a",
            new_hash="b",
            refresh_reason="r",
            performed_by="u",
        )
        assert store.get("ghost") is None
        assert tracker.is_current_hash("ghost", "b") is True

    def test_attest_inventory_only_no_tracker(self):
        from src.protocols.runtime.model_inventory.schema import (
            ModelRecord,
            ModelStatus,
            RiskTier,
        )
        from src.protocols.runtime.model_inventory.store import ModelInventoryStore

        store = ModelInventoryStore()
        store.register(ModelRecord(
            model_id="m",
            name="m",
            provider="p",
            version="1",
            registered_at="2026-01-01T00:00:00Z",
            risk_tier=RiskTier.LOW,
            frameworks=[],
            status=ModelStatus.ACTIVE,
            version_hash="old",
        ))
        gov = ModelRefreshGovernance(
            emit=lambda *a, **k: None,
            inventory_store=store,
        )
        gov.attest(
            model_id="m",
            prior_hash="old",
            new_hash="new",
            refresh_reason="r",
            performed_by="u",
        )
        assert store.get("m").version_hash == "new"

    def test_should_refresh_active_filter_excludes(self):
        # Drift signal has severity 0.9 but its agent is NOT in the active set.
        signals = [_make_drift(agent_id="retired-model", severity=0.9)]
        result = ModelRefreshGovernance.should_refresh(
            signals, [], active_model_ids=["live-model"],
        )
        assert result is False

    def test_should_refresh_active_filter_includes(self):
        signals = [_make_drift(agent_id="live-model", severity=0.9)]
        result = ModelRefreshGovernance.should_refresh(
            signals, [], active_model_ids=["live-model"],
        )
        assert result is True

    def test_should_refresh_active_filter_empty_set(self):
        # Empty active set -> all signals filtered out; incidents still trigger.
        signals = [_make_drift(severity=0.9)]
        assert ModelRefreshGovernance.should_refresh(
            signals, [], active_model_ids=[],
        ) is False
        assert ModelRefreshGovernance.should_refresh(
            signals, [_make_incident()], active_model_ids=[],
        ) is True

    def test_custom_emit_called(self):
        """Custom emit callback should be invoked with correct args."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        gov = ModelRefreshGovernance(emit=fake_emit)
        result = gov.attest(
            model_id="model-emit",
            prior_hash="old",
            new_hash="new",
            refresh_reason="test",
            performed_by="test",
        )
        assert len(emitted) == 1
        assert emitted[0][0] == "model_refresh_event"
        assert emitted[0][1]["model_id"] == "model-emit"
        assert emitted[0][1]["prior_hash"] == "old"
        assert emitted[0][1]["new_hash"] == "new"
