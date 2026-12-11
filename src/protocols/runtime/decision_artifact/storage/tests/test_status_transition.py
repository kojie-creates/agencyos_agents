"""Status transition audit-journal tests (WQ-UNI-3404)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage import (
    LocalReceipt,
    LocalReceiptStore,
    ReceiptDecision,
    ReceiptStatus,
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


# ------------------------------------------------------------------- legal transitions


class TestLegalTransitions:
    def test_draft_to_local_provisional(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        result = store.transition_status(
            "r1", ReceiptStatus.local_provisional, reason="minting complete"
        )
        assert result["old_status"] == "draft"
        assert result["new_status"] == "local_provisional"
        row = store.get_receipt("r1")
        assert row["status"] == "local_provisional"

    def test_local_provisional_to_synced(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        result = store.transition_status("r1", ReceiptStatus.synced, reason="upstream ok")
        assert result["old_status"] == "local_provisional"
        assert result["new_status"] == "synced"
        # Non-draft transition: row NOT mutated.
        row = store.get_receipt("r1")
        assert row["status"] == "local_provisional"

    def test_local_provisional_to_stale(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        result = store.transition_status("r1", ReceiptStatus.stale, reason="timeout")
        assert result["new_status"] == "stale"

    def test_local_provisional_to_voided(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        result = store.transition_status("r1", ReceiptStatus.voided, reason="admin")
        assert result["new_status"] == "voided"

    def test_local_provisional_to_rejected(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        result = store.transition_status("r1", ReceiptStatus.rejected, reason="upstream nack")
        assert result["new_status"] == "rejected"

    def test_local_provisional_to_conflicted(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        result = store.transition_status("r1", ReceiptStatus.conflicted, reason="fork")
        assert result["new_status"] == "conflicted"

    def test_stale_to_local_provisional(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.stale, reason="timeout")
        result = store.transition_status("r1", ReceiptStatus.local_provisional, reason="recheck")
        assert result["new_status"] == "local_provisional"

    def test_stale_to_voided(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.stale, reason="timeout")
        result = store.transition_status("r1", ReceiptStatus.voided, reason="cleanup")
        assert result["new_status"] == "voided"

    def test_rejected_to_local_provisional(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.rejected, reason="upstream nack")
        result = store.transition_status("r1", ReceiptStatus.local_provisional, reason="retry")
        assert result["new_status"] == "local_provisional"

    def test_conflicted_to_local_provisional(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.conflicted, reason="fork")
        result = store.transition_status("r1", ReceiptStatus.local_provisional, reason="resolve")
        assert result["new_status"] == "local_provisional"


# --------------------------------------------------------------- illegal transitions


class TestIllegalTransitions:
    def test_local_provisional_to_draft_rejected(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        with pytest.raises(ValueError, match="Illegal transition"):
            store.transition_status("r1", ReceiptStatus.draft, reason="nope")

    def test_synced_is_terminal(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.synced, reason="upstream ok")
        with pytest.raises(ValueError, match="Illegal transition"):
            store.transition_status("r1", ReceiptStatus.stale, reason="nope")
        with pytest.raises(ValueError, match="Illegal transition"):
            store.transition_status("r1", ReceiptStatus.draft, reason="nope")

    def test_voided_is_terminal(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.voided, reason="admin")
        with pytest.raises(ValueError, match="Illegal transition"):
            store.transition_status("r1", ReceiptStatus.local_provisional, reason="nope")

    def test_draft_to_draft_rejected(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        with pytest.raises(ValueError, match="Illegal transition"):
            store.transition_status("r1", ReceiptStatus.draft, reason="nope")

    def test_stale_to_synced_rejected(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.stale, reason="timeout")
        with pytest.raises(ValueError, match="Illegal transition"):
            store.transition_status("r1", ReceiptStatus.synced, reason="nope")


# --------------------------------------------------------------- audit journal


class TestAuditJournal:
    def test_evidence_queue_entry_created(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        # Query evidence_queue directly
        cur = store._conn.execute(
            "SELECT * FROM evidence_queue WHERE receipt_id = ? ORDER BY created_at",
            ("r1",),
        )
        rows = cur.fetchall()
        assert len(rows) == 1
        assert rows[0]["event_type"] == "sync"
        payload = json.loads(rows[0]["payload"])
        assert payload["old_status"] == "draft"
        assert payload["new_status"] == "local_provisional"
        assert payload["reason"] == "mint"

    def test_multiple_transitions_all_recorded(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        store.transition_status("r1", ReceiptStatus.rejected, reason="upstream nack")
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="retry")
        store.transition_status("r1", ReceiptStatus.synced, reason="upstream ok")
        cur = store._conn.execute(
            "SELECT * FROM evidence_queue WHERE receipt_id = ? ORDER BY created_at",
            ("r1",),
        )
        rows = cur.fetchall()
        assert len(rows) == 4
        transitions = [(json.loads(r["payload"])["old_status"],
                        json.loads(r["payload"])["new_status"]) for r in rows]
        assert transitions == [
            ("draft", "local_provisional"),
            ("local_provisional", "rejected"),
            ("rejected", "local_provisional"),
            ("local_provisional", "synced"),
        ]

    def test_returns_transition_dict(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        result = store.transition_status(
            "r1", ReceiptStatus.local_provisional, reason="mint"
        )
        assert result == {
            "receipt_id": "r1",
            "old_status": "draft",
            "new_status": "local_provisional",
            "reason": "mint",
        }


# --------------------------------------------------------------- edge cases


class TestEdgeCases:
    def test_missing_receipt_raises(self, store):
        with pytest.raises(ValueError, match="not found"):
            store.transition_status("nonexistent", ReceiptStatus.synced)

    def test_empty_reason_allowed(self, store):
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        result = store.transition_status("r1", ReceiptStatus.local_provisional)
        assert result["reason"] == ""

    def test_row_updated_for_draft_transition(self, store):
        """draft→X updates the row; evidence_queue is also populated."""
        store.write_receipt(_make("r1", status=ReceiptStatus.draft))
        store.transition_status("r1", ReceiptStatus.local_provisional, reason="mint")
        row = store.get_receipt("r1")
        assert row["status"] == "local_provisional"
        # Verify evidence_queue also recorded
        cur = store._conn.execute(
            "SELECT COUNT(*) FROM evidence_queue WHERE receipt_id = ?", ("r1",)
        )
        assert cur.fetchone()[0] == 1
