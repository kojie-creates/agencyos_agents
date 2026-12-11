"""Tests for WQ-UNI-3370 runtime correction and supersession receipt."""

from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.correction_receipt import (
    CorrectionKind,
    DecisionKind,
    DecisionPropagationState,
    DecisionStoreProtocol,
    ImmutableReceiptError,
    PropagationState,
    RuntimeCorrectionReceipt,
    SelfSupersessionError,
    ValidationError,
    _coerce_decision_state,
)
from src.protocols.runtime.decision_artifact.receipt_index import ReceiptIndex


def _base_kwargs(**overrides):
    base = {
        "receipt_id": "rcr-1",
        "corrects_claim_id": "claim-1",
        "correction_kind": CorrectionKind.clarify,
        "prior_claim_hash": "hash-prior",
        "new_claim_hash": "hash-new",
        "rationale": "wrong outcome",
        "issued_by": "qa-user",
        "issued_at": "2026-05-17T12:00:00Z",
        "propagation_status": {},
        "corrects_decision_id": "dec-A",
        "decision_kind": DecisionKind.approval,
        "prior_outcome": "approved",
        "new_outcome": "denied",
        "superseded_by_decision_id": None,
        "affected_downstream_decisions": {},
    }
    base.update(overrides)
    return base


class _FakeStore:
    def __init__(self, known_ids):
        self._known = set(known_ids)

    def get(self, decision_id):
        return object() if decision_id in self._known else None


# ---------------------------------------------------------------------------
# REQ-1: schema, round-trip, self-supersession
# ---------------------------------------------------------------------------


def test_round_trip_preserves_runtime_fields():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(
            propagation_status={"site": "pending"},
            affected_downstream_decisions={"dec-B": "pending"},
        )
    )
    d = r.to_dict()
    rebuilt = RuntimeCorrectionReceipt.from_dict(d)
    assert rebuilt.to_dict() == d
    assert rebuilt.decision_kind == DecisionKind.approval
    assert rebuilt.affected_downstream_decisions == {
        "dec-B": DecisionPropagationState.pending
    }


def test_from_dict_accepts_string_decision_kind():
    d = _base_kwargs(decision_kind="denial")
    r = RuntimeCorrectionReceipt.from_dict(d)
    assert r.decision_kind == DecisionKind.denial


def test_invalid_decision_kind_raises():
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt(**_base_kwargs(decision_kind="bogus"))


def test_missing_corrects_decision_id_raises():
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt(**_base_kwargs(corrects_decision_id=""))


def test_missing_prior_outcome_raises():
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt(**_base_kwargs(prior_outcome=None))


def test_self_supersession_raises():
    with pytest.raises(SelfSupersessionError):
        RuntimeCorrectionReceipt(
            **_base_kwargs(superseded_by_decision_id="dec-A")
        )


def test_from_dict_missing_runtime_field_raises():
    d = _base_kwargs()
    d.pop("corrects_decision_id")
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt.from_dict(d)


def test_from_dict_missing_base_field_raises():
    d = _base_kwargs()
    d.pop("receipt_id")
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt.from_dict(d)


def test_from_dict_rejects_non_mapping_propagation():
    d = _base_kwargs()
    d["propagation_status"] = ["nope"]
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt.from_dict(d)


def test_from_dict_rejects_non_mapping_downstream():
    d = _base_kwargs()
    d["affected_downstream_decisions"] = ["nope"]
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt.from_dict(d)


def test_invalid_downstream_state_raises():
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt(
            **_base_kwargs(affected_downstream_decisions={"dec-B": "bogus"})
        )


def test_empty_downstream_id_raises():
    with pytest.raises(ValidationError):
        RuntimeCorrectionReceipt(
            **_base_kwargs(affected_downstream_decisions={"": "pending"})
        )


def test_coerce_decision_state_rejects_unknown_type():
    with pytest.raises(ValidationError):
        _coerce_decision_state(42)


def test_coerce_decision_state_passthrough_enum():
    assert (
        _coerce_decision_state(DecisionPropagationState.unchanged)
        == DecisionPropagationState.unchanged
    )


# ---------------------------------------------------------------------------
# REQ-2: propagation map at decision granularity + store validation
# ---------------------------------------------------------------------------


def test_set_downstream_updates_one_id():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(
            affected_downstream_decisions={
                "dec-B": "pending",
                "dec-C": "unchanged",
            }
        )
    )
    r.set_downstream("dec-B", DecisionPropagationState.re_evaluated)
    assert r.downstream_for("dec-B") == DecisionPropagationState.re_evaluated
    assert r.downstream_for("dec-C") == DecisionPropagationState.unchanged


def test_set_downstream_accepts_string():
    r = RuntimeCorrectionReceipt(**_base_kwargs())
    r.set_downstream("dec-B", "failed")
    assert r.downstream_for("dec-B") == DecisionPropagationState.failed


def test_set_downstream_rejects_empty_id():
    r = RuntimeCorrectionReceipt(**_base_kwargs())
    with pytest.raises(ValidationError):
        r.set_downstream("", DecisionPropagationState.pending)


def test_downstream_for_unknown_returns_none():
    r = RuntimeCorrectionReceipt(**_base_kwargs())
    assert r.downstream_for("missing") is None


def test_validate_downstream_against_store_passes():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(affected_downstream_decisions={"dec-B": "pending"})
    )
    r.validate_downstream_against_store(_FakeStore(["dec-B"]))


def test_validate_downstream_against_store_missing_raises():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(
            affected_downstream_decisions={"dec-B": "pending", "dec-C": "pending"}
        )
    )
    with pytest.raises(ValidationError) as exc:
        r.validate_downstream_against_store(_FakeStore(["dec-B"]))
    assert "dec-C" in str(exc.value)


def test_store_protocol_satisfied_by_minimal_class():
    assert isinstance(_FakeStore([]), DecisionStoreProtocol)


# ---------------------------------------------------------------------------
# REQ-3: withdraw-approval cascade
# ---------------------------------------------------------------------------


def test_withdraw_approval_cascade_marks_pending():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(
            correction_kind=CorrectionKind.withdraw,
            new_claim_hash=None,
            decision_kind=DecisionKind.approval,
            affected_downstream_decisions={
                "dec-B": "unchanged",
                "dec-C": "re_evaluated",
            },
        )
    )
    r.apply_withdraw_cascade()
    assert r.downstream_for("dec-B") == DecisionPropagationState.pending
    assert r.downstream_for("dec-C") == DecisionPropagationState.pending


def test_cascade_no_op_when_not_approval():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(
            correction_kind=CorrectionKind.withdraw,
            new_claim_hash=None,
            decision_kind=DecisionKind.denial,
            affected_downstream_decisions={"dec-B": "unchanged"},
        )
    )
    r.apply_withdraw_cascade()
    assert r.downstream_for("dec-B") == DecisionPropagationState.unchanged


def test_cascade_no_op_when_not_withdraw():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(
            correction_kind=CorrectionKind.clarify,
            decision_kind=DecisionKind.approval,
            affected_downstream_decisions={"dec-B": "unchanged"},
        )
    )
    r.apply_withdraw_cascade()
    assert r.downstream_for("dec-B") == DecisionPropagationState.unchanged


# ---------------------------------------------------------------------------
# REQ-4: ReceiptIndex.lookup_by_decision_id ordered by issued_at
# ---------------------------------------------------------------------------


def test_lookup_by_decision_id_orders_by_issued_at():
    idx = ReceiptIndex()
    r_late = RuntimeCorrectionReceipt(
        **_base_kwargs(receipt_id="rcr-late", issued_at="2026-05-17T15:00:00Z")
    )
    r_early = RuntimeCorrectionReceipt(
        **_base_kwargs(receipt_id="rcr-early", issued_at="2026-05-17T09:00:00Z")
    )
    idx.add_runtime_correction_receipt(r_late)
    idx.add_runtime_correction_receipt(r_early)
    result = idx.lookup_by_decision_id("dec-A")
    assert [r.receipt_id for r in result] == ["rcr-early", "rcr-late"]


def test_lookup_by_decision_id_filters_other_decisions():
    idx = ReceiptIndex()
    r_a = RuntimeCorrectionReceipt(**_base_kwargs(receipt_id="rcr-a"))
    r_b = RuntimeCorrectionReceipt(
        **_base_kwargs(receipt_id="rcr-b", corrects_decision_id="dec-Z")
    )
    idx.add_runtime_correction_receipt(r_a)
    idx.add_runtime_correction_receipt(r_b)
    assert [r.receipt_id for r in idx.lookup_by_decision_id("dec-A")] == ["rcr-a"]


def test_lookup_by_decision_id_empty_input_returns_empty():
    idx = ReceiptIndex()
    idx.add_runtime_correction_receipt(RuntimeCorrectionReceipt(**_base_kwargs()))
    assert idx.lookup_by_decision_id("") == []


def test_lookup_by_decision_id_unknown_returns_empty():
    idx = ReceiptIndex()
    assert idx.lookup_by_decision_id("missing") == []


