"""Generalization engine tests (WQ-LEARN-02).

Covers REQ-LEARN-02-001..012 with real ``LocalReceiptStore(tmp_path)`` +
``ResilienceStore(base_path=tmp_path)`` fixtures and the
``submit_observation``-injection pattern from ``action_memory.recommend_from_alert``.

Cases:
- happy path: 3 decisions, same signature+verdict -> exactly ONE submit_observation
  (right proposal_id + payload shape) — REQ-005/008/011.
- below threshold: 2 same-key -> NO emission — REQ-005.
- mixed verdicts on the same signature: two groups, neither reaches N -> none — REQ-004.
- idempotency: run twice -> second pass emits nothing — REQ-007.
- skip-on-None: resolve_signature -> None -> decision skipped, no crash, not counted — REQ-003.
- no-verdict: a decision with no followups is skipped — REQ-006.
- author-separation: engine never calls approve_proposal (patched, 0 calls) — REQ-009.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from src.protocols.runtime.decision_artifact.storage import verdict_followup as vf
from src.protocols.runtime.governance.resilience import generalization_engine as ge
from src.protocols.runtime.governance.resilience.learning_lifecycle import (
    LearningReceiptLedger,
    submit_observation,
)
from src.protocols.runtime.governance.resilience.learning_receipt import ProposalNotFoundError
from src.protocols.runtime.governance.resilience.store import ResilienceStore


# --------------------------------------------------------------------- fixtures
@pytest.fixture
def receipt_store(tmp_path: Path):
    s = LocalReceiptStore(tmp_path / "store.db")
    yield s
    s.close()


@pytest.fixture
def resilience_store(tmp_path: Path) -> ResilienceStore:
    return ResilienceStore(base_path=tmp_path / "resilience")


def _decision(
    store: LocalReceiptStore,
    receipt_id: str,
    *,
    evaluator_id: str = "orig-eval",
    policy_version: str = "v1",
    action_type: str = "tool",
    decision: ReceiptDecision = ReceiptDecision.deny,
    evidence_origin: str = "system_observed",
) -> str:
    """Write a real decision receipt and return its id.

    ``policy_version`` is part of the derived ``dimension_key``, so varying it
    produces a distinct signature group.
    """
    receipt = LocalReceipt(
        receipt_id=receipt_id,
        layer_id="local",
        action_hash=f"ah-{receipt_id}",
        action_type=action_type,
        decision=decision,
        policy_version=policy_version,
        policy_hash="ph-1",
        evaluator_id=evaluator_id,
        device_site_id="dev-1",
        evidence_origin=evidence_origin,
        consent_hash="ch-1",  # avoid consent_gap classifier branch
    )
    store.write_receipt(receipt)
    return receipt_id


def _label(
    store: LocalReceiptStore,
    decision_receipt_id: str,
    verdict: vf.FollowupVerdict,
    *,
    reviewer_id: str = "reviewer-A",
) -> None:
    vf.record_verdict_followup(
        store,
        decision_receipt_id=decision_receipt_id,
        reviewer_id=reviewer_id,
        followup_verdict=verdict,
        rationale="hindsight review",
        layer_id="local",
        policy_version="v1",
        policy_hash="ph-1",
        device_site_id="dev-1",
    )


class _Recorder:
    """Injectable submit_observation spy that delegates to the real one."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return submit_observation(**kwargs)


# --------------------------------------------------------------------- happy path
def test_happy_path_three_same_signature_emits_one(receipt_store, resilience_store):
    for i in range(3):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.wrong)

    rec = _Recorder()
    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )

    assert len(rec.calls) == 1  # REQ-005 inclusive at N=3
    assert len(emitted) == 1
    call = rec.calls[0]
    assert call["proposal_id"].startswith("learn02-")
    assert call["proposal_id"].endswith("-wrong")
    assert call["observation_author"] == "gen-engine"
    assert call["pattern_source"].startswith("generalization_engine:")

    payload = call["proposed_policy_delta"]  # REQ-011 exact shape
    assert payload["schema_version"] == "1"
    assert payload["lesson_kind"] == "aggregated_verdict"
    assert payload["followup_verdict"] == "wrong"
    assert payload["supporting_count"] == 3
    assert sorted(payload["supporting_receipt_ids"]) == ["dec-0", "dec-1", "dec-2"]
    assert payload["threshold_n"] == 3
    assert "policy_delta" not in payload  # descriptive only, no policy mutation
    assert set(payload.keys()) == {
        "schema_version",
        "lesson_kind",
        "dimension_key",
        "pattern_kind",
        "dimension_labels",
        "followup_verdict",
        "supporting_count",
        "supporting_receipt_ids",
        "threshold_n",
        "aggregated_at",
    }

    # The lesson really entered the witnessed ledger as `observation`.
    proposal = LearningReceiptLedger(resilience_store).replay(emitted[0])
    assert proposal.current_state.value == "observation"


# --------------------------------------------------------------------- below threshold
def test_below_threshold_two_emits_nothing(receipt_store, resilience_store):
    for i in range(2):  # REQ-005 — count == 2 < N
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.wrong)

    rec = _Recorder()
    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )
    assert rec.calls == []
    assert emitted == []


