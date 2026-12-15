"""Tests for WQ-UNI-3355 REQ-4 render adapter."""

from __future__ import annotations

import pytest

from src.protocols.runtime.claims.render_adapter import render_claim
from src.protocols.runtime.decision_artifact.correction_receipt import (
    CorrectionKind,
    CorrectionReceipt,
    PropagationState,
)
from src.protocols.runtime.decision_artifact.receipt_index import ReceiptIndex


def _make_receipt(**overrides):
    base = dict(
        receipt_id="r-1",
        corrects_claim_id="claim-1",
        correction_kind=CorrectionKind.clarify,
        prior_claim_hash="hash-prior",
        new_claim_hash="hash-new",
        rationale="updated number",
        issued_by="ps",
        issued_at="2026-05-17T00:00:00Z",
        propagation_status={},
    )
    base.update(overrides)
    return CorrectionReceipt(**base)


def test_render_without_correction_omits_banner():
    idx = ReceiptIndex()
    result = render_claim("claim-1", "Original text", idx)
    assert result == {"claim_text": "Original text"}


def test_render_with_open_correction_includes_banner():
    idx = ReceiptIndex()
    idx.add_correction_receipt(_make_receipt(propagation_status={"site": "pending"}))
    result = render_claim("claim-1", "Original text", idx)
    assert result["claim_text"] == "Original text"
    assert result["correction_banner"] == "Clarification: updated number"


def test_render_with_published_correction_omits_banner():
    idx = ReceiptIndex()
    idx.add_correction_receipt(
        _make_receipt(propagation_status={"site": PropagationState.published})
    )
    result = render_claim("claim-1", "Original text", idx)
    assert "correction_banner" not in result


def test_render_uses_latest_open_correction():
    idx = ReceiptIndex()
    idx.add_correction_receipt(
        _make_receipt(
            receipt_id="r-old",
            rationale="old rationale",
            propagation_status={"site": "pending"},
        )
    )
    idx.add_correction_receipt(
        _make_receipt(
            receipt_id="r-new",
            correction_kind=CorrectionKind.withdraw,
            new_claim_hash=None,
            rationale="new rationale",
            propagation_status={"site": "pending"},
        )
    )
    result = render_claim("claim-1", "Original text", idx)
    assert result["correction_banner"] == "Withdrawn: new rationale"


def test_render_skips_closed_corrections_for_latest():
    idx = ReceiptIndex()
    idx.add_correction_receipt(
        _make_receipt(
            receipt_id="r-open",
            rationale="still open",
            propagation_status={"site": "failed"},
        )
    )
    idx.add_correction_receipt(
        _make_receipt(
            receipt_id="r-closed",
            rationale="closed",
            propagation_status={"site": "published"},
        )
    )
    result = render_claim("claim-1", "Original text", idx)
    assert result["correction_banner"] == "Clarification: still open"


def test_render_ignores_non_correction_entries():
    idx = ReceiptIndex()
    # Bypass add_correction_receipt validation by appending directly to
    # exercise the isinstance filter in _latest_open_correction.
    idx._correction_receipts.append(object())  # noqa: SLF001
    result = render_claim("claim-1", "Original text", idx)
    assert result == {"claim_text": "Original text"}


def test_render_rejects_empty_claim_id():
    with pytest.raises(ValueError):
        render_claim("", "text", ReceiptIndex())


def test_render_rejects_none_claim_text():
    with pytest.raises(ValueError):
        render_claim("claim-1", None, ReceiptIndex())


def test_banner_kind_mapping_covers_partial_retract():
    idx = ReceiptIndex()
    idx.add_correction_receipt(
        _make_receipt(
            correction_kind=CorrectionKind.partial_retract,
            rationale="partial",
            propagation_status={"site": "pending"},
        )
    )
    result = render_claim("claim-1", "text", idx)
    assert result["correction_banner"] == "Partial retraction: partial"


def test_banner_kind_mapping_covers_replace():
    idx = ReceiptIndex()
    idx.add_correction_receipt(
        _make_receipt(
            correction_kind=CorrectionKind.replace,
            rationale="replaced",
            propagation_status={"site": "pending"},
        )
    )
    result = render_claim("claim-1", "text", idx)
    assert result["correction_banner"] == "Replaced: replaced"
