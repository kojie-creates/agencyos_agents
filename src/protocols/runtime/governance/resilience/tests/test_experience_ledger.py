"""Tests for WQ-LEARN-03 Experience Ledger (REQ-LEARN-03-001..013).

Fixtures are built through the REAL learning lifecycle transitions into a real
``ResilienceStore(base_path=tmp_path)``, then the ledger is asserted to project
them correctly. No mocks of the receipt stream — the substrate is exercised end
to end, as the design requires.
"""
from __future__ import annotations

import inspect

import pytest

from src.protocols.runtime.governance.resilience import learning_lifecycle as ll
from src.protocols.runtime.governance.resilience import experience_ledger as el
from src.protocols.runtime.governance.resilience.experience_ledger import (
    ExperienceLedger,
    Lesson,
)
from src.protocols.runtime.governance.resilience.learning_receipt import LearningState
from src.protocols.runtime.governance.resilience.store import ResilienceStore


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def store(tmp_path):
    return ResilienceStore(base_path=tmp_path)


def _build_applied(store, proposal_id, *, author="alice", approver="bob",
                   applier="carol"):
    """Drive a proposal through the full real lifecycle to `applied`."""
    p, _ = ll.submit_observation(
        proposal_id=proposal_id,
        observation_author=author,
        pattern_source=f"generalization_engine:{proposal_id}",
        proposed_policy_delta={"rule": proposal_id},
        reason="seed",
        store=store,
    )
    p, _ = ll.promote_to_recommendation(p, actor_id=author, reason="r", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id=author, reason="p", store=store)
    p, approved_receipt = ll.approve_proposal(
        p, approver_id=approver, reason="ok", store=store
    )
    p, applied_receipt = ll.apply_approved(
        p, applier_id=applier, reason="apply", store=store
    )
    return p, approved_receipt, applied_receipt


def _build_approved(store, proposal_id, *, author="alice", approver="bob"):
    """Drive a proposal only to `approved` (not yet applied)."""
    p, _ = ll.submit_observation(
        proposal_id=proposal_id,
        observation_author=author,
        pattern_source=f"generalization_engine:{proposal_id}",
        proposed_policy_delta={"rule": proposal_id},
        reason="seed",
        store=store,
    )
    p, _ = ll.promote_to_recommendation(p, actor_id=author, reason="r", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id=author, reason="p", store=store)
    p, approved_receipt = ll.approve_proposal(
        p, approver_id=approver, reason="ok", store=store
    )
    return p, approved_receipt


def _build_to_proposal(store, proposal_id, *, author="alice"):
    p, _ = ll.submit_observation(
        proposal_id=proposal_id,
        observation_author=author,
        pattern_source="x",
        proposed_policy_delta={"rule": proposal_id},
        reason="seed",
        store=store,
    )
    p, _ = ll.promote_to_recommendation(p, actor_id=author, reason="r", store=store)
    p, _ = ll.promote_to_proposal(p, actor_id=author, reason="p", store=store)
    return p


def _receipt_count(store):
    return len(list(store.iter_learning_receipts()))


