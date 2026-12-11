"""
WQ-UNI-3360 — Tests for the decision appeal pipeline.

Covers all nine architect-design requirements (REQ-3360-001 through 009).
"""

from __future__ import annotations

import hashlib
import json

import pytest

from src.protocols.runtime.governance.appeal import (
    APPEAL_ELIGIBLE_OUTCOMES,
    Appeal,
    AppealEvent,
    AppealResolution,
    AppealReview,
    CompensatingDecision,
    DecisionRef,
    IllegalTransition,
    InMemoryAppealStore,
    InvalidAppeal,
    ReviewerNotDistinct,
    UnknownAppeal,
    emit_resolution_receipt,
    make_appeal,
    make_compensating_decision,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _decision(
    *,
    outcome: str = "allow",
    decision_id: str = "decision-001",
    decision_maker_id: str = "dm-1",
    approver_chain: tuple[str, ...] = ("approver-A",),
) -> DecisionRef:
    payload = {"decision_id": decision_id, "outcome": outcome}
    return DecisionRef(
        decision_id=decision_id,
        decision_maker_id=decision_maker_id,
        approver_chain=approver_chain,
        outcome=outcome,
        content_hash=hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    )


def _submit(
    store: InMemoryAppealStore,
    *,
    outcome: str = "allow",
    appellant_id: str = "appellant-1",
    appellant_role: str = "affected_party",
    requested: str = "overturned",
    decision: DecisionRef | None = None,
) -> tuple[Appeal, DecisionRef]:
    decision = decision or _decision(outcome=outcome)
    appeal = make_appeal(
        decision=decision,
        appellant_id=appellant_id,
        appellant_role=appellant_role,
        grounds="harm evidence attached",
        evidence_refs=("evid-1",),
        requested_resolution=requested,
    )
    store.submit(appeal, decision)
    return appeal, decision


# ---------------------------------------------------------------------------
# REQ-3360-001 — six appeal-eligible outcomes
# ---------------------------------------------------------------------------

def test_req001_covers_all_six_outcomes():
    assert set(APPEAL_ELIGIBLE_OUTCOMES) == {
        "allow", "block", "warn", "hold", "degrade", "dispute",
    }
    store = InMemoryAppealStore()
    for outcome in APPEAL_ELIGIBLE_OUTCOMES:
        appeal, decision = _submit(
            store,
            outcome=outcome,
            appellant_id=f"app-{outcome}",
            decision=_decision(outcome=outcome, decision_id=f"d-{outcome}"),
        )
        assert appeal.original_outcome == outcome
        assert appeal.decision_id == f"d-{outcome}"


# ---------------------------------------------------------------------------
# REQ-3360-002 — original decision is byte-identical across full lifecycle
# ---------------------------------------------------------------------------

def test_req002_original_decision_byte_identical_across_lifecycle():
    store = InMemoryAppealStore()
    decision = _decision(outcome="block")
    pre_hash = decision.content_hash

    appeal = make_appeal(
        decision=decision,
        appellant_id="appellant-1",
        appellant_role="requester",
        grounds="scope clarification",
        evidence_refs=("e1",),
        requested_resolution="overturned",
    )
    store.submit(appeal, decision)

    review = AppealReview(
        appeal_id=appeal.appeal_id,
        reviewer_id="reviewer-1",
        reviewer_role="oversight_role",
        started_at="2026-05-17T00:00:00+00:00",
        notes="ok",
    )
    store.start_review(appeal.appeal_id, review, decision)

    compensating = make_compensating_decision(
        appeal=appeal, new_outcome="allow", rationale="evidence reframed"
    )
    receipt = emit_resolution_receipt(
        appeal=appeal,
        resolution="overturned",
        rationale="evidence reframed",
        reviewer_id="reviewer-1",
        compensating=compensating,
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id,
        reviewer_id="reviewer-1",
        resolved_at="2026-05-17T00:01:00+00:00",
        resolution="overturned",
        rationale="evidence reframed",
        compensating_decision_id=compensating.decision_id,
        trust_receipt_id=receipt.receipt_id,
    )
    store.resolve(appeal.appeal_id, resolution, compensating=compensating)

    assert decision.content_hash == pre_hash
    # DecisionRef is frozen — no mutation possible at all
    with pytest.raises(Exception):
        decision.outcome = "allow"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# REQ-3360-003 — reviewer != original decision_maker
# ---------------------------------------------------------------------------

def test_req003_rejects_reviewer_equal_to_decision_maker():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store)
    review = AppealReview(
        appeal_id=appeal.appeal_id,
        reviewer_id="dm-1",  # same as decision.decision_maker_id
        reviewer_role="oversight_role",
        started_at="t",
        notes="",
    )
    with pytest.raises(ReviewerNotDistinct):
        store.start_review(appeal.appeal_id, review, decision)


def test_req003_rejects_reviewer_in_approver_chain():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store)
    review = AppealReview(
        appeal_id=appeal.appeal_id,
        reviewer_id="approver-A",
        reviewer_role="oversight_role",
        started_at="t",
        notes="",
    )
    with pytest.raises(ReviewerNotDistinct):
        store.start_review(appeal.appeal_id, review, decision)


# ---------------------------------------------------------------------------
# REQ-3360-004 — reviewer != appellant
# ---------------------------------------------------------------------------

def test_req004_rejects_reviewer_equal_to_appellant():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, appellant_id="appellant-7")
    review = AppealReview(
        appeal_id=appeal.appeal_id,
        reviewer_id="appellant-7",
        reviewer_role="oversight_role",
        started_at="t",
        notes="",
    )
    with pytest.raises(ReviewerNotDistinct):
        store.start_review(appeal.appeal_id, review, decision)


# ---------------------------------------------------------------------------
# REQ-3360-005 — overturn / partial yield compensating decision
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("resolution_kind", ["overturned", "partial"])
def test_req005_overturn_or_partial_emits_compensating(resolution_kind):
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="block", requested=resolution_kind)
    review = AppealReview(
        appeal_id=appeal.appeal_id,
        reviewer_id="reviewer-9",
        reviewer_role="oversight_role",
        started_at="t",
        notes="",
    )
    store.start_review(appeal.appeal_id, review, decision)
    compensating = make_compensating_decision(
        appeal=appeal,
        new_outcome="allow" if resolution_kind == "overturned" else "degrade",
        rationale="see evidence",
    )
    receipt = emit_resolution_receipt(
        appeal=appeal,
        resolution=resolution_kind,
        rationale="see evidence",
        reviewer_id="reviewer-9",
        compensating=compensating,
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id,
        reviewer_id="reviewer-9",
        resolved_at="t2",
        resolution=resolution_kind,
        rationale="see evidence",
        compensating_decision_id=compensating.decision_id,
        trust_receipt_id=receipt.receipt_id,
    )
    store.resolve(appeal.appeal_id, resolution, compensating=compensating)

    assert compensating.prior_decision_id == decision.decision_id
    assert compensating.produced_by == f"appeal:{appeal.appeal_id}"
    persisted = store.compensating_decision(compensating.decision_id)
    assert persisted == compensating


def test_req005_upheld_must_not_carry_compensating():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="warn", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id,
            reviewer_id="reviewer-2",
            reviewer_role="oversight_role",
            started_at="t",
            notes="",
        ),
        decision,
    )
    bogus = make_compensating_decision(
        appeal=appeal, new_outcome="warn", rationale="x"
    )
    receipt = emit_resolution_receipt(
        appeal=appeal,
        resolution="upheld",
        rationale="x",
        reviewer_id="reviewer-2",
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id,
        reviewer_id="reviewer-2",
        resolved_at="t2",
        resolution="upheld",
        rationale="x",
        compensating_decision_id=None,
        trust_receipt_id=receipt.receipt_id,
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, resolution, compensating=bogus)


# ---------------------------------------------------------------------------
# REQ-3360-006 — every resolution emits its own TrustReceipt
# ---------------------------------------------------------------------------

def test_req006_every_resolution_emits_trust_receipt():
    appeal = make_appeal(
        decision=_decision(outcome="hold"),
        appellant_id="ap-1",
        appellant_role="oversight_role",
        grounds="g",
        evidence_refs=(),
        requested_resolution="withdrawn",
    )
    receipt = emit_resolution_receipt(
        appeal=appeal,
        resolution="upheld",
        rationale="hold remains",
        reviewer_id="reviewer-1",
    )
    assert receipt.receipt_id
    assert receipt.receipt_hash
    assert receipt.decision_outcome == "upheld"

    compensating = make_compensating_decision(
        appeal=appeal, new_outcome="allow", rationale="released"
    )
    receipt2 = emit_resolution_receipt(
        appeal=appeal,
        resolution="overturned",
        rationale="released",
        reviewer_id="reviewer-1",
        compensating=compensating,
    )
    assert receipt2.decision_id == compensating.decision_id
    assert receipt.receipt_id != receipt2.receipt_id


def test_req006_resolve_requires_trust_receipt_id():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="hold", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r", reviewer_role="oversight_role",
            started_at="t", notes="",
        ),
        decision,
    )
    bad = AppealResolution(
        appeal_id=appeal.appeal_id,
        reviewer_id="r",
        resolved_at="t",
        resolution="upheld",
        rationale="",
        compensating_decision_id=None,
        trust_receipt_id="",
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, bad)


# ---------------------------------------------------------------------------
# REQ-3360-007 — terminal states block further transitions
# ---------------------------------------------------------------------------

def test_req007_no_transitions_out_of_terminal_states():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="warn", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r", reviewer_role="oversight_role",
            started_at="t", notes="",
        ),
        decision,
    )
    receipt = emit_resolution_receipt(
        appeal=appeal, resolution="upheld", rationale="ok", reviewer_id="r",
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t2",
        resolution="upheld", rationale="ok",
        compensating_decision_id=None, trust_receipt_id=receipt.receipt_id,
    )
    store.resolve(appeal.appeal_id, resolution)

    # Second resolve must fail
    with pytest.raises(IllegalTransition):
        store.resolve(appeal.appeal_id, resolution)
    # Withdrawal post-resolution must fail
    with pytest.raises(IllegalTransition):
        store.withdraw(appeal.appeal_id, "appellant-1", "too late")


def test_req007_withdrawn_is_terminal():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store)
    store.withdraw(appeal.appeal_id, "appellant-1", "changed mind")
    assert store.state(appeal.appeal_id) == "withdrawn"
    with pytest.raises(IllegalTransition):
        store.start_review(
            appeal.appeal_id,
            AppealReview(
                appeal_id=appeal.appeal_id, reviewer_id="r",
                reviewer_role="oversight_role", started_at="t", notes="",
            ),
            decision,
        )


# ---------------------------------------------------------------------------
# REQ-3360-008 — event log is append-only and folds to current state
# ---------------------------------------------------------------------------

def test_req008_event_log_folds_to_state():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="degrade", requested="overturned")
    assert store.state(appeal.appeal_id) == "submitted"
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r-2",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    assert store.state(appeal.appeal_id) == "under_review"
    compensating = make_compensating_decision(
        appeal=appeal, new_outcome="allow", rationale="restored"
    )
    receipt = emit_resolution_receipt(
        appeal=appeal, resolution="overturned", rationale="restored",
        reviewer_id="r-2", compensating=compensating,
    )
    store.resolve(
        appeal.appeal_id,
        AppealResolution(
            appeal_id=appeal.appeal_id, reviewer_id="r-2", resolved_at="t",
            resolution="overturned", rationale="restored",
            compensating_decision_id=compensating.decision_id,
            trust_receipt_id=receipt.receipt_id,
        ),
        compensating=compensating,
    )
    events = store.events(appeal.appeal_id)
    assert [e.event_type for e in events] == ["submitted", "review_started", "resolved"]
    assert store.state(appeal.appeal_id) == "overturned"

    # No mutation API exists on stored events
    assert not hasattr(store, "update_event")
    assert not hasattr(store, "delete_event")
    # Events list returned to caller is a copy — mutating it must not affect store
    events.append(AppealEvent(appeal.appeal_id, "tamper", "x", "t", "x"))
    assert len(store.events(appeal.appeal_id)) == 3


# ---------------------------------------------------------------------------
# REQ-3360-009 — appeals_for_decision returns linked appeals, decision unchanged
# ---------------------------------------------------------------------------

def test_req009_appeals_for_decision_does_not_mutate_decision():
    store = InMemoryAppealStore()
    decision = _decision(outcome="block")
    pre = decision.content_hash
    a1, _ = _submit(store, outcome="block", appellant_id="ap-A", decision=decision)
    a2, _ = _submit(store, outcome="block", appellant_id="ap-B", decision=decision)
    found = store.appeals_for_decision(decision.decision_id)
    assert {a.appeal_id for a in found} == {a1.appeal_id, a2.appeal_id}
    assert decision.content_hash == pre


# ---------------------------------------------------------------------------
# Submit-time validation
# ---------------------------------------------------------------------------

