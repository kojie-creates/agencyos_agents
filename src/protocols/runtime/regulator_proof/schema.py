"""
RegulatorProofArtifact schema — WQ-290.

Wraps one or more CanonicalDecisionArtifact (WQ-291) records into a
regulator-ready, formally admissible proof package with chain-of-custody,
replay evidence, and regulatory submission metadata.

Design authority: WQ-290 architect structural design.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


# ---------------------------------------------------------------------------
# Algorithm constant
# ---------------------------------------------------------------------------

ALGORITHM = "Ed25519"


# ---------------------------------------------------------------------------
# Chain-of-custody
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CustodyEvent:
    """
    Single entry in the append-only chain of custody.

    Fields:
        occurred_at:       ISO8601 UTC timestamp of this custody event.
        actor:             Identifier of the system or human that acted.
        action:            Description of the action taken (e.g. "artifact_generated",
                           "exported", "verified", "transmitted").
        signature:          Ed25519 hex signature over canonical custody bytes.
                           Provides tamper evidence for the custody log itself.
    """

    occurred_at: str
    actor: str
    action: str
    signature: str = ""


def build_canonical_custody_bytes(
    occurred_at: str,
    actor: str,
    action: str,
    sequence: int,
) -> bytes:
    """
    Compute canonical byte string for a custody event signature.

    Format: {sequence}\n{occurred_at}\n{actor}\n{action}\n
    """
    return f"{sequence}\n{occurred_at}\n{actor}\n{action}\n".encode("utf-8")


def compute_custody_event_hash(events: list[CustodyEvent]) -> str:
    """
    Compute a SHA-256 hash over the full custody chain.

    Used to bind the artifact to its custody history. Each event's signature
    covers its own canonical bytes; the chain hash binds them together.

    Args:
        events: List of CustodyEvent in insertion order.

    Returns:
        Lowercase hex SHA-256 digest of the serialized event sequence.
    """
    if not events:
        return hashlib.sha256(b"empty_custody_chain").hexdigest()
    parts = [
        json.dumps(
            {"occurred_at": e.occurred_at, "actor": e.actor, "action": e.action},
            sort_keys=True,
            ensure_ascii=True,
        ).encode("utf-8")
        for e in events
    ]
    separator = b"\x00"
    return hashlib.sha256(separator.join(parts)).hexdigest()


# ---------------------------------------------------------------------------
# Replay evidence (embedded from replay_decision)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReplayEvidence:
    """
    Embedded replay result per WQ-290 replay capability.

    Fields:
        replay_available:  True when a packet_hash + decision was supplied
                           and replay was executed.
        matched:           True when replay produced identical decision.
        original_hash:     Packet content hash supplied at replay time.
        computed_hash:     Packet hash recomputed during replay.
        hash_verified:     True when original_hash == computed_hash.
        original_decision: Decision outcome from the original evaluation.
        replay_decision:   Decision outcome from the replay evaluation.
        mismatch_reason:   Reason for divergence when matched=False.
        criteria_versions: dict mapping criterion_id -> version used in replay.
    """

    replay_available: bool = False
    matched: bool = False
    original_hash: str = ""
    computed_hash: str = ""
    hash_verified: bool = False
    original_decision: str = ""
    replay_decision: str = ""
    mismatch_reason: str = ""
    criteria_versions: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "replay_available": self.replay_available,
            "matched": self.matched,
            "original_hash": self.original_hash,
            "computed_hash": self.computed_hash,
            "hash_verified": self.hash_verified,
            "original_decision": self.original_decision,
            "replay_decision": self.replay_decision,
            "mismatch_reason": self.mismatch_reason,
            "criteria_versions": dict(self.criteria_versions),
        }


# ---------------------------------------------------------------------------
# RegulatorProofArtifact
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RegulatorProofArtifact:
    """
    WQ-290 — Formal Admissibility Proof Artifact for regulator export.

    Wraps one or more CanonicalDecisionArtifact records into a
    regulator-ready, independently verifiable proof package.

    Design decisions:
      - Always contains at least one CanonicalDecisionArtifact (decision_id)
      - Chain of custody is append-only; each event is individually signed
      - Replay evidence is embedded when a packet_hash + decision is supplied
      - regulatory_framework field allows multiple frameworks per artifact
      - Sensitive inputs are never stored raw (only as hashes)
      - No external systems required for verification

    Fields:
        admissibility_id:    UUID4 string, globally unique per proof package.
        generated_at:         ISO8601 UTC, set at proof generation time.
        regulatory_framework: Identifier of the regulatory framework this proof
                              satisfies (e.g. "EU_AI_ACT", "GDPR", "SOX").
        submission_metadata:  Regulator-specific submission context.
        decision_artifacts:   One or more CanonicalDecisionArtifact decision_ids
                              that are the subject of this proof.
        replay_evidence:      Embedded ReplayEvidence when replay was performed.
        custody_chain:        Append-only list of CustodyEvent entries.
        custody_chain_hash:   SHA-256 hash binding the full custody chain.
        algorithm:            Signing algorithm ("Ed25519").
        signature:             Hex-encoded Ed25519 signature over canonical bytes.
        proof_version:         Schema version for this proof artifact ("1.0").
    """

    admissibility_id: str
    generated_at: str
    regulatory_framework: str
    submission_metadata: dict[str, Any]
    decision_artifacts: tuple[str, ...]   # decision_id references
    replay_evidence: ReplayEvidence
    custody_chain: tuple[CustodyEvent, ...]
    custody_chain_hash: str
    algorithm: str
    signature: str
    proof_version: str = "1.0"

    def __post_init__(self) -> None:
        """Coerce dict inputs to proper dataclass types for frozen dataclass compatibility."""
        # ReplayEvidence: dict -> ReplayEvidence
        if isinstance(self.replay_evidence, dict):
            object.__setattr__(
                self,
                "replay_evidence",
                ReplayEvidence(
                    replay_available=self.replay_evidence.get("replay_available", False),
                    matched=self.replay_evidence.get("matched", False),
                    original_hash=self.replay_evidence.get("original_hash", ""),
                    computed_hash=self.replay_evidence.get("computed_hash", ""),
                    hash_verified=self.replay_evidence.get("hash_verified", False),
                    original_decision=self.replay_evidence.get("original_decision", ""),
                    replay_decision=self.replay_evidence.get("replay_decision", ""),
                    mismatch_reason=self.replay_evidence.get("mismatch_reason", ""),
                    criteria_versions=self.replay_evidence.get("criteria_versions", {}),
                ),
            )
        # CustodyEvent: dict -> CustodyEvent
        if self.custody_chain:
            coerced = []
            for e in self.custody_chain:
                if isinstance(e, dict):
                    coerced.append(
                        CustodyEvent(
                            occurred_at=e.get("occurred_at", ""),
                            actor=e.get("actor", ""),
                            action=e.get("action", ""),
                            signature=e.get("signature", ""),
                        )
                    )
                else:
                    coerced.append(e)
            object.__setattr__(self, "custody_chain", tuple(coerced))

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        replay_ev = (
            self.replay_evidence.to_dict()
            if hasattr(self.replay_evidence, "to_dict")
            else dict(self.replay_evidence)
        )
        custody_chain_list = []
        for e in self.custody_chain:
            if hasattr(e, "__dataclass_fields__"):
                custody_chain_list.append(asdict(e))
            else:
                custody_chain_list.append(dict(e))
        return {
            "admissibility_id": self.admissibility_id,
            "generated_at": self.generated_at,
            "regulatory_framework": self.regulatory_framework,
            "submission_metadata": dict(self.submission_metadata),
            "decision_artifacts": list(self.decision_artifacts),
            "replay_evidence": replay_ev,
            "custody_chain": custody_chain_list,
            "custody_chain_hash": self.custody_chain_hash,
            "algorithm": self.algorithm,
            "signature": self.signature,
            "proof_version": self.proof_version,
        }

    @property
    def is_signed(self) -> bool:
        """True when signature is present and non-empty."""
        return bool(self.signature)

    def for_export(self) -> dict[str, Any]:
        """
        Return an export-ready dict with computed integrity fields.

        Includes a content_hash for external verification without signature check.
        """
        d = self.to_dict()
        d["content_hash"] = compute_proof_content_hash(self.to_dict())
        return d


# ---------------------------------------------------------------------------
# Canonical bytes construction (for signing)
# ---------------------------------------------------------------------------

def build_canonical_proof_bytes(
    admissibility_id: str,
    generated_at: str,
    regulatory_framework: str,
    submission_metadata: dict[str, Any],
    decision_artifacts: tuple[str, ...],
    replay_evidence: ReplayEvidence,
    custody_chain_hash: str,
    proof_version: str,
    algorithm: str,
) -> bytes:
    """
    Compute canonical byte string over which Ed25519 signature is computed.

    Format per WQ-290 architect design:
      - Fields in declaration order
      - Each field terminated by a single newline
      - dicts serialized as JSON with sorted keys
      - decision_artifacts sorted by decision_id
      - custody_chain_hash is already a hex string
    """
    meta_json = json.dumps(submission_metadata, sort_keys=True, ensure_ascii=True)
    artifacts_json = json.dumps(sorted(decision_artifacts), sort_keys=True, ensure_ascii=True)
    replay_dict = replay_evidence.to_dict()
    replay_json = json.dumps(replay_dict, sort_keys=True, ensure_ascii=True)

    return (
        f"{admissibility_id}\n"
        f"{generated_at}\n"
        f"{regulatory_framework}\n"
        f"{meta_json}\n"
        f"{artifacts_json}\n"
        f"{replay_json}\n"
        f"{custody_chain_hash}\n"
        f"{proof_version}\n"
        f"{algorithm}\n"
    ).encode("utf-8")


# ---------------------------------------------------------------------------
# Content hash computation
# ---------------------------------------------------------------------------

def compute_proof_content_hash(proof_dict: dict[str, Any]) -> str:
    """
    Compute SHA-256 content hash over a proof artifact dict.

    Used for external verification where signature may not be available.
    Excludes signature to avoid circular dependency.

    Args:
        proof_dict: Dict representation of RegulatorProofArtifact.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    content = {k: v for k, v in proof_dict.items() if k != "signature"}
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def generate_admissibility_id() -> str:
    """Generate a new UUID v4 for a regulator proof artifact."""
    return str(uuid.uuid4())


def generate_timestamp() -> str:
    """Return current UTC timestamp in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()
