"""Tests for WQ-UNI-3295 learning lifecycle (REQ 3295-R1..R12).

Coverage: 7 legal transitions, >=8 illegal pairs, author/approver conflict,
3 no-silent-mutation attack paths, payload-hash drift, replay round-trip,
export determinism, terminal-state immutability.
"""
from __future__ import annotations

import json
import time
from dataclasses import FrozenInstanceError

import pytest

from src.protocols.runtime.governance.resilience import learning_lifecycle as ll
from src.protocols.runtime.governance.resilience.learning_receipt import (
    TERMINAL_STATES,
    AuthorityConflictError,
    IllegalTransitionError,
    LearningLifecycleError,
    LearningProposal,
    LearningReceipt,
    LearningState,
    PayloadMutationError,
    ProposalNotFoundError,
    compute_payload_hash,
)
from src.protocols.runtime.governance.resilience.store import ResilienceStore


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def store(tmp_path):
    return ResilienceStore(base_path=tmp_path)


@pytest.fixture
def delta():
    return {"rule": "raise_severity_on_anomaly_burst", "from": "low", "to": "moderate"}


@pytest.fixture
def submitted(store, delta):
    proposal, _ = ll.submit_observation(
        proposal_id="p1",
        observation_author="alice",
        pattern_source="cluster_5a.anomaly_detector:approval_spike",
        proposed_policy_delta=delta,
        reason="anomaly recurrence",
        store=store,
    )
    return proposal


# ---------------------------------------------------------------- R1 enum
def test_learning_state_has_seven_members():
    assert len(list(LearningState)) == 7


def test_terminal_states_exact_set():
    assert TERMINAL_STATES == frozenset(
        {LearningState.applied, LearningState.withdrawn, LearningState.rejected}
    )


# ---------------------------------------------------------------- R3 hash determinism
def test_payload_hash_deterministic():
    a = {"x": 1, "y": [1, 2]}
    b = {"y": [1, 2], "x": 1}
    assert compute_payload_hash(a) == compute_payload_hash(b)


def test_payload_hash_changes_on_mutation():
    a = {"x": 1}
    b = {"x": 2}
    assert compute_payload_hash(a) != compute_payload_hash(b)


# ---------------------------------------------------------------- R2 frozen
def test_proposal_is_frozen(submitted):
    with pytest.raises(FrozenInstanceError):
        submitted.current_state = LearningState.recommendation


def test_receipt_is_frozen(submitted):
    with pytest.raises(FrozenInstanceError):
        submitted.history[0].reason = "tampered"


def test_history_is_tuple(submitted):
    assert isinstance(submitted.history, tuple)


# ---------------------------------------------------------------- R4 legal transitions (7)
def test_submit_observation(store, delta):
    proposal, receipt = ll.submit_observation(
        proposal_id="x1",
        observation_author="alice",
        pattern_source="p",
        proposed_policy_delta=delta,
        reason="seed",
        store=store,
    )
    assert proposal.current_state is LearningState.observation
    assert receipt.from_state is None
    assert receipt.to_state is LearningState.observation


def test_promote_to_recommendation(store, submitted):
    p, r = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    assert p.current_state is LearningState.recommendation
    assert r.from_state is LearningState.observation


