"""LocalReceiptStore integration tests (WQ-UNI-3296).

Covers DDL load, sequence persistence across restart, append-only
trigger enforcement, hash chain integrity, basic readers, exhaustion
plumbing, and the SQLCipher capability stub.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage import (
    AppendOnlyViolation,
    LocalReceipt,
    LocalReceiptStore,
    ReceiptDecision,
    ReceiptStatus,
    sqlcipher_available,
)


def _make(receipt_id: str, **overrides) -> LocalReceipt:
    base = dict(
        receipt_id=receipt_id,
        layer_id="local",
        action_hash=f"ah-{receipt_id}",
        action_type="tool",
        decision=ReceiptDecision.allow,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id="eval-1",
        device_site_id="dev-1",
    )
    base.update(overrides)
    return LocalReceipt(**base)


@pytest.fixture
def store(tmp_path: Path):
    s = LocalReceiptStore(tmp_path / "store.db")
    yield s
    s.close()


# ---------------------------------------------------------------------------
# Capability stub
# ---------------------------------------------------------------------------


def test_sqlcipher_stub_returns_false():
    assert sqlcipher_available() is False


# ---------------------------------------------------------------------------
# Init + basic writes
# ---------------------------------------------------------------------------


class TestInit:
    def test_creates_db_file(self, tmp_path):
        path = tmp_path / "x.db"
        store = LocalReceiptStore(path)
        assert path.exists()
        store.close()

    def test_creates_parent_dir(self, tmp_path):
        path = tmp_path / "deep" / "nested" / "x.db"
        store = LocalReceiptStore(path)
        assert path.exists()
        store.close()

    def test_initial_sequence_is_zero(self, store):
        assert store.current_sequence() == 0
        assert store.count_receipts() == 0


class TestWriteReceipt:
    def test_writes_and_assigns_sequence(self, store):
        seq, h = store.write_receipt(_make("r1"))
        assert seq == 1
        assert len(h) == 64
        assert store.count_receipts() == 1

    def test_sequence_monotonic(self, store):
        seqs = [store.write_receipt(_make(f"r{i}"))[0] for i in range(5)]
        assert seqs == [1, 2, 3, 4, 5]

    def test_chain_links_via_previous_hash(self, store):
        _, h1 = store.write_receipt(_make("r1"))
        _, h2 = store.write_receipt(_make("r2"))
        row2 = store.get_receipt("r2")
        assert row2["previous_receipt_hash"] == h1
        assert row2["receipt_hash"] == h2

    def test_first_receipt_has_null_previous_hash(self, store):
        store.write_receipt(_make("r1"))
        assert store.get_receipt("r1")["previous_receipt_hash"] is None

    def test_duplicate_receipt_id_rolls_back_sequence(self, store):
        store.write_receipt(_make("r1"))
        seq_before = store.current_sequence()
        with pytest.raises(sqlite3.IntegrityError):
            store.write_receipt(_make("r1"))
        # Rollback restored the counter; next valid write reuses that number.
        assert store.current_sequence() == seq_before
        store.write_receipt(_make("r2"))
        assert store.get_receipt("r2")["sequence_number"] == seq_before + 1


# ---------------------------------------------------------------------------
# Restart-safe sequence reconciliation
# ---------------------------------------------------------------------------


class TestRestartReconciliation:
    def test_counter_advances_to_max_after_restart(self, tmp_path):
        path = tmp_path / "reload.db"
        s1 = LocalReceiptStore(path)
        for i in range(3):
            s1.write_receipt(_make(f"r{i}"))
        assert s1.current_sequence() == 3
        s1.close()

        s2 = LocalReceiptStore(path)
        try:
            assert s2.current_sequence() == 3
            seq, _ = s2.write_receipt(_make("r-new"))
            assert seq == 4
        finally:
            s2.close()


# ---------------------------------------------------------------------------
# Append-only enforcement
# ---------------------------------------------------------------------------


class TestAppendOnly:
    def test_update_on_non_draft_rejected(self, store):
        store.write_receipt(_make("r1"))
        with pytest.raises(AppendOnlyViolation, match="append-only"):
            store.mark_synced("r1")

    def test_update_on_draft_allowed(self, store):
        store.write_receipt(_make("r-draft", status=ReceiptStatus.draft))
        # mark_synced calls UPDATE; trigger only fires when OLD.status != draft
        store.mark_synced("r-draft")
        assert store.get_receipt("r-draft")["status"] == "synced"

    def test_delete_always_rejected(self, store):
        store.write_receipt(_make("r1"))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            store._conn.execute("DELETE FROM trust_receipts WHERE receipt_id = 'r1'")


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------


class TestReaders:
    def test_get_missing_returns_none(self, store):
        assert store.get_receipt("never") is None

    def test_list_pending_sync_returns_unsynced(self, store):
        store.write_receipt(_make("r1"))
        store.write_receipt(_make("r2"))
        pending = store.list_pending_sync()
        assert {r["receipt_id"] for r in pending} == {"r1", "r2"}


# ---------------------------------------------------------------------------
# Chain verify
# ---------------------------------------------------------------------------


class TestVerifyChain:
    def test_clean_chain_returns_empty(self, store):
        for i in range(5):
            store.write_receipt(_make(f"r{i}"))
        assert store.verify_chain() == []

    def test_tampered_row_flagged(self, store):
        store.write_receipt(_make("r1"))
        # Corrupt the row by writing a draft-status row then mutating it
        # (cannot UPDATE non-draft; insert tampered row directly bypassing API).
        store._conn.execute(
            "INSERT INTO trust_receipts (receipt_id, layer_id, sequence_number, "
            "action_hash, action_type, decision, timestamp, policy_version, "
            "policy_hash, evidence_origin, evaluator_id, device_site_id, "
            "receipt_hash) VALUES "
            "('tamper', 'local', 999, 'ah', 'tool', 'allow', 'now', 'v1', "
            "'ph', 'system_observed', 'eval', 'dev', 'WRONG_HASH')"
        )
        bad = store.verify_chain()
        assert "tamper" in bad


# ---------------------------------------------------------------------------
# Evidence queue
# ---------------------------------------------------------------------------


class TestEvidenceQueue:
    def test_append_event(self, store):
        store.append_queue_event(
            queue_entry_id="q1",
            event_type="decision",
            payload="{}",
            receipt_id=None,
            priority=5,
        )
        cur = store._conn.execute("SELECT COUNT(*) FROM evidence_queue")
        assert cur.fetchone()[0] == 1


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


class TestLifecycle:
    def test_context_manager_closes(self, tmp_path):
        path = tmp_path / "ctx.db"
        with LocalReceiptStore(path) as s:
            s.write_receipt(_make("r1"))
        # After close, executing on the conn raises ProgrammingError
        with pytest.raises(sqlite3.ProgrammingError):
            s._conn.execute("SELECT 1")
