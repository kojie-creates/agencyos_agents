"""
WQ-UNI-191 — Ed25519 CryptoSigner for ImmutableEventLog
=========================================================
Runtime key management for event log cryptographic integrity.

Key design:
  - Private key: generated at runtime, held in memory only, never persisted
  - Public key: 32 bytes (64 hex chars), stored with each entry for rotation support
  - Signing: Ed25519 deterministic signing (no RNG required per signature)
  - Key rotation: per-session keypair; log contains entries signed by different keys

Authority: team/handoff_packets/2026-04-15_wq_uni_191_architect_handoff.md
"""

from __future__ import annotations

from typing import Optional, Tuple

from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


class CryptoSigner:
    """
    Ed25519 signer for ImmutableEventLog entries.

    Per WQ-UNI-191 §5:
      - Private key generated once at initialization, held in memory only
      - Public key exposed as hex string for embedding in log entries
      - Signing is deterministic (Ed25519 RFC 8032)
    """

    def __init__(self) -> None:
        self._private_key: Ed25519PrivateKey = Ed25519PrivateKey.generate()
        self._public_key: Ed25519PublicKey = self._private_key.public_key()
        self._public_key_hex: str = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        ).hex()

    @property
    def public_key_hex(self) -> str:
        """Return 64-hex-char Ed25519 public key for embedding in entries."""
        return self._public_key_hex

    def sign(self, canonical_bytes: bytes) -> str:
        """
        Sign canonical byte representation of an event record.

        Args:
            canonical_bytes: Deterministic canonical form of the event record
                            (UTF-8 encoded JSON with sorted keys).

        Returns:
            128-hex-char Ed25519 signature.
        """
        signature: bytes = self._private_key.sign(canonical_bytes)
        return signature.hex()

    @staticmethod
    def verify(
        public_key_hex: str,
        signature_hex: str,
        canonical_bytes: bytes,
    ) -> Tuple[bool, Optional[str]]:
        """
        Verify a signature against canonical bytes using a hex-encoded public key.

        Args:
            public_key_hex: 64-hex-char Ed25519 public key.
            signature_hex:  128-hex-char Ed25519 signature.
            canonical_bytes: The canonical byte representation that was signed.

        Returns:
            (True, None)           on successful verification.
            (False, error_message) on failure.
        """
        try:
            public_key_bytes = bytes.fromhex(public_key_hex)
            pubkey = Ed25519PublicKey.from_public_bytes(public_key_bytes)
            signature_bytes = bytes.fromhex(signature_hex)
            pubkey.verify(signature_bytes, canonical_bytes)
            return (True, None)
        except Exception as exc:  # noqa: BLE001
            return (False, str(exc))


# Module-level signer instance — initialized once per runtime session
_signer: Optional[CryptoSigner] = None


def get_signer() -> CryptoSigner:
    """Return (or lazily create) the module-level CryptoSigner singleton."""
    global _signer
    if _signer is None:
        _signer = CryptoSigner()
    return _signer


def sha256_hex(data: bytes) -> str:
    """
    Return SHA-256 hex digest of data.

    Canonical hash function per WQ-UNI-191 §3.1.
    """
    import hashlib

    return hashlib.sha256(data).hexdigest()