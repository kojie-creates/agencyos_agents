"""Tests for WQ-UNI-3292 counterfactual governance review.

Covers REQ 3292-R1..R13 with >=25 cases and 100% line coverage of the
explanation package (dimension.py, explanation_receipt.py, counterfactual.py,
store.py, __init__.py).
"""
from __future__ import annotations

import inspect
import json
from dataclasses import FrozenInstanceError, dataclass
from pathlib import Path

import pytest

import runtime.governance.explanation as explanation_pkg
from src.protocols.runtime.governance.explanation import counterfactual as cf_mod
from src.protocols.runtime.governance.explanation.counterfactual import (
    DimensionEvaluator,
    DimensionEvaluatorSet,
    _evaluator_id,
    export_explanations,
    review,
)
from src.protocols.runtime.governance.explanation.dimension import Dimension, FlipDirection
from src.protocols.runtime.governance.explanation.explanation_receipt import (
    CounterfactualReviewError,
    DimensionCounterfactual,
    EvaluatorCoverageError,
    ExplanationReceipt,
    FabricatedDeltaError,
    SourceDecisionMissingError,
)
from src.protocols.runtime.governance.explanation.store import (
    ExplanationStore,
    get_default_store,
)


# ---------------------------------------------------------------------------
# Test fixtures + helpers
# ---------------------------------------------------------------------------

@dataclass
class FakeDecision:
    decision_id: str = "dec-001"
    outcome: str = "blocked"


def make_evaluator(dim: Dimension, direction: FlipDirection, delta=None, confidence="medium"):
    """Return a named function so __qualname__ is meaningful for hashing."""
    payload = {} if direction in (FlipDirection.no_flip, FlipDirection.unknowable) else (delta or {"add": "x"})

    def _ev(decision):
        return DimensionCounterfactual(
            dimension=dim,
            direction=direction,
            minimal_delta=payload,
            confidence=confidence,
            reason=f"{dim.value}:{direction.value}",
        )
    _ev.__name__ = f"ev_{dim.value}_{direction.value}"
    _ev.__qualname__ = _ev.__name__
    return _ev


def full_evaluator_set(direction: FlipDirection = FlipDirection.no_flip):
    return DimensionEvaluatorSet(
        evaluators={d: make_evaluator(d, direction) for d in Dimension}
    )


# ---------------------------------------------------------------------------
# REQ 3292-R1 — Dimension enum (6 declaration-ordered members)
# ---------------------------------------------------------------------------

def test_r1_dimension_has_exactly_six_members():
    assert len(list(Dimension)) == 6


def test_r1_dimension_declaration_order():
    assert [d.value for d in Dimension] == [
        "evidence",
        "consent",
        "authority",
        "policy",
        "jurisdiction",
        "layer_state",
    ]


# ---------------------------------------------------------------------------
# REQ 3292-R2 — FlipDirection enum (4 members)
# ---------------------------------------------------------------------------

def test_r2_flip_direction_has_exactly_four_members():
    assert {d.value for d in FlipDirection} == {
        "would_have_admitted",
        "would_have_blocked",
        "no_flip",
        "unknowable",
    }


# ---------------------------------------------------------------------------
# REQ 3292-R3 — DimensionCounterfactual frozen + round-trip
# ---------------------------------------------------------------------------

def test_r3_dimension_counterfactual_round_trip():
    cf = DimensionCounterfactual(
        dimension=Dimension.consent,
        direction=FlipDirection.would_have_admitted,
        minimal_delta={"add_consent": True},
        confidence="high",
        reason="missing consent",
    )
    restored = DimensionCounterfactual.from_dict(cf.to_dict())
    assert restored == cf


def test_r3_dimension_counterfactual_is_frozen():
    cf = DimensionCounterfactual(
        dimension=Dimension.evidence,
        direction=FlipDirection.no_flip,
        minimal_delta={},
        confidence="low",
        reason="ok",
    )
    with pytest.raises(FrozenInstanceError):
        cf.reason = "mutated"  # type: ignore[misc]


def test_r3_from_dict_handles_missing_minimal_delta():
    cf = DimensionCounterfactual.from_dict({
        "dimension": "policy",
        "direction": "no_flip",
        "confidence": "low",
        "reason": "n/a",
    })
    assert cf.minimal_delta == {}


