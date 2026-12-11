"""Tests for WQ-UNI-3355 correction receipt schema, propagation, and index."""

from __future__ import annotations

import threading

import pytest

from src.protocols.runtime.decision_artifact.correction_receipt import (
    CorrectionKind,
    CorrectionReceipt,
    PropagationState,
    ValidationError,
    _coerce_state,
)
from src.protocols.runtime.decision_artifact.receipt_index import ReceiptIndex


def _base_kwargs(**overrides):
    base = {
        "receipt_id": "r-1",
        "corrects_claim_id": "claim-1",
        "correction_kind": CorrectionKind.clarify,
        "prior_claim_hash": "hash-prior",
        "new_claim_hash": "hash-new",
        "rationale": "fix wording",
        "issued_by": "ps-user",
        "issued_at": "2026-05-17T12:00:00Z",
        "propagation_status": {},
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# REQ-1: schema + round-trip
# ---------------------------------------------------------------------------


def test_round_trip_preserves_fields():
    r = CorrectionReceipt(**_base_kwargs(propagation_status={"site": "pending"}))
    d = r.to_dict()
    rebuilt = CorrectionReceipt.from_dict(d)
    assert rebuilt.to_dict() == d
    assert rebuilt.correction_kind == CorrectionKind.clarify
    assert rebuilt.propagation_status == {"site": PropagationState.pending}


def test_from_dict_accepts_string_correction_kind():
    d = _base_kwargs(correction_kind="replace")
    d["propagation_status"] = {}
    r = CorrectionReceipt.from_dict(d)
    assert r.correction_kind == CorrectionKind.replace


@pytest.mark.parametrize(
    "missing_field",
    [
        "receipt_id",
        "corrects_claim_id",
        "prior_claim_hash",
        "rationale",
        "issued_by",
        "issued_at",
    ],
)
def test_missing_required_field_raises(missing_field):
    d = _base_kwargs()
    d.pop(missing_field)
    with pytest.raises(ValidationError):
        CorrectionReceipt.from_dict(d)


def test_missing_correction_kind_raises():
    d = _base_kwargs()
    d.pop("correction_kind")
    with pytest.raises(ValidationError):
        CorrectionReceipt.from_dict(d)


def test_empty_rationale_raises():
    with pytest.raises(ValidationError):
        CorrectionReceipt(**_base_kwargs(rationale=""))


def test_invalid_correction_kind_raises():
    with pytest.raises(ValidationError):
        CorrectionReceipt(**_base_kwargs(correction_kind="bogus"))


def test_withdraw_with_new_hash_raises():
    with pytest.raises(ValidationError):
        CorrectionReceipt(
            **_base_kwargs(
                correction_kind=CorrectionKind.withdraw,
                new_claim_hash="hash-new",
            )
        )


def test_withdraw_without_new_hash_succeeds():
    r = CorrectionReceipt(
        **_base_kwargs(
            correction_kind=CorrectionKind.withdraw,
            new_claim_hash=None,
        )
    )
    assert r.new_claim_hash is None


def test_non_withdraw_requires_new_hash():
    with pytest.raises(ValidationError):
        CorrectionReceipt(
            **_base_kwargs(
                correction_kind=CorrectionKind.replace,
                new_claim_hash=None,
            )
        )


def test_from_dict_rejects_non_mapping_propagation():
    d = _base_kwargs()
    d["propagation_status"] = ["nope"]
    with pytest.raises(ValidationError):
        CorrectionReceipt.from_dict(d)


def test_invalid_propagation_state_raises():
    with pytest.raises(ValidationError):
        CorrectionReceipt(
            **_base_kwargs(propagation_status={"site": "bogus"})
        )


def test_empty_surface_key_raises():
    with pytest.raises(ValidationError):
        CorrectionReceipt(**_base_kwargs(propagation_status={"": "pending"}))


def test_non_string_surface_key_raises():
    with pytest.raises(ValidationError):
        CorrectionReceipt(**_base_kwargs(propagation_status={1: "pending"}))


def test_coerce_state_rejects_unknown_type():
    with pytest.raises(ValidationError):
        _coerce_state(42)


# ---------------------------------------------------------------------------
# REQ-2: propagation map isolation + serialization
# ---------------------------------------------------------------------------


def test_set_propagation_does_not_mutate_other_surfaces():
    r = CorrectionReceipt(
        **_base_kwargs(propagation_status={"site": "pending", "dashboard": "published"})
    )
    r.set_propagation("site", PropagationState.published)
    assert r.propagation_status["site"] == PropagationState.published
    assert r.propagation_status["dashboard"] == PropagationState.published


def test_set_propagation_accepts_string():
    r = CorrectionReceipt(**_base_kwargs())
    r.set_propagation("site", "published")
    assert r.propagation_for("site") == PropagationState.published


def test_set_propagation_rejects_empty_surface():
    r = CorrectionReceipt(**_base_kwargs())
    with pytest.raises(ValidationError):
        r.set_propagation("", PropagationState.pending)


def test_set_propagation_rejects_invalid_state():
    r = CorrectionReceipt(**_base_kwargs())
    with pytest.raises(ValidationError):
        r.set_propagation("site", "bogus")


def test_concurrent_updates_serialized():
    r = CorrectionReceipt(**_base_kwargs())
    surfaces = [f"surface-{i}" for i in range(50)]

    def worker(name: str) -> None:
        r.set_propagation(name, PropagationState.published)

    threads = [threading.Thread(target=worker, args=(s,)) for s in surfaces]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(r.propagation_status) == 50
    for s in surfaces:
        assert r.propagation_for(s) == PropagationState.published


def test_to_dict_serializes_propagation_values():
    r = CorrectionReceipt(**_base_kwargs(propagation_status={"site": "published"}))
    assert r.to_dict()["propagation_status"] == {"site": "published"}


# ---------------------------------------------------------------------------
# REQ-3: ReceiptIndex correction lookup
# ---------------------------------------------------------------------------


def test_lookup_by_claim_id_returns_chronological():
    idx = ReceiptIndex()
    r1 = CorrectionReceipt(**_base_kwargs(receipt_id="r-1"))
    r2 = CorrectionReceipt(
        **_base_kwargs(
            receipt_id="r-2",
            correction_kind=CorrectionKind.withdraw,
            new_claim_hash=None,
        )
    )
    idx.add_correction_receipt(r1)
    idx.add_correction_receipt(r2)
    history = idx.lookup_by_claim_id("claim-1")
    assert [r.receipt_id for r in history] == ["r-1", "r-2"]


def test_lookup_by_claim_id_filters_other_claims():
    idx = ReceiptIndex()
    r1 = CorrectionReceipt(**_base_kwargs(receipt_id="r-1", corrects_claim_id="claim-A"))
    r2 = CorrectionReceipt(**_base_kwargs(receipt_id="r-2", corrects_claim_id="claim-B"))
    idx.add_correction_receipt(r1)
    idx.add_correction_receipt(r2)
    assert [r.receipt_id for r in idx.lookup_by_claim_id("claim-A")] == ["r-1"]


def test_lookup_by_claim_id_unknown_returns_empty():
    idx = ReceiptIndex()
    assert idx.lookup_by_claim_id("missing") == []


def test_lookup_by_claim_id_empty_input_returns_empty():
    idx = ReceiptIndex()
    idx.add_correction_receipt(CorrectionReceipt(**_base_kwargs()))
    assert idx.lookup_by_claim_id("") == []


def test_add_correction_receipt_rejects_none():
    idx = ReceiptIndex()
    with pytest.raises(ValueError):
        idx.add_correction_receipt(None)


def test_add_correction_receipt_rejects_missing_claim_id():
    idx = ReceiptIndex()

    class _Bad:
        corrects_claim_id = None

    with pytest.raises(ValueError):
        idx.add_correction_receipt(_Bad())


# ---------------------------------------------------------------------------
# has_open_correction
# ---------------------------------------------------------------------------


def test_has_open_correction_empty_map_is_open():
    r = CorrectionReceipt(**_base_kwargs())
    assert r.has_open_correction() is True


def test_has_open_correction_pending_is_open():
    r = CorrectionReceipt(**_base_kwargs(propagation_status={"site": "pending"}))
    assert r.has_open_correction() is True


def test_has_open_correction_failed_is_open():
    r = CorrectionReceipt(**_base_kwargs(propagation_status={"site": "failed"}))
    assert r.has_open_correction() is True


def test_has_open_correction_all_published_is_closed():
    r = CorrectionReceipt(
        **_base_kwargs(
            propagation_status={"site": "published", "dashboard": "not_applicable"}
        )
    )
    assert r.has_open_correction() is False
