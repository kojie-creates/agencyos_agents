"""
tests/test_wq346_quota_enforcement.py — WQ-346: Atomic Quota Enforcement.

Validates:
  1. Normal admission under limit — check() returns QuotaDecision(allowed=True).
  2. Exact-limit rejection — the (limit+1)-th submission raises QuotaExceededError.
  3. Unlimited quota (limit=-1) — never rejects.
  4. Counter increments are accurate under sequential submissions.
  5. Race condition safety — concurrent submissions from N threads never exceed
     the configured limit (the core success criterion for WQ-346).
  6. Reset — counter returns to zero after QuotaStore.reset().
  7. QuotaDecision and QuotaExceededError carry correct field values.
"""
from __future__ import annotations

import threading
import pytest

from src.protocols.runtime.quota import (
    QuotaConfig,
    QuotaDecision,
    QuotaEnforcer,
    QuotaExceededError,
    QuotaStore,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_enforcer(limit: int, resource_type: str = "workflow_submission") -> tuple[QuotaEnforcer, QuotaStore]:
    """Return a fresh (enforcer, store) pair isolated from the singleton."""
    store = QuotaStore.__new__(QuotaStore)
    store._counters = {}
    store._lock_registry = __import__(
        "runtime.concurrency", fromlist=["LockRegistry"]
    ).LockRegistry.__new__(
        __import__("runtime.concurrency", fromlist=["LockRegistry"]).LockRegistry
    )
    import threading as _t
    store._lock_registry._locks = {}
    store._lock_registry._locks_lock = _t.Lock()
    config = QuotaConfig(resource_type=resource_type, limit=limit, period_label="test")
    enforcer = QuotaEnforcer(config=config, store=store)
    return enforcer, store


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

class TestQuotaConfig:
    def test_valid_config(self):
        cfg = QuotaConfig(resource_type="workflow_submission", limit=100)
        assert cfg.limit == 100
        assert cfg.resource_type == "workflow_submission"
        assert cfg.period_label == "total"

    def test_unlimited_config(self):
        cfg = QuotaConfig(resource_type="workflow_submission", limit=-1)
        assert cfg.limit == -1

    def test_invalid_limit_raises(self):
        with pytest.raises(ValueError):
            QuotaConfig(resource_type="workflow_submission", limit=-2)

    def test_to_dict_round_trip(self):
        cfg = QuotaConfig(resource_type="wf", limit=50, period_label="monthly")
        assert QuotaConfig.from_dict(cfg.to_dict()) == cfg


class TestQuotaDecision:
    def test_to_dict(self):
        d = QuotaDecision(
            org_id="org-1",
            resource_type="workflow_submission",
            allowed=True,
            current=1,
            limit=10,
            reason="allowed",
        )
        raw = d.to_dict()
        assert raw["allowed"] is True
        assert raw["current"] == 1
        assert raw["org_id"] == "org-1"


class TestQuotaStoreSequential:
    def test_increments_correctly(self):
        enforcer, store = make_enforcer(limit=5)
        for i in range(1, 6):
            decision = enforcer.check(org_id="org-seq")
            assert decision.allowed is True
            assert decision.current == i

    def test_rejects_at_limit(self):
        enforcer, store = make_enforcer(limit=3)
        for _ in range(3):
            enforcer.check(org_id="org-rej")
        with pytest.raises(QuotaExceededError) as exc_info:
            enforcer.check(org_id="org-rej")
        err = exc_info.value
        assert err.org_id == "org-rej"
        assert err.limit == 3
        assert err.current == 3
        assert err.decision.allowed is False

    def test_continues_to_reject_after_limit(self):
        enforcer, _ = make_enforcer(limit=1)
        enforcer.check(org_id="org-x")
        for _ in range(5):
            with pytest.raises(QuotaExceededError):
                enforcer.check(org_id="org-x")

    def test_unlimited_never_rejects(self):
        enforcer, _ = make_enforcer(limit=-1)
        for _ in range(1000):
            decision = enforcer.check(org_id="org-unlimited")
            assert decision.allowed is True

    def test_reset_restores_counter(self):
        enforcer, store = make_enforcer(limit=2)
        enforcer.check(org_id="org-reset")
        enforcer.check(org_id="org-reset")
        with pytest.raises(QuotaExceededError):
            enforcer.check(org_id="org-reset")
        store.reset(org_id="org-reset", resource_type="workflow_submission")
        decision = enforcer.check(org_id="org-reset")
        assert decision.current == 1

    def test_orgs_are_isolated(self):
        enforcer, _ = make_enforcer(limit=1)
        enforcer.check(org_id="org-a")
        with pytest.raises(QuotaExceededError):
            enforcer.check(org_id="org-a")
        # org-b has its own counter — should still be admitted
        decision = enforcer.check(org_id="org-b")
        assert decision.allowed is True

    def test_current_count_reflects_state(self):
        enforcer, _ = make_enforcer(limit=10)
        assert enforcer.current_count("org-cc") == 0
        enforcer.check(org_id="org-cc")
        enforcer.check(org_id="org-cc")
        assert enforcer.current_count("org-cc") == 2


# ---------------------------------------------------------------------------
# Concurrency test — core WQ-346 success criterion
# ---------------------------------------------------------------------------

class TestQuotaEnforcerConcurrency:
    """
    Spawn N threads all trying to submit simultaneously.
    Assert that exactly `limit` are admitted and the rest are rejected —
    no thread can bypass the limit via a race condition.
    """

    def _run_concurrent(
        self,
        limit: int,
        n_threads: int,
        org_id: str = "org-concurrent",
    ) -> tuple[list[QuotaDecision], list[QuotaExceededError]]:
        enforcer, _ = make_enforcer(limit=limit)
        allowed: list[QuotaDecision] = []
        rejected: list[QuotaExceededError] = []
        lock = threading.Lock()
        barrier = threading.Barrier(n_threads)

        def submit():
            barrier.wait()  # synchronise all threads to maximise contention
            try:
                d = enforcer.check(org_id=org_id)
                with lock:
                    allowed.append(d)
            except QuotaExceededError as e:
                with lock:
                    rejected.append(e)

        threads = [threading.Thread(target=submit) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        return allowed, rejected

    def test_exactly_limit_admitted(self):
        limit = 10
        n = 50
        allowed, rejected = self._run_concurrent(limit=limit, n_threads=n)
        assert len(allowed) == limit, (
            f"Expected exactly {limit} admissions, got {len(allowed)}"
        )
        assert len(rejected) == n - limit

    def test_quota_not_exceeded(self):
        limit = 5
        allowed, _ = self._run_concurrent(limit=limit, n_threads=100)
        # Counter values on allowed decisions must all be <= limit
        for d in allowed:
            assert d.current <= limit, (
                f"Counter {d.current} exceeds limit {limit} — race condition detected"
            )

    def test_all_decisions_accounted(self):
        limit = 20
        n = 20
        allowed, rejected = self._run_concurrent(limit=limit, n_threads=n)
        assert len(allowed) + len(rejected) == n

    def test_high_contention_large_pool(self):
        """Stress test: 200 threads, limit 50."""
        limit = 50
        n = 200
        allowed, rejected = self._run_concurrent(limit=limit, n_threads=n)
        assert len(allowed) == limit
        assert len(rejected) == n - limit

    def test_error_fields_correct_under_concurrency(self):
        limit = 3
        n = 20
        _, rejected = self._run_concurrent(limit=limit, n_threads=n, org_id="org-err")
        for err in rejected:
            assert err.org_id == "org-err"
            assert err.limit == limit
            assert err.current >= limit
            assert err.decision.allowed is False
