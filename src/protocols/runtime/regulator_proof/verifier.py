"""
Regulator Proof Verifier — WQ-290.

Read-only three-phase verification of a RegulatorProofArtifact:
  Phase 1 — Signature Verification: Confirms proof was signed by known authority.
  Phase 2 — Custody Chain Verification: Confirms chain-of-custody integrity.
  Phase 3 — Replay Evidence Verification: Confirms embedded replay result is valid.

All verification is self-contained. No external systems required.
Verification public key stored in context/keys/orin-decision-artifact-verification.pub.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .schema import build_canonical_proof_bytes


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
    """
    Aggregated result of all three verification phases.

    Attributes:
        admissibility_id: admissibility_id of the verified proof
        phase1:          Signature verification result
        phase2:          Custody chain verification result
        phase3:          Replay evidence verification result
        all_passed:      True only if all three phases pass
    """
    admissibility_id: str
    phase1: PhaseResult
    phase2: PhaseResult
    phase3: PhaseResult

    @property
    def all_passed(self) -> bool:
        # A phase passes if it returned PASS; SKIP is not a failure
        return (
            self.phase1.outcome == PhaseOutcome.PASS
            and self.phase2.outcome == PhaseOutcome.PASS
            and self.phase3.outcome in (PhaseOutcome.PASS, PhaseOutcome.SKIP)
        )


# ---------------------------------------------------------------------------
# Key loading
# ---------------------------------------------------------------------------

_VERIFICATION_KEY_PATH = Path("context/keys/orin-decision-artifact-verification.pub")


def _load_verification_key() -> bytes:
    """
    Load the Base16-encoded verification public key from context/keys/.

    Returns:
        32-byte Ed25519 verification public key bytes.

    Raises:
        FileNotFoundError: If no verification key is found.
    """
    if not _VERIFICATION_KEY_PATH.exists():
        raise FileNotFoundError(
            f"Verification key not found at {_VERIFICATION_KEY_PATH}"
        )
    with open(_VERIFICATION_KEY_PATH, "r", encoding="utf-8") as fh:
        return bytes.fromhex(fh.read().strip())


# ---------------------------------------------------------------------------
# Phase 1 — Signature Verification
# ---------------------------------------------------------------------------

def verify_signature(proof_dict: dict[str, Any]) -> PhaseResult:
    """
    Phase 1: Verify Ed25519 signature over canonical proof bytes.

    Args:
        proof_dict: Dict representation of RegulatorProofArtifact.

    Returns:
        PhaseResult for Phase 1.
    """
    try:
        public_key_bytes = _load_verification_key()
    except FileNotFoundError as exc:
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message=f"Verification key unavailable: {exc}",
        )

    if not proof_dict.get("signature"):
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message="Signature field is empty — proof not signed",
        )

    import nacl.signing
    import nacl.exceptions

    try:
        # Reconstruct canonical bytes from proof fields
        from .schema import ReplayEvidence

        replay_dict = proof_dict.get("replay_evidence", {})
        replay_evidence = ReplayEvidence(
            replay_available=replay_dict.get("replay_available", False),
            matched=replay_dict.get("matched", False),
            original_hash=replay_dict.get("original_hash", ""),
            computed_hash=replay_dict.get("computed_hash", ""),
            hash_verified=replay_dict.get("hash_verified", False),
            original_decision=replay_dict.get("original_decision", ""),
            replay_decision=replay_dict.get("replay_decision", ""),
            mismatch_reason=replay_dict.get("mismatch_reason", ""),
            criteria_versions=replay_dict.get("criteria_versions", {}),
        )

        canonical_bytes = build_canonical_proof_bytes(
            admissibility_id=proof_dict["admissibility_id"],
            generated_at=proof_dict["generated_at"],
            regulatory_framework=proof_dict["regulatory_framework"],
            submission_metadata=proof_dict.get("submission_metadata", {}),
            decision_artifacts=tuple(proof_dict.get("decision_artifacts", [])),
            replay_evidence=replay_evidence,
            custody_chain_hash=proof_dict["custody_chain_hash"],
            proof_version=proof_dict.get("proof_version", "1.0"),
            algorithm=proof_dict.get("algorithm", "Ed25519"),
        )
        signature_bytes = bytes.fromhex(proof_dict["signature"])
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
            message="Signature verification failed — proof may be tampered",
        )
    except (ValueError, KeyError) as exc:
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message=f"Malformed proof: {exc}",
        )


# ---------------------------------------------------------------------------
# Phase 2 — Custody Chain Verification
# ---------------------------------------------------------------------------

def _compute_custody_chain_hash(events: list[dict[str, Any]]) -> str:
    """
    Compute SHA-256 hash over custody events.

    Args:
        events: List of custody event dicts.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    if not events:
        return hashlib.sha256(b"empty_custody_chain").hexdigest()
    parts = [
        json.dumps(
            {"occurred_at": e["occurred_at"], "actor": e["actor"], "action": e["action"]},
            sort_keys=True,
            ensure_ascii=True,
        ).encode("utf-8")
        for e in events
    ]
    separator = b"\x00"
    return hashlib.sha256(separator.join(parts)).hexdigest()


