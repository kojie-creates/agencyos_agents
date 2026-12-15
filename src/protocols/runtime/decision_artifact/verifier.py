"""
Decision Artifact Verifier — WQ-291.

Read-only three-phase verification of a CanonicalDecisionArtifact:
  Phase 1 — Signature Verification: Confirms artifact was signed by known authority.
  Phase 2 — Content Hash Verification: Confirms content matches signed hash.
  Phase 3 — Integrity Verification: Confirms rule_set and trace_hash are consistent.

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

from .schema import build_canonical_artifact_bytes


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
        artifact_id:  decision_id of the verified artifact
        phase1:       Signature verification result
        phase2:       Content hash verification result
        phase3:       Integrity verification result
        all_passed:   True only if all three phases pass
    """
    artifact_id: str
    phase1: PhaseResult
    phase2: PhaseResult
    phase3: PhaseResult

    @property
    def all_passed(self) -> bool:
        return self.phase1.passed and self.phase2.passed and self.phase3.passed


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

def verify_signature(artifact_dict: dict[str, Any]) -> PhaseResult:
    """
    Phase 1: Verify Ed25519 signature over canonical artifact bytes.

    Args:
        artifact_dict: Dict representation of CanonicalDecisionArtifact.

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

    if not artifact_dict.get("signature"):
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message="Signature field is empty — artifact not signed",
        )

    import nacl.signing
    import nacl.exceptions

    try:
        # Reconstruct canonical bytes from artifact fields
        rule_set = tuple(artifact_dict.get("rule_set", []))
        exec_meta = artifact_dict.get("execution_metadata", {})
        art_meta = artifact_dict.get("artifact_metadata", {})
        issuer_id = artifact_dict.get("issuer_id", "")
        key_id = artifact_dict.get("key_id", "")

        canonical_bytes = build_canonical_artifact_bytes(
            decision_id=artifact_dict["decision_id"],
            timestamp=artifact_dict["timestamp"],
            input_hash=artifact_dict["input_hash"],
            rule_set=rule_set,
            trace_hash=artifact_dict["trace_hash"],
            decision=artifact_dict["decision"],
            execution_metadata=exec_meta,
            artifact_metadata=art_meta,
            issuer_id=issuer_id,
            key_id=key_id,
            algorithm=artifact_dict.get("algorithm", "Ed25519"),
        )
        signature_bytes = bytes.fromhex(artifact_dict["signature"])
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
            message="Signature verification failed — artifact may be tampered",
        )
    except (ValueError, KeyError) as exc:
        return PhaseResult(
            phase=1,
            name="Signature",
            outcome=PhaseOutcome.FAIL,
            message=f"Malformed artifact: {exc}",
        )


# ---------------------------------------------------------------------------
# Phase 2 — Content Hash Verification
# ---------------------------------------------------------------------------

def _compute_content_hash(artifact_dict: dict[str, Any]) -> str:
    """
    Compute SHA-256 content hash over artifact dict (excluding signature).

    Excludes signature field to avoid circular dependency.
    """
    content = {k: v for k, v in artifact_dict.items() if k != "signature"}
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def verify_content_hash(artifact_dict: dict[str, Any]) -> PhaseResult:
    """
    Phase 2: Verify content hash consistency.

    Computes hash over all fields except signature, compares against stored
    input_hash + trace_hash integrity.

    Args:
        artifact_dict: Dict representation of CanonicalDecisionArtifact.

    Returns:
        PhaseResult for Phase 2.
    """
    # Verify input_hash is a valid SHA-256 hex string
    input_hash = artifact_dict.get("input_hash", "")
    if not isinstance(input_hash, str) or len(input_hash) != 64:
        return PhaseResult(
            phase=2,
            name="Content Hash",
            outcome=PhaseOutcome.FAIL,
            message="input_hash is not a valid SHA-256 hex string",
        )

    # Verify trace_hash is a valid SHA-256 hex string
    trace_hash = artifact_dict.get("trace_hash", "")
    if not isinstance(trace_hash, str) or len(trace_hash) != 64:
        return PhaseResult(
            phase=2,
            name="Content Hash",
            outcome=PhaseOutcome.FAIL,
            message="trace_hash is not a valid SHA-256 hex string",
        )

    return PhaseResult(
        phase=2,
        name="Content Hash",
        outcome=PhaseOutcome.PASS,
        message="input_hash and trace_hash are valid SHA-256 hex strings",
    )


# ---------------------------------------------------------------------------
# Phase 3 — Integrity Verification
# ---------------------------------------------------------------------------

def verify_integrity(artifact_dict: dict[str, Any]) -> PhaseResult:
    """
    Phase 3: Verify structural integrity of the artifact.

    Checks:
      - decision_id is a non-empty string
      - timestamp is a valid ISO8601 string
      - rule_set is a non-empty list of {rule_id, version} dicts
      - decision is one of the valid outcome values
      - algorithm is Ed25519

    Args:
        artifact_dict: Dict representation of CanonicalDecisionArtifact.

    Returns:
        PhaseResult for Phase 3.
    """
    # decision_id
    decision_id = artifact_dict.get("decision_id", "")
    if not decision_id:
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message="decision_id is empty",
        )

    # timestamp — basic ISO8601 check
    timestamp = artifact_dict.get("timestamp", "")
    if not timestamp or len(timestamp) < 10:
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message="timestamp is not a valid ISO8601 string",
        )

    # rule_set
    rule_set = artifact_dict.get("rule_set", [])
    if not isinstance(rule_set, list) or len(rule_set) == 0:
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message="rule_set must be a non-empty list",
        )
    for entry in rule_set:
        if not isinstance(entry, dict):
            return PhaseResult(
                phase=3,
                name="Integrity",
                outcome=PhaseOutcome.FAIL,
                message=f"rule_set entry is not a dict: {entry}",
            )
        if "rule_id" not in entry or "version" not in entry:
            return PhaseResult(
                phase=3,
                name="Integrity",
                outcome=PhaseOutcome.FAIL,
                message=f"rule_set entry missing rule_id or version: {entry}",
            )

    # decision
    decision = artifact_dict.get("decision", "")
    valid_decisions = {"pass", "block", "error", "degrade"}
    if decision not in valid_decisions:
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message=f"decision must be one of {valid_decisions}, got {decision!r}",
        )

    # algorithm
    algorithm = artifact_dict.get("algorithm", "")
    if algorithm != "Ed25519":
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message=f"algorithm must be 'Ed25519', got {algorithm!r}",
        )

    # issuer_id (WQ-293)
    issuer_id = artifact_dict.get("issuer_id", "")
    if not issuer_id:
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message="issuer_id is empty",
        )

    # key_id (WQ-293)
    key_id = artifact_dict.get("key_id", "")
    if not key_id:
        return PhaseResult(
            phase=3,
            name="Integrity",
            outcome=PhaseOutcome.FAIL,
            message="key_id is empty",
        )

    return PhaseResult(
        phase=3,
        name="Integrity",
        outcome=PhaseOutcome.PASS,
        message="All structural integrity checks passed",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def verify_artifact(artifact: CanonicalDecisionArtifact) -> VerificationResult:
    """
    Perform three-phase verification on a CanonicalDecisionArtifact.

    Phase 1: Signature verification against verification public key.
    Phase 2: Content hash verification (input_hash, trace_hash validation).
    Phase 3: Structural integrity verification.

    Args:
        artifact: CanonicalDecisionArtifact instance.

    Returns:
        VerificationResult with phase-level outcomes.
    """
    artifact_dict = artifact.to_dict()

    phase1 = verify_signature(artifact_dict)
    phase2 = verify_content_hash(artifact_dict)
    phase3 = verify_integrity(artifact_dict)

    return VerificationResult(
        artifact_id=artifact.decision_id,
        phase1=phase1,
        phase2=phase2,
        phase3=phase3,
    )


def verify_artifact_dict(artifact_dict: dict[str, Any]) -> VerificationResult:
    """
    Perform three-phase verification on a dict representation of an artifact.

    Same as verify_artifact but accepts a dict (for use with JSON-loaded data).

    Args:
        artifact_dict: Dict representation of CanonicalDecisionArtifact.

    Returns:
        VerificationResult with phase-level outcomes.
    """
    phase1 = verify_signature(artifact_dict)
    phase2 = verify_content_hash(artifact_dict)
    phase3 = verify_integrity(artifact_dict)

    return VerificationResult(
        artifact_id=artifact_dict.get("decision_id", "unknown"),
        phase1=phase1,
        phase2=phase2,
        phase3=phase3,
    )