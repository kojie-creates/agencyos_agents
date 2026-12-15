"""
MOCK-JW-007 — Resilience fail-safe verification.

Bounded deterministic harness around already-stable runtime surfaces that
implement the fail-closed / saturation-blocked contract:

  - runtime/admissibility/cap_enforcer.py
  - runtime/rate_limit/limiter.py
  - runtime/quota/enforcer.py + runtime/quota/store.py

See team/handoffs/MOCK-JW-007_architect_design.md for the REQ table and
docs/resilience/MOCK-JW-007_resilience_test_plan.md for the runbook and
the residual-risk register (items NOT proved by this file).

Failure modes proved here:
  REQ-MOCK-JW-007-001  CapEnforcer  -- dependency unavailable (store raises) -> deny
  REQ-MOCK-JW-007-002  CapEnforcer  -- unknown tier (config drift) -> deny
  REQ-MOCK-JW-007-003  CapEnforcer  -- saturation (count >= cap) -> deny
  REQ-MOCK-JW-007-004  RateLimiter  -- saturation -> BLOCKED
  REQ-MOCK-JW-007-005  RateLimiter  -- distributed backend down -> local fallback (not fail-open)
  REQ-MOCK-JW-007-006  QuotaEnforcer-- concurrent saturation race -> exactly `limit` admits
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import pytest

from src.protocols.runtime.admissibility.cap_enforcer import CapEnforcer
from src.protocols.runtime.quota.enforcer import QuotaEnforcer
from src.protocols.runtime.quota.schema import QuotaConfig, QuotaExceededError
from src.protocols.runtime.quota.store import QuotaStore
from src.protocols.runtime.rate_limit.limiter import RateLimiter
from src.protocols.runtime.rate_limit.schema import RateLimitOutcome, WindowConfig


# ---------------------------------------------------------------------------
# CapEnforcer test doubles
# ---------------------------------------------------------------------------


class _StubTierMapper:
    def __init__(self, caps: dict[str, Optional[int]]):
        self._caps = caps

    def system_cap(self, tier_name: str) -> Optional[int]:
        if tier_name not in self._caps:
            raise ValueError(f"unknown tier {tier_name!r}")
        return self._caps[tier_name]


class _RaisingMeteringStore:
    def get_period_total(self, *, tenant_id: str, period_start: str) -> int:
        raise RuntimeError("metering store offline")


class _FixedCountMeteringStore:
    def __init__(self, total: int):
        self._total = total

    def get_period_total(self, *, tenant_id: str, period_start: str) -> int:
        return self._total


# ---------------------------------------------------------------------------
# REQ-MOCK-JW-007-001 — CapEnforcer dep failure fails closed
# ---------------------------------------------------------------------------


def test_req_001_cap_enforcer_dep_failure_fails_closed():
    enf = CapEnforcer(
        metering_store=_RaisingMeteringStore(),
        tier_mapper=_StubTierMapper({"Starter": 10}),
    )
    result = enf.check(
        tenant_id="t-jw",
        tier_name="Starter",
        period_start="2026-05-19T00:00:00Z",
    )
    assert result is not None, "fail-closed broken: dependency failure returned None (admit)"
    assert result.admitted is False
    assert "metering store unavailable" in result.rejection_reason
    assert result.gate_failed == 4


# ---------------------------------------------------------------------------
# REQ-MOCK-JW-007-002 — Unknown tier (config drift / stale upstream)
# ---------------------------------------------------------------------------


def test_req_002_cap_enforcer_unknown_tier_fails_closed():
    enf = CapEnforcer(
        metering_store=_FixedCountMeteringStore(total=0),
        tier_mapper=_StubTierMapper({"Starter": 10}),
    )
    result = enf.check(
        tenant_id="t-jw",
        tier_name="GhostTier",
        period_start="2026-05-19T00:00:00Z",
    )
    assert result is not None
    assert result.admitted is False
    assert "unknown tier" in result.rejection_reason
    assert result.gate_failed == 4


# ---------------------------------------------------------------------------
# REQ-MOCK-JW-007-003 — Saturation: at-or-above cap denies
# ---------------------------------------------------------------------------


def test_req_003_cap_enforcer_at_cap_denies():
    enf = CapEnforcer(
        metering_store=_FixedCountMeteringStore(total=10),
        tier_mapper=_StubTierMapper({"Starter": 10}),
    )
    result = enf.check(
        tenant_id="t-jw",
        tier_name="Starter",
        period_start="2026-05-19T00:00:00Z",
    )
    assert result is not None
    assert result.admitted is False
    assert "10" in result.rejection_reason
    assert result.gate_failed == 4


# ---------------------------------------------------------------------------
# REQ-MOCK-JW-007-004 — RateLimiter saturation -> BLOCKED
# ---------------------------------------------------------------------------


def test_req_004_rate_limiter_saturation_blocks():
    limiter = RateLimiter(
        key_config=WindowConfig(
            window_seconds=60.0,
            max_requests=3,
            burst_threshold=3,
            block_threshold=5,
        )
    )
    outcomes = []
    for _ in range(6):
        outcomes.append(limiter.evaluate(caller_key="caller-jw").outcome)

    # Saturation MUST end in BLOCKED. THROTTLED MUST appear in the middle —
    # otherwise the limiter is silently over-admitting.
    assert outcomes[-1] == RateLimitOutcome.BLOCKED, outcomes
    assert RateLimitOutcome.THROTTLED in outcomes, outcomes


# ---------------------------------------------------------------------------
# REQ-MOCK-JW-007-005 — Distributed backend failure falls back to local
# ---------------------------------------------------------------------------


class _AlwaysFailingBackend:
    """Stands in for a remote RateLimit backend that is partition-isolated."""

    def evaluate(self, *args, **kwargs):  # noqa: D401
        raise RuntimeError("distributed backend partitioned")


def test_req_005_rate_limiter_backend_failure_falls_back_to_local():
    limiter = RateLimiter(
        key_config=WindowConfig(
            window_seconds=60.0,
            max_requests=3,
            burst_threshold=3,
            block_threshold=5,
        ),
        redis_backend=_AlwaysFailingBackend(),
    )
    outcomes = []
    for _ in range(6):
        outcomes.append(limiter.evaluate(caller_key="caller-jw-degraded").outcome)

    # Degradation, not fail-open: even with the remote backend gone, the local
    # window MUST still enforce and produce BLOCKED past block_threshold.
    assert outcomes[-1] == RateLimitOutcome.BLOCKED, outcomes


# ---------------------------------------------------------------------------
# REQ-MOCK-JW-007-006 — Concurrent saturation race: atomic boundary holds
# ---------------------------------------------------------------------------


def test_req_006_quota_enforcer_concurrent_saturation_atomic():
    limit = 50
    threads = 200
    store = QuotaStore()
    enf = QuotaEnforcer(
        config=QuotaConfig(
            resource_type="workflow_submission",
            limit=limit,
            period_label="daily",
        ),
        store=store,
    )

    allowed = 0
    denied = 0
    lock = threading.Lock()
    ready = threading.Barrier(threads)

    def _worker():
        nonlocal allowed, denied
        ready.wait()  # release all threads at once -> max contention
        try:
            enf.check(org_id="org-jw")
        except QuotaExceededError:
            with lock:
                denied += 1
        else:
            with lock:
                allowed += 1

    with ThreadPoolExecutor(max_workers=threads) as pool:
        futures = [pool.submit(_worker) for _ in range(threads)]
        for f in as_completed(futures):
            f.result()

    assert allowed == limit, (allowed, denied)
    assert denied == threads - limit, (allowed, denied)
    assert allowed + denied == threads