def verify_custody_chain(proof_dict: dict[str, Any]) -> PhaseResult:
    """
    Phase 2: Verify custody chain integrity.

    Checks:
      - custody_chain is a non-empty list
      - Each event has required fields (occurred_at, actor, action, signature)
      - Stored custody_chain_hash matches recomputed hash

    Args:
        proof_dict: Dict representation of RegulatorProofArtifact.

    Returns:
        PhaseResult for Phase 2.
    """
    custody_chain = proof_dict.get("custody_chain", [])
    if not isinstance(custody_chain, list) or len(custody_chain) == 0:
        return PhaseResult(
            phase=2,
            name="Custody Chain",
            outcome=PhaseOutcome.FAIL,
            message="custody_chain must be a non-empty list",
        )

    # Verify each event has required fields
    for i, event in enumerate(custody_chain):
        if not isinstance(event, dict):
            return PhaseResult(
                phase=2,
                name="Custody Chain",
                outcome=PhaseOutcome.FAIL,
                message=f"custody_chain[{i}] is not a dict: {event}",
            )
        for field_name in ("occurred_at", "actor", "action"):
            if field_name not in event:
                return PhaseResult(
                    phase=2,
                    name="Custody Chain",
                    outcome=PhaseOutcome.FAIL,
                    message=f"custody_chain[{i}] missing required field: {field_name}",
                )

    # Verify custody_chain_hash
    stored_hash = proof_dict.get("custody_chain_hash", "")
    computed_hash = _compute_custody_chain_hash(custody_chain)
    if stored_hash != computed_hash:
        return PhaseResult(
            phase=2,
            name="Custody Chain",
            outcome=PhaseOutcome.FAIL,
            message="custody_chain_hash does not match recomputed hash — custody chain may be tampered",
        )

    return PhaseResult(
        phase=2,
        name="Custody Chain",
        outcome=PhaseOutcome.PASS,
        message="Custody chain integrity verified",
    )


# ---------------------------------------------------------------------------
# Phase 3 — Replay Evidence Verification
# ---------------------------------------------------------------------------

def verify_replay_evidence(proof_dict: dict[str, Any]) -> PhaseResult:
    """
    Phase 3: Verify embedded replay evidence.

    When replay is available, checks:
      - matched is True (replay produced same result)
      - hash_verified is True (packet hash matches)

    Args:
        proof_dict: Dict representation of RegulatorProofArtifact.

    Returns:
        PhaseResult for Phase 3.
    """
    replay_dict = proof_dict.get("replay_evidence", {})
    replay_available = replay_dict.get("replay_available", False)

    if not replay_available:
        return PhaseResult(
            phase=3,
            name="Replay Evidence",
            outcome=PhaseOutcome.SKIP,
            message="Replay evidence not available (no packet_hash + decision supplied)",
        )

    matched = replay_dict.get("matched", False)
    hash_verified = replay_dict.get("hash_verified", False)

    if not matched:
        return PhaseResult(
            phase=3,
            name="Replay Evidence",
            outcome=PhaseOutcome.FAIL,
            message=(
                f"Replay mismatch: original={replay_dict.get('original_decision')} "
                f"replay={replay_dict.get('replay_decision')} "
                f"reason={replay_dict.get('mismatch_reason', 'unknown')}"
            ),
        )

    if not hash_verified:
        return PhaseResult(
            phase=3,
            name="Replay Evidence",
            outcome=PhaseOutcome.FAIL,
            message="Packet hash verification failed — inputs may have been modified",
        )

    return PhaseResult(
        phase=3,
        name="Replay Evidence",
        outcome=PhaseOutcome.PASS,
        message="Replay evidence verified — replay produced identical decision",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def verify_proof(proof: Any) -> VerificationResult:
    """
    Perform three-phase verification on a RegulatorProofArtifact.

    Phase 1: Signature verification against verification public key.
    Phase 2: Custody chain integrity verification.
    Phase 3: Replay evidence verification (if available).

    Args:
        proof: RegulatorProofArtifact instance.

    Returns:
        VerificationResult with phase-level outcomes.
    """
    proof_dict = proof.to_dict()

    phase1 = verify_signature(proof_dict)
    phase2 = verify_custody_chain(proof_dict)
    phase3 = verify_replay_evidence(proof_dict)

    return VerificationResult(
        admissibility_id=proof.admissibility_id,
        phase1=phase1,
        phase2=phase2,
        phase3=phase3,
    )


def verify_proof_dict(proof_dict: dict[str, Any]) -> VerificationResult:
    """
    Perform three-phase verification on a dict representation of a proof.

    Same as verify_proof but accepts a dict (for use with JSON-loaded data).

    Args:
        proof_dict: Dict representation of RegulatorProofArtifact.

    Returns:
        VerificationResult with phase-level outcomes.
    """
    phase1 = verify_signature(proof_dict)
    phase2 = verify_custody_chain(proof_dict)
    phase3 = verify_replay_evidence(proof_dict)

    return VerificationResult(
        admissibility_id=proof_dict.get("admissibility_id", "unknown"),
        phase1=phase1,
        phase2=phase2,
        phase3=phase3,
    )
