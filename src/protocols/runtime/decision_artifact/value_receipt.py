"""WQ-UNI-3367: Risk and Value Realization Receipt.

Carefully caveated receipts for blocked risky actions, avoided-exposure
estimates, review-time savings, and audit-prep value. The point is to make
value claims defensible, not to inflate them.

See `team/handoffs/cluster_4b_claim_honesty_unified_architect_design.md`
§ WQ-UNI-3367 (REQs 1–5) for the authoritative scope.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .receipt_posture import CAVEAT_LIBRARY, get_caveat_phrase


class ClaimKind(str, Enum):
    risk_blocked = "risk_blocked"
    exposure_avoided = "exposure_avoided"
    review_time_saved = "review_time_saved"
    audit_prep_value = "audit_prep_value"


class Confidence(str, Enum):
    measured = "measured"
    estimated = "estimated"
    modeled = "modeled"


class ValueReceiptError(ValueError):
    """Base class for ValueReceipt validation errors."""


class MissingCaveatError(ValueReceiptError):
    """Raised when a ValueReceipt is constructed with no caveats."""


class UnknownCaveatError(ValueReceiptError):
    """Raised when a caveat slug is not registered in CAVEAT_LIBRARY."""


class ComparativeClaimNotAllowedError(ValueReceiptError):
    """Raised when `quantity` is comparative (ratio / "X% better") form."""


class MissingEvidenceError(ValueReceiptError):
    """Raised when confidence='measured' but evidence_refs is empty."""


# Comparative-form detector. Matches strings such as:
#   "20%", "3x better", "2x", "+15%", "1.5x faster"
# These shapes carry an implicit comparison and are banned at validation.
_COMPARATIVE_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*%)"            # any percent
    r"|(?:\d+(?:\.\d+)?\s*[xX]\b)"      # Nx multiplier
    r"|(?:\bbetter\b|\bworse\b|\bfaster\b|\bslower\b)",
    re.IGNORECASE,
)


def _is_comparative(value: Any) -> bool:
    """Return True when value looks like a ratio/comparative claim."""
    if isinstance(value, str) and _COMPARATIVE_RE.search(value):
        return True
    return False


@dataclass(frozen=True)
class ValueReceipt:
    """Caveated receipt for a realized governance value claim.

    Fields are positional-friendly via kwargs; instances are immutable.

    Required:
        receipt_id, claim_kind, quantity, unit, confidence, caveats,
        method_ref, evidence_refs, issued_at.
    """

    receipt_id: str
    claim_kind: ClaimKind
    quantity: Any  # absolute scalar (int/float/str); ratio-form rejected
    unit: str
    confidence: Confidence
    caveats: tuple[str, ...]
    method_ref: str
    evidence_refs: tuple[str, ...]
    issued_at: str

    def __post_init__(self) -> None:
        # Enum coercion for ergonomics — accept raw strings on construction.
        if not isinstance(self.claim_kind, ClaimKind):
            object.__setattr__(self, "claim_kind", ClaimKind(self.claim_kind))
        if not isinstance(self.confidence, Confidence):
            object.__setattr__(self, "confidence", Confidence(self.confidence))

        # Tuple coercion so callers can pass lists at construction.
        if not isinstance(self.caveats, tuple):
            object.__setattr__(self, "caveats", tuple(self.caveats))
        if not isinstance(self.evidence_refs, tuple):
            object.__setattr__(self, "evidence_refs", tuple(self.evidence_refs))

        # REQ-1: required scalars non-empty.
        for name in ("receipt_id", "unit", "method_ref", "issued_at"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueReceiptError(f"{name} must be a non-empty string")

        # REQ-1: caveats non-empty.
        if not self.caveats:
            raise MissingCaveatError(
                "ValueReceipt requires at least one caveat slug"
            )

        # REQ-2: caveats validate against CAVEAT_LIBRARY.
        for slug in self.caveats:
            if slug not in CAVEAT_LIBRARY:
                raise UnknownCaveatError(
                    f"unknown caveat slug: {slug!r}"
                )

        # REQ-1: measured confidence requires ≥1 evidence_refs entry.
        if self.confidence == Confidence.measured and not self.evidence_refs:
            raise MissingEvidenceError(
                "confidence='measured' requires at least one evidence_refs entry"
            )

        # REQ-3: comparative quantity ban.
        if _is_comparative(self.quantity):
            raise ComparativeClaimNotAllowedError(
                f"quantity must be absolute, not comparative: {self.quantity!r}"
            )

    # ------------------------------------------------------------------
    # REQ-5: public summary rendering
    # ------------------------------------------------------------------

    def to_public_summary(self) -> dict[str, str]:
        """Return a renderable public summary.

        Keys:
            headline             - caveat phrase first, then quantity_with_unit
            quantity_with_unit   - "<quantity> <unit>"
            confidence_label     - human-friendly confidence string
            caveat_text          - " | "-joined caveat phrases
        """
        caveat_text = " | ".join(
            get_caveat_phrase(slug) for slug in self.caveats
        )
        quantity_with_unit = f"{self.quantity} {self.unit}"
        # REQ-5: caveat MUST appear BEFORE the quantity in headline ordering.
        headline = f"{caveat_text} — {quantity_with_unit}"
        confidence_label = self.confidence.value
        return {
            "headline": headline,
            "quantity_with_unit": quantity_with_unit,
            "confidence_label": confidence_label,
            "caveat_text": caveat_text,
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for storage / transport."""
        return {
            "receipt_id": self.receipt_id,
            "claim_kind": self.claim_kind.value,
            "quantity": self.quantity,
            "unit": self.unit,
            "confidence": self.confidence.value,
            "caveats": list(self.caveats),
            "method_ref": self.method_ref,
            "evidence_refs": list(self.evidence_refs),
            "issued_at": self.issued_at,
        }
