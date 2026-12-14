"""
WQ-UNI-191 — Chain Verifier for ImmutableEventLog
====================================================
Full-chain and incremental verification protocols for the event log hash chain.

Verification order per entry (§6.1 of architect handoff):
  1. Verify prev_hash matches previous entry's entry_hash (or "" for genesis)
  2. Recompute entry_hash from record fields, compare to stored value
  3. Verify entry_signature against entry_hash using the stored public key

Authority: team/handoff_packets/2026-04-15_wq_uni_191_architect_handoff.md
"""

from __future__ import annotations

import dataclasses
import json
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.state.crypto_signer import CryptoSigner, sha256_hex

# Genesis prev_hash sentinel
GENESIS_PREV_HASH = ""


def canonical_form_for_hash(
    event_id: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    event_type: str,
    payload: dict,
    timestamp: str,
    prev_hash: str,
    region: str = "",
    jurisdiction: str = "",
    ai_system_id: str = "",
) -> bytes:
    """
    Return the canonical byte representation used for entry_hash computation.

    Excludes entry_hash, entry_signature, and public_key (they are computed
    after this canonical form is established).

    Per WQ-UNI-191 §4.2: sort_keys=True, ensure_ascii=False, separators=(',', ':').

    WQ-UNI-204: region and jurisdiction are included in the hash canonical form
    to bind the record's data-residency declaration to its integrity identity.
    """
    hash_payload = {
        "event_id": event_id,
        "trace_id": trace_id,
        "turn_number": turn_number,
        "sequence": sequence,
        "event_type": event_type,
        "payload": payload,
        "timestamp": timestamp,
        "prev_hash": prev_hash,
        "region": region,
        "jurisdiction": jurisdiction,
        "ai_system_id": ai_system_id,
    }
    json_str = json.dumps(hash_payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return json_str.encode("utf-8")


def verify_entry(
    event_id: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    event_type: str,
    payload: dict,
    timestamp: str,
    prev_hash: str,
    entry_hash: str,
    entry_signature: str,
    public_key: str,
    prev_entry_hash: Optional[str],
    region: str = "",
    jurisdiction: str = "",
    ai_system_id: str = "",
) -> Tuple[bool, List[str]]:
    """
    Verify a single entry's cryptographic integrity.

    Args:
        event_id:         This entry's event_id.
        trace_id:         This entry's trace_id.
        turn_number:      This entry's turn_number.
        sequence:         This entry's sequence.
        event_type:       This entry's event_type.
        payload:          This entry's payload dict.
        timestamp:        This entry's timestamp.
        prev_hash:        This entry's prev_hash field.
        entry_hash:       This entry's entry_hash field.
        entry_signature:  This entry's entry_signature field.
        public_key:       This entry's public_key field (64 hex chars).
        prev_entry_hash:  The previous entry's entry_hash (None for first entry).
        region:           WQ-UNI-204: This entry's region field.
        jurisdiction:     WQ-UNI-204: This entry's jurisdiction field.

    Returns:
        (is_valid, list_of_failure_reasons)
    """
    failures: List[str] = []

    # 1. Verify prev_hash linkage
    if prev_entry_hash is None:
        # First entry in the log — prev_hash must be empty (genesis)
        if prev_hash != GENESIS_PREV_HASH:
            failures.append(f"Genesis entry has non-empty prev_hash: {prev_hash}")
    else:
        if prev_hash != prev_entry_hash:
            failures.append(
                f"prev_hash mismatch at seq {sequence}: "
                f"expected previous entry_hash {prev_entry_hash}, got {prev_hash}"
            )

    # 2. Verify entry_hash — recompute and compare
    canonical = canonical_form_for_hash(
        event_id, trace_id, turn_number, sequence, event_type,
        payload, timestamp, prev_hash, region, jurisdiction, ai_system_id,
    )
    computed_hash = sha256_hex(canonical)
    if computed_hash != entry_hash:
        failures.append(
            f"entry_hash mismatch at seq {sequence}: "
            f"computed {computed_hash}, stored {entry_hash}"
        )

    # 3. Verify signature
    is_valid, error = CryptoSigner.verify(public_key, entry_signature, canonical)
    if not is_valid:
        failures.append(f"Signature verification failed at seq {sequence}: {error}")

    return (len(failures) == 0, failures)


def verify_chain(records: list) -> Tuple[bool, Dict[int, List[str]]]:
    """
    Verify the entire hash chain from genesis to tip.

    Args:
        records: List of event record dicts (ordered by sequence).

    Returns:
        (all_valid, {sequence_number: [failure_reasons]})
    """
    failures_by_seq: Dict[int, List[str]] = {}
    prev_entry_hash: Optional[str] = None

    for record in records:
        # WQ-ARCH-12: records may arrive as EventRecord frozen dataclasses
        # (from ImmutableEventLog._read_all_ordered) or as plain dicts (legacy
        # callers). Normalize dataclasses to dicts once so the existing .get()
        # field access works for both. None region/jurisdiction (stored as
        # null for some records) must read as "" to match the write-path
        # canonical form.
        if dataclasses.is_dataclass(record) and not isinstance(record, type):
            record = dataclasses.asdict(record)

        seq = record.get("sequence", 0)
        is_valid, failures = verify_entry(
            event_id=record.get("event_id", ""),
            trace_id=record.get("trace_id", ""),
            turn_number=record.get("turn_number", 0),
            sequence=seq,
            event_type=record.get("event_type", ""),
            payload=record.get("payload", {}),
            timestamp=record.get("timestamp", ""),
            prev_hash=record.get("prev_hash", ""),
            entry_hash=record.get("entry_hash", ""),
            entry_signature=record.get("entry_signature", ""),
            public_key=record.get("public_key", ""),
            prev_entry_hash=prev_entry_hash,
            region=record.get("region") or "",
            jurisdiction=record.get("jurisdiction") or "",
            ai_system_id=record.get("ai_system_id", ""),
        )
        if not is_valid:
            failures_by_seq[seq] = failures

        # Update prev_hash for next iteration
        prev_entry_hash = record.get("entry_hash")

    return (len(failures_by_seq) == 0, failures_by_seq)


class ChainVerifier:
    """
    Incremental chain verifier for append-only verification.

    Used to verify new entries as they arrive without re-reading the full chain.
    Maintains running state of last verified entry's hash and sequence.
    """

    def __init__(self) -> None:
        self._last_entry_hash: Optional[str] = None
        self._last_sequence: int = -1

    def verify_append(
        self,
        event_id: str,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        timestamp: str,
        prev_hash: str,
        entry_hash: str,
        entry_signature: str,
        public_key: str,
        region: str = "",
        jurisdiction: str = "",
        ai_system_id: str = "",
    ) -> Tuple[bool, List[str]]:
        """
        Verify a new entry appended to the chain.

        Checks sequence continuity and hash chain linkage in addition to
        cryptographic integrity (entry_hash + signature).

        Args:
            event_id:        This entry's event_id.
            trace_id:        This entry's trace_id.
            turn_number:     This entry's turn_number.
            sequence:        This entry's sequence number.
            event_type:      This entry's event_type.
            payload:         This entry's payload dict.
            timestamp:       This entry's timestamp.
            prev_hash:       This entry's prev_hash field.
            entry_hash:      This entry's entry_hash field.
            entry_signature: This entry's entry_signature field.
            public_key:      This entry's public_key field (64 hex chars).

        Returns:
            (is_valid, list_of_failure_reasons)
        """
        failures: List[str] = []

        # Check sequence continuity
        if sequence != self._last_sequence + 1:
            failures.append(
                f"Sequence gap at seq {sequence}: "
                f"expected {self._last_sequence + 1}, got {sequence}"
            )

        # Check prev_hash linkage
        if self._last_entry_hash is not None and prev_hash != self._last_entry_hash:
            failures.append(
                f"Hash chain break at seq {sequence}: "
                f"expected prev_hash {self._last_entry_hash}, got {prev_hash}"
            )

        # Verify entry hash and signature (skipping prev_hash check since we did it above)
        canonical = canonical_form_for_hash(
            event_id, trace_id, turn_number, sequence, event_type, payload, timestamp, prev_hash,
            region, jurisdiction, ai_system_id,
        )
        computed_hash = sha256_hex(canonical)
        if computed_hash != entry_hash:
            failures.append(
                f"entry_hash mismatch at seq {sequence}: "
                f"computed {computed_hash}, stored {entry_hash}"
            )

        is_valid, sig_failures = CryptoSigner.verify(public_key, entry_signature, canonical)
        if not is_valid:
            failures.append(f"Signature verification failed at seq {sequence}: {sig_failures}")

        if not failures:
            # Update state only on success
            self._last_entry_hash = entry_hash
            self._last_sequence = sequence

        return (len(failures) == 0, failures)

    def reset(self) -> None:
        """Reset the verifier state (e.g., after a new log is loaded)."""
        self._last_entry_hash = None
        self._last_sequence = -1