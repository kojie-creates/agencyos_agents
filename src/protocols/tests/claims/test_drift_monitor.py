"""Tests for WQ-UNI-3352 Public Claim Drift Monitor.

Covers:
- REQ-1: claim_store registration + evidence_locator validation.
- REQ-2: ClaimEvaluator returns an EvaluationResult.
- REQ-3: Drift detection on disagreement OR stale.
- REQ-4: Resolver registry built-ins + register_resolver + unknown kind.
- REQ-5: auto_correct enqueues a CorrectionReceipt draft.

All tests use an isolated ClaimStore and CorrectionDraftQueue to avoid
shared-state coupling between cases.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.claims import drift_monitor as dm_module
from src.protocols.runtime.claims.drift_monitor import (
    ClaimEvaluator,
    CorrectionDraftQueue,
    EvaluationResult,
    PublicClaimDriftEvent,
    UnknownClaimKindError,
    _callable_resolver,
    default_draft_queue,
    register_resolver,
    resolver_for,
)
from src.protocols.runtime.claims.store import (
    Claim,
    ClaimStore,
    UnknownClaimError,
    ValidationError,
    claim_store as module_default_claim_store,
)
from src.protocols.runtime.decision_artifact.correction_receipt import (
    CorrectionKind,
    CorrectionReceipt,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def store() -> ClaimStore:
    return ClaimStore()


@pytest.fixture
def queue() -> CorrectionDraftQueue:
    return CorrectionDraftQueue()


@pytest.fixture
def fixed_now() -> datetime:
    return datetime(2026, 5, 17, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def evaluator(store: ClaimStore, queue: CorrectionDraftQueue, fixed_now: datetime) -> ClaimEvaluator:
    return ClaimEvaluator(
        store=store,
        tolerance_window=timedelta(days=7),
        draft_queue=queue,
        clock=lambda: fixed_now,
    )


# ---------------------------------------------------------------------------
# REQ-1: claim_store registration + validation
# ---------------------------------------------------------------------------


class TestClaimRegistration:
    def test_register_with_evidence_returns_claim(self, store: ClaimStore, fixed_now):
        claim = store.register_claim(
            claim_id="c1",
            claim_kind="engine_count",
            evidence_locator=lambda: 7,
            asserted_runtime_value=7,
            last_verified_at=fixed_now,
        )
        assert isinstance(claim, Claim)
        assert claim.claim_id == "c1"
        assert claim.claim_kind == "engine_count"
        assert claim.last_verified_at == fixed_now
        assert "c1" in store
        assert len(store) == 1

    def test_register_without_evidence_locator_raises(self, store: ClaimStore):
        with pytest.raises(ValidationError, match="evidence_locator"):
            store.register_claim(
                claim_id="c1",
                claim_kind="engine_count",
                evidence_locator=None,
            )

    def test_register_defaults_last_verified_to_now(self, store: ClaimStore):
        claim = store.register_claim(
            claim_id="c2",
            claim_kind="coverage_percent",
            evidence_locator=lambda: 100,
        )
        assert isinstance(claim.last_verified_at, datetime)

    def test_register_duplicate_id_raises(self, store: ClaimStore, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 1, 1, fixed_now)
        with pytest.raises(ValidationError, match="already registered"):
            store.register_claim("c1", "engine_count", lambda: 2, 2, fixed_now)

    def test_get_unknown_raises(self, store: ClaimStore):
        with pytest.raises(UnknownClaimError):
            store.get("missing")

    def test_mark_verified_updates_timestamp(self, store: ClaimStore, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 1, 1, fixed_now)
        later = fixed_now + timedelta(days=1)
        store.mark_verified("c1", later)
        assert store.get("c1").last_verified_at == later

    def test_mark_verified_unknown_raises(self, store: ClaimStore, fixed_now):
        with pytest.raises(UnknownClaimError):
            store.mark_verified("missing", fixed_now)

    def test_iteration_and_len(self, store: ClaimStore, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 1, 1, fixed_now)
        store.register_claim("c2", "pricing_tier", lambda: "pro", "pro", fixed_now)
        ids = sorted(c.claim_id for c in store)
        assert ids == ["c1", "c2"]
        assert len(store) == 2


class TestClaimDataclassDirect:
    """Direct Claim() construction also enforces invariants."""

    def test_empty_claim_id(self, fixed_now):
        with pytest.raises(ValidationError, match="claim_id"):
            Claim(claim_id="", claim_kind="k", last_verified_at=fixed_now, evidence_locator=lambda: 1)

    def test_empty_claim_kind(self, fixed_now):
        with pytest.raises(ValidationError, match="claim_kind"):
            Claim(claim_id="c", claim_kind="", last_verified_at=fixed_now, evidence_locator=lambda: 1)

    def test_missing_evidence(self, fixed_now):
        with pytest.raises(ValidationError, match="evidence_locator"):
            Claim(claim_id="c", claim_kind="k", last_verified_at=fixed_now, evidence_locator=None)

    def test_non_datetime_verified(self):
        with pytest.raises(ValidationError, match="datetime"):
            Claim(claim_id="c", claim_kind="k", last_verified_at="yesterday", evidence_locator=lambda: 1)


def test_module_default_claim_store_exists():
    # Smoke test the module-level singleton; isolation per test uses local stores.
    assert module_default_claim_store is not None
    assert isinstance(module_default_claim_store, ClaimStore)


# ---------------------------------------------------------------------------
# REQ-4: Resolver registry
# ---------------------------------------------------------------------------


class TestResolverRegistry:
    def test_builtin_resolvers_registered(self):
        for kind in ("engine_count", "coverage_percent", "pricing_tier", "deployment_status"):
            assert resolver_for(kind) is _callable_resolver

    def test_unknown_kind_raises(self):
        with pytest.raises(UnknownClaimKindError):
            resolver_for("never_registered_kind_xyz")

    def test_register_and_lookup_custom_resolver(self):
        def my_resolver(claim):
            return "stub"

        register_resolver("custom_kind_3352", my_resolver)
        try:
            assert resolver_for("custom_kind_3352") is my_resolver
        finally:
            # Clean up to avoid leaking into other tests.
            with dm_module._RESOLVER_LOCK:
                dm_module._RESOLVERS.pop("custom_kind_3352", None)

    def test_register_resolver_rejects_empty_kind(self):
        with pytest.raises(ValueError, match="claim_kind"):
            register_resolver("", lambda c: None)

    def test_register_resolver_rejects_non_callable(self):
        with pytest.raises(TypeError, match="callable"):
            register_resolver("bad_kind_xyz", "not-a-callable")  # type: ignore[arg-type]

    def test_callable_resolver_requires_callable_locator(self, fixed_now):
        bogus = Claim(
            claim_id="c",
            claim_kind="engine_count",
            last_verified_at=fixed_now,
            evidence_locator="not-callable",
        )
        with pytest.raises(TypeError, match="callable"):
            _callable_resolver(bogus)

    def test_callable_resolver_invokes_locator(self, fixed_now):
        c = Claim(
            claim_id="c",
            claim_kind="engine_count",
            last_verified_at=fixed_now,
            evidence_locator=lambda: 42,
        )
        assert _callable_resolver(c) == 42


# ---------------------------------------------------------------------------
# REQ-2: ClaimEvaluator.evaluate
# ---------------------------------------------------------------------------


class TestEvaluate:
    def test_agreement_true(self, store, evaluator, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 7, 7, fixed_now)
        result = evaluator.evaluate("c1")
        assert isinstance(result, EvaluationResult)
        assert result.claim_id == "c1"
        assert result.current_value == 7
        assert result.asserted_value == 7
        assert result.agreement is True
        assert result.evaluated_at == fixed_now

    def test_agreement_false(self, store, evaluator, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 9, 7, fixed_now)
        result = evaluator.evaluate("c1")
        assert result.agreement is False
        assert result.current_value == 9
        assert result.asserted_value == 7


# ---------------------------------------------------------------------------
# REQ-3: Drift detection
# ---------------------------------------------------------------------------


class TestDetectDrift:
    def test_no_drift_when_fresh_and_agrees(self, store, evaluator, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 7, 7, fixed_now)
        assert evaluator.detect_drift("c1") is None

    def test_disagreement_emits_event(self, store, evaluator, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 9, 7, fixed_now)
        event = evaluator.detect_drift("c1")
        assert isinstance(event, PublicClaimDriftEvent)
        assert event.reason == "disagreement"
        assert event.severity == "high"
        assert event.current_value == 9
        assert event.asserted_value == 7
        assert event.auto_correct is False

    def test_stale_emits_event_even_when_agrees(self, store, evaluator, fixed_now):
        old = fixed_now - timedelta(days=30)
        store.register_claim("c1", "engine_count", lambda: 7, 7, old)
        event = evaluator.detect_drift("c1")
        assert event is not None
        assert event.reason == "stale"

    def test_severity_per_kind(self, store, evaluator, fixed_now):
        store.register_claim("c_eng", "engine_count", lambda: 1, 2, fixed_now)
        store.register_claim("c_cov", "coverage_percent", lambda: 90, 100, fixed_now)
        store.register_claim("c_price", "pricing_tier", lambda: "x", "y", fixed_now)
        store.register_claim("c_dep", "deployment_status", lambda: "down", "up", fixed_now)
        assert evaluator.detect_drift("c_eng").severity == "high"
        assert evaluator.detect_drift("c_cov").severity == "medium"
        assert evaluator.detect_drift("c_price").severity == "high"
        assert evaluator.detect_drift("c_dep").severity == "critical"

    def test_severity_default_for_unknown_kind(self, store, evaluator, fixed_now):
        register_resolver("misc_kind_test", _callable_resolver)
        try:
            store.register_claim("c_misc", "misc_kind_test", lambda: 1, 2, fixed_now)
            event = evaluator.detect_drift("c_misc")
            assert event.severity == "medium"
        finally:
            with dm_module._RESOLVER_LOCK:
                dm_module._RESOLVERS.pop("misc_kind_test", None)

    def test_unknown_kind_at_evaluation_raises(self, store, evaluator, fixed_now):
        # Bypass registration validation by writing a claim with an
        # unregistered kind directly.
        c = Claim(
            claim_id="c1",
            claim_kind="unregistered_drift_kind_xyz",
            last_verified_at=fixed_now,
            evidence_locator=lambda: 1,
            asserted_runtime_value=1,
        )
        store._claims["c1"] = c  # direct insert; bypasses register_claim
        with pytest.raises(UnknownClaimKindError):
            evaluator.detect_drift("c1")


# ---------------------------------------------------------------------------
# REQ-5: auto_correct enqueues a draft
# ---------------------------------------------------------------------------


class TestAutoCorrect:
    def test_auto_correct_enqueues_draft(self, store, evaluator, queue, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 9, 7, fixed_now)
        event = evaluator.detect_drift("c1", auto_correct=True)
        assert event is not None
        assert event.auto_correct is True
        assert len(queue) == 1
        draft = queue.pending()[0]
        assert isinstance(draft, CorrectionReceipt)
        assert draft.corrects_claim_id == "c1"
        assert draft.correction_kind == CorrectionKind.replace
        assert draft.issued_by == "drift_monitor"
        assert "drift detection" in draft.rationale

    def test_auto_correct_skipped_when_no_drift(self, store, evaluator, queue, fixed_now):
        store.register_claim("c1", "engine_count", lambda: 7, 7, fixed_now)
        assert evaluator.detect_drift("c1", auto_correct=True) is None
        assert len(queue) == 0

    def test_default_draft_queue_singleton(self):
        q1 = default_draft_queue()
        q2 = default_draft_queue()
        assert q1 is q2
        assert isinstance(q1, CorrectionDraftQueue)


# ---------------------------------------------------------------------------
# Sweep + default-arg branches
# ---------------------------------------------------------------------------


class TestSweep:
    def test_sweep_returns_only_drifted(self, store, evaluator, fixed_now):
        store.register_claim("ok", "engine_count", lambda: 7, 7, fixed_now)
        store.register_claim("bad", "engine_count", lambda: 9, 7, fixed_now)
        events = evaluator.sweep()
        assert len(events) == 1
        assert events[0].claim_id == "bad"

    def test_sweep_with_auto_correct_enqueues(self, store, evaluator, queue, fixed_now):
        store.register_claim("bad", "engine_count", lambda: 9, 7, fixed_now)
        events = evaluator.sweep(auto_correct=True)
        assert len(events) == 1
        assert len(queue) == 1


class TestEvaluatorDefaults:
    def test_evaluator_uses_module_defaults_when_unspecified(self, fixed_now):
        ev = ClaimEvaluator(clock=lambda: fixed_now)
        # The default store / queue references are the module-level singletons.
        assert ev._store is module_default_claim_store
        assert ev._queue is default_draft_queue()

    def test_evaluator_default_clock_returns_datetime(self):
        ev = ClaimEvaluator()
        # Trip the default-clock branch by calling it once.
        now = ev._clock()
        assert isinstance(now, datetime)