def test_submit_rejects_non_eligible_outcome():
    store = InMemoryAppealStore()
    decision = _decision(outcome="error")
    appeal = Appeal(
        appeal_id="a-1", decision_id="decision-001", original_outcome="error",
        appellant_id="ap", appellant_role="requester", submitted_at="t",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    with pytest.raises(InvalidAppeal):
        store.submit(appeal, decision)


def test_submit_rejects_outcome_mismatch():
    store = InMemoryAppealStore()
    decision = _decision(outcome="allow")
    appeal = Appeal(
        appeal_id="a-1", decision_id="decision-001", original_outcome="block",
        appellant_id="ap", appellant_role="requester", submitted_at="t",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    with pytest.raises(InvalidAppeal):
        store.submit(appeal, decision)


def test_submit_rejects_appellant_equals_decision_maker():
    store = InMemoryAppealStore()
    decision = _decision()
    appeal = make_appeal(
        decision=decision, appellant_id="dm-1", appellant_role="requester",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    with pytest.raises(InvalidAppeal):
        store.submit(appeal, decision)


def test_submit_rejects_invalid_requested_resolution():
    store = InMemoryAppealStore()
    decision = _decision()
    appeal = Appeal(
        appeal_id="a-1", decision_id=decision.decision_id, original_outcome="allow",
        appellant_id="ap", appellant_role="requester", submitted_at="t",
        grounds="g", evidence_refs=(), requested_resolution="upheld",
    )
    with pytest.raises(InvalidAppeal):
        store.submit(appeal, decision)


def test_submit_rejects_invalid_appellant_role():
    store = InMemoryAppealStore()
    decision = _decision()
    appeal = Appeal(
        appeal_id="a-1", decision_id=decision.decision_id, original_outcome="allow",
        appellant_id="ap", appellant_role="random", submitted_at="t",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    with pytest.raises(InvalidAppeal):
        store.submit(appeal, decision)


def test_submit_rejects_duplicate_appeal_id():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store)
    duplicate = Appeal(**{**appeal.__dict__})
    with pytest.raises(InvalidAppeal):
        store.submit(duplicate, decision)


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

def test_get_unknown_appeal_raises():
    store = InMemoryAppealStore()
    with pytest.raises(UnknownAppeal):
        store.get("missing")


def test_query_filters_by_state_appellant_reviewer():
    store = InMemoryAppealStore()
    a1, d1 = _submit(store, appellant_id="alice", decision=_decision(decision_id="d1"))
    a2, d2 = _submit(store, appellant_id="bob", decision=_decision(decision_id="d2"))
    store.start_review(
        a1.appeal_id,
        AppealReview(
            appeal_id=a1.appeal_id, reviewer_id="rev-X",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        d1,
    )
    by_state = store.query(state="under_review")
    assert [a.appeal_id for a in by_state] == [a1.appeal_id]
    by_appellant = store.query(appellant_id="bob")
    assert [a.appeal_id for a in by_appellant] == [a2.appeal_id]
    by_reviewer = store.query(reviewer_id="rev-X")
    assert [a.appeal_id for a in by_reviewer] == [a1.appeal_id]
    all_apps = store.query()
    assert {a.appeal_id for a in all_apps} == {a1.appeal_id, a2.appeal_id}


def test_query_unknown_appellant_returns_empty():
    store = InMemoryAppealStore()
    _submit(store)
    assert store.query(appellant_id="nobody") == []
    assert store.query(reviewer_id="nobody") == []


def test_compensating_decision_lookup_returns_none_for_missing():
    store = InMemoryAppealStore()
    assert store.compensating_decision("missing") is None


# ---------------------------------------------------------------------------
# State machine — additional negative paths
# ---------------------------------------------------------------------------

def test_resolve_from_submitted_state_raises():
    store = InMemoryAppealStore()
    appeal, _ = _submit(store)
    receipt_like_resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="upheld", rationale="x",
        compensating_decision_id=None, trust_receipt_id="rcpt-1",
    )
    with pytest.raises(IllegalTransition):
        store.resolve(appeal.appeal_id, receipt_like_resolution)


def test_resolve_reviewer_must_match_active_review():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store)
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r-1",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    bad = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="impostor", resolved_at="t",
        resolution="upheld", rationale="x",
        compensating_decision_id=None, trust_receipt_id="rcpt-1",
    )
    with pytest.raises(IllegalTransition):
        store.resolve(appeal.appeal_id, bad)


def test_resolve_resolution_must_be_eligible_for_outcome():
    store = InMemoryAppealStore()
    # allow has no 'withdrawn'; submit as withdrawn-request to trigger ineligibility
    decision = _decision(outcome="allow")
    appeal = make_appeal(
        decision=decision, appellant_id="ap", appellant_role="requester",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    store.submit(appeal, decision)
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    bad = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="withdrawn", rationale="",
        compensating_decision_id=None, trust_receipt_id="rcpt-1",
    )
    with pytest.raises(IllegalTransition):
        store.resolve(appeal.appeal_id, bad)


def test_resolve_overturn_requires_compensating():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="block", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    bad = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="overturned", rationale="",
        compensating_decision_id=None, trust_receipt_id="rcpt-1",
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, bad)