# ---------------------------------------------------------------- REQ-001/002
def test_lesson_is_frozen_dataclass_with_exact_fields():
    import dataclasses

    assert dataclasses.is_dataclass(Lesson)
    params = dataclasses.fields(Lesson)
    names = [f.name for f in params]
    assert names == [
        "proposal_id",
        "state",
        "lesson_author",
        "proposed_at",
        "approved_by",
        "approved_at",
        "applied_at",
        "applied_by",
        "payload_hash",
        "pattern_source",
        "dimension_key",
        "history_receipt_ids",
    ]
    lesson = Lesson(
        proposal_id="x", state=LearningState.applied, lesson_author="a",
        proposed_at="t", approved_by="b", approved_at="t", applied_at="t",
        applied_by="c", payload_hash="h", pattern_source="ps",
        dimension_key=None, history_receipt_ids=(),
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        lesson.proposal_id = "y"  # type: ignore[misc]


# ---------------------------------------------------------------- REQ-003/010 WITNESS
def test_module_imports_no_transition_function():
    """REQ-003/010 — the module namespace binds no transition function, and the
    executable source (docstrings stripped) references none either."""
    forbidden = (
        "submit_observation",
        "promote_to_recommendation",
        "promote_to_proposal",
        "approve_proposal",
        "apply_approved",
        "withdraw",
        "reject",
        "_advance",
    )
    # 1. No transition function is bound in the module namespace.
    for name in forbidden:
        assert not hasattr(el, name), f"reader-only violation: binds {name}"
    # 2. The executable source (with all docstrings removed) references none.
    #    Docstrings legitimately *name* the forbidden functions in prose; code
    #    must not. Strip every string-expression docstring node, then re-check.
    import ast

    tree = ast.parse(inspect.getsource(el))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                body[0].value.value = ""
    code_only = ast.unparse(tree)
    for name in forbidden:
        assert name not in code_only, f"reader-only violation: references {name}"


def test_reads_append_zero_receipts(store):
    """REQ-010 — every read call leaves the store receipt count unchanged."""
    _build_applied(store, "learn02-latency-wrong")
    _build_approved(store, "learn02-staleness-right")
    before = _receipt_count(store)

    ledger = ExperienceLedger(store=store)
    ledger.lessons()
    ledger.pending_lessons()
    ledger.lessons_for("latency")
    ledger.lesson("learn02-latency-wrong")
    ledger.lesson("nope")
    ledger.lessons(since="2000-01-01")

    assert _receipt_count(store) == before


# ---------------------------------------------------------------- REQ-011 INCLUSION
def test_inclusion_applied_only_in_lessons(store):
    _build_applied(store, "learn02-a-wrong")
    ledger = ExperienceLedger(store=store)
    assert [x.proposal_id for x in ledger.lessons()] == ["learn02-a-wrong"]
    assert ledger.pending_lessons() == []


def test_inclusion_approved_only_in_pending(store):
    _build_approved(store, "learn02-b-right")
    ledger = ExperienceLedger(store=store)
    assert ledger.lessons() == []
    assert [x.proposal_id for x in ledger.pending_lessons()] == ["learn02-b-right"]


def test_inclusion_approved_then_applied_moves_lists(store):
    p, _ = _build_approved(store, "learn02-c-wrong")
    ledger = ExperienceLedger(store=store)
    assert [x.proposal_id for x in ledger.pending_lessons()] == ["learn02-c-wrong"]
    assert ledger.lessons() == []
    # apply it -> moves to lessons(), out of pending_lessons()
    ll.apply_approved(p, applier_id="carol", reason="apply", store=store)
    ledger2 = ExperienceLedger(store=store)
    assert [x.proposal_id for x in ledger2.lessons()] == ["learn02-c-wrong"]
    assert ledger2.pending_lessons() == []


def test_inclusion_withdrawn_and_rejected_in_neither(store):
    # withdrawn from observation
    pw, _ = ll.submit_observation(
        proposal_id="learn02-w-wrong", observation_author="alice",
        pattern_source="x", proposed_policy_delta={"r": 1}, reason="s", store=store,
    )
    ll.withdraw(pw, actor_id="alice", reason="drop", store=store)
    # rejected from proposal
    pr = _build_to_proposal(store, "learn02-r-right")
    ll.reject(pr, actor_id="bob", reason="no", store=store)

    ledger = ExperienceLedger(store=store)
    assert ledger.lessons() == []
    assert ledger.pending_lessons() == []


def test_intermediate_states_excluded(store):
    _build_to_proposal(store, "learn02-mid-wrong")
    ledger = ExperienceLedger(store=store)
    assert ledger.lessons() == []
    assert ledger.pending_lessons() == []


# ---------------------------------------------------------------- REQ-012 ORDERING/PURITY
def test_lessons_ascending_applied_at_and_pure(store):
    # build with deterministic but distinct applied_at by ordering creation
    _build_applied(store, "learn02-first-wrong")
    _build_applied(store, "learn02-second-wrong")
    ledger = ExperienceLedger(store=store)
    first = ledger.lessons()
    applied_ats = [x.applied_at for x in first]
    assert applied_ats == sorted(applied_ats)
    # purity: identical results across repeated calls
    second = ledger.lessons()
    assert first == second


def test_pending_lessons_pure(store):
    _build_approved(store, "learn02-p1-wrong")
    _build_approved(store, "learn02-p2-right")
    ledger = ExperienceLedger(store=store)
    assert ledger.pending_lessons() == ledger.pending_lessons()


# ---------------------------------------------------------------- REQ-013 ATTRIBUTION
def test_attribution_approved_by_and_applied_at(store):
    p, approved_receipt, applied_receipt = _build_applied(
        store, "learn02-attr-wrong", author="alice", approver="bob", applier="carol"
    )
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.lessons()
    assert lesson.approved_by == "bob"
    assert lesson.applied_at == applied_receipt.recorded_at
    assert lesson.applied_by == "carol"
    assert lesson.approved_at == approved_receipt.recorded_at
    assert lesson.lesson_author == "alice"
    assert lesson.state is LearningState.applied


def test_pending_lesson_has_none_applied_fields(store):
    _build_approved(store, "learn02-pend-wrong", approver="bob")
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.pending_lessons()
    assert lesson.applied_at is None
    assert lesson.applied_by is None
    assert lesson.approved_by == "bob"
    assert lesson.state is LearningState.approved


# ---------------------------------------------------------------- REQ-007 dimension_key parse
def test_dimension_key_parsed_from_learn02_id(store):
    _build_applied(store, "learn02-request_latency-wrong")
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.lessons()
    assert lesson.dimension_key == "request_latency"


def test_dimension_key_none_for_non_learn02_id(store):
    _build_applied(store, "manual-proposal-1")
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.lessons()
    assert lesson.dimension_key is None


def test_dimension_key_none_when_no_verdict_segment(store):
    # "learn02-onlykey" -> prefix stripped leaves "onlykey", no hyphen -> None
    _build_applied(store, "learn02-onlykey")
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.lessons()
    assert lesson.dimension_key is None


def test_dimension_key_with_hyphenated_key(store):
    # dimension_key may itself contain hyphens; verdict is the final segment
    _build_applied(store, "learn02-multi-part-key-wrong")
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.lessons()
    assert lesson.dimension_key == "multi-part-key"


# ---------------------------------------------------------------- REQ-008 lessons_for
def test_lessons_for_exact_match_only(store):
    _build_applied(store, "learn02-latency-wrong")
    _build_applied(store, "learn02-staleness-right")
    ledger = ExperienceLedger(store=store)
    out = ledger.lessons_for("latency")
    assert [x.proposal_id for x in out] == ["learn02-latency-wrong"]


def test_lessons_for_excludes_none_dimension_key(store):
    _build_applied(store, "manual-x")
    ledger = ExperienceLedger(store=store)
    assert ledger.lessons_for("manual") == []


def test_lessons_for_only_applied_subset(store):
    # approved (pending) latency must NOT appear in lessons_for
    _build_approved(store, "learn02-latency-wrong")
    ledger = ExperienceLedger(store=store)
    assert ledger.lessons_for("latency") == []


# ---------------------------------------------------------------- REQ-005 since filter
def test_since_filter_excludes_earlier(store):
    _build_applied(store, "learn02-x-wrong")
    ledger = ExperienceLedger(store=store)
    [lesson] = ledger.lessons()
    # since in the future -> excluded
    assert ledger.lessons(since="9999-01-01") == []
    # since at/before applied_at -> included
    assert ledger.lessons(since=lesson.applied_at) == [lesson]


def test_lessons_empty_when_nothing_applied(store):
    ledger = ExperienceLedger(store=store)
    assert ledger.lessons() == []
    assert ledger.pending_lessons() == []


# ---------------------------------------------------------------- REQ-009 lesson()
def test_lesson_returns_applied_projection(store):
    _build_applied(store, "learn02-single-wrong")
    ledger = ExperienceLedger(store=store)
    lesson = ledger.lesson("learn02-single-wrong")
    assert lesson is not None
    assert lesson.proposal_id == "learn02-single-wrong"
    assert lesson.state is LearningState.applied


def test_lesson_returns_approved_projection(store):
    _build_approved(store, "learn02-appr-wrong")
    ledger = ExperienceLedger(store=store)
    lesson = ledger.lesson("learn02-appr-wrong")
    assert lesson is not None
    assert lesson.state is LearningState.approved


def test_lesson_none_on_missing(store):
    ledger = ExperienceLedger(store=store)
    assert ledger.lesson("does-not-exist") is None


def test_lesson_none_for_non_applied_non_approved_state(store):
    _build_to_proposal(store, "learn02-mid2-wrong")
    ledger = ExperienceLedger(store=store)
    assert ledger.lesson("learn02-mid2-wrong") is None
