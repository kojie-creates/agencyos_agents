"""write_receipt enforcement wiring (WQ-UNI-3555).

Wires the 5-tier exhaustion ladder (WQ-UNI-3403 mechanism) into the real
write path: LocalReceiptStore.write_receipt enforces an injected
StorageExhaustionMonitor before persisting. Default (no monitor) = byte-
identical to today.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.storage.exhaustion import (
    StorageExhaustedError,
    StorageExhaustionMonitor,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore


def _receipt(rid, *, decision=ReceiptDecision.allow, user_override=False,
             status=ReceiptStatus.local_provisional, unsynced=True):
    return LocalReceipt(
        receipt_id=rid, layer_id="L1", action_hash=f"ah-{rid}",
        action_type="evaluate", decision=decision, policy_version="v1",
        policy_hash="ph", evaluator_id="ev1", device_site_id="dev1",
        status=status, unsynced=unsynced, user_override=user_override,
    )


def _monitor(used, capacity=1000, evictor=None):
    return StorageExhaustionMonitor(
        ".", capacity_bytes=capacity, used_probe=lambda _: used, evictor=evictor,
    )


def test_default_no_monitor_writes_succeed(tmp_path):
    s = LocalReceiptStore(tmp_path / "s.db")
    try:
        seq, h = s.write_receipt(_receipt("r1"))
        assert seq == 1 and h
        assert s.count_receipts() == 1
    finally:
        s.close()


def test_block_all_rejects_write_and_no_row(tmp_path):
    s = LocalReceiptStore(tmp_path / "s.db", exhaustion_monitor=_monitor(985))
    try:
        with pytest.raises(StorageExhaustedError, match="blocked"):
            s.write_receipt(_receipt("r1", decision=ReceiptDecision.deny))
        assert s.count_receipts() == 0          # nothing persisted
        assert s.current_sequence() == 0        # sequence not advanced
    finally:
        s.close()


def test_block_low_risk_rejects_low_admits_high(tmp_path):
    s = LocalReceiptStore(tmp_path / "s.db", exhaustion_monitor=_monitor(960))
    try:
        with pytest.raises(StorageExhaustedError, match="low-risk"):
            s.write_receipt(_receipt("low", decision=ReceiptDecision.allow))
        assert s.count_receipts() == 0
        # HIGH-risk governance evidence still admitted at 95%
        seq, _ = s.write_receipt(_receipt("high", decision=ReceiptDecision.deny))
        assert seq == 1 and s.count_receipts() == 1
    finally:
        s.close()


def test_evict_tier_reclaims_then_writes(tmp_path):
    state = {"used": 920}  # evict tier

    class _SpyEvictor:
        def __init__(self): self.calls = 0
        def evict_until(self, target):
            self.calls += 1
            state["used"] = 100  # reclaim drops to ok

    spy = _SpyEvictor()
    mon = StorageExhaustionMonitor(".", capacity_bytes=1000,
                                   used_probe=lambda _: state["used"], evictor=spy)
    s = LocalReceiptStore(tmp_path / "s.db", exhaustion_monitor=mon)
    try:
        seq, _ = s.write_receipt(_receipt("r1"))
        assert spy.calls == 1            # eviction fired during write
        assert seq == 1 and s.count_receipts() == 1
    finally:
        s.close()


def test_ok_tier_writes(tmp_path):
    s = LocalReceiptStore(tmp_path / "s.db", exhaustion_monitor=_monitor(100))
    try:
        seq, _ = s.write_receipt(_receipt("r1"))
        assert seq == 1 and s.count_receipts() == 1
    finally:
        s.close()