def test_resolve_compensating_prior_id_must_match():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="block", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    wrong = CompensatingDecision(
        decision_id="bad-1", prior_decision_id="wrong-prior",
        outcome="allow", rationale="x", produced_by=f"appeal:{appeal.appeal_id}",
        created_at="t", content_hash="h",
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="overturned", rationale="x",
        compensating_decision_id="bad-1", trust_receipt_id="rcpt-1",
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, resolution, compensating=wrong)


def test_resolve_compensating_produced_by_must_match():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="block", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    wrong = CompensatingDecision(
        decision_id="bad-1", prior_decision_id=appeal.decision_id,
        outcome="allow", rationale="x", produced_by="appeal:other",
        created_at="t", content_hash="h",
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="overturned", rationale="x",
        compensating_decision_id="bad-1", trust_receipt_id="rcpt-1",
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, resolution, compensating=wrong)


def test_resolve_resolution_compensating_id_must_match():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="block", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    compensating = make_compensating_decision(
        appeal=appeal, new_outcome="allow", rationale="x"
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="overturned", rationale="x",
        compensating_decision_id="some-other-id", trust_receipt_id="rcpt-1",
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, resolution, compensating=compensating)


def test_upheld_with_compensating_id_set_raises():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="warn", requested="overturned")
    store.start_review(
        appeal.appeal_id,
        AppealReview(
            appeal_id=appeal.appeal_id, reviewer_id="r",
            reviewer_role="oversight_role", started_at="t", notes="",
        ),
        decision,
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="r", resolved_at="t",
        resolution="upheld", rationale="x",
        compensating_decision_id="leaked-id", trust_receipt_id="rcpt-1",
    )
    with pytest.raises(InvalidAppeal):
        store.resolve(appeal.appeal_id, resolution)


# ---------------------------------------------------------------------------
# Withdraw paths
# ---------------------------------------------------------------------------

def test_withdraw_by_appellant_is_terminal():
    store = InMemoryAppealStore()
    appeal, _ = _submit(store, appellant_id="ap-w")
    store.withdraw(appeal.appeal_id, "ap-w", "reason")
    assert store.state(appeal.appeal_id) == "withdrawn"


def test_withdraw_by_oversight_role_allowed():
    store = InMemoryAppealStore()
    appeal, _ = _submit(store, appellant_id="ap-w")
    store.withdraw(appeal.appeal_id, "oversight:auditor-1", "reason")
    assert store.state(appeal.appeal_id) == "withdrawn"


def test_withdraw_by_random_actor_raises():
    store = InMemoryAppealStore()
    appeal, _ = _submit(store, appellant_id="ap-w")
    with pytest.raises(IllegalTransition):
        store.withdraw(appeal.appeal_id, "rando", "no")


def test_start_review_from_terminal_raises():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store)
    store.withdraw(appeal.appeal_id, "appellant-1", "n")
    with pytest.raises(IllegalTransition):
        store.start_review(
            appeal.appeal_id,
            AppealReview(
                appeal_id=appeal.appeal_id, reviewer_id="r",
                reviewer_role="oversight_role", started_at="t", notes="",
            ),
            decision,
        )


def test_start_review_decision_must_match_submission():
    store = InMemoryAppealStore()
    appeal, _ = _submit(store)
    wrong_decision = _decision(decision_id="other-decision")
    with pytest.raises(InvalidAppeal):
        store.start_review(
            appeal.appeal_id,
            AppealReview(
                appeal_id=appeal.appeal_id, reviewer_id="r",
                reviewer_role="oversight_role", started_at="t", notes="",
            ),
            wrong_decision,
        )


# ---------------------------------------------------------------------------
# Receipt emission edge cases
# ---------------------------------------------------------------------------