def test_add_runtime_correction_receipt_rejects_none():
    idx = ReceiptIndex()
    with pytest.raises(ValueError):
        idx.add_runtime_correction_receipt(None)


def test_add_runtime_correction_receipt_rejects_missing_decision_id():
    idx = ReceiptIndex()

    class _Bad:
        corrects_decision_id = None
        corrects_claim_id = "claim-1"

    with pytest.raises(ValueError):
        idx.add_runtime_correction_receipt(_Bad())


def test_add_runtime_correction_receipt_rejects_missing_claim_id():
    idx = ReceiptIndex()

    class _Bad:
        corrects_decision_id = "dec-A"
        corrects_claim_id = None

    with pytest.raises(ValueError):
        idx.add_runtime_correction_receipt(_Bad())


def test_runtime_correction_visible_via_claim_lookup():
    idx = ReceiptIndex()
    r = RuntimeCorrectionReceipt(**_base_kwargs())
    idx.add_runtime_correction_receipt(r)
    by_claim = idx.lookup_by_claim_id("claim-1")
    assert r in by_claim


# ---------------------------------------------------------------------------
# REQ-5: immutability + supersession chain
# ---------------------------------------------------------------------------


def test_delete_runtime_correction_raises_immutable():
    idx = ReceiptIndex()
    r = RuntimeCorrectionReceipt(**_base_kwargs())
    idx.add_runtime_correction_receipt(r)
    with pytest.raises(ImmutableReceiptError):
        idx.delete_runtime_correction_receipt("rcr-1")


def test_supersession_chain_traversable():
    idx = ReceiptIndex()
    r1 = RuntimeCorrectionReceipt(
        **_base_kwargs(
            receipt_id="rcr-1",
            corrects_decision_id="dec-A",
            superseded_by_decision_id="dec-B",
            issued_at="2026-05-17T09:00:00Z",
        )
    )
    r2 = RuntimeCorrectionReceipt(
        **_base_kwargs(
            receipt_id="rcr-2",
            corrects_decision_id="dec-B",
            superseded_by_decision_id="dec-C",
            issued_at="2026-05-17T10:00:00Z",
        )
    )
    r3 = RuntimeCorrectionReceipt(
        **_base_kwargs(
            receipt_id="rcr-3",
            corrects_decision_id="dec-C",
            superseded_by_decision_id=None,
            issued_at="2026-05-17T11:00:00Z",
        )
    )
    idx.add_runtime_correction_receipt(r1)
    idx.add_runtime_correction_receipt(r2)
    idx.add_runtime_correction_receipt(r3)
    chain = idx.supersession_chain("dec-A")
    assert [r.receipt_id for r in chain] == ["rcr-1", "rcr-2", "rcr-3"]


def test_supersession_chain_empty_start():
    idx = ReceiptIndex()
    assert idx.supersession_chain("") == []


def test_supersession_chain_unknown_decision():
    idx = ReceiptIndex()
    assert idx.supersession_chain("missing") == []


def test_supersession_chain_terminates_on_self_loop_guard():
    """If a chain points back to a seen decision, traversal stops cleanly."""
    idx = ReceiptIndex()
    # Two receipts where dec-A's terminal receipt points to dec-B, and dec-B's
    # terminal receipt points back to dec-A. Without the seen-set guard this
    # would loop forever.
    r1 = RuntimeCorrectionReceipt(
        **_base_kwargs(
            receipt_id="rcr-1",
            corrects_decision_id="dec-A",
            superseded_by_decision_id="dec-B",
            issued_at="2026-05-17T09:00:00Z",
        )
    )
    r2 = RuntimeCorrectionReceipt(
        **_base_kwargs(
            receipt_id="rcr-2",
            corrects_decision_id="dec-B",
            superseded_by_decision_id="dec-A",
            issued_at="2026-05-17T10:00:00Z",
        )
    )
    idx.add_runtime_correction_receipt(r1)
    idx.add_runtime_correction_receipt(r2)
    chain = idx.supersession_chain("dec-A")
    assert [r.receipt_id for r in chain] == ["rcr-1", "rcr-2"]


# ---------------------------------------------------------------------------
# Base PropagationState still works on the runtime subclass
# ---------------------------------------------------------------------------


def test_base_propagation_status_still_functional():
    r = RuntimeCorrectionReceipt(
        **_base_kwargs(propagation_status={"site": "pending"})
    )
    r.set_propagation("site", PropagationState.published)
    assert r.propagation_for("site") == PropagationState.published