# --------------------------------------------------------------------- mixed verdicts
def test_mixed_verdicts_same_signature_no_group_reaches_n(receipt_store, resilience_store):
    # Same signature (same fields) but split 2 wrong / 2 right -> two groups of 2.
    verdicts = [
        vf.FollowupVerdict.wrong,
        vf.FollowupVerdict.wrong,
        vf.FollowupVerdict.right,
        vf.FollowupVerdict.right,
    ]
    for i, v in enumerate(verdicts):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, v)

    rec = _Recorder()
    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )
    assert rec.calls == []  # REQ-004 — separate groups, neither hits 3
    assert emitted == []


# --------------------------------------------------------------------- idempotency
def test_idempotent_second_pass_emits_nothing(receipt_store, resilience_store):
    for i in range(3):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.wrong)

    first = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=submit_observation,
    )
    assert len(first) == 1

    rec = _Recorder()
    second = ge.run(  # REQ-007 — proposal_id already in ledger -> skip
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )
    assert rec.calls == []
    assert second == []


# --------------------------------------------------------------------- skip-on-None
def test_skip_on_unresolved_signature(receipt_store, resilience_store, monkeypatch):
    # One decision resolves to None; it must be skipped (not counted, no crash),
    # so the remaining two cannot reach N=3 -> no emission.
    for i in range(3):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.wrong)

    real_resolve = ge.resolve_signature

    def fake_resolve(receipt_or_id, *, store=None):
        if receipt_or_id == "dec-0":
            return None  # REQ-003 — unresolvable; engine must NOT synthesize
        return real_resolve(receipt_or_id, store=store)

    monkeypatch.setattr(ge, "resolve_signature", fake_resolve)

    rec = _Recorder()
    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )
    assert rec.calls == []  # only 2 resolvable -> below N
    assert emitted == []


# --------------------------------------------------------------------- no-verdict
def test_no_verdict_decision_skipped(receipt_store, resilience_store):
    # A decision with NO followup labels is not enumerated / produces no group.
    _decision(receipt_store, "dec-novote")  # no label written

    # Plus a real group of 3 so we know the engine ran and the no-vote one was
    # simply absent from the population.
    for i in range(3):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.right)

    rec = _Recorder()
    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )
    assert len(rec.calls) == 1
    payload = rec.calls[0]["proposed_policy_delta"]
    assert "dec-novote" not in payload["supporting_receipt_ids"]  # REQ-006


# --------------------------------------------------------------------- author-separation
def test_engine_never_approves_its_own_lesson(receipt_store, resilience_store, monkeypatch):
    import runtime.governance.resilience.learning_lifecycle as ll

    calls = {"approve": 0, "promote_rec": 0, "promote_prop": 0, "apply": 0}

    def _boom_approve(*a, **k):
        calls["approve"] += 1
        raise AssertionError("engine must not approve")

    monkeypatch.setattr(ll, "approve_proposal", _boom_approve)

    for i in range(3):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.wrong)

    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=submit_observation,
    )
    assert len(emitted) == 1  # REQ-008 — emitted via submit_observation only
    assert calls["approve"] == 0  # REQ-009 — no self-promotion / approval


# --------------------------------------------------------------------- pure helpers
def test_latest_verdict_empty_rows_returns_none():
    assert ge.latest_verdict([]) is None  # REQ-006 boundary


def test_proposal_id_is_group_identity_only():
    # REQ-007 — key derives only from (dimension_key, verdict), not receipt ids.
    pid = ge.proposal_id_for("abc123", vf.FollowupVerdict.right)
    assert pid == "learn02-abc123-right"


def test_emittable_groups_skips_present_in_ledger(receipt_store, resilience_store):
    # Drive emittable_groups directly with a ledger_has predicate (pure STEP 4-5).
    for i in range(3):
        rid = _decision(receipt_store, f"dec-{i}")
        _label(receipt_store, rid, vf.FollowupVerdict.wrong)
    ids = ge.enumerate_verdicted_decisions(receipt_store)
    resolved = []
    for rid in ids:
        rows = vf.followups_for(receipt_store, rid)
        sig = ge.resolve_signature(rid, store=receipt_store)
        resolved.append((rid, ge.latest_verdict(rows), sig))
    groups = ge.group_decisions(resolved)

    # Present in ledger -> filtered out.
    assert ge.emittable_groups(groups, ledger_has=lambda pid: True) == []
    # Absent -> emittable.
    out = ge.emittable_groups(groups, ledger_has=lambda pid: False)
    assert len(out) == 1
    assert out[0].count == 3


def test_run_skips_enumerated_id_with_no_rows(receipt_store, resilience_store, monkeypatch):
    # Defensive branch: an id survives enumeration but followups_for yields no
    # rows (e.g. concurrent deletion) -> latest_verdict None -> skip, no crash.
    rid = _decision(receipt_store, "dec-0")
    _label(receipt_store, rid, vf.FollowupVerdict.wrong)

    monkeypatch.setattr(ge, "followups_for", lambda store, _id: [])

    rec = _Recorder()
    emitted = ge.run(
        receipt_store,
        emitter_id="gen-engine",
        resilience_store=resilience_store,
        submit_observation=rec,
    )
    assert rec.calls == []
    assert emitted == []


def test_ledger_has_false_when_absent(resilience_store):
    has = ge._ledger_has(LearningReceiptLedger(resilience_store))
    assert has("learn02-nope-right") is False
    with pytest.raises(ProposalNotFoundError):
        LearningReceiptLedger(resilience_store).replay("learn02-nope-right")
