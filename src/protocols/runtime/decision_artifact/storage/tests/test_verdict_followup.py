"""verdict_followup outcome-feedback channel tests (WQ-LEARN-01).

Covers REQ-LEARN-01-001..011: happy-path label write + chain intact, exact
binding read, author-separation rejection, non-existent-parent rejection,
binds_receipt_id mismatch rejection, append-only correction (latest by
sequence), verify_chain with labels present, and that the reflection gate is
never invoked.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from src.protocols.runtime.decision_artifact.storage import verdict_followup as vf
from src.protocols.runtime.governance.resilience.learning_receipt import AuthorityConflictError


@pytest.fixture
def store(tmp_path: Path):
    s = LocalReceiptStore(tmp_path / "store.db")
    yield s
    s.close()


def _decision_receipt(store: LocalReceiptStore, *, evaluator_id="orig-eval") -> str:
    """Write a real decision receipt and return its receipt_id."""
    receipt = LocalReceipt(
        receipt_id="dec-1",
        layer_id="local",
        action_hash="ah-dec-1",
        action_type="tool",
        decision=ReceiptDecision.deny,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id=evaluator_id,
        device_site_id="dev-1",
    )
    store.write_receipt(receipt)
    return receipt.receipt_id


def _record(store: LocalReceiptStore, **overrides):
    base = dict(
        decision_receipt_id="dec-1",
        reviewer_id="reviewer-A",
        followup_verdict=vf.FollowupVerdict.wrong,
        rationale="the BLOCK was overcautious",
        layer_id="local",
        policy_version="v1",
        policy_hash="ph-1",
        device_site_id="dev-1",
    )
    base.update(overrides)
    return vf.record_verdict_followup(store, **base)


# --------------------------------------------------------------- REQ-001/003/004
def test_happy_path_writes_label_row_chain_intact(store):
    """REQ-001: label is a new row in trust_receipts via write_receipt.
    REQ-003/004: action_type, decision=unknown, evidence_origin, action_hash.
    REQ-011: chain stays intact."""
    _decision_receipt(store)
    receipt, seq, rhash = _record(store)

    row = store.get_receipt(receipt.receipt_id)
    assert row is not None
    assert row["action_type"] == "verdict_followup"
    assert row["decision"] == ReceiptDecision.unknown.value
    assert row["evidence_origin"] == "human_attested"
    assert row["evaluator_id"] == "reviewer-A"
    assert row["parent_receipt_id"] == "dec-1"
    assert seq > 0 and rhash
    assert store.verify_chain() == []  # REQ-011


def test_action_hash_matches_canonical_payload(store):
    """REQ-003: action_hash = sha256(sort_keys,separators canonical payload)."""
    _decision_receipt(store)
    receipt, _, _ = _record(
        store,
        reviewer_id="reviewer-A",
        followup_verdict=vf.FollowupVerdict.right,
        rationale="correct call",
    )
    row = store.get_receipt(receipt.receipt_id)
    payload = json.loads(row["decision_reason"])
    assert payload["binds_receipt_id"] == "dec-1"  # REQ-003
    assert payload["source"] == "human_review"  # REQ-004
    assert payload["followup_verdict"] == "right"
    assert payload["original_evaluator_id"] == "orig-eval"
    expected = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert row["action_hash"] == expected


def test_source_enum_reserves_future_values():
    """REQ-010: incident_signal + time_decay are schema-valid, not used in v1."""
    assert vf.FollowupSource.human_review.value == "human_review"
    assert vf.FollowupSource.incident_signal.value == "incident_signal"
    assert vf.FollowupSource.time_decay.value == "time_decay"


# --------------------------------------------------------------- REQ-002/009
def test_followups_for_exact_binding_ordered(store):
    """REQ-002 exact binding; REQ-009 ordered by sequence_number, no aggregation."""
    _decision_receipt(store)
    # an unrelated decision + its own label must not leak in
    other = LocalReceipt(
        receipt_id="dec-2",
        layer_id="local",
        action_hash="ah-dec-2",
        action_type="tool",
        decision=ReceiptDecision.allow,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id="orig-eval-2",
        device_site_id="dev-1",
    )
    store.write_receipt(other)
    _record(store, decision_receipt_id="dec-2", reviewer_id="reviewer-X")

    r1, s1, _ = _record(store, receipt_id="lbl-1")
    r2, s2, _ = _record(store, receipt_id="lbl-2")

    rows = vf.followups_for(store, "dec-1")
    assert [r["receipt_id"] for r in rows] == ["lbl-1", "lbl-2"]
    assert [r["sequence_number"] for r in rows] == sorted(
        [r["sequence_number"] for r in rows]
    )
    # dec-2's label is excluded — exact binding only
    assert all(r["parent_receipt_id"] == "dec-1" for r in rows)


# --------------------------------------------------------------- REQ-005
def test_author_separation_rejects_self_grading(store):
    """REQ-005: reviewer_id == parent evaluator_id raises AuthorityConflictError."""
    _decision_receipt(store, evaluator_id="orig-eval")
    with pytest.raises(AuthorityConflictError):
        _record(store, reviewer_id="orig-eval")


# --------------------------------------------------------------- REQ-006
def test_rejects_nonexistent_parent(store):
    """REQ-006: binding to a missing receipt id is rejected."""
    with pytest.raises(ValueError, match="does not exist"):
        _record(store, decision_receipt_id="no-such-id")


# --------------------------------------------------------------- REQ-003 mismatch
def test_binds_receipt_id_must_equal_parent(store, monkeypatch):
    """REQ-003: payload binds_receipt_id != parent_receipt_id is rejected."""
    _decision_receipt(store)

    def _bad_payload(*, binds_receipt_id, source, followup_verdict, reviewer_id,
                     original_evaluator_id, rationale, labeled_at):
        # Force a payload whose binds_receipt_id does NOT match the parent,
        # exercising the REQ-003 defensive guard in record_verdict_followup.
        return {
            "schema_version": vf.SCHEMA_VERSION,
            "binds_receipt_id": "tampered",
            "source": source.value,
            "followup_verdict": followup_verdict.value,
            "reviewer_id": reviewer_id,
            "original_evaluator_id": original_evaluator_id,
            "rationale": rationale,
            "labeled_at": labeled_at,
        }

    monkeypatch.setattr(vf, "build_verdict_payload", _bad_payload)
    with pytest.raises(ValueError, match="binds_receipt_id must equal"):
        _record(store)


# --------------------------------------------------------------- REQ-008
def test_correction_is_appended_latest_by_sequence(store):
    """REQ-008: correcting a label = append a new label; latest by sequence."""
    _decision_receipt(store)
    _record(store, receipt_id="lbl-1", followup_verdict=vf.FollowupVerdict.wrong)
    _record(store, receipt_id="lbl-2", followup_verdict=vf.FollowupVerdict.right)

    rows = vf.followups_for(store, "dec-1")
    assert len(rows) == 2  # original retained, not mutated
    latest = rows[-1]
    assert latest["receipt_id"] == "lbl-2"
    assert json.loads(latest["decision_reason"])["followup_verdict"] == "right"
    # original label content unchanged
    assert json.loads(rows[0]["decision_reason"])["followup_verdict"] == "wrong"


def test_label_is_born_local_provisional_immutable(store):
    """REQ-008: born local_provisional -> append-only trigger blocks UPDATE."""
    _decision_receipt(store)
    receipt, _, _ = _record(store, receipt_id="lbl-1")
    with pytest.raises(Exception):
        store._conn.execute(
            "UPDATE trust_receipts SET decision_reason = 'x' WHERE receipt_id = ?",
            (receipt.receipt_id,),
        )


# --------------------------------------------------------------- REQ-011
def test_verify_chain_passes_with_labels_present(store):
    """REQ-011: chain verifies with decision + multiple label rows interleaved."""
    _decision_receipt(store)
    _record(store, receipt_id="lbl-1")
    _record(store, receipt_id="lbl-2", reviewer_id="reviewer-B")
    assert store.verify_chain() == []


# --------------------------------------------------------------- REQ-007
def test_reflection_gate_not_invoked(store, monkeypatch):
    """REQ-007: recording a label must NOT call the reflection gate."""
    import runtime.decision_artifact.trust_receipt as tr

    called = {"n": 0}

    def _boom(*a, **k):
        called["n"] += 1
        raise AssertionError("reflection gate must not be invoked by a label")

    monkeypatch.setattr(tr, "reflect_trust_receipt", _boom, raising=False)
    _decision_receipt(store)
    _record(store)
    assert called["n"] == 0


# --------------------------------------------------------------- input guards
def test_empty_rationale_rejected(store):
    _decision_receipt(store)
    with pytest.raises(ValueError, match="rationale must be non-empty"):
        _record(store, rationale="")


def test_bad_verdict_type_rejected(store):
    _decision_receipt(store)
    with pytest.raises(TypeError, match="FollowupVerdict"):
        _record(store, followup_verdict="right")


def test_bad_source_type_rejected(store):
    _decision_receipt(store)
    with pytest.raises(TypeError, match="FollowupSource"):
        _record(store, source="human_review")
