"""Eviction mechanism + anchor-aware verify_chain (WQ-UNI-3403).

Tamper-core tests: synced-only contiguous eviction, retention floor,
archive-before-drop, anchor-chained verify_chain, and real VACUUM reclaim.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.eviction import (
    ArchiveVerificationError,
    Evictor,
    RETENTION_FLOOR_COUNT,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore


def _receipt(rid, *, status=ReceiptStatus.synced, unsynced=False,
             decision=ReceiptDecision.allow, user_override=False):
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


@pytest.fixture
def store(tmp_path):
    s = LocalReceiptStore(tmp_path / "store.db")
    yield s
    s.close()


def _write_n_synced(store, n, start=0):
    for i in range(start, start + n):
        store.write_receipt(_receipt(f"r{i}", status=ReceiptStatus.synced, unsynced=False))


# ----------------------------------------------------------------- Group 4
# Schema: chain_anchor table + block-unless-synced delete trigger.

def test_chain_anchor_absent_initially(store):
    assert store.get_chain_anchor() is None


def test_delete_synced_row_allowed(store):
    store.write_receipt(_receipt("s1", status=ReceiptStatus.synced, unsynced=False))
    store._conn.execute("DELETE FROM trust_receipts WHERE receipt_id = 's1'")
    assert store.get_receipt("s1") is None


def test_delete_unsynced_row_rejected(store):
    store.write_receipt(
        _receipt("p1", status=ReceiptStatus.local_provisional, unsynced=True)
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        store._conn.execute("DELETE FROM trust_receipts WHERE receipt_id = 'p1'")


def test_delete_conflicted_row_rejected(store):
    store.write_receipt(
        _receipt("c1", status=ReceiptStatus.conflicted, unsynced=False)
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        store._conn.execute("DELETE FROM trust_receipts WHERE receipt_id = 'c1'")


# ----------------------------------------------------------------- Group 5
# Eviction safety: synced-only, contiguous prefix, retention floor.

def test_evicts_oldest_synced_above_retention_floor(store):
    _write_n_synced(store, 5)  # r0..r4, seq 1..5
    ev = Evictor(store, retention_floor=2)
    result = ev.evict_until(0.0)
    # retention floor keeps newest 2 (r3,r4); evicts oldest 3 (r0,r1,r2)
    assert result.evicted_count == 3
    assert store.get_receipt("r0") is None
    assert store.get_receipt("r2") is None
    assert store.get_receipt("r3") is not None
    assert store.get_receipt("r4") is not None


def test_eviction_stops_at_first_unsynced_contiguous(store):
    store.write_receipt(_receipt("r0", status=ReceiptStatus.synced, unsynced=False))
    store.write_receipt(_receipt("r1", status=ReceiptStatus.synced, unsynced=False))
    store.write_receipt(
        _receipt("r2", status=ReceiptStatus.local_provisional, unsynced=True)
    )
    store.write_receipt(_receipt("r3", status=ReceiptStatus.synced, unsynced=False))
    ev = Evictor(store, retention_floor=0)
    result = ev.evict_until(0.0)
    assert result.evicted_count == 2          # r0, r1 only
    assert store.get_receipt("r0") is None
    assert store.get_receipt("r1") is None
    assert store.get_receipt("r2") is not None  # unsynced barrier
    assert store.get_receipt("r3") is not None  # behind the barrier, not evicted


def test_never_evicts_conflicted(store):
    store.write_receipt(_receipt("c0", status=ReceiptStatus.conflicted, unsynced=False))
    store.write_receipt(_receipt("s1", status=ReceiptStatus.synced, unsynced=False))
    ev = Evictor(store, retention_floor=0)
    result = ev.evict_until(0.0)
    assert result.evicted_count == 0           # conflicted blocks the prefix
    assert store.get_receipt("c0") is not None


def test_evict_noop_when_nothing_evictable(store):
    store.write_receipt(
        _receipt("p0", status=ReceiptStatus.local_provisional, unsynced=True)
    )
    ev = Evictor(store, retention_floor=0)
    assert ev.evict_until(0.0).evicted_count == 0


def test_evict_respects_retention_floor_evicts_nothing(store):
    _write_n_synced(store, 3)
    ev = Evictor(store, retention_floor=5)  # floor exceeds count
    assert ev.evict_until(0.0).evicted_count == 0


# ----------------------------------------------------------------- Group 6
# Archive-before-drop + abort on archive-verify failure.

def test_archive_written_with_full_columns_before_drop(store, tmp_path):
    _write_n_synced(store, 3)
    archive = tmp_path / "cold.jsonl"
    ev = Evictor(store, retention_floor=1, archive_path=archive)
    ev.evict_until(0.0)  # evicts r0, r1
    lines = [l for l in archive.read_text(encoding="utf-8").splitlines() if l]
    assert len(lines) == 2
    first = json.loads(lines[0])
    # full row archived — hashes retained so evicted history is reconstructable
    assert first["receipt_id"] == "r0"
    assert "receipt_hash" in first and "previous_receipt_hash" in first
    assert first["status"] == "synced"


def test_archive_verify_failure_aborts_with_zero_deletes(store, monkeypatch):
    _write_n_synced(store, 3)
    ev = Evictor(store, retention_floor=0)

    def _boom(_rows):
        raise ArchiveVerificationError("simulated archive failure")

    monkeypatch.setattr(ev, "_archive_and_verify", _boom)
    with pytest.raises(ArchiveVerificationError):
        ev.evict_until(0.0)
    # nothing deleted, anchor untouched
    assert store.count_receipts() == 3
    assert store.get_chain_anchor() is None


# ----------------------------------------------------------------- Group 7
# Anchor-aware verify_chain stays green; live-row tamper still detected;
# VACUUM reclaims real file bytes.

def test_verify_chain_green_after_eviction(store):
    _write_n_synced(store, 6)  # real hash chain, seq 1..6
    assert store.verify_chain() == []
    Evictor(store, retention_floor=2).evict_until(0.0)  # evict seq 1..4
    anchor = store.get_chain_anchor()
    assert anchor["evicted_through_sequence"] == 4
    assert store.verify_chain() == []  # live segment re-anchored, still green


def test_tamper_of_live_row_detected_after_eviction(store):
    _write_n_synced(store, 6)
    Evictor(store, retention_floor=2).evict_until(0.0)  # live: r4 (seq5), r5 (seq6)
    # Attacker with raw DB access bypasses the append-only trigger and mutates
    # a hashed field of a live row without recomputing its receipt_hash.
    store._conn.execute("DROP TRIGGER IF EXISTS block_receipt_update")
    store._conn.execute(
        "UPDATE trust_receipts SET action_hash = 'HACKED' WHERE receipt_id = 'r4'"
    )
    assert "r4" in store.verify_chain()


def test_vacuum_reclaims_real_file_bytes(tmp_path):
    s = LocalReceiptStore(tmp_path / "vac.db")
    try:
        for i in range(500):
            s.write_receipt(_receipt(f"r{i}", status=ReceiptStatus.synced,
                                     unsynced=False))
        s._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        size_before = s.db_path.stat().st_size
        Evictor(s, retention_floor=50).evict_until(0.0)  # evict 450 rows + VACUUM
        size_after = s.db_path.stat().st_size
        assert size_after < size_before
        assert s.verify_chain() == []
    finally:
        s.close()


# ----------------------------------------------------------------- Group 8
# Backward-compat: with no anchor row, verify_chain is the genesis walk.

def test_no_anchor_genesis_walk(store):
    _write_n_synced(store, 4)
    assert store.get_chain_anchor() is None      # no eviction ever
    assert store.verify_chain() == []            # genesis walk, green


def test_no_anchor_genesis_walk_detects_tamper(store):
    _write_n_synced(store, 3)
    store._conn.execute("DROP TRIGGER IF EXISTS block_receipt_update")
    store._conn.execute(
        "UPDATE trust_receipts SET decision = 'deny' WHERE receipt_id = 'r1'"
    )
    assert store.get_chain_anchor() is None
    assert "r1" in store.verify_chain()


def test_second_eviction_advances_existing_anchor(store):
    _write_n_synced(store, 6)  # seq 1..6
    ev = Evictor(store, retention_floor=2)
    ev.evict_until(0.0)  # evicts seq 1..4, anchor through=4
    assert store.get_chain_anchor()["evicted_through_sequence"] == 4
    _write_n_synced(store, 4, start=6)  # r6..r9, seq 7..10
    ev.evict_until(0.0)  # anchor already exists -> advances
    anchor = store.get_chain_anchor()
    assert anchor["evicted_through_sequence"] == 8   # newest 2 (seq 9,10) retained
    assert anchor["evicted_count"] == 8              # 4 + 4 cumulative
    assert store.verify_chain() == []


def test_archive_path_defaults_next_to_db(store):
    ev = Evictor(store)
    assert ev.archive_path == store.db_path.parent / "evicted_receipts.archive.jsonl"


def test_anchor_table_created_on_existing_db(tmp_path):
    # Reopening a DB re-runs _init_schema idempotently; anchor table present.
    path = tmp_path / "reopen.db"
    LocalReceiptStore(path).close()
    s = LocalReceiptStore(path)
    try:
        cur = s._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='chain_anchor'"
        )
        assert cur.fetchone() is not None
    finally:
        s.close()
