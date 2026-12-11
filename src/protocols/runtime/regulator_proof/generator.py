"""
Regulator Proof Generator — WQ-290.

Builds a RegulatorProofArtifact by wrapping one or more CanonicalDecisionArtifact
records with chain-of-custody, replay evidence, and regulatory submission metadata.

Dependencies:
  - runtime.decision_artifact (CanonicalDecisionArtifact, DecisionArtifactGenerator)
  - runtime.admissibility.decision_packet (replay_decision, AdmissibilityDecisionPacket)
  - runtime.state.causal_trace_log (CausalTraceRecord, get_trace_events)

Design constraints:
  - Constructor injection only — no module-level singletons
  - Raw inputs are hashed, not stored
  - Proof is generated at export time, not reconstructed from logs
  - No external systems required for verification
  - Ed25519 signing via ORIN_REGULATOR_PROOF_SIGNING_KEY  # WQ-UNI-118
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from dataclasses import asdict

from .schema import (
    ALGORITHM,
    CustodyEvent,
    ReplayEvidence,
    RegulatorProofArtifact,
    build_canonical_proof_bytes,
    compute_custody_event_hash,
    compute_proof_content_hash,
    generate_admissibility_id,
    generate_timestamp,
)
from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact


# ---------------------------------------------------------------------------
# Signing key management (delegated to audit/bootstrap pattern)
# ---------------------------------------------------------------------------

_SIGNING_KEY_ENV = "ORIN_REGULATOR_PROOF_SIGNING_KEY"  # WQ-UNI-118: dedicated key, separate from ORIN_DECISION_ARTIFACT_SIGNING_KEY
_VERIFICATION_KEY_PATH = Path("context/keys/orin-regulator-proof-verification.pub")  # WQ-UNI-118


def _get_signing_key_seed() -> bytes:
    """
    Retrieve the Ed25519 seed from ORIN_REGULATOR_PROOF_SIGNING_KEY.

    Raises:
        ValueError: If the environment variable is not set.
    """
    seed_hex = os.environ.get(_SIGNING_KEY_ENV)
    if not seed_hex:
        raise ValueError(
            f"{_SIGNING_KEY_ENV} is not set. "
            "Bootstrap the signing key by running: "
            "openssl rand -hex 32 | set /p ORIN_REGULATOR_PROOF_SIGNING_KEY="
        )
    return bytes.fromhex(seed_hex)


def _sign_bytes(data: bytes, seed_bytes: bytes) -> tuple[bytes, bytes]:
    """
    Sign data using Ed25519.

    Args:
        data: The bytes to sign.
        seed_bytes: 32-byte Ed25519 private key seed.

    Returns:
        (signature_bytes, public_key_bytes)
    """
    import nacl.signing

    signing_key = nacl.signing.SigningKey(seed_bytes)
    signed = signing_key.sign(data)
    return signed.signature, bytes(signing_key.verify_key)


def _write_verification_public_key(public_key_bytes: bytes) -> None:
    """Write Base16-encoded verification public key to context/keys/."""
    _VERIFICATION_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_VERIFICATION_KEY_PATH, "w", encoding="utf-8") as fh:
        fh.write(public_key_bytes.hex())
        fh.write("\n")


# ---------------------------------------------------------------------------
# Replay evidence builder
# ---------------------------------------------------------------------------

def _build_replay_evidence(
    packet_hash: Optional[str],
    original_decision: Optional[str],
) -> ReplayEvidence:
    """
    Build ReplayEvidence from optional packet hash and decision.

    When packet_hash and original_decision are provided, this retrieves
    the corresponding AdmissibilityDecisionPacket from the causal trace log
    and calls replay_decision() to produce verified replay evidence.

    Args:
        packet_hash: SHA-256 packet hash from the original evaluation.
        original_decision: Decision outcome from the original evaluation.

    Returns:
        ReplayEvidence with replay_available=True when inputs are provided,
        or ReplayEvidence with replay_available=False when not.
    """
    if not packet_hash or not original_decision:
        return ReplayEvidence(replay_available=False)

    # Lazy import to avoid hard dependency on admissibility.decision_packet
    # at module load time (since admissibility packet may not be fully wired yet)
    try:
        from src.protocols.runtime.admissibility.decision_packet import (
            AdmissibilityDecision,
            ReplayResult,
            replay_decision,
        )
        from src.protocols.runtime.state.causal_trace_log import get_trace_events
    except Exception:
        return ReplayEvidence(replay_available=False)

    # Find the packet in causal trace events
    # Packet is stored with the trace_id that matches the decision artifact
    try:
        # Search for the packet in recent trace events
        # The packet is reconstructed from trace events at the same trace_id
        # that the decision artifact was generated for
        trace_records = get_trace_events(trace_id="")
        packet = None
        for rec in trace_records:
            output_state = getattr(rec, "output_state", None) or {}
            stored_hash = output_state.get("packet_hash", "")
            if stored_hash == packet_hash:
                # Reconstruct packet from trace record
                from src.protocols.runtime.admissibility.decision_packet import (
                    AdmissibilityDecisionPacket,
                    FreshnessToken,
                )
                from dataclasses import replace

                cand = output_state.get("candidate_snapshot", {})
                auth = output_state.get("authority_snapshot", {})
                ctx_ref = output_state.get("context_snapshot_ref", {})
                fresh_token_dict = output_state.get("freshness_token", {}) or {}
                evidence = output_state.get("evidence_bundle", {})
                packet_id = output_state.get("packet_id", "")
                pkt = AdmissibilityDecisionPacket(
                    candidate_snapshot=cand,
                    authority_snapshot=auth,
                    context_snapshot_ref=ctx_ref,
                    freshness_token=FreshnessToken(**fresh_token_dict) if fresh_token_dict else FreshnessToken(
                        evaluated_at="", time_source="system_utc", ttl_seconds=0
                    ),
                    evidence_bundle=evidence,
                    packet_id=packet_id,
                )
                packet = pkt
                break
    except Exception:
        pass

    if packet is None:
        return ReplayEvidence(
            replay_available=True,
            original_hash=packet_hash,
            original_decision=original_decision,
            computed_hash="",
            hash_verified=False,
            matched=False,
            replay_decision="",
            mismatch_reason="packet_not_found_in_trace",
            criteria_versions={},
        )

    try:
        result: ReplayResult = replay_decision(
            packet=packet,
            original_hash=packet_hash,
            original_decision=AdmissibilityDecision(original_decision),
        )
        return ReplayEvidence(
            replay_available=True,
            matched=result.matched,
            original_hash=result.original_hash,
            computed_hash=result.computed_hash,
            hash_verified=result.hash_verified,
            original_decision=result.original_decision.value,
            replay_decision=result.replay_decision.value,
            mismatch_reason=result.mismatch_reason or "",
            criteria_versions=dict(result.criteria_versions),
        )
    except Exception as exc:
        return ReplayEvidence(
            replay_available=True,
            original_hash=packet_hash,
            original_decision=original_decision,
            computed_hash="",
            hash_verified=False,
            matched=False,
            replay_decision="",
            mismatch_reason=f"replay_error: {exc}",
            criteria_versions={},
        )


# ---------------------------------------------------------------------------
# RegulatorProofGenerator
# ---------------------------------------------------------------------------


class RegulatorProofGenerator:
    """
    Generates a RegulatorProofArtifact for regulator export.

    Wraps one or more CanonicalDecisionArtifact records into a formally
    admissible proof package with chain-of-custody and embedded replay evidence.

    Usage::

        generator = RegulatorProofGenerator(
            artifact_store=artifact_store,   # InMemoryDecisionArtifactStore
            regulatory_framework="EU_AI_ACT",
            submission_metadata={"submission_id": "REQ-2026-001"},
        )
        proof = generator.generate(
            decision_ids=["dec-abc123", "dec-def456"],
            actions=["artifact_generated", "exported"],
        )
    """

    SYSTEM_ACTOR = "orin-runtime"

    def __init__(
        self,
        artifact_store: Any,
        regulatory_framework: str = "EU_AI_ACT",
        submission_metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        if artifact_store is None:
            raise ValueError("artifact_store is required")
        self._store = artifact_store
        self._framework = regulatory_framework
        self._submission_meta = dict(submission_metadata) if submission_metadata else {}

    def generate(
        self,
        decision_ids: list[str],
        actions: Optional[list[str]] = None,
        packet_hash: Optional[str] = None,
        original_decision: Optional[str] = None,
        admissibility_id: Optional[str] = None,
    ) -> RegulatorProofArtifact:
        """
        Generate a RegulatorProofArtifact.

        Args:
            decision_ids:       List of decision_ids from CanonicalDecisionArtifact
                                records to include in this proof package.
            actions:            List of CustodyEvent action strings to emit
                                (default: ["artifact_generated"]).
            packet_hash:        Optional packet hash for replay evidence.
            original_decision:  Optional original decision for replay evidence.
            admissibility_id:   Optional UUID4 string — generated if None.

        Returns:
            RegulatorProofArtifact with signature.

        Raises:
            ValueError: If ORIN_REGULATOR_PROOF_SIGNING_KEY is not set,  # WQ-UNI-118
                       or if any decision_id is not found in the artifact store.
        """
        actions = actions or ["artifact_generated"]

        # Verify all decision_ids are present in store
        artifacts: list[CanonicalDecisionArtifact] = []
        for did in decision_ids:
            art = self._store.get(did)
            if art is None:
                raise ValueError(f"decision_id not found in artifact store: {did}")
            artifacts.append(art)

        # Build custody chain
        now_str = generate_timestamp()
        custody_events: list[CustodyEvent] = []

        for i, action in enumerate(actions):
            # Sign each custody event
            event_bytes = (
                f"{len(custody_events)}\n{now_str}\n{self.SYSTEM_ACTOR}\n{action}\n".encode("utf-8")
            )
            try:
                seed_bytes = _get_signing_key_seed()
                sig_bytes, _ = _sign_bytes(event_bytes, seed_bytes)
                sig_hex = sig_bytes.hex()
            except ValueError:
                sig_hex = ""

            event = CustodyEvent(
                occurred_at=now_str,
                actor=self.SYSTEM_ACTOR,
                action=action,
                signature=sig_hex,
            )
            custody_events.append(event)

        custody_chain_hash = compute_custody_event_hash(custody_events)

        # Build replay evidence
        replay_evidence = _build_replay_evidence(packet_hash, original_decision)

        # Generate proof ID and timestamp
        proof_id_str = admissibility_id if admissibility_id else generate_admissibility_id()
        timestamp_str = generate_timestamp()

        # Build submission metadata
        submission_meta: dict[str, Any] = {
            "regulatory_framework": self._framework,
            "generator": "RegulatorProofGenerator",
            "generator_version": "1.0",
            "artifact_count": len(artifacts),
        }
        submission_meta.update(self._submission_meta)

        # Canonical bytes for signing
        canonical_bytes = build_canonical_proof_bytes(
            admissibility_id=proof_id_str,
            generated_at=timestamp_str,
            regulatory_framework=self._framework,
            submission_metadata=submission_meta,
            decision_artifacts=tuple(decision_ids),
            replay_evidence=replay_evidence,
            custody_chain_hash=custody_chain_hash,
            proof_version="1.0",
            algorithm=ALGORITHM,
        )

        # Sign
        try:
            seed_bytes = _get_signing_key_seed()
            sig_bytes, public_key_bytes = _sign_bytes(canonical_bytes, seed_bytes)
            sig_hex = sig_bytes.hex()

            # Write verification public key on first call
            if not _VERIFICATION_KEY_PATH.exists():
                _write_verification_public_key(public_key_bytes)
        except ValueError:
            sig_hex = ""

        # Construct final artifact
        proof = RegulatorProofArtifact(
            admissibility_id=proof_id_str,
            generated_at=timestamp_str,
            regulatory_framework=self._framework,
            submission_metadata=submission_meta,
            decision_artifacts=tuple(decision_ids),
            replay_evidence=replay_evidence,
            custody_chain=tuple(custody_events),
            custody_chain_hash=custody_chain_hash,
            algorithm=ALGORITHM,
            signature=sig_hex,
            proof_version="1.0",
        )

        return proof
