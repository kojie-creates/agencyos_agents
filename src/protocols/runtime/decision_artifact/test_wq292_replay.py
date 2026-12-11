"""
Tests for WQ-292 — Deterministic Replay & Decision Reproducibility Guarantee.

Tests cover:
  - ReplayResultRecord construction and to_dict
  - ReplayVarianceExplanation construction and to_dict
  - ReplayParams default values
  - DeterminismMode enum values
  - InMemoryReplayResultStore put/get/get_by_decision/list_all
  - ReplayError hierarchy (DecisionArtifactNotFound, ReplayDependencyMissing, ReplayEngineError)
  - ArtifactReplayEngine replay() with mocked stores and engine
  - STRICT vs BOUNDED mode match evaluation
  - Variance explanation generation for BOUNDED mode
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import pytest

from src.protocols.runtime.decision_artifact import (
    DeterminismMode,
    ReplayParams,
    ReplayResultRecord,
    ReplayVarianceExplanation,
    InMemoryReplayResultStore,
    ArtifactReplayEngine,
    DecisionArtifactNotFound,
    ReplayDependencyMissing,
    ReplayEngineError,
    ReplayError,
)


# ---------------------------------------------------------------------------
# DeterminismMode tests
# ---------------------------------------------------------------------------

class TestDeterminismMode:
    def test_strict_value(self):
        assert DeterminismMode.STRICT == "STRICT"

    def test_bounded_value(self):
        assert DeterminismMode.BOUNDED == "BOUNDED"

    def test_is_string_enum(self):
        assert isinstance(DeterminismMode.STRICT, str)


# ---------------------------------------------------------------------------
# ReplayParams tests
# ---------------------------------------------------------------------------

class TestReplayParams:
    def test_defaults(self):
        params = ReplayParams()
        assert params.determinism_mode == DeterminismMode.STRICT
        assert params.model_id is None
        assert params.execution_environment == {}
        assert params.allow_stale_rules is False

    def test_custom_values(self):
        params = ReplayParams(
            determinism_mode=DeterminismMode.BOUNDED,
            model_id="gpt-4o-2025-01-01",
            execution_environment={"host": "prod-1"},
            allow_stale_rules=True,
        )
        assert params.determinism_mode == DeterminismMode.BOUNDED
        assert params.model_id == "gpt-4o-2025-01-01"
        assert params.execution_environment == {"host": "prod-1"}
        assert params.allow_stale_rules is True

    def test_to_dict(self):
        params = ReplayParams(determinism_mode=DeterminismMode.BOUNDED, model_id="test-model")
        d = params.to_dict()
        assert d["determinism_mode"] == "BOUNDED"
        assert d["model_id"] == "test-model"
        assert d["execution_environment"] == {}
        assert d["allow_stale_rules"] is False


# ---------------------------------------------------------------------------
# ReplayVarianceExplanation tests
# ---------------------------------------------------------------------------

class TestReplayVarianceExplanation:
    def test_acceptable_severity(self):
        exp = ReplayVarianceExplanation(
            root_cause="model_output_nondeterministic",
            explanation="Model output differed between original and replay.",
            affected_fields=("replayed_decision", "original_decision"),
            severity="acceptable",
        )
        assert exp.root_cause == "model_output_nondeterministic"
        assert exp.severity == "acceptable"
        d = exp.to_dict()
        assert d["affected_fields"] == ["replayed_decision", "original_decision"]

    def test_anomaly_severity(self):
        exp = ReplayVarianceExplanation(
            root_cause="unknown",
            explanation="Unexplained divergence requiring investigation.",
            affected_fields=("replayed_decision",),
            severity="anomaly",
        )
        assert exp.severity == "anomaly"


# ---------------------------------------------------------------------------
# ReplayResultRecord tests
# ---------------------------------------------------------------------------

class TestReplayResultRecord:
    def test_to_dict_with_variance(self):
        variance = ReplayVarianceExplanation(
            root_cause="model_output_nondeterministic",
            explanation="Model output differed.",
            affected_fields=("replayed_decision",),
            severity="acceptable",
        )
        record = ReplayResultRecord(
            decision_id="dec-001",
            replay_id="replay-001",
            performed_at="2026-04-12T00:00:00+00:00",
            original_decision="pass",
            replayed_decision="block",
            matched=False,
            determinism_mode=DeterminismMode.BOUNDED,
            variance_explanation=variance,
            rule_version_id="GOV-R001:1.0.0",
            rule_version_available=True,
            trace_id="trace_1_1",
            trace_available=True,
            replay_environment={"host": "prod-1"},
            error=None,
        )
        d = record.to_dict()
        assert d["decision_id"] == "dec-001"
        assert d["matched"] is False
        assert d["variance_explanation"]["root_cause"] == "model_output_nondeterministic"
        assert d["variance_explanation"]["severity"] == "acceptable"

    def test_to_dict_without_variance(self):
        record = ReplayResultRecord(
            decision_id="dec-002",
            replay_id="replay-002",
            performed_at="2026-04-12T00:00:00+00:00",
            original_decision="pass",
            replayed_decision="pass",
            matched=True,
            determinism_mode=DeterminismMode.STRICT,
            variance_explanation=None,
            rule_version_id="GOV-R001:1.0.0",
            rule_version_available=True,
            trace_id="trace_2_1",
            trace_available=True,
            replay_environment={},
            error=None,
        )
        d = record.to_dict()
        assert d["matched"] is True
        assert d["variance_explanation"] is None

    def test_to_dict_with_error(self):
        record = ReplayResultRecord(
            decision_id="dec-003",
            replay_id="replay-003",
            performed_at="2026-04-12T00:00:00+00:00",
            original_decision="pass",
            replayed_decision="",
            matched=False,
            determinism_mode=DeterminismMode.STRICT,
            variance_explanation=None,
            rule_version_id="",
            rule_version_available=False,
            trace_id=None,
            trace_available=False,
            replay_environment={},
            error="Rule version not found in store",
        )
        d = record.to_dict()
        assert d["error"] == "Rule version not found in store"


# ---------------------------------------------------------------------------
# InMemoryReplayResultStore tests
# ---------------------------------------------------------------------------

class TestInMemoryReplayResultStore:
    def test_put_and_get(self):
        store = InMemoryReplayResultStore()
        record = _make_record(decision_id="dec-001", replay_id="replay-001")
        store.put(record)
        retrieved = store.get("dec-001", "replay-001")
        assert retrieved is not None
        assert retrieved.decision_id == "dec-001"

    def test_get_not_found(self):
        store = InMemoryReplayResultStore()
        result = store.get("nonexistent", "nonexistent")
        assert result is None

    def test_get_by_decision_multiple(self):
        store = InMemoryReplayResultStore()
        for i in range(3):
            store.put(_make_record(decision_id="dec-001", replay_id=f"replay-{i}"))
        results = store.get_by_decision("dec-001")
        assert len(results) == 3

    def test_get_by_decision_empty(self):
        store = InMemoryReplayResultStore()
        results = store.get_by_decision("dec-999")
        assert results == []

    def test_list_all(self):
        store = InMemoryReplayResultStore()
        store.put(_make_record("dec-A", "r-A"))
        store.put(_make_record("dec-B", "r-B"))
        all_records = store.list_all()
        assert len(all_records) == 2

    def test_list_all_empty(self):
        store = InMemoryReplayResultStore()
        assert store.list_all() == []

    def test_put_idempotent_by_key(self):
        store = InMemoryReplayResultStore()
        record1 = _make_record(decision_id="dec-X", replay_id="replay-X")
        record2 = _make_record(decision_id="dec-X", replay_id="replay-Y")
        store.put(record1)
        store.put(record2)
        # Both records exist under different keys
        assert store.get("dec-X", "replay-X") is not None
        assert store.get("dec-X", "replay-Y") is not None

    def test_put_requires_non_empty_ids(self):
        store = InMemoryReplayResultStore()
        record_empty_decision = _make_record("", "replay-1")
        with pytest.raises(ValueError):
            store.put(record_empty_decision)


# ---------------------------------------------------------------------------
# ReplayError hierarchy tests
# ---------------------------------------------------------------------------

class TestReplayErrorHierarchy:
    def test_base_catch_all(self):
        with pytest.raises(ReplayError):
            raise ReplayError("generic error")

    def test_decision_artifact_not_found(self):
        exc = DecisionArtifactNotFound("dec-123")
        assert exc.decision_id == "dec-123"
        assert "dec-123" in str(exc)

    def test_replay_dependency_missing(self):
        exc = ReplayDependencyMissing("GOV-R001:1.0.0")
        assert exc.missing_dependency == "GOV-R001:1.0.0"
        assert "missing dependency" in str(exc)

    def test_replay_engine_error_chains_cause(self):
        inner = ValueError("original error")
        exc = ReplayEngineError("engine failed", inner)
        assert exc.__cause__ is inner
        assert "engine failed" in str(exc)


# ---------------------------------------------------------------------------
# ArtifactReplayEngine — match evaluation tests
# ---------------------------------------------------------------------------

class TestArtifactReplayEngineMatchEvaluation:
    """
    Unit test ArtifactReplayEngine._evaluate_match by constructing
    an engine with mocked sub-components and testing the match logic
    directly through the private method.
    """

    def _make_engine(self):
        # Use a minimal mock setup — engine with None stores
        # _evaluate_match is tested directly via a private method call
        # using a real ArtifactReplayEngine instance with safe mock stores
        from src.protocols.runtime.decision_artifact.replay_store import InMemoryReplayResultStore

        class _DummyArtifactStore:
            def get(self, decision_id):
                return None

        class _DummyVersionStore:
            def get_history(self, rule_id):
                return []

        class _DummyEventLog:
            def __call__(self, trace_id=None, turn_number=None):
                return []

        store = InMemoryReplayResultStore()
        engine = ArtifactReplayEngine(
            artifact_store=_DummyArtifactStore(),
            version_store=_DummyVersionStore(),
            event_log=_DummyEventLog(),
            replay_store=store,
        )
        return engine

    def test_strict_mode_identical_outcome(self):
        engine = self._make_engine()

        # Mock ReplayResult with is_consistent=True
        class _MockReplayResult:
            is_consistent = True
            replayed_outcome = "pass"
            rule_version_id = "GOV-R001:1.0.0"

        matched, variance = engine._evaluate_match(
            original_decision="pass",
            replayed_outcome="pass",
            mode=DeterminismMode.STRICT,
            replay_result=_MockReplayResult(),
        )
        assert matched is True
        assert variance is None

    def test_strict_mode_divergence(self):
        engine = self._make_engine()

        class _MockReplayResult:
            is_consistent = False
            replayed_outcome = "block"

        matched, variance = engine._evaluate_match(
            original_decision="pass",
            replayed_outcome="block",
            mode=DeterminismMode.STRICT,
            replay_result=_MockReplayResult(),
        )
        assert matched is False
        assert variance is not None
        assert variance.severity == "anomaly"
        assert "STRICT mode" in variance.explanation

    def test_bounded_mode_divergence_acceptable(self):
        engine = self._make_engine()

        class _MockReplayResult:
            is_consistent = False
            replayed_outcome = "block"

        matched, variance = engine._evaluate_match(
            original_decision="pass",
            replayed_outcome="block",
            mode=DeterminismMode.BOUNDED,
            replay_result=_MockReplayResult(),
        )
        assert matched is False
        assert variance is not None
        # root cause classified as model_output_nondeterministic
        assert variance.root_cause == "model_output_nondeterministic"
        assert variance.severity == "acceptable"

    def test_bounded_mode_identical_outcome(self):
        engine = self._make_engine()

        class _MockReplayResult:
            is_consistent = True
            replayed_outcome = "pass"

        matched, variance = engine._evaluate_match(
            original_decision="pass",
            replayed_outcome="pass",
            mode=DeterminismMode.BOUNDED,
            replay_result=_MockReplayResult(),
        )
        assert matched is True
        assert variance is None


# ---------------------------------------------------------------------------
# ArtifactReplayEngine — replay() method tests
# ---------------------------------------------------------------------------

class TestArtifactReplayEngineReplay:
    def _make_engine(self, artifact_store, version_store, event_log):
        from src.protocols.runtime.decision_artifact.replay_store import InMemoryReplayResultStore

        class _DummyReplayEngine:
            def __init__(self, result_to_return):
                self._result = result_to_return

            def replay(self, trace_id):
                return self._result

        dummy_replay_engine = _DummyReplayEngine(None)
        engine = ArtifactReplayEngine(
            artifact_store=artifact_store,
            version_store=version_store,
            event_log=event_log,
            replay_store=InMemoryReplayResultStore(),
            replay_engine=dummy_replay_engine,
        )
        return engine

    def test_decision_artifact_not_found_raises(self):
        class _DummyArtifactStore:
            def get(self, decision_id):
                return None

        engine = self._make_engine(
            artifact_store=_DummyArtifactStore(),
            version_store=None,
            event_log=None,
        )

        from src.protocols.runtime.decision_artifact import ReplayParams

        with pytest.raises(DecisionArtifactNotFound):
            engine.replay("nonexistent-decision", ReplayParams())

    def test_empty_rule_set_raises_dependency_missing(self):
        from src.protocols.runtime.decision_artifact import ReplayParams
        from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
        from datetime import datetime, timezone

        artifact = CanonicalDecisionArtifact(
            decision_id="dec-001",
            timestamp=datetime.now(timezone.utc).isoformat(),
            input_hash="abc123",
            rule_set=(),  # Empty
            trace_hash="trace-hash-abc",
            decision="pass",
            execution_metadata={},
            artifact_metadata={},
            issuer_id="test-issuer",
            key_id="test-key",
            algorithm="Ed25519",
            signature="sig",
        )

        class _DummyArtifactStore:
            def get(self, decision_id):
                return artifact

        class _DummyVersionStore:
            def get_history(self, rule_id):
                return []

        class _DummyEventLog:
            def __call__(self, trace_id=None, turn_number=None):
                return []

        engine = self._make_engine(
            artifact_store=_DummyArtifactStore(),
            version_store=_DummyVersionStore(),
            event_log=_DummyEventLog(),
        )

        params = ReplayParams()
        with pytest.raises(ReplayDependencyMissing):
            engine.replay("dec-001", params)


# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------

def _make_record(
    decision_id: str,
    replay_id: str,
    original_decision: str = "pass",
    replayed_decision: str = "pass",
    matched: bool = True,
    determinism_mode: DeterminismMode = DeterminismMode.STRICT,
) -> ReplayResultRecord:
    return ReplayResultRecord(
        decision_id=decision_id,
        replay_id=replay_id,
        performed_at=datetime.now(timezone.utc).isoformat(),
        original_decision=original_decision,
        replayed_decision=replayed_decision,
        matched=matched,
        determinism_mode=determinism_mode,
        variance_explanation=None,
        rule_version_id="GOV-R001:1.0.0",
        rule_version_available=True,
        trace_id="trace_1_1",
        trace_available=True,
        replay_environment={},
        error=None,
    )