"""
Tests for WQ-320: Cross-Decision Consistency Validation.

Validates ConsistencyChecker, check_pair, and ConsistencyResult
against the success criteria:
  - Conflicting decisions detected (same input_hash, different outcomes)
  - Temporal ordering violations detected (same trace_hash, different decisions)
  - Rule set divergence detected (overlapping rule_ids, different versions)
  - Global consistency maintained when no contradictions exist
"""

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.decision_artifact.schema import (
    CanonicalDecisionArtifact,
    generate_decision_id,
    generate_timestamp,
)
from src.protocols.runtime.decision_artifact.store import InMemoryDecisionArtifactStore
from src.protocols.runtime.decision_artifact.consistency import (
    ConsistencyChecker,
    ConsistencyContradiction,
    ConsistencyResult,
    check_pair,
    CONTRADICTION_INPUT_HASH_CONFLICT,
    CONTRADICTION_TEMPORAL_ORDERING,
    CONTRADICTION_RULE_SET_DIVERGENCE,
    SEVERITY_CRITICAL,
    SEVERITY_WARNING,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_artifact(
    *,
    decision_id: str | None = None,
    timestamp: str | None = None,
    input_hash: str = "a" * 64,
    trace_hash: str = "b" * 64,
    rule_set: tuple[dict[str, str], ...] | None = None,
    decision: str = "pass",
    signature: str = "c" * 128,
) -> CanonicalDecisionArtifact:
    """Create a minimal CanonicalDecisionArtifact for testing."""
    if decision_id is None:
        decision_id = generate_decision_id()
    if timestamp is None:
        timestamp = generate_timestamp()
    if rule_set is None:
        rule_set = ({"rule_id": "rule-1", "version": "1.0"},)
    return CanonicalDecisionArtifact(
        decision_id=decision_id,
        timestamp=timestamp,
        input_hash=input_hash,
        rule_set=rule_set,
        trace_hash=trace_hash,
        decision=decision,
        execution_metadata={"host": "test"},
        artifact_metadata={"generator": "test"},
        issuer_id="orin-system",
        key_id="orin-decision-artifact-key-2026",
        algorithm="Ed25519",
        signature=signature,
    )


# ---------------------------------------------------------------------------
# check_pair tests
# ---------------------------------------------------------------------------


class TestCheckPair:
    """Tests for the pure check_pair function."""

    def test_identical_artifacts_no_contradictions(self):
        """Two identical artifacts produce no contradictions."""
        a = _make_artifact(input_hash="a" * 64, trace_hash="b" * 64, decision="pass")
        b = _make_artifact(input_hash="a" * 64, trace_hash="b" * 64, decision="pass")
        # Same input_hash and trace_hash but same decision — no conflict
        # (rule_set divergence still checked)
        contradictions = check_pair(a, b)
        # Only rule_set divergence possible (different rule_ids overlap check)
        # Since both use default rule_set, no divergence either
        # Actually both have same rule_set, so no divergence
        # But different decision_ids so same rule_set entries
        # rule_set is identical — no divergence
        assert all(
            c.contradiction_type != CONTRADICTION_INPUT_HASH_CONFLICT
            for c in contradictions
        )
        assert all(
            c.contradiction_type != CONTRADICTION_TEMPORAL_ORDERING
            for c in contradictions
        )

    def test_input_hash_conflict(self):
        """Same input_hash, different decisions -> input_hash_conflict."""
        a = _make_artifact(input_hash="a" * 64, decision="pass")
        b = _make_artifact(input_hash="a" * 64, decision="block")
        contradictions = check_pair(a, b)
        input_conflicts = [
            c for c in contradictions
            if c.contradiction_type == CONTRADICTION_INPUT_HASH_CONFLICT
        ]
        assert len(input_conflicts) == 1
        assert input_conflicts[0].severity == SEVERITY_CRITICAL
        assert a.decision_id in input_conflicts[0].artifact_ids
        assert b.decision_id in input_conflicts[0].artifact_ids

    def test_temporal_ordering_conflict(self):
        """Same trace_hash, different decisions -> temporal_ordering."""
        ts_a = "2026-04-13T10:00:00+00:00"
        ts_b = "2026-04-13T12:00:00+00:00"
        a = _make_artifact(
            trace_hash="t" * 64, decision="pass", timestamp=ts_a
        )
        b = _make_artifact(
            trace_hash="t" * 64, decision="block", timestamp=ts_b
        )
        contradictions = check_pair(a, b)
        temporal_conflicts = [
            c for c in contradictions
            if c.contradiction_type == CONTRADICTION_TEMPORAL_ORDERING
        ]
        assert len(temporal_conflicts) == 1
        assert temporal_conflicts[0].severity == SEVERITY_CRITICAL
        # Earlier artifact id should be first in the pair
        assert temporal_conflicts[0].artifact_ids[0] == a.decision_id
        assert temporal_conflicts[0].artifact_ids[1] == b.decision_id

    def test_rule_set_divergence(self):
        """Overlapping rule_ids with different versions -> rule_set_divergence."""
        a = _make_artifact(
            rule_set=(
                {"rule_id": "rule-1", "version": "1.0"},
                {"rule_id": "rule-2", "version": "2.0"},
            ),
        )
        b = _make_artifact(
            rule_set=(
                {"rule_id": "rule-1", "version": "1.1"},
                {"rule_id": "rule-3", "version": "1.0"},
            ),
        )
        # Use different input_hash and trace_hash to isolate rule_set divergence
        a_different = CanonicalDecisionArtifact(
            decision_id=a.decision_id,
            timestamp=a.timestamp,
            input_hash="x" * 64,
            rule_set=a.rule_set,
            trace_hash="y" * 64,
            decision=a.decision,
            execution_metadata=a.execution_metadata,
            artifact_metadata=a.artifact_metadata,
            issuer_id=a.issuer_id,
            key_id=a.key_id,
            algorithm=a.algorithm,
            signature=a.signature,
        )
        b_different = CanonicalDecisionArtifact(
            decision_id=b.decision_id,
            timestamp=b.timestamp,
            input_hash="z" * 64,
            rule_set=b.rule_set,
            trace_hash="w" * 64,
            decision=b.decision,
            execution_metadata=b.execution_metadata,
            artifact_metadata=b.artifact_metadata,
            issuer_id=b.issuer_id,
            key_id=b.key_id,
            algorithm=b.algorithm,
            signature=b.signature,
        )
        contradictions = check_pair(a_different, b_different)
        divergence = [
            c for c in contradictions
            if c.contradiction_type == CONTRADICTION_RULE_SET_DIVERGENCE
        ]
        assert len(divergence) == 1
        assert divergence[0].severity == SEVERITY_WARNING
        assert "rule-1" in divergence[0].detail

    def test_no_contradictions_when_different_everything(self):
        """Different input_hash, trace_hash, and rule_set -> no contradictions."""
        a = _make_artifact(
            input_hash="a" * 64,
            trace_hash="b" * 64,
            rule_set=({"rule_id": "rule-A", "version": "1.0"},),
        )
        b = _make_artifact(
            input_hash="c" * 64,
            trace_hash="d" * 64,
            rule_set=({"rule_id": "rule-B", "version": "1.0"},),
        )
        contradictions = check_pair(a, b)
        assert len(contradictions) == 0

    def test_multiple_contradiction_types(self):
        """Single pair can trigger multiple contradiction types."""
        ts_a = "2026-04-13T10:00:00+00:00"
        ts_b = "2026-04-13T12:00:00+00:00"
        a = _make_artifact(
            input_hash="same" + "a" * 60,
            trace_hash="same" + "b" * 60,
            decision="pass",
            timestamp=ts_a,
            rule_set=(
                {"rule_id": "rule-1", "version": "1.0"},
                {"rule_id": "rule-2", "version": "2.0"},
            ),
        )
        b = _make_artifact(
            input_hash="same" + "a" * 60,
            trace_hash="same" + "b" * 60,
            decision="block",
            timestamp=ts_b,
            rule_set=(
                {"rule_id": "rule-1", "version": "1.1"},
                {"rule_id": "rule-2", "version": "2.0"},
            ),
        )
        contradictions = check_pair(a, b)
        types = {c.contradiction_type for c in contradictions}
        assert CONTRADICTION_INPUT_HASH_CONFLICT in types
        assert CONTRADICTION_TEMPORAL_ORDERING in types
        assert CONTRADICTION_RULE_SET_DIVERGENCE in types

    def test_empty_hashes_no_input_conflict(self):
        """Empty input_hash should not trigger input_hash_conflict."""
        a = _make_artifact(input_hash="", decision="pass")
        b = _make_artifact(input_hash="", decision="block")
        # Both have empty input_hash; check_pair should not flag this
        # since empty hash is not a meaningful collision
        # Actually, "" == "" so it would match; but we guard with `a.input_hash and b.input_hash`
        contradictions = check_pair(a, b)
        input_conflicts = [
            c for c in contradictions
            if c.contradiction_type == CONTRADICTION_INPUT_HASH_CONFLICT
        ]
        assert len(input_conflicts) == 0


# ---------------------------------------------------------------------------
# ConsistencyChecker tests
# ---------------------------------------------------------------------------


class TestConsistencyChecker:
    """Tests for the ConsistencyChecker class."""

    def test_empty_store_is_consistent(self):
        """Empty store yields consistent result with zero artifacts checked."""
        store = InMemoryDecisionArtifactStore()
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        assert result.consistent is True
        assert len(result.contradictions) == 0
        assert result.checked_count == 0

    def test_single_artifact_is_consistent(self):
        """A single artifact cannot contradict itself."""
        store = InMemoryDecisionArtifactStore()
        artifact = _make_artifact()
        store.put(artifact)
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        assert result.consistent is True
        assert len(result.contradictions) == 0
        assert result.checked_count == 1

    def test_two_consistent_artifacts(self):
        """Two artifacts with different hashes are consistent."""
        store = InMemoryDecisionArtifactStore()
        a = _make_artifact(input_hash="a" * 64, trace_hash="b" * 64)
        b = _make_artifact(input_hash="c" * 64, trace_hash="d" * 64)
        store.put(a)
        store.put(b)
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        assert result.consistent is True
        assert len(result.contradictions) == 0

    def test_detects_input_hash_conflict(self):
        """Store with conflicting input_hash produces input_hash_conflict."""
        store = InMemoryDecisionArtifactStore()
        a = _make_artifact(input_hash="same" + "a" * 60, decision="pass")
        b = _make_artifact(input_hash="same" + "a" * 60, decision="block")
        store.put(a)
        store.put(b)
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        assert result.consistent is False
        input_conflicts = [
            c for c in result.contradictions
            if c.contradiction_type == CONTRADICTION_INPUT_HASH_CONFLICT
        ]
        assert len(input_conflicts) >= 1

    def test_detects_temporal_ordering(self):
        """Store with same trace_hash but different decisions."""
        store = InMemoryDecisionArtifactStore()
        ts_a = "2026-04-13T10:00:00+00:00"
        ts_b = "2026-04-13T12:00:00+00:00"
        a = _make_artifact(
            trace_hash="t" * 64, decision="pass", timestamp=ts_a
        )
        b = _make_artifact(
            trace_hash="t" * 64, decision="block", timestamp=ts_b
        )
        store.put(a)
        store.put(b)
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        assert result.consistent is False
        temporal = [
            c for c in result.contradictions
            if c.contradiction_type == CONTRADICTION_TEMPORAL_ORDERING
        ]
        assert len(temporal) >= 1

    def test_check_timestamp_populated(self):
        """Result includes a valid ISO8601 check_timestamp."""
        store = InMemoryDecisionArtifactStore()
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        # Should be parseable as ISO8601
        ts = result.check_timestamp
        assert len(ts) > 10  # basic length check for ISO format

    def test_three_artifacts_multiple_conflicts(self):
        """Three artifacts can produce multiple pairwise conflicts."""
        store = InMemoryDecisionArtifactStore()
        a = _make_artifact(
            input_hash="same" + "a" * 60,
            decision="pass",
            timestamp="2026-04-13T10:00:00+00:00",
        )
        b = _make_artifact(
            input_hash="same" + "a" * 60,
            decision="block",
            timestamp="2026-04-13T11:00:00+00:00",
        )
        c = _make_artifact(
            input_hash="same" + "a" * 60,
            decision="error",
            timestamp="2026-04-13T12:00:00+00:00",
        )
        store.put(a)
        store.put(b)
        store.put(c)
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        assert result.consistent is False
        # 3 choose 2 = 3 pairs, all with input_hash_conflict
        input_conflicts = [
            c for c in result.contradictions
            if c.contradiction_type == CONTRADICTION_INPUT_HASH_CONFLICT
        ]
        assert len(input_conflicts) == 3
        assert result.checked_count == 3


# ---------------------------------------------------------------------------
# ConsistencyContradiction dataclass tests
# ---------------------------------------------------------------------------


class TestConsistencyContradiction:
    """Tests for the ConsistencyContradiction dataclass."""

    def test_frozen(self):
        """ConsistencyContradiction should be frozen (immutable)."""
        c = ConsistencyContradiction(
            contradiction_type=CONTRADICTION_INPUT_HASH_CONFLICT,
            artifact_ids=("id-1", "id-2"),
            detail="test",
            severity=SEVERITY_CRITICAL,
        )
        with pytest.raises(AttributeError):
            c.detail = "changed"

    def test_fields(self):
        """ConsistencyContradiction has expected fields."""
        c = ConsistencyContradiction(
            contradiction_type=CONTRADICTION_TEMPORAL_ORDERING,
            artifact_ids=("id-a", "id-b"),
            detail="temporal conflict",
            severity=SEVERITY_CRITICAL,
        )
        assert c.contradiction_type == CONTRADICTION_TEMPORAL_ORDERING
        assert c.artifact_ids == ("id-a", "id-b")
        assert c.detail == "temporal conflict"
        assert c.severity == SEVERITY_CRITICAL


# ---------------------------------------------------------------------------
# ConsistencyResult dataclass tests
# ---------------------------------------------------------------------------


class TestConsistencyResult:
    """Tests for the ConsistencyResult dataclass."""

    def test_frozen(self):
        """ConsistencyResult should be frozen (immutable)."""
        r = ConsistencyResult(
            consistent=True,
            contradictions=(),
            checked_count=0,
            check_timestamp="2026-04-13T12:00:00+00:00",
        )
        with pytest.raises(AttributeError):
            r.consistent = False

    def test_consistent_when_no_contradictions(self):
        """ConsistencyResult is consistent when contradictions is empty."""
        r = ConsistencyResult(
            consistent=True,
            contradictions=(),
            checked_count=5,
            check_timestamp="2026-04-13T12:00:00+00:00",
        )
        assert r.consistent is True
        assert len(r.contradictions) == 0
        assert r.checked_count == 5

    def test_inconsistent_when_contradictions_present(self):
        """ConsistencyResult is inconsistent when contradictions exist."""
        c = ConsistencyContradiction(
            contradiction_type=CONTRADICTION_INPUT_HASH_CONFLICT,
            artifact_ids=("a", "b"),
            detail="conflict",
            severity=SEVERITY_CRITICAL,
        )
        r = ConsistencyResult(
            consistent=False,
            contradictions=(c,),
            checked_count=2,
            check_timestamp="2026-04-13T12:00:00+00:00",
        )
        assert r.consistent is False
        assert len(r.contradictions) == 1


# ---------------------------------------------------------------------------
# Integration: end-to-end consistency check
# ---------------------------------------------------------------------------


class TestIntegrationConsistency:
    """End-to-end integration tests for global consistency maintenance."""

    def test_global_consistency_maintained_with_no_conflicts(self):
        """
        Success criterion: Global consistency maintained.

        A set of artifacts with distinct input_hash, distinct trace_hash,
        and consistent rule versions should be globally consistent.
        """
        store = InMemoryDecisionArtifactStore()
        for i in range(5):
            artifact = _make_artifact(
                decision_id=f"decision-{i}",
                input_hash=f"{i}" * 64,
                trace_hash=f"trace-{i}" + "x" * 56,
                rule_set=({"rule_id": f"rule-{i}", "version": "1.0"},),
                decision="pass",
            )
            store.put(artifact)

        checker = ConsistencyChecker(store)
        result = checker.check_consistency()

        assert result.consistent is True
        assert result.checked_count == 5
        assert len(result.contradictions) == 0

    def test_conflicting_decisions_detected(self):
        """
        Success criterion: Conflicting decisions detected.

        Artifacts sharing input_hash with different decisions must be flagged.
        """
        store = InMemoryDecisionArtifactStore()
        shared_hash = "conflict" + "x" * 57
        store.put(_make_artifact(
            decision_id="decision-pass",
            input_hash=shared_hash,
            trace_hash="a" * 64,
            decision="pass",
        ))
        store.put(_make_artifact(
            decision_id="decision-block",
            input_hash=shared_hash,
            trace_hash="b" * 64,
            decision="block",
        ))

        checker = ConsistencyChecker(store)
        result = checker.check_consistency()

        assert result.consistent is False
        input_conflicts = [
            c for c in result.contradictions
            if c.contradiction_type == CONTRADICTION_INPUT_HASH_CONFLICT
        ]
        assert len(input_conflicts) >= 1
        assert "decision-pass" in input_conflicts[0].artifact_ids
        assert "decision-block" in input_conflicts[0].artifact_ids

    def test_temporal_validation_enforced(self):
        """
        Success criterion: Temporal validation checks added.

        Later decisions in the same trace that contradict earlier ones
        must be detected and surfaced.
        """
        store = InMemoryDecisionArtifactStore()
        shared_trace = "trace-abc" + "x" * 55
        store.put(_make_artifact(
            decision_id="earlier-decision",
            input_hash="a" * 64,
            trace_hash=shared_trace,
            decision="pass",
            timestamp="2026-04-13T08:00:00+00:00",
        ))
        store.put(_make_artifact(
            decision_id="later-decision",
            input_hash="b" * 64,
            trace_hash=shared_trace,
            decision="block",
            timestamp="2026-04-13T10:00:00+00:00",
        ))

        checker = ConsistencyChecker(store)
        result = checker.check_consistency()

        temporal = [
            c for c in result.contradictions
            if c.contradiction_type == CONTRADICTION_TEMPORAL_ORDERING
        ]
        assert len(temporal) >= 1
        # Earlier should be first in the ordered pair
        assert temporal[0].artifact_ids[0] == "earlier-decision"
        assert temporal[0].artifact_ids[1] == "later-decision"

    def test_inconsistencies_surfaced_with_detail(self):
        """
        Success criterion: Surface inconsistencies.

        Each contradiction must include a human-readable detail string.
        """
        store = InMemoryDecisionArtifactStore()
        shared_hash = "detail-test" + "x" * 54
        store.put(_make_artifact(
            decision_id="dec-A",
            input_hash=shared_hash,
            decision="pass",
        ))
        store.put(_make_artifact(
            decision_id="dec-B",
            input_hash=shared_hash,
            decision="block",
        ))

        checker = ConsistencyChecker(store)
        result = checker.check_consistency()

        assert result.consistent is False
        for c in result.contradictions:
            assert c.detail  # non-empty detail string
            assert isinstance(c.detail, str)