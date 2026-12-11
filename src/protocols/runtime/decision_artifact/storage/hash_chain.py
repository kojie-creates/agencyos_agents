"""Receipt running hash chain.

WQ-UNI-3296 / 3272 §4. SHA-256 chain over canonical fields:

    receipt.receipt_hash =
        SHA256(canonical_fields(receipt) || previous_receipt_hash || b"")

Canonical-field encoding is the concatenation of the field values in a
fixed order, separated by ``\x1f`` (unit separator). Empty optional fields
serialize as the empty string. Sequence number is included so chain breaks
in either direction are detectable.
"""
from __future__ import annotations

import hashlib
from typing import Optional

from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptStatus,
)


_UNIT_SEP = "\x1f"

# Canonical field order — extending this is a chain-version change.
_CANONICAL_FIELDS: tuple[str, ...] = (
    "receipt_id",
    "sequence_number",
    "action_hash",
    "decision",
    "timestamp",
    "policy_version",
    "consent_hash",
    "status",
    "provisional",
    "offline",
)


def canonical_fields(receipt: LocalReceipt, sequence_number: int) -> str:
    """Return the canonical string encoding for hash input."""
    parts: list[str] = []
    for name in _CANONICAL_FIELDS:
        if name == "sequence_number":
            parts.append(str(sequence_number))
            continue
        value = getattr(receipt, name, None)
        if value is None:
            parts.append("")
        elif isinstance(value, bool):
            parts.append("1" if value else "0")
        elif isinstance(value, ReceiptStatus):
            parts.append(value.value)
        elif hasattr(value, "value"):
            parts.append(str(value.value))
        else:
            parts.append(str(value))
    return _UNIT_SEP.join(parts)


class ReceiptHashChain:
    """SHA-256 running chain over receipt canonical fields."""

    def compute(
        self,
        receipt: LocalReceipt,
        *,
        sequence_number: int,
        previous_receipt_hash: Optional[str],
    ) -> str:
        canonical = canonical_fields(receipt, sequence_number)
        h = hashlib.sha256()
        h.update(canonical.encode("utf-8"))
        h.update(_UNIT_SEP.encode("utf-8"))
        h.update((previous_receipt_hash or "").encode("utf-8"))
        return h.hexdigest()