# ---------------------------------------------------------------------------
# REQ 3292-R4/R5 — 6 dimensions x 4 flip directions parameterized (24 cases)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dim", list(Dimension))
@pytest.mark.parametrize("direction", list(FlipDirection))
def test_r4_r5_24_evaluator_behaviors(dim, direction):
    ev_set = DimensionEvaluatorSet(
        evaluators={
            d: make_evaluator(d, direction if d == dim else FlipDirection.no_flip)
            for d in Dimension
        }
    )
    receipt = review(FakeDecision(), evaluators=ev_set, now="2026-05-17T00:00:00Z")
    target = next(cf for cf in receipt.counterfactuals if cf.dimension == dim)
    assert target.direction == direction


# ---------------------------------------------------------------------------
# REQ 3292-R5 — evaluator coverage rejection (missing 1, 2, ... dimensions)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n_missing", [1, 2, 3, 6])
def test_r5_evaluator_coverage_rejects_missing(n_missing):
    keep = list(Dimension)[n_missing:]
    bad = {d: make_evaluator(d, FlipDirection.no_flip) for d in keep}
    with pytest.raises(EvaluatorCoverageError) as exc:
        DimensionEvaluatorSet(evaluators=bad)
    assert "missing evaluators" in str(exc.value)


# ---------------------------------------------------------------------------
# REQ 3292-R6 — fabricated-delta rejection
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("direction", [FlipDirection.no_flip, FlipDirection.unknowable])
@pytest.mark.parametrize("delta", [{"x": 1}, {"any": "thing"}])
def test_r6_fabricated_delta_rejected(direction, delta):
    with pytest.raises(FabricatedDeltaError):
        DimensionCounterfactual(
            dimension=Dimension.evidence,
            direction=direction,
            minimal_delta=delta,
            confidence="low",
            reason="bad",
        )


def test_r6_admit_direction_with_delta_is_accepted():
    cf = DimensionCounterfactual(
        dimension=Dimension.evidence,
        direction=FlipDirection.would_have_admitted,
        minimal_delta={"present": True},
        confidence="medium",
        reason="ok",
    )
    assert cf.minimal_delta == {"present": True}


# ---------------------------------------------------------------------------
# REQ 3292-R7 — evaluator exceptions captured as unknowable
# ---------------------------------------------------------------------------

def test_r7_evaluator_exception_captured_as_unknowable():
    def boom(decision):
        raise RuntimeError("kaboom")
    boom.__qualname__ = "boom"

    ev_set = DimensionEvaluatorSet(
        evaluators={
            **{d: make_evaluator(d, FlipDirection.no_flip) for d in Dimension},
            Dimension.policy: boom,
        }
    )
    receipt = review(FakeDecision(), evaluators=ev_set, now="2026-05-17T00:00:00Z")
    policy_cf = next(cf for cf in receipt.counterfactuals if cf.dimension == Dimension.policy)
    assert policy_cf.direction == FlipDirection.unknowable
    assert policy_cf.reason.startswith("evaluator_error:")
    assert "RuntimeError" in policy_cf.reason
    assert policy_cf.minimal_delta == {}


def test_r7_evaluator_returning_wrong_dimension_is_coerced_to_unknowable():
    """Evaluator for dim A returns a counterfactual labelled dim B — coerce."""
    def wrong(decision):
        return DimensionCounterfactual(
            dimension=Dimension.evidence,  # wrong; we register under jurisdiction
            direction=FlipDirection.would_have_admitted,
            minimal_delta={"x": 1},
            confidence="low",
            reason="mislabelled",
        )
    wrong.__qualname__ = "wrong_dim_evaluator"
    ev_set = DimensionEvaluatorSet(
        evaluators={
            **{d: make_evaluator(d, FlipDirection.no_flip) for d in Dimension},
            Dimension.jurisdiction: wrong,
        }
    )
    receipt = review(FakeDecision(), evaluators=ev_set, now="2026-05-17T00:00:00Z")
    juris_cf = next(cf for cf in receipt.counterfactuals if cf.dimension == Dimension.jurisdiction)
    assert juris_cf.direction == FlipDirection.unknowable
    assert "DimensionMismatch" in juris_cf.reason


# ---------------------------------------------------------------------------
# REQ 3292-R8 — ExplanationReceipt exactly-6 + dimension-ordered + hash
# ---------------------------------------------------------------------------

def test_r8_receipt_has_exactly_six_dimension_ordered():
    receipt = review(FakeDecision(), evaluators=full_evaluator_set(), now="2026-05-17T00:00:00Z")
    assert len(receipt.counterfactuals) == 6
    assert [cf.dimension for cf in receipt.counterfactuals] == list(Dimension)