def test_emit_resolution_receipt_rejects_unknown_resolution():
    appeal = make_appeal(
        decision=_decision(),
        appellant_id="ap", appellant_role="requester",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    with pytest.raises(InvalidAppeal):
        emit_resolution_receipt(
            appeal=appeal, resolution="invented",
            rationale="x", reviewer_id="r",
        )


def test_emit_resolution_receipt_maps_compensating_outcome_to_boundary_state():
    appeal = make_appeal(
        decision=_decision(outcome="block"),
        appellant_id="ap", appellant_role="requester",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    for outcome in ("allow", "block", "hold", "degrade"):
        compensating = make_compensating_decision(
            appeal=appeal, new_outcome=outcome, rationale="r"
        )
        receipt = emit_resolution_receipt(
            appeal=appeal, resolution="overturned",
            rationale="r", reviewer_id="reviewer-Q", compensating=compensating,
        )
        assert receipt.decision_id == compensating.decision_id


# ---------------------------------------------------------------------------
# Inspection helpers
# ---------------------------------------------------------------------------

def test_review_and_resolution_lookups_round_trip():
    store = InMemoryAppealStore()
    appeal, decision = _submit(store, outcome="hold", requested="overturned")
    assert store.review(appeal.appeal_id) is None
    assert store.resolution(appeal.appeal_id) is None
    review = AppealReview(
        appeal_id=appeal.appeal_id, reviewer_id="rv",
        reviewer_role="oversight_role", started_at="t", notes="n",
    )
    store.start_review(appeal.appeal_id, review, decision)
    assert store.review(appeal.appeal_id) == review
    compensating = make_compensating_decision(
        appeal=appeal, new_outcome="allow", rationale="release"
    )
    receipt = emit_resolution_receipt(
        appeal=appeal, resolution="overturned",
        rationale="release", reviewer_id="rv", compensating=compensating,
    )
    resolution = AppealResolution(
        appeal_id=appeal.appeal_id, reviewer_id="rv", resolved_at="t",
        resolution="overturned", rationale="release",
        compensating_decision_id=compensating.decision_id,
        trust_receipt_id=receipt.receipt_id,
    )
    store.resolve(appeal.appeal_id, resolution, compensating=compensating)
    assert store.resolution(appeal.appeal_id) == resolution
    assert store.get(appeal.appeal_id) == appeal


def test_events_unknown_appeal_raises():
    store = InMemoryAppealStore()
    with pytest.raises(UnknownAppeal):
        store.events("missing")


def test_state_unknown_appeal_raises():
    store = InMemoryAppealStore()
    with pytest.raises(UnknownAppeal):
        store.state("missing")


def test_compensating_decision_to_dict_round_trip():
    appeal = make_appeal(
        decision=_decision(),
        appellant_id="ap", appellant_role="requester",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    comp = make_compensating_decision(appeal=appeal, new_outcome="allow", rationale="x")
    d = comp.to_dict()
    assert d["decision_id"] == comp.decision_id
    assert d["prior_decision_id"] == comp.prior_decision_id
    assert d["produced_by"] == comp.produced_by


def test_submit_rejects_decision_id_mismatch_when_outcome_matches():
    store = InMemoryAppealStore()
    decision = _decision(outcome="allow", decision_id="decision-X")
    appeal = Appeal(
        appeal_id="a-mix", decision_id="decision-Y", original_outcome="allow",
        appellant_id="ap", appellant_role="requester", submitted_at="t",
        grounds="g", evidence_refs=(), requested_resolution="overturned",
    )
    with pytest.raises(InvalidAppeal):
        store.submit(appeal, decision)


def test_derive_state_raises_when_resolved_event_lacks_resolution():
    """REQ-3360-008 defensive guard: a 'resolved' event without a stored
    resolution record indicates store corruption and is surfaced loudly."""
    store = InMemoryAppealStore()
    appeal, _ = _submit(store)
    # Hand-craft a corrupted state: append a 'resolved' event but leave
    # _resolutions empty for this appeal.
    store._events[appeal.appeal_id].append(
        AppealEvent(appeal.appeal_id, "resolved", "x", "t", "")
    )
    with pytest.raises(IllegalTransition):
        store.state(appeal.appeal_id)


def test_enforce_group_distinctness_flag_constructs():
    store = InMemoryAppealStore(enforce_group_distinctness=True)
    appeal, decision = _submit(store)
    # Identity-equality still blocked via REQ-3360-003 path
    bad = AppealReview(
        appeal_id=appeal.appeal_id, reviewer_id="dm-1",
        reviewer_role="oversight_role", started_at="t", notes="",
    )
    with pytest.raises(ReviewerNotDistinct):
        store.start_review(appeal.appeal_id, bad, decision)