def test_promote_to_proposal(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p2, r = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    assert p2.current_state is LearningState.proposal
    assert r.from_state is LearningState.recommendation


def test_approve_proposal(store, submitted):
    p = submitted
    p, _ = ll.promote_to_recommendation(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, r = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    assert p.current_state is LearningState.approved
    assert r.actor_role == "approver"


def test_apply_approved(store, submitted):
    p = submitted
    p, _ = ll.promote_to_recommendation(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    p, r = ll.apply_approved(p, applier_id="dave", reason="rollout", store=store)
    assert p.current_state is LearningState.applied
    assert r.actor_role == "applier"


def test_withdraw_from_observation(store, submitted):
    p, r = ll.withdraw(submitted, actor_id="alice", reason="false positive", store=store)
    assert p.current_state is LearningState.withdrawn
    assert r.from_state is LearningState.observation


def test_reject_from_proposal(store, submitted):
    p = submitted
    p, _ = ll.promote_to_recommendation(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, r = ll.reject(p, actor_id="carol", reason="unsound", store=store)
    assert p.current_state is LearningState.rejected
    assert r.actor_role == "approver"


# ---------------------------------------------------------------- R4 illegal transitions (>=8)
def test_illegal_observation_to_proposal(store, submitted):
    with pytest.raises(IllegalTransitionError):
        ll.promote_to_proposal(submitted, actor_id="bob", reason="skip", store=store)


def test_illegal_observation_to_approved(store, submitted):
    with pytest.raises(IllegalTransitionError):
        ll.approve_proposal(submitted, approver_id="carol", reason="skip", store=store)


def test_illegal_observation_to_applied(store, submitted):
    with pytest.raises(IllegalTransitionError):
        ll.apply_approved(submitted, applier_id="dave", reason="skip", store=store)


def test_illegal_recommendation_to_approved(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.approve_proposal(p, approver_id="carol", reason="skip", store=store)


def test_illegal_proposal_to_applied(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.apply_approved(p, applier_id="dave", reason="skip", store=store)


def test_illegal_approved_to_recommendation(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.promote_to_recommendation(p, actor_id="bob", reason="downgrade", store=store)


def test_illegal_applied_to_anything(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    p, _ = ll.apply_approved(p, applier_id="dave", reason="rollout", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.withdraw(p, actor_id="alice", reason="too late", store=store)


def test_illegal_withdrawn_to_anything(store, submitted):
    p, _ = ll.withdraw(submitted, actor_id="alice", reason="oops", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.promote_to_recommendation(p, actor_id="bob", reason="revive", store=store)


def test_illegal_rejected_to_anything(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.reject(p, actor_id="carol", reason="bad", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.approve_proposal(p, approver_id="carol", reason="reconsider", store=store)


def test_illegal_observation_to_rejected(store, submitted):
    with pytest.raises(IllegalTransitionError):
        ll.reject(submitted, actor_id="carol", reason="skip", store=store)


# ---------------------------------------------------------------- R5 author/approver
def test_author_cannot_approve_self(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    with pytest.raises(AuthorityConflictError):
        ll.approve_proposal(p, approver_id="alice", reason="self", store=store)


# ---------------------------------------------------------------- R6 no-silent-mutation (3 attack paths)
def test_attack_direct_construction_applied_empty_history(delta):
    with pytest.raises(PayloadMutationError):
        LearningProposal(
            proposal_id="evil",
            created_at="2026-01-01T00:00:00+00:00",
            observation_author="x",
            pattern_source="p",
            proposed_policy_delta=delta,
            current_state=LearningState.applied,
            history=(),
        )


def test_attack_direct_construction_applied_forged_history(delta):
    # Craft a forged history that ends with the right `to_state` but a wrong
    # `from_state`, simulating a caller who skipped the approval gate.
    forged = LearningReceipt(
        receipt_id="r1",
        proposal_id="evil",
        from_state=LearningState.proposal,  # wrong: should be approved
        to_state=LearningState.applied,
        actor_id="x",
        actor_role="applier",
        reason="bypass",
        recorded_at="2026-01-01T00:00:00+00:00",
        payload_hash=compute_payload_hash(delta),
    )
    with pytest.raises(PayloadMutationError):
        LearningProposal(
            proposal_id="evil",
            created_at="2026-01-01T00:00:00+00:00",
            observation_author="x",
            pattern_source="p",
            proposed_policy_delta=delta,
            current_state=LearningState.applied,
            history=(forged,),
        )


def test_attack_apply_from_non_approved(store, submitted):
    # No constructor or function can produce `applied` without going through
    # apply_approved on an `approved` proposal.
    with pytest.raises(IllegalTransitionError):
        ll.apply_approved(submitted, applier_id="dave", reason="skip-gate", store=store)


# ---------------------------------------------------------------- R7 store append per transition
def test_each_transition_appends_to_store(store, submitted):
    # submit already appended one.
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    p, _ = ll.apply_approved(p, applier_id="dave", reason="rollout", store=store)
    rows = list(store.iter_learning_receipts())
    assert len(rows) == 5  # submit + 4 advances


# ---------------------------------------------------------------- R8 payload hash drift
def test_payload_hash_drift_rejected(store, submitted):
    # Construct a tampered proposal whose delta differs from history's hash.
    tampered = LearningProposal(
        proposal_id=submitted.proposal_id,
        created_at=submitted.created_at,
        observation_author=submitted.observation_author,
        pattern_source=submitted.pattern_source,
        proposed_policy_delta={"rule": "TAMPERED"},
        current_state=submitted.current_state,
        history=submitted.history,
    )
    with pytest.raises(PayloadMutationError):
        ll.promote_to_recommendation(tampered, actor_id="bob", reason="ok", store=store)


# ---------------------------------------------------------------- R9 replay round-trip
def test_replay_round_trip(store, submitted):
    p = submitted
    p, _ = ll.promote_to_recommendation(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    p, _ = ll.apply_approved(p, applier_id="dave", reason="rollout", store=store)
    ledger = ll.LearningReceiptLedger(store=store)
    replayed = ledger.replay(submitted.proposal_id)
    assert replayed.current_state is LearningState.applied
    assert len(replayed.history) == len(p.history)


def test_replay_idempotent(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    ledger = ll.LearningReceiptLedger(store=store)
    a = ledger.replay(submitted.proposal_id)
    b = ledger.replay(submitted.proposal_id)
    assert a.current_state is b.current_state
    assert len(a.history) == len(b.history)


def test_replay_missing_proposal_raises(store):
    ledger = ll.LearningReceiptLedger(store=store)
    with pytest.raises(ProposalNotFoundError):
        ledger.replay("does-not-exist")


def test_replay_corrupt_first_receipt(store, delta, tmp_path):
    # Write a malformed first receipt (recommendation without prior observation).
    corrupt = LearningReceipt(
        receipt_id="r1",
        proposal_id="corrupt",
        from_state=LearningState.observation,
        to_state=LearningState.recommendation,
        actor_id="x",
        actor_role="reviewer",
        reason="bypass",
        recorded_at="2026-01-01T00:00:00+00:00",
        payload_hash=compute_payload_hash(delta),
    )
    store.append_learning_receipt(corrupt.to_dict())
    ledger = ll.LearningReceiptLedger(store=store)
    with pytest.raises(LearningLifecycleError):
        ledger.replay("corrupt")


# ---------------------------------------------------------------- R10 export determinism
def test_export_ledger_deterministic_order(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    out1 = ll.export_ledger(store=store)
    out2 = ll.export_ledger(store=store)
    # generated_at differs; receipts order + content must match.
    assert out1["receipts"] == out2["receipts"]
    assert out1["schema_version"] == "1"


def test_export_ledger_sorted_by_recorded_at(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    out = ll.export_ledger(store=store)
    times = [r["recorded_at"] for r in out["receipts"]]
    assert times == sorted(times)


def test_export_ledger_since_filter(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    # Pick a `since` value strictly after the first receipt; expect <= len.
    all_rows = ll.export_ledger(store=store)["receipts"]
    cutoff = all_rows[-1]["recorded_at"]
    filtered = ll.export_ledger(since=cutoff, store=store)["receipts"]
    assert len(filtered) <= len(all_rows)
    assert all(r["recorded_at"] >= cutoff for r in filtered)


# ---------------------------------------------------------------- R11 exception hierarchy
def test_exception_hierarchy_all_subclass_base():
    for exc in (
        IllegalTransitionError,
        AuthorityConflictError,
        PayloadMutationError,
        ProposalNotFoundError,
    ):
        assert issubclass(exc, LearningLifecycleError)


# ---------------------------------------------------------------- terminal-state immutability
def test_terminal_applied_blocks_further_transitions(store, submitted):
    p = submitted
    p, _ = ll.promote_to_recommendation(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.approve_proposal(p, approver_id="carol", reason="ok", store=store)
    p, _ = ll.apply_approved(p, applier_id="dave", reason="rollout", store=store)
    for fn in (
        lambda: ll.promote_to_recommendation(p, actor_id="x", reason="r", store=store),
        lambda: ll.withdraw(p, actor_id="x", reason="r", store=store),
        lambda: ll.reject(p, actor_id="x", reason="r", store=store),
    ):
        with pytest.raises(IllegalTransitionError):
            fn()


def test_terminal_withdrawn_blocks_further_transitions(store, submitted):
    p, _ = ll.withdraw(submitted, actor_id="alice", reason="oops", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.apply_approved(p, applier_id="x", reason="r", store=store)


def test_terminal_rejected_blocks_further_transitions(store, submitted):
    p, _ = ll.promote_to_recommendation(submitted, actor_id="bob", reason="ok", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id="bob", reason="ok", store=store)
    p, _ = ll.reject(p, actor_id="carol", reason="bad", store=store)
    with pytest.raises(IllegalTransitionError):
        ll.apply_approved(p, applier_id="x", reason="r", store=store)


# ---------------------------------------------------------------- misc — receipt round-trip
def test_receipt_to_from_dict_round_trip(submitted):
    r = submitted.history[0]
    d = r.to_dict()
    r2 = LearningReceipt.from_dict(d)
    assert r2 == r


def test_receipt_from_dict_with_from_state_none():
    payload = {
        "receipt_id": "x",
        "proposal_id": "p",
        "from_state": None,
        "to_state": "observation",
        "actor_id": "a",
        "actor_role": "observer",
        "reason": "r",
        "recorded_at": "2026-01-01T00:00:00+00:00",
        "payload_hash": "deadbeef",
    }
    r = LearningReceipt.from_dict(payload)
    assert r.from_state is None


# ---------------------------------------------------------------- default-store fall-through
def test_default_store_used_when_not_injected(tmp_path, monkeypatch, delta):
    from src.protocols.runtime.governance.resilience import learning_lifecycle as mod

    captured = {}

    class _Spy:
        def append_learning_receipt(self, payload):
            captured["payload"] = payload

        def iter_learning_receipts(self):  # pragma: no cover  (not exercised here)
            return iter(())

    monkeypatch.setattr(mod, "get_default_store", lambda: _Spy())
    ll.submit_observation(
        proposal_id="d1",
        observation_author="alice",
        pattern_source="p",
        proposed_policy_delta=delta,
        reason="seed",
    )
    assert captured["payload"]["proposal_id"] == "d1"


def test_default_store_used_for_ledger(monkeypatch):
    from src.protocols.runtime.governance.resilience import learning_lifecycle as mod

    class _Spy:
        def iter_learning_receipts(self):
            return iter(())

    monkeypatch.setattr(mod, "get_default_store", lambda: _Spy())
    ledger = ll.LearningReceiptLedger()
    with pytest.raises(ProposalNotFoundError):
        ledger.replay("missing")


def test_default_store_used_for_export(monkeypatch):
    from src.protocols.runtime.governance.resilience import learning_lifecycle as mod

    class _Spy:
        def iter_learning_receipts(self):
            return iter(())

    monkeypatch.setattr(mod, "get_default_store", lambda: _Spy())
    out = ll.export_ledger()
    assert out["receipts"] == []
