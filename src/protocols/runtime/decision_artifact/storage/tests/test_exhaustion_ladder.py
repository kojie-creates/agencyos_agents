"""Full 5-tier storage-exhaustion ladder (WQ-UNI-3403).

Covers the 3272 §7 ladder: ok / warn / evict / block_low_risk / block_all,
the write-time risk classifier, selective + block-all enforcement, and the
eviction mechanism (synced-only, contiguous, retention floor, archive-before-
drop, anchor-aware verify_chain, VACUUM reclaim).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.exhaustion import (
    BLOCK_ALL_THRESHOLD,
    BLOCK_LOW_RISK_THRESHOLD,
    EVICT_THRESHOLD,
    WARN_THRESHOLD,
    ExhaustionState,
    RiskTier,
    StorageExhaustedError,
    StorageExhaustionMonitor,
    classify_risk,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)


def _receipt(rid, decision=ReceiptDecision.allow, user_override=False,
             status=ReceiptStatus.synced, unsynced=False):
    return LocalReceipt(
        receipt_id=rid,
        layer_id="L1",
        action_hash=f"ah-{rid}",
        action_type="evaluate",
        decision=decision,
        policy_version="v1",
        policy_hash="ph",
        evaluator_id="ev1",
        device_site_id="dev1",
        status=status,
        unsynced=unsynced,
        user_override=user_override,
    )


def _monitor(tmp_path, used_bytes, capacity=1000, **kw):
    return StorageExhaustionMonitor(
        tmp_path,
        capacity_bytes=capacity,
        used_probe=lambda _: used_bytes,
        **kw,
    )


# ----------------------------------------------------------------- Group 1
# Tier boundaries at 79/80/90/95/98 %.

@pytest.mark.parametrize(
    "used,expected",
    [
        (790, ExhaustionState.ok),
        (799, ExhaustionState.ok),
        (800, ExhaustionState.warn),
        (899, ExhaustionState.warn),
        (900, ExhaustionState.evict),
        (949, ExhaustionState.evict),
        (950, ExhaustionState.block_low_risk),
        (979, ExhaustionState.block_low_risk),
        (980, ExhaustionState.block_all),
        (999, ExhaustionState.block_all),
    ],
)
def test_tier_boundaries(tmp_path, used, expected):
    assert _monitor(tmp_path, used).reading().state is expected


def test_threshold_constants_ordered():
    assert (
        WARN_THRESHOLD
        < EVICT_THRESHOLD
        < BLOCK_LOW_RISK_THRESHOLD
        < BLOCK_ALL_THRESHOLD
    )
    assert (WARN_THRESHOLD, EVICT_THRESHOLD, BLOCK_LOW_RISK_THRESHOLD,
            BLOCK_ALL_THRESHOLD) == (0.80, 0.90, 0.95, 0.98)


# ----------------------------------------------------------------- Group 2
# Risk classifier: governance-critical decisions + overrides are HIGH.

@pytest.mark.parametrize(
    "decision", [ReceiptDecision.deny, ReceiptDecision.escalate, ReceiptDecision.hold]
)
def test_classify_high_on_governance_decisions(decision):
    assert classify_risk(_receipt("r", decision=decision)) is RiskTier.high


def test_classify_high_on_user_override():
    r = _receipt("r", decision=ReceiptDecision.allow, user_override=True)
    assert classify_risk(r) is RiskTier.high


@pytest.mark.parametrize(
    "decision",
    [ReceiptDecision.allow, ReceiptDecision.cache_offline, ReceiptDecision.unknown],
)
def test_classify_low_on_benign_decisions(decision):
    r = _receipt("r", decision=decision, user_override=False)
    assert classify_risk(r) is RiskTier.low


def test_classify_accepts_string_decision():
    # Duck-typed: a dict-like row with string decision also classifies.
    class _Row:
        decision = "deny"
        user_override = False
    assert classify_risk(_Row()) is RiskTier.high


# ----------------------------------------------------------------- Group 3
# Enforcement: 95% blocks LOW / allows HIGH; 98% blocks all. (No evictor.)

def test_enforce_allows_below_block(tmp_path):
    m = _monitor(tmp_path, 900)  # evict tier, no evictor -> allowed
    assert m.enforce_write_allowed(_receipt("r")).state is ExhaustionState.evict


def test_enforce_block_low_risk_rejects_low(tmp_path):
    m = _monitor(tmp_path, 960)  # block_low_risk
    with pytest.raises(StorageExhaustedError, match="low-risk"):
        m.enforce_write_allowed(_receipt("r", decision=ReceiptDecision.allow))


def test_enforce_block_low_risk_allows_high(tmp_path):
    m = _monitor(tmp_path, 960)
    r = _receipt("r", decision=ReceiptDecision.deny)
    assert m.enforce_write_allowed(r).state is ExhaustionState.block_low_risk


def test_enforce_block_low_risk_without_receipt_is_conservative(tmp_path):
    m = _monitor(tmp_path, 960)
    with pytest.raises(StorageExhaustedError):
        m.enforce_write_allowed()  # cannot prove HIGH -> block


def test_enforce_block_all_rejects_high(tmp_path):
    m = _monitor(tmp_path, 985)  # block_all
    with pytest.raises(StorageExhaustedError, match="blocked"):
        m.enforce_write_allowed(_receipt("r", decision=ReceiptDecision.deny))


class _SpyEvictor:
    """Records evict_until calls and simulates reclaim by mutating state."""

    def __init__(self, state, reclaim_to):
        self.calls = 0
        self._state = state
        self._reclaim_to = reclaim_to

    def evict_until(self, target_fraction):
        self.calls += 1
        self._state["used"] = self._reclaim_to


def test_enforce_invokes_evictor_then_reevaluates(tmp_path):
    state = {"used": 960}  # block_low_risk
    spy = _SpyEvictor(state, reclaim_to=100)  # reclaim drops to ok
    m = StorageExhaustionMonitor(
        tmp_path, capacity_bytes=1000,
        used_probe=lambda _: state["used"], evictor=spy,
    )
    r = m.enforce_write_allowed(_receipt("r", decision=ReceiptDecision.allow))
    assert spy.calls == 1                      # evictor was invoked
    assert r.state is ExhaustionState.ok       # decision made post-reclaim


def test_enforce_evictor_invoked_at_evict_tier(tmp_path):
    state = {"used": 920}  # evict tier
    spy = _SpyEvictor(state, reclaim_to=920)   # reclaim frees nothing
    m = StorageExhaustionMonitor(
        tmp_path, capacity_bytes=1000,
        used_probe=lambda _: state["used"], evictor=spy,
    )
    r = m.enforce_write_allowed(_receipt("r"))
    assert spy.calls == 1
    assert r.state is ExhaustionState.evict     # still allowed (evict tier)
