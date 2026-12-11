"""
Decision Artifact Generator — WQ-291.

Generates a CanonicalDecisionArtifact at the moment of governance decision.
Uses SHA-256 for content hashing, Ed25519 for signing.

Dependencies: runtime.snapshot (SystemStateSnapshot), runtime.evidence (NormalizedEvent),
              runtime.state.causal_trace_log (CausalTraceRecord), runtime.rule_engine.version_store.

Design constraints:
  - Constructor injection only — no module-level singletons
  - Raw inputs are hashed, not stored
  - Artifact is generated at decision time, not reconstructed from logs
  - Must not depend on external systems for verification
  - Must remain backward compatible with existing schema
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from dataclasses import asdict

from .schema import (
    ALGORITHM,
    SIGNING_AUTHORITY,
    CURRENT_KEY_ID,
    CanonicalDecisionArtifact,
    build_canonical_artifact_bytes,
    compute_input_hash,
    compute_trace_hash,
    generate_decision_id,
    generate_timestamp,
)
from src.protocols.runtime.state.causal_trace_log import get_trace_events


# ---------------------------------------------------------------------------
# Signing key management (delegated to audit/bootstrap pattern)
# ---------------------------------------------------------------------------

_SIGNING_KEY_ENV = "ORIN_DECISION_ARTIFACT_SIGNING_KEY"
_SIGNING_KEY_CONFIG = Path("runtime/keys/orin-decision-artifact-signing.key")
_VERIFICATION_KEY_PATH = Path("context/keys/orin-decision-artifact-verification.pub")


def _get_signing_key_seed() -> bytes:
    """
    Retrieve the Ed25519 seed from the ORIN_DECISION_ARTIFACT_SIGNING_KEY
    environment variable.

    Returns:
        32-byte Ed25519 seed encoded in Base16 (hex).

    Raises:
        ValueError: If the environment variable is not set.
    """
    seed_hex = os.environ.get(_SIGNING_KEY_ENV)
    if not seed_hex:
        raise ValueError(
            f"{_SIGNING_KEY_ENV} is not set. "
            "Bootstrap the signing key by running: "
            "openssl rand -hex 32 | set /p ORIN_DECISION_ARTIFACT_SIGNING_KEY="
        )
    return bytes.fromhex(seed_hex)


def _write_verification_public_key(public_key_bytes: bytes) -> None:
    """
    Write the Base16-encoded verification public key to context/keys/.

    This is a committed key — write once at key bootstrap time.
    """
    _VERIFICATION_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_VERIFICATION_KEY_PATH, "w", encoding="utf-8") as fh:
        fh.write(public_key_bytes.hex())
        fh.write("\n")


# ---------------------------------------------------------------------------
# Signing interface
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# ArtifactGenerator
# ---------------------------------------------------------------------------


class DecisionArtifactGenerator:
    """
    Generates a CanonicalDecisionArtifact at the moment of governance decision.

    Constructor args:
        version_store:  An instance of ``runtime.rule_engine.version_store.RuleVersionStore``.
                        Used to enumerate active rule versions for the artifact's rule_set.
                        Must not be None.
        snapshot_store: An instance of ``InMemorySnapshotStore`` or compatible.
                        Used to retrieve the decision point snapshot if available.
                        May be None (rule_set will be derived directly from version_store).
        event_log:      Not used by artifact generator directly; trace records are
                        retrieved via ``get_trace_events()`` from causal_trace_log.
        environment_metadata: Extra runtime context (host, git_sha, model_host, etc.)
                              passed through to artifact's execution_metadata.
        extra_metadata: Additional artifact_metadata fields (generator version, etc.)

    Usage::

        generator = DecisionArtifactGenerator(
            version_store=version_store,
            snapshot_store=snapshot_store,
            environment_metadata={"host": "prod-1", "git_sha": "abc123"},
        )
        artifact = generator.generate(
            decision_id="dec-abc123",   # optional — generated if None
            raw_inputs={"user_id": "u1", "action": "publish"},
            trace_id="trace_1_1",
            decision_outcome="pass",
            extra_metadata={"rule_count": 3},
        )
    """

    def __init__(
        self,
        version_store: Any,
        snapshot_store: Optional[Any] = None,
        event_log: Optional[Any] = None,
        environment_metadata: Optional[dict[str, Any]] = None,
        extra_metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        if version_store is None:
            raise ValueError("version_store is required")
        self._version_store = version_store
        self._snapshot_store = snapshot_store
        self._environment_metadata = dict(environment_metadata) if environment_metadata else {}
        self._extra_metadata = dict(extra_metadata) if extra_metadata else {}

    def generate(
        self,
        raw_inputs: dict[str, Any],
        trace_id: str,
        decision_outcome: str,
        decision_id: Optional[str] = None,
        extra_metadata: Optional[dict[str, Any]] = None,
        document_refs: Optional[dict[str, Any]] = None,
    ) -> CanonicalDecisionArtifact:
        """
        Generate a CanonicalDecisionArtifact for a governance decision.

        Phase 1: Gather decision context (rule versions, trace records, snapshot).
        Phase 2: Compute hashes (input_hash, trace_hash).
        Phase 3: Build artifact and sign.

        Args:
            raw_inputs:        Arbitrary input dict — hashed, never stored raw.
            trace_id:          Causal trace identifier for this decision.
            decision_outcome:  Decision verdict (pass | block | error | degrade).
            decision_id:       Optional UUID4 string — generated if None.
            extra_metadata:    Additional artifact_metadata fields merged into
                               the generated artifact's artifact_metadata.
            document_refs:     Optional dict of document references (WQ-UNI-492).

        Returns:
            CanonicalDecisionArtifact with signature.

        Raises:
            ValueError: If ORIN_DECISION_ARTIFACT_SIGNING_KEY is not set.
        """
        # Phase 1: Collect decision context

        # Gather active rule versions from version_store
        rule_ids = self._version_store.list_rule_ids()
        rule_set: list[dict[str, str]] = []
        for rule_id in rule_ids:
            entry = self._version_store.get_current_version(rule_id)
            if entry is not None:
                rule_set.append({"rule_id": rule_id, "version": entry.version})

        # Sort rule_set for deterministic canonical bytes
        rule_set.sort(key=lambda r: r["rule_id"])

        # Gather trace records for trace_hash computation
        trace_records = get_trace_events(trace_id=trace_id)
        trace_record_dicts = [asdict(rec) for rec in trace_records]

        # Collect execution metadata
        execution_metadata = dict(self._environment_metadata)

        # Build artifact_metadata
        artifact_metadata: dict[str, Any] = {
            "generator": "DecisionArtifactGenerator",
            "generator_version": "1.0",
            "rule_count": len(rule_set),
            "trace_event_count": len(trace_records),
        }
        artifact_metadata.update(self._extra_metadata)
        if extra_metadata:
            artifact_metadata.update(extra_metadata)

        # Phase 2: Compute hashes

        decision_id_str = decision_id if decision_id else generate_decision_id()
        timestamp_str = generate_timestamp()
        input_hash_str = compute_input_hash(raw_inputs)
        trace_hash_str = compute_trace_hash(trace_record_dicts)

        # Phase 3: Build and sign artifact

        canonical_bytes = build_canonical_artifact_bytes(
            decision_id=decision_id_str,
            timestamp=timestamp_str,
            input_hash=input_hash_str,
            rule_set=tuple(rule_set),
            trace_hash=trace_hash_str,
            decision=decision_outcome,
            execution_metadata=execution_metadata,
            artifact_metadata=artifact_metadata,
            issuer_id=SIGNING_AUTHORITY,
            key_id=CURRENT_KEY_ID,
            algorithm=ALGORITHM,
            document_refs=document_refs,
        )

        # Sign
        seed_bytes = _get_signing_key_seed()
        signature_bytes, public_key_bytes = _sign_bytes(canonical_bytes, seed_bytes)
        signature_hex = signature_bytes.hex()

        # Write verification public key on first call
        if not _VERIFICATION_KEY_PATH.exists():
            _write_verification_public_key(public_key_bytes)

        # Construct final artifact
        artifact = CanonicalDecisionArtifact(
            decision_id=decision_id_str,
            timestamp=timestamp_str,
            input_hash=input_hash_str,
            rule_set=tuple(rule_set),
            trace_hash=trace_hash_str,
            decision=decision_outcome,
            execution_metadata=execution_metadata,
            artifact_metadata=artifact_metadata,
            issuer_id=SIGNING_AUTHORITY,
            key_id=CURRENT_KEY_ID,
            algorithm=ALGORITHM,
            signature=signature_hex,
            document_refs=document_refs,
        )

        return artifact


# ---------------------------------------------------------------------------
# Module-level convenience function (backward-compatible with existing callers)
# ---------------------------------------------------------------------------

# Keep backward compatibility: module-level convenience function
_audit_signing_key_path = Path("runtime/keys/orin-decision-artifact-signing.key")
_audit_signing_key_env = "ORIN_DECISION_ARTIFACT_SIGNING_KEY"


def generate_artifact(
    version_store: Any,
    raw_inputs: dict[str, Any],
    trace_id: str,
    decision_outcome: str,
    decision_id: Optional[str] = None,
    snapshot_store: Optional[Any] = None,
    environment_metadata: Optional[dict[str, Any]] = None,
    extra_metadata: Optional[dict[str, Any]] = None,
    document_refs: Optional[dict[str, Any]] = None,
) -> CanonicalDecisionArtifact:
    """
    Convenience function wrapping DecisionArtifactGenerator.generate().

    All arguments match DecisionArtifactGenerator.__init__ and .generate().

    Args:
        document_refs: Optional dict of document references (WQ-UNI-492).

    Returns:
        CanonicalDecisionArtifact with signature.
    """
    generator = DecisionArtifactGenerator(
        version_store=version_store,
        snapshot_store=snapshot_store,
        environment_metadata=environment_metadata,
        extra_metadata=extra_metadata,
    )
    return generator.generate(
        raw_inputs=raw_inputs,
        trace_id=trace_id,
        decision_outcome=decision_outcome,
        decision_id=decision_id,
        extra_metadata=extra_metadata,
        document_refs=document_refs,
    )