"""
Dispatch Invariant Ledger — hash chain + signature (WQ-UNI-295.1).

Mirrors runtime/state/chain_verifier.py patterns for append-only integrity:
    canonical_form_for_hash(entry)  — deterministic UTF-8 bytes
    sign_entry(entry, signer)       — compute prev-bound entry_hash + signature
    verify_entry(entry, prev_entry_hash) — verify hash chain + signature

Canonical JSON form: sort_keys=True, ensure_ascii=False, separators=(',', ':').
The entry_hash, entry_signature, and public_key fields are excluded from the
hash canonical form (they are the output of the hash/sign step).
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.state.crypto_signer import CryptoSigner, sha256_hex


GENESIS_PREV_HASH = ""


def canonical_form_for_hash(entry: Dict[str, Any]) -> bytes:
    """
    Return canonical UTF-8 bytes of a ledger entry for hash/signature.

    Excludes entry_hash, entry_signature, public_key — they are derived
    from the canonical form and must not participate in their own input.
    """
    hash_payload = {
        "invariant_id": entry["invariant_id"],
        "invariant_type": entry["invariant_type"],
        "stratum": entry["stratum"],
        "predicate": entry["predicate"],
        "violation_class": entry["violation_class"],
        "rationale_link": entry["rationale_link"],
        "created_by": entry["created_by"],
        "created_at": entry["created_at"],
        "supersedes": entry["supersedes"],
        "prev_hash": entry["prev_hash"],
    }
    json_str = json.dumps(
        hash_payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return json_str.encode("utf-8")


def sign_entry(entry: Dict[str, Any], signer: CryptoSigner) -> Dict[str, Any]:
    """
    Compute entry_hash and entry_signature for an entry using the given signer.

    Returns a new dict with entry_hash, entry_signature, and public_key populated.
    The input entry must already have prev_hash set.
    """
    canonical = canonical_form_for_hash(entry)
    entry_hash = sha256_hex(canonical)
    signature = signer.sign(canonical)
    signed = dict(entry)
    signed["entry_hash"] = entry_hash
    signed["entry_signature"] = signature
    signed["public_key"] = signer.public_key_hex
    return signed


def verify_entry(
    entry: Dict[str, Any],
    prev_entry_hash: Optional[str],
) -> Tuple[bool, List[str]]:
    """
    Verify a single ledger entry's hash-chain linkage, entry_hash, and signature.

    Args:
        entry:           The ledger entry dict to verify.
        prev_entry_hash: The previous entry's entry_hash (None for genesis).

    Returns:
        (is_valid, list_of_failure_reasons)
    """
    failures: List[str] = []

    prev_hash = entry.get("prev_hash", "")

    # 1. prev_hash linkage
    if prev_entry_hash is None:
        if prev_hash != GENESIS_PREV_HASH:
            failures.append(
                f"Genesis entry {entry.get('invariant_id')!r} has non-empty "
                f"prev_hash: {prev_hash!r}"
            )
    else:
        if prev_hash != prev_entry_hash:
            failures.append(
                f"prev_hash mismatch at {entry.get('invariant_id')!r}: "
                f"expected {prev_entry_hash!r}, got {prev_hash!r}"
            )

    # 2. entry_hash recomputation
    canonical = canonical_form_for_hash(entry)
    computed_hash = sha256_hex(canonical)
    if computed_hash != entry.get("entry_hash", ""):
        failures.append(
            f"entry_hash mismatch at {entry.get('invariant_id')!r}: "
            f"computed {computed_hash}, stored {entry.get('entry_hash')}"
        )

    # 3. signature verification
    public_key = entry.get("public_key", "")
    signature = entry.get("entry_signature", "")
    if not public_key or not signature:
        failures.append(
            f"signature or public_key absent on {entry.get('invariant_id')!r}"
        )
    else:
        is_valid, error = CryptoSigner.verify(public_key, signature, canonical)
        if not is_valid:
            failures.append(
                f"Signature verification failed on "
                f"{entry.get('invariant_id')!r}: {error}"
            )

    return (len(failures) == 0, failures)
