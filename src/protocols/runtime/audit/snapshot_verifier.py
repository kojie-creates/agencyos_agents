"""
Read-only three-phase snapshot verification module — WQ-239.

Phase 1 — Signature Verification: Confirms snapshot was signed by known authority.
Phase 2 — Content Hash Verification: Confirms records match signed content.
Phase 3 — Chain Verification: Confirms snapshot chain continuity.

All verification is read-only. No key material appears in error messages.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Verification result types
# ---------------------------------------------------------------------------


class PhaseOutcome(Enum):
    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"


@dataclass(frozen=True)
class PhaseResult:
    """Outcome of a single verification phase."""

    phase: int
    name: str
    outcome: PhaseOutcome
    message: str

    @property
    def passed(self) -> bool:
        return self.outcome == PhaseOutcome.PASS


@dataclass(frozen=True)
class VerificationResult:
    """Aggregated result of all three verification phases."""

    bundle_path: Path
    phase1: PhaseResult
    phase2: PhaseResult
    phase3: PhaseResult

    @property
    def passed(self) -> bool:
        """True only if Phase 1 and Phase 2 both pass."""
        return self.phase1.passed and self.phase2.passed

    @property
    def full_chain_passed(self) -> bool:
        """True only if all three phases pass."""
        return self.phase1.passed and self.phase2.passed and self.phase3.passed


# ---------------------------------------------------------------------------
# Key loading (no key material in output)
# ---------------------------------------------------------------------------

_VERIFICATION_KEY_PATH = Path("context/keys/orin-audit-verification.pub")


def _load_verification_key(signing_authority: str) -> bytes:
    """
    Load the Base16-encoded verification public key from context/keys/.

    The key is looked up by signing_authority. For the MVP, only the
    single "orin-audit-key-2025" key is supported.

    Args:
        signing_authority: Key identifier string.

    Returns:
        32-byte Ed25519 verification public key bytes.

    Raises:
        FileNotFoundError: If no verification key is found for the authority.
    """
    key_path = _VERIFICATION_KEY_PATH
    if not key_path.exists():
        raise FileNotFoundError(
            f"Verification key not found for authority {signing_authority!r}"
        )
    with open(key_path, "r", encoding="utf-8") as fh:
        hex_key = fh.read().strip()
    return bytes.fromhex(hex_key)


# ---------------------------------------------------------------------------
# Canonical snapshot reconstruction
# ---------------------------------------------------------------------------


def _reconstruct_canonical_bytes(record: dict[str, Any]) -> bytes:
    """
    Reconstruct the canonical snapshot bytes from a SnapshotRecord dict.

    Per WQ-239 audit_integrity_design.md §2.3.
    """
    prev_id = record.get("previous_snapshot_id")
    if prev_id is None:
        prev_id = "none"

    return (
        f"{record['snapshot_id']}\n"
        f"{record['sequence_number']}\n"
        f"{record['started_at']}\n"
        f"{record['ended_at']}\n"
        f"{record['record_count']}\n"
        f"{record['first_trace_id']}\n"
        f"{record['last_trace_id']}\n"
        f"{record['content_hash']}\n"
        f"{prev_id}\n"
        f"{record['algorithm']}\n"
        f"{record['signing_authority']}\n"
        f"{record['signed_at']}\n"
    ).encode("utf-8")


# ---------------------------------------------------------------------------
# Phase 1 — Signature Verification
# ---------------------------------------------------------------------------


def verify_signature(
    snapshot_record: dict[str, Any],
    signing_authority: str,
) -> PhaseResult:
    """
    Phase 1: Verify Ed25519 signature over canonical snapshot bytes.

    Args:
        snapshot_record: Dict representation of SnapshotRecord.
        signing_authority: Key identifier for lookup.

    Returns:
        PhaseResult for Phase 1.
    """
    try:
        public_key_bytes = _load_verification_key(signing_authority)
    except FileNotFoundError as exc:
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message=f"Verification key unavailable: {exc}",
        )

    # Deferred import
    import nacl.signing
    import nacl.exceptions

    try:
        canonical_bytes = _reconstruct_canonical_bytes(snapshot_record)
        signature_bytes = bytes.fromhex(snapshot_record["signature"])
        verify_key = nacl.signing.VerifyKey(public_key_bytes)
        verify_key.verify(canonical_bytes, signature_bytes)
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.PASS,
            message="Signature valid",
        )
    except nacl.exceptions.CryptoError:
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message="Signature verification failed — snapshot may be tampered",
        )
    except (ValueError, KeyError) as exc:
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message=f"Malformed snapshot record: {exc}",
        )


# ---------------------------------------------------------------------------
# Phase 2 — Content Hash Verification
# ---------------------------------------------------------------------------


def _compute_content_hash_from_records(records: list[dict[str, Any]]) -> str:
    """
    Compute SHA-256 content hash over canonicalized record list.

    Per WQ-239 audit_integrity_design.md §2.2.
    """
    canonical_records = [
        json.dumps(rec, sort_keys=True, ensure_ascii=True).encode("utf-8") for rec in records
    ]
    separator = b"\x00"
    return hashlib.sha256(separator.join(canonical_records)).hexdigest()


def verify_content_hash(
    snapshot_record: dict[str, Any],
    trace_events: list[dict[str, Any]],
    denial_records: list[dict[str, Any]],
) -> PhaseResult:
    """
    Phase 2: Verify content hash matches the records in the bundle.

    Args:
        snapshot_record: Dict representation of SnapshotRecord.
        trace_events: List of trace event dicts from records/trace_events.json.
        denial_records: List of denial record dicts from records/denial_records.json.

    Returns:
        PhaseResult for Phase 2.
    """
    all_records = list(trace_events) + list(denial_records)
    # Sort by (trace_id, sequence) — per §2.2
    try:
        all_records.sort(key=lambda r: (r.get("trace_id", ""), r.get("sequence", 0)))
    except TypeError:
        # If sort fails, proceed with hash as-is; verification will likely fail
        pass

    computed_hash = _compute_content_hash_from_records(all_records)
    stored_hash = snapshot_record["content_hash"]

    if computed_hash == stored_hash:
        return PhaseResult(
            phase=2,
            name="Content Hash",
            outcome=PhaseOutcome.PASS,
            message=f"Content hash matches ({len(all_records)} records)",
        )
    else:
        return PhaseResult(
            phase=2,
            name="Content Hash",
            outcome=PhaseOutcome.FAIL,
            message=(
                f"Content hash mismatch: computed={computed_hash[:16]}..., "
                f"stored={stored_hash[:16]}..."
            ),
        )


# ---------------------------------------------------------------------------
# Phase 3 — Chain Verification
# ---------------------------------------------------------------------------


def verify_chain(
    snapshot_record: dict[str, Any],
    previous_snapshot_record: dict[str, Any] | None,
) -> PhaseResult:
    """
    Phase 3: Verify snapshot chain continuity.

    Args:
        snapshot_record: Dict representation of SnapshotRecord for S[n].
        previous_snapshot_record: Dict representation of SnapshotRecord for S[n-1],
                                  or None if S[n] is the first snapshot.

    Returns:
        PhaseResult for Phase 3.
    """
    seq = snapshot_record["sequence_number"]
    prev_id = snapshot_record.get("previous_snapshot_id")

    # First snapshot in chain
    if seq == 1:
        if prev_id is not None:
            return PhaseResult(
                phase=3,
                name="Chain",
                outcome=PhaseOutcome.FAIL,
                message=f"Sequence 1 must have null previous_snapshot_id, got {prev_id!r}",
            )
        return PhaseResult(
            phase=3,
            name="Chain",
            outcome=PhaseOutcome.PASS,
            message="First snapshot in chain — chain start confirmed",
        )

    # Non-first snapshot
    if previous_snapshot_record is None:
        return PhaseResult(
            phase=3,
            name="Chain",
            outcome=PhaseOutcome.FAIL,
            message=(
                f"Snapshot S[{seq}] has previous_snapshot_id={prev_id!r} "
                "but predecessor snapshot not found in bundle set"
            ),
        )

    # Verify chain invariants
    if prev_id != previous_snapshot_record["snapshot_id"]:
        return PhaseResult(
            phase=3,
            name="Chain",
            outcome=PhaseOutcome.FAIL,
            message=(
                f"Chain break: S[{seq}].previous_snapshot_id={prev_id!r} != "
                f"S[{seq-1}].snapshot_id={previous_snapshot_record['snapshot_id']!r}"
            ),
        )

    if snapshot_record["sequence_number"] != (
        previous_snapshot_record["sequence_number"] + 1
    ):
        return PhaseResult(
            phase=3,
            name="Chain",
            outcome=PhaseOutcome.FAIL,
            message=(
                f"Sequence discontinuity: S[{seq}].sequence_number={seq} "
                f"!= S[{seq-1}].sequence_number+1="
                f"{previous_snapshot_record['sequence_number']+1}"
            ),
        )

    return PhaseResult(
        phase=3,
        name="Chain",
        outcome=PhaseOutcome.PASS,
        message=f"Chain link S[{seq-1}] -> S[{seq}] verified",
    )


# ---------------------------------------------------------------------------
# Public verification API
# ---------------------------------------------------------------------------


def verify_bundle(
    bundle_path: Path | str,
    previous_snapshot_record: dict[str, Any] | None = None,
) -> VerificationResult:
    """
    Perform three-phase verification on an export bundle.

    Phase 1: Signature verification against verification public key.
    Phase 2: Content hash verification against records in bundle.
    Phase 3: Chain verification (optional; pass previous_snapshot_record).

    Args:
        bundle_path: Path to the export_bundle.zip file.
        previous_snapshot_record: Optional SnapshotRecord dict for the
                                 preceding snapshot, for Phase 3 verification.

    Returns:
        VerificationResult with phase-level outcomes.
    """
    bundle_path = Path(bundle_path)

    if not bundle_path.exists():
        return VerificationResult(
            bundle_path=bundle_path,
            phase1=PhaseResult(1, "Signature", PhaseOutcome.FAIL, "Bundle not found"),
            phase2=PhaseResult(2, "Content Hash", PhaseOutcome.FAIL, "Bundle not found"),
            phase3=PhaseResult(3, "Chain", PhaseOutcome.FAIL, "Bundle not found"),
        )

    try:
        with zipfile.ZipFile(bundle_path, "r") as zf:
            # Load snapshot.json
            try:
                snapshot_data = json.loads(zf.read("snapshot.json"))
            except (KeyError, json.JSONDecodeError) as exc:
                return VerificationResult(
                    bundle_path=bundle_path,
                    phase1=PhaseResult(
                        1, "Signature", PhaseOutcome.FAIL,
                        f"Failed to read snapshot.json: {exc}",
                    ),
                    phase2=PhaseResult(
                        2, "Content Hash", PhaseOutcome.FAIL,
                        f"Failed to read snapshot.json: {exc}",
                    ),
                    phase3=PhaseResult(
                        3, "Chain", PhaseOutcome.FAIL,
                        f"Failed to read snapshot.json: {exc}",
                    ),
                )

            # Load records
            try:
                trace_events = json.loads(zf.read("records/trace_events.json"))
            except (KeyError, json.JSONDecodeError):
                trace_events = []

            try:
                denial_records = json.loads(zf.read("records/denial_records.json"))
            except (KeyError, json.JSONDecodeError):
                denial_records = []

    except zipfile.BadZipFile as exc:
        return VerificationResult(
            bundle_path=bundle_path,
            phase1=PhaseResult(1, "Signature", PhaseOutcome.FAIL, f"Invalid zip: {exc}"),
            phase2=PhaseResult(2, "Content Hash", PhaseOutcome.FAIL, f"Invalid zip: {exc}"),
            phase3=PhaseResult(3, "Chain", PhaseOutcome.FAIL, f"Invalid zip: {exc}"),
        )

    # Phase 1
    phase1_result = verify_signature(
        snapshot_data,
        snapshot_data.get("signing_authority", ""),
    )

    # Phase 2
    phase2_result = verify_content_hash(
        snapshot_data,
        trace_events,
        denial_records,
    )

    # Phase 3
    phase3_result = verify_chain(snapshot_data, previous_snapshot_record)

    return VerificationResult(
        bundle_path=bundle_path,
        phase1=phase1_result,
        phase2=phase2_result,
        phase3=phase3_result,
    )