def test_r8_receipt_rejects_wrong_length():
    with pytest.raises(ValueError):
        ExplanationReceipt(
            explanation_id="exp-1",
            source_decision_id="dec-1",
            source_decision_outcome="admitted",
            counterfactuals=tuple(),
            generated_at="2026-05-17T00:00:00Z",
            evaluator_set_hash="x",
        )


def test_r8_receipt_rejects_wrong_order():
    cfs = tuple(
        DimensionCounterfactual(
            dimension=d,
            direction=FlipDirection.no_flip,
            minimal_delta={},
            confidence="low",
            reason="",
        )
        for d in list(reversed(list(Dimension)))
    )
    with pytest.raises(ValueError):
        ExplanationReceipt(
            explanation_id="exp-1",
            source_decision_id="dec-1",
            source_decision_outcome="admitted",
            counterfactuals=cfs,
            generated_at="2026-05-17T00:00:00Z",
            evaluator_set_hash="x",
        )


def test_r8_receipt_round_trip():
    receipt = review(FakeDecision(), evaluators=full_evaluator_set(), now="2026-05-17T00:00:00Z")
    restored = ExplanationReceipt.from_dict(receipt.to_dict())
    assert restored == receipt


def test_r8_evaluator_set_hash_determinism_same_set():
    ev_set_a = full_evaluator_set()
    ev_set_b = DimensionEvaluatorSet(evaluators=dict(ev_set_a.evaluators))
    assert ev_set_a.hash() == ev_set_b.hash()


def test_r8_evaluator_set_hash_differs_for_different_set():
    ev_set_a = full_evaluator_set(FlipDirection.no_flip)

    def other(decision):
        return DimensionCounterfactual(
            dimension=Dimension.evidence,
            direction=FlipDirection.no_flip,
            minimal_delta={},
            confidence="low",
            reason="",
        )
    other.__qualname__ = "totally_different_evaluator_name"
    new_evs = dict(ev_set_a.evaluators)
    new_evs[Dimension.evidence] = other
    ev_set_b = DimensionEvaluatorSet(evaluators=new_evs)
    assert ev_set_a.hash() != ev_set_b.hash()


def test_r8_evaluator_id_explicit_attribute():
    def ev(decision):  # pragma: no cover - body not invoked
        return DimensionCounterfactual(
            dimension=Dimension.evidence, direction=FlipDirection.no_flip,
            minimal_delta={}, confidence="low", reason="",
        )
    ev.id = "explicit-id"  # type: ignore[attr-defined]
    assert _evaluator_id(ev) == "explicit-id"


def test_r8_evaluator_id_falls_back_to_name():
    class _Callable:
        __name__ = "name_only_evaluator"

        def __call__(self, decision):  # pragma: no cover - body not invoked
            return DimensionCounterfactual(
                dimension=Dimension.evidence, direction=FlipDirection.no_flip,
                minimal_delta={}, confidence="low", reason="",
            )
    ev = _Callable()
    # Instance lacks __qualname__ but the class assigns __name__ via lookup.
    assert not hasattr(ev, "__qualname__")
    assert _evaluator_id(ev) == "name_only_evaluator"


# ---------------------------------------------------------------------------
# REQ 3292-R9 — no-action API surface
# ---------------------------------------------------------------------------

def test_r9_no_mutate_or_retry_or_lifecycle_surface():
    exported = set(cf_mod.__all__)
    forbidden_substrings = ("retry", "mutate", "lifecycle", "decide", "enforce")
    for name in exported:
        lower = name.lower()
        for sub in forbidden_substrings:
            assert sub not in lower, f"forbidden export name: {name}"


def test_r9_no_learning_lifecycle_import():
    src = Path(cf_mod.__file__).read_text(encoding="utf-8")
    assert "learning_lifecycle" not in src


# ---------------------------------------------------------------------------
# REQ 3292-R10 — source-decision linkage required
# ---------------------------------------------------------------------------

def test_r10_review_rejects_empty_decision_id():
    with pytest.raises(SourceDecisionMissingError):
        review(FakeDecision(decision_id=""), evaluators=full_evaluator_set(), now="t")


def test_r10_review_rejects_none_decision_id():
    with pytest.raises(SourceDecisionMissingError):
        review(FakeDecision(decision_id=None), evaluators=full_evaluator_set(), now="t")  # type: ignore[arg-type]


def test_r10_review_rejects_bad_outcome():
    with pytest.raises(SourceDecisionMissingError):
        review(FakeDecision(outcome="weird"), evaluators=full_evaluator_set(), now="t")


def test_r10_receipt_carries_source_decision_id():
    receipt = review(FakeDecision(decision_id="dec-77"), evaluators=full_evaluator_set(), now="t")
    assert receipt.source_decision_id == "dec-77"


# ---------------------------------------------------------------------------
# REQ 3292-R11 — audit export determinism
# ---------------------------------------------------------------------------

def test_r11_export_explanations_deterministic_and_sorted():
    r_late = review(FakeDecision(decision_id="d2"), evaluators=full_evaluator_set(), now="2026-05-17T02:00:00Z")
    r_early = review(FakeDecision(decision_id="d1"), evaluators=full_evaluator_set(), now="2026-05-17T01:00:00Z")
    bundle1 = export_explanations([r_late, r_early], generated_at="2026-05-17T03:00:00Z")
    bundle2 = export_explanations([r_early, r_late], generated_at="2026-05-17T03:00:00Z")
    assert json.dumps(bundle1, sort_keys=True) == json.dumps(bundle2, sort_keys=True)
    assert [e["generated_at"] for e in bundle1["explanations"]] == [
        "2026-05-17T01:00:00Z",
        "2026-05-17T02:00:00Z",
    ]
    assert bundle1["schema_version"] == "1"


def test_r11_export_explanations_since_filter():
    r1 = review(FakeDecision(decision_id="d1"), evaluators=full_evaluator_set(), now="2026-05-17T01:00:00Z")
    r2 = review(FakeDecision(decision_id="d2"), evaluators=full_evaluator_set(), now="2026-05-17T02:00:00Z")
    bundle = export_explanations([r1, r2], generated_at="2026-05-17T03:00:00Z", since="2026-05-17T01:00:00Z")
    assert len(bundle["explanations"]) == 1
    assert bundle["explanations"][0]["generated_at"] == "2026-05-17T02:00:00Z"


# ---------------------------------------------------------------------------
# REQ 3292-R12 — exception hierarchy
# ---------------------------------------------------------------------------

def test_r12_exception_hierarchy():
    assert issubclass(EvaluatorCoverageError, CounterfactualReviewError)
    assert issubclass(FabricatedDeltaError, CounterfactualReviewError)
    assert issubclass(SourceDecisionMissingError, CounterfactualReviewError)


# ---------------------------------------------------------------------------
# Store coverage (shared cluster 5c JSONL substrate)
# ---------------------------------------------------------------------------

def test_store_append_and_iter_explanations(tmp_path):
    store = ExplanationStore(base_path=tmp_path)
    store.append_explanation({"a": 1})
    store.append_explanation({"a": 2})
    rows = list(store.iter_explanations())
    assert rows == [{"a": 1}, {"a": 2}]


def test_store_append_and_iter_hygiene_and_send_gate(tmp_path):
    store = ExplanationStore(base_path=tmp_path)
    store.append_hygiene_application({"h": 1})
    store.append_send_gate_decision({"g": 1})
    assert list(store.iter_hygiene_applications()) == [{"h": 1}]
    assert list(store.iter_send_gate_decisions()) == [{"g": 1}]


def test_store_iter_missing_file_returns_empty(tmp_path):
    store = ExplanationStore(base_path=tmp_path / "nonexistent")
    assert list(store.iter_explanations()) == []
    assert list(store.iter_hygiene_applications()) == []
    assert list(store.iter_send_gate_decisions()) == []


def test_store_iter_skips_blank_lines(tmp_path):
    store = ExplanationStore(base_path=tmp_path)
    store.append_explanation({"a": 1})
    # Inject blank line
    with store.explanation_path.open("a", encoding="utf-8") as f:
        f.write("\n   \n")
    store.append_explanation({"a": 2})
    rows = list(store.iter_explanations())
    assert rows == [{"a": 1}, {"a": 2}]


def test_store_paths(tmp_path):
    store = ExplanationStore(base_path=tmp_path)
    assert store.explanation_path == tmp_path / "explanations.jsonl"
    assert store.hygiene_path == tmp_path / "hygiene_applications.jsonl"
    assert store.send_gate_path == tmp_path / "send_gate.jsonl"


def test_store_default_base_path():
    store = ExplanationStore()
    assert store.base_path == Path("runtime_state/governance_explanation")


def test_get_default_store():
    store = get_default_store()
    assert isinstance(store, ExplanationStore)


# ---------------------------------------------------------------------------
# Package surface smoke
# ---------------------------------------------------------------------------

def test_package_module_present():
    assert explanation_pkg.__doc__ is not None
