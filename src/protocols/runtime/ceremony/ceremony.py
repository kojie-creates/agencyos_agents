"""
WQ-SEC-006: Ceremony orchestration — bootstrap, rotate, revoke, expand.

Smoke-skeleton scope: only ``bootstrap()`` is fully implemented.
``rotate()``, ``revoke()``, and ``expand()`` exist as stubs that raise
NotImplementedError to establish the calling convention for future tickets.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from typing import TYPE_CHECKING

from src.protocols.runtime.ceremony.audit import write_ceremony_audit
from src.protocols.runtime.ceremony.shamir import generate_shares, reconstruct_secret
from src.protocols.runtime.ceremony.types import (
    CeremonyConfig,
    CeremonyRecord,
    CeremonyShare,
    CeremonyTrigger,
    SHAMIR_PRIME,
)

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def bootstrap(
    secret_bytes: bytes,
    config: CeremonyConfig,
    event_log: "ImmutableEventLog",
) -> CeremonyRecord:
    """Run a full key-generation bootstrap ceremony.

    1. Resolve M-of-N from config (or topology defaults).
    2. Generate N Shamir shares of ``secret_bytes``.
    3. Serialize each share as a JSON file in ``config.output_dir``.
    4. Build a ``CeremonyRecord`` with an Ed25519 attestation signature.
    5. Write the audit event to ``event_log``.

    Args:
        secret_bytes: The secret to split (e.g. 32-byte Ed25519 seed).
        config: Ceremony configuration (topology, optional M/N, output dir).
        event_log: ImmutableEventLog for audit trail writing.

    Returns:
        A fully populated CeremonyRecord with ceremony_id, fingerprints,
        and attestation.
    """
    m, n = config.resolve_m_n()

    # Pre-ceremony fingerprint of secret
    key_fingerprint_pre = hashlib.sha256(secret_bytes).hexdigest()

    # Generate shares
    shares, key_fingerprint_post = generate_shares(secret_bytes, m, n)

    # Build ceremony record
    ceremony_id = str(uuid.uuid4())
    shareholder_fingerprints = [
        hashlib.sha256(str(s.value).encode()).hexdigest() for s in shares
    ]

    record = CeremonyRecord(
        ceremony_id=ceremony_id,
        trigger=CeremonyTrigger.BOOTSTRAP,
        topology=config.topology,
        m=m,
        n=n,
        key_fingerprint_pre=key_fingerprint_pre,
        key_fingerprint_post=key_fingerprint_post,
        shareholder_fingerprints=shareholder_fingerprints,
    )

    # Serialize shares to JSON files
    _serialize_shares(shares, config, ceremony_id, m, n, key_fingerprint_post)

    # Create attestation signature over canonical JSON of record data
    record.attestation = _create_attestation(record)

    # Write audit trail
    write_ceremony_audit(record, event_log)

    return record


def rotate(
    secret_bytes: bytes,
    config: CeremonyConfig,
    event_log: "ImmutableEventLog",
) -> CeremonyRecord:
    """Rotate ceremony keys (deferred — smoke skeleton stub).

    Raises NotImplementedError on every call.
    """
    raise NotImplementedError("rotate ceremony is deferred (WQ-SEC-006 smoke skeleton)")


def revoke(
    config: CeremonyConfig,
    event_log: "ImmutableEventLog",
) -> CeremonyRecord:
    """Revoke ceremony keys (deferred — smoke skeleton stub).

    Raises NotImplementedError on every call.
    """
    raise NotImplementedError("revoke ceremony is deferred (WQ-SEC-006 smoke skeleton)")


def expand(
    config: CeremonyConfig,
    event_log: "ImmutableEventLog",
) -> CeremonyRecord:
    """Expand ceremony share set (deferred — smoke skeleton stub).

    Raises NotImplementedError on every call.
    """
    raise NotImplementedError("expand ceremony is deferred (WQ-SEC-006 smoke skeleton)")


def verify_reconstruction(
    shares: list[CeremonyShare],
    fingerprint: str,
    prime: int = SHAMIR_PRIME,
) -> bool:
    """Verify that reconstructing from *shares* yields a secret whose
    SHA-256 matches ``fingerprint``.

    This proves threshold correctness without exposing the secret to a
    caller that only holds the fingerprint.

    Args:
        shares: At least threshold CeremonyShare objects.
        fingerprint: Expected SHA-256 hex digest of the secret.
        prime: The prime modulus (default: SHAMIR_PRIME).

    Returns:
        True if SHA-256(reconstructed) == fingerprint, False otherwise.
    """
    try:
        secret = reconstruct_secret(shares, prime)
    except ValueError:
        return False
    return hashlib.sha256(secret).hexdigest() == fingerprint


def _serialize_shares(
    shares: list[CeremonyShare],
    config: CeremonyConfig,
    ceremony_id: str,
    m: int,
    n: int,
    key_fingerprint: str,
) -> None:
    """Write each share as a JSON file ``share-{index:03d}.json``."""
    os.makedirs(config.output_dir, exist_ok=True)
    for share in shares:
        filename = f"share-{share.index:03d}.json"
        filepath = os.path.join(config.output_dir, filename)
        data = {
            "ceremony_id": ceremony_id,
            "index": share.index,
            "value_hex": hex(share.value)[2:],  # strip "0x" prefix
            "threshold": m,
            "total": n,
            "prime_hex": hex(SHAMIR_PRIME)[2:],
            "key_fingerprint": key_fingerprint,
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


def _create_attestation(record: CeremonyRecord) -> str:
    """Create an Ed25519 attestation signature over the canonical JSON of
    the CeremonyRecord's data fields (excluding the attestation field)."""
    from src.protocols.runtime.state.crypto_signer import CryptoSigner

    signer = CryptoSigner()
    # Build canonical JSON — sorted keys, no attestation
    canonical = json.dumps(
        {
            "ceremony_id": record.ceremony_id,
            "trigger": record.trigger.value,
            "topology": record.topology.value,
            "m": record.m,
            "n": record.n,
            "key_fingerprint_pre": record.key_fingerprint_pre,
            "key_fingerprint_post": record.key_fingerprint_post,
            "shareholder_fingerprints": record.shareholder_fingerprints,
            "timestamp": record.timestamp,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return signer.sign(canonical.encode("utf-8"))
