"""WQ-UNI-3367 — ValueReceipt + ReceiptIndex.lookup_by_claim_kind tests.

Covers REQ-1 through REQ-5 from
``team/handoffs/cluster_4b_claim_honesty_unified_architect_design.md``
§ WQ-UNI-3367.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.receipt_index import ReceiptIndex
from src.protocols.runtime.decision_artifact.receipt_posture import (
    CAVEAT_LIBRARY,
    get_caveat_phrase,
)
from src.protocols.runtime.decision_artifact.value_receipt import (
    ClaimKind,
    ComparativeClaimNotAllowedError,
    Confidence,
    MissingCaveatError,
    MissingEvidenceError,
    UnknownCaveatError,
    ValueReceipt,
    ValueReceiptError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_receipt(**overrides):
    base = dict(
        receipt_id="vr-1",
        claim_kind=ClaimKind.risk_blocked,
        quantity=12,
        unit="actions",
        confidence=Confidence.estimated,
        caveats=("estimate_not_measured",),
        method_ref="docs/methods/risk_blocked_v1.md",
        evidence_refs=(),
        issued_at="2026-05-17T10:00:00Z",
    )
    base.update(overrides)
    return ValueReceipt(**base)


# ---------------------------------------------------------------------------
# REQ-1: schema + required fields
# ---------------------------------------------------------------------------


def test_construct_minimal_receipt_succeeds():
    r = _make_receipt()
    assert r.claim_kind == ClaimKind.risk_blocked
    assert r.confidence == Confidence.estimated
    assert r.caveats == ("estimate_not_measured",)


def test_string_enums_are_coerced():
    r = _make_receipt(claim_kind="exposure_avoided", confidence="modeled")
    assert r.claim_kind == ClaimKind.exposure_avoided
    assert r.confidence == Confidence.modeled


def test_list_inputs_are_coerced_to_tuples():
    r = _make_receipt(
        caveats=["estimate_not_measured"],
        evidence_refs=["ev-1"],
        confidence=Confidence.measured,
    )
    assert isinstance(r.caveats, tuple)
    assert isinstance(r.evidence_refs, tuple)


@pytest.mark.parametrize(
    "field_name",
    ["receipt_id", "unit", "method_ref", "issued_at"],
)
def test_required_scalars_must_be_non_empty(field_name):
    with pytest.raises(ValueReceiptError):
        _make_receipt(**{field_name: ""})


def test_empty_caveats_raises_missing_caveat_error():
    with pytest.raises(MissingCaveatError):
        _make_receipt(caveats=())


def test_measured_without_evidence_raises():
    with pytest.raises(MissingEvidenceError):
        _make_receipt(confidence=Confidence.measured, evidence_refs=())


def test_measured_with_evidence_succeeds():
    r = _make_receipt(
        confidence=Confidence.measured, evidence_refs=("ev-7",)
    )
    assert r.evidence_refs == ("ev-7",)


# ---------------------------------------------------------------------------
# REQ-2: caveat library validation
# ---------------------------------------------------------------------------


def test_unknown_caveat_slug_raises():
    with pytest.raises(UnknownCaveatError):
        _make_receipt(caveats=("not_a_real_slug",))


def test_all_library_slugs_are_accepted():
    for slug in CAVEAT_LIBRARY:
        r = _make_receipt(caveats=(slug,))
        assert slug in r.caveats


def test_get_caveat_phrase_returns_library_text():
    assert get_caveat_phrase("estimate_not_measured") == CAVEAT_LIBRARY[
        "estimate_not_measured"
    ]


def test_get_caveat_phrase_unknown_raises_keyerror():
    with pytest.raises(KeyError):
        get_caveat_phrase("nope")


# ---------------------------------------------------------------------------
# REQ-3: comparative-claim ban
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_quantity",
    [
        "20%",
        "3x better",
        "1.5x",
        "+15%",
        "faster than baseline",
        "WORSE than v1",
    ],
)
def test_comparative_quantities_are_rejected(bad_quantity):
    with pytest.raises(ComparativeClaimNotAllowedError):
        _make_receipt(quantity=bad_quantity)


@pytest.mark.parametrize(
    "ok_quantity",
    [12, 12.5, "12 actions blocked", "47 minutes"],
)
def test_absolute_quantities_pass(ok_quantity):
    r = _make_receipt(quantity=ok_quantity)
    assert r.quantity == ok_quantity


# ---------------------------------------------------------------------------
# REQ-4: ReceiptIndex.lookup_by_claim_kind
# ---------------------------------------------------------------------------


def test_lookup_returns_only_matching_kind_ordered_by_issued_at():
    idx = ReceiptIndex()
    later = _make_receipt(
        receipt_id="vr-late",
        claim_kind=ClaimKind.risk_blocked,
        issued_at="2026-05-17T12:00:00Z",
    )
    earlier = _make_receipt(
        receipt_id="vr-early",
        claim_kind=ClaimKind.risk_blocked,
        issued_at="2026-05-17T08:00:00Z",
    )
    other = _make_receipt(
        receipt_id="vr-other",
        claim_kind=ClaimKind.audit_prep_value,
        issued_at="2026-05-17T09:00:00Z",
    )
    # Register out of order.
    idx.add_value_receipt(later)
    idx.add_value_receipt(other)
    idx.add_value_receipt(earlier)

    results = idx.lookup_by_claim_kind(ClaimKind.risk_blocked)
    assert [r.receipt_id for r in results] == ["vr-early", "vr-late"]


def test_lookup_accepts_string_claim_kind():
    idx = ReceiptIndex()
    idx.add_value_receipt(_make_receipt(claim_kind=ClaimKind.review_time_saved))
    assert len(idx.lookup_by_claim_kind("review_time_saved")) == 1


def test_lookup_with_unparsable_issued_at_falls_back_to_registration_order():
    idx = ReceiptIndex()
    a = _make_receipt(receipt_id="vr-a", issued_at="not-a-date")
    b = _make_receipt(receipt_id="vr-b", issued_at="also-bad")
    idx.add_value_receipt(a)
    idx.add_value_receipt(b)
    results = idx.lookup_by_claim_kind(ClaimKind.risk_blocked)
    assert [r.receipt_id for r in results] == ["vr-a", "vr-b"]


def test_lookup_none_returns_empty_list():
    idx = ReceiptIndex()
    idx.add_value_receipt(_make_receipt())
    assert idx.lookup_by_claim_kind(None) == []


def test_add_value_receipt_rejects_none():
    idx = ReceiptIndex()
    with pytest.raises(ValueError):
        idx.add_value_receipt(None)


def test_add_value_receipt_rejects_missing_claim_kind():
    class Stub:
        claim_kind = None

    idx = ReceiptIndex()
    with pytest.raises(ValueError):
        idx.add_value_receipt(Stub())


# ---------------------------------------------------------------------------
# REQ-5: to_public_summary — caveat before quantity
# ---------------------------------------------------------------------------


def test_public_summary_ordering_caveat_before_quantity():
    r = _make_receipt(
        quantity=12,
        unit="actions",
        caveats=("estimate_not_measured",),
    )
    summary = r.to_public_summary()
    caveat_phrase = CAVEAT_LIBRARY["estimate_not_measured"]

    assert summary["quantity_with_unit"] == "12 actions"
    assert summary["caveat_text"] == caveat_phrase
    assert summary["confidence_label"] == "estimated"

    # Snapshot: caveat MUST appear before the quantity in the headline.
    headline = summary["headline"]
    assert headline.index(caveat_phrase) < headline.index("12 actions")
    assert headline == f"{caveat_phrase} — 12 actions"


def test_public_summary_joins_multiple_caveats():
    r = _make_receipt(
        caveats=("estimate_not_measured", "single_customer_sample"),
    )
    summary = r.to_public_summary()
    assert " | " in summary["caveat_text"]
    assert CAVEAT_LIBRARY["estimate_not_measured"] in summary["caveat_text"]
    assert CAVEAT_LIBRARY["single_customer_sample"] in summary["caveat_text"]


# ---------------------------------------------------------------------------
# Serialization round-trip (supporting REQ-1)
# ---------------------------------------------------------------------------


def test_to_dict_round_trip_shape():
    r = _make_receipt(
        confidence=Confidence.measured,
        evidence_refs=("ev-1", "ev-2"),
        caveats=("estimate_not_measured", "evidence_partial"),
    )
    d = r.to_dict()
    assert d["claim_kind"] == "risk_blocked"
    assert d["confidence"] == "measured"
    assert d["caveats"] == ["estimate_not_measured", "evidence_partial"]
    assert d["evidence_refs"] == ["ev-1", "ev-2"]
