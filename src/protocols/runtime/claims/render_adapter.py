"""WQ-UNI-3355 REQ-4: render adapter for claims with optional corrections.

Public surfaces render a claim by calling :func:`render_claim`. When the
claim has an open correction receipt, the returned dict carries a
``correction_banner`` derived from the most recent correction's rationale.
When no correction is open, the banner key is absent.
"""

from __future__ import annotations

from typing import Any, Optional

from src.protocols.runtime.claims.provenance_ledger import (
    MissingProvenanceError,
    ProvenanceLedger,
)
from src.protocols.runtime.decision_artifact.correction_receipt import (
    CorrectionKind,
    CorrectionReceipt,
)
from src.protocols.runtime.decision_artifact.receipt_index import ReceiptIndex


_BANNER_PREFIX = {
    CorrectionKind.clarify: "Clarification",
    CorrectionKind.replace: "Replaced",
    CorrectionKind.withdraw: "Withdrawn",
    CorrectionKind.partial_retract: "Partial retraction",
}


def render_claim(
    claim_id: str,
    claim_text: str,
    receipt_index: ReceiptIndex,
) -> dict[str, Any]:
    """Render a claim, attaching a correction banner if a correction is open.

    Args:
        claim_id: The claim being rendered.
        claim_text: The current claim text to display.
        receipt_index: ReceiptIndex containing any registered corrections.

    Returns:
        ``{"claim_text": ...}`` when no open correction exists, or
        ``{"claim_text": ..., "correction_banner": ...}`` when one does.
        The banner reflects the most recently registered open correction.
    """
    if not claim_id:
        raise ValueError("claim_id must be non-empty")
    if claim_text is None:
        raise ValueError("claim_text must not be None")

    correction = _latest_open_correction(receipt_index, claim_id)
    if correction is None:
        return {"claim_text": claim_text}
    return {
        "claim_text": claim_text,
        "correction_banner": _banner_for(correction),
    }


def _latest_open_correction(
    receipt_index: ReceiptIndex,
    claim_id: str,
) -> Optional[CorrectionReceipt]:
    receipts = receipt_index.lookup_by_claim_id(claim_id)
    for receipt in reversed(receipts):
        if isinstance(receipt, CorrectionReceipt) and receipt.has_open_correction():
            return receipt
    return None


def _banner_for(receipt: CorrectionReceipt) -> str:
    prefix = _BANNER_PREFIX[receipt.correction_kind]
    return f"{prefix}: {receipt.rationale}"


# ---------------------------------------------------------------------------
# WQ-UNI-3359 REQ-5: published-content render contract
# ---------------------------------------------------------------------------


def render_published_content(
    content_id: str,
    body: str,
    ledger: ProvenanceLedger,
    *,
    public: bool = True,
) -> dict[str, Any]:
    """Render published content with a provenance footer.

    Public surfaces MUST expose a ``provenance`` triple of
    ``{model_id, final_edit_status, human_reviewer}``. If the ledger has no
    row for ``content_id`` and ``public=True``, ``MissingProvenanceError`` is
    raised — the render path fails closed.

    Non-public surfaces (e.g. internal previews) may render without provenance;
    the returned dict simply omits the ``provenance`` key in that case.
    """
    if not content_id:
        raise ValueError("content_id must be non-empty")
    if body is None:
        raise ValueError("body must not be None")

    latest = ledger.latest(content_id)
    if latest is None:
        if public:
            raise MissingProvenanceError(
                f"content_id {content_id!r} has no provenance row; "
                "public surfaces require provenance"
            )
        return {"body": body}

    return {
        "body": body,
        "provenance": {
            "model_id": latest.model_id,
            "final_edit_status": latest.final_edit_status.value,
            "human_reviewer": latest.human_reviewer,
        },
    }
