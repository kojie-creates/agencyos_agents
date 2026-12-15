"""Per-field AES-GCM encryption for high-sensitivity receipt columns.

WQ-UNI-3402. Used by ``LocalReceiptStore`` when ``field_encryption=True``
and full-DB SQLCipher is unavailable. Covers the ``decision_reason`` and
``payload`` fields per WQ-UNI-3272 §Encryption.

Envelope: ``b"PFv1" + nonce(12) + AESGCM(ct + tag)``.
Field-key = ``HKDF(root, salt=b"obexgate:pf:" + field_name, info=b"v1", 32)``.
AAD binds ciphertext to its row identity (receipt_id / queue_entry_id).
"""
from __future__ import annotations

import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes


MAGIC = b"PFv1"
NONCE_LEN = 12


class FieldCryptoError(ValueError):
    """Raised when an envelope is malformed, AAD mismatches, or key is wrong."""


def _derive_field_key(root_key: bytes, field_name: bytes) -> bytes:
    if not isinstance(root_key, (bytes, bytearray)) or len(root_key) < 16:
        raise FieldCryptoError("root_key must be >= 16 bytes")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"obexgate:pf:" + field_name,
        info=b"v1",
    ).derive(bytes(root_key))


def encrypt_field(
    field_name: bytes,
    plaintext: str,
    aad: bytes,
    *,
    root_key: bytes,
) -> bytes:
    """Encrypt ``plaintext`` and return the on-disk envelope (BLOB)."""
    if not isinstance(plaintext, str):
        raise FieldCryptoError("plaintext must be str")
    key = _derive_field_key(root_key, field_name)
    nonce = secrets.token_bytes(NONCE_LEN)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return MAGIC + nonce + ct


def decrypt_field(
    field_name: bytes,
    blob: bytes,
    aad: bytes,
    *,
    root_key: bytes,
) -> str:
    """Decrypt an envelope produced by :func:`encrypt_field`."""
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < len(MAGIC) + NONCE_LEN:
        raise FieldCryptoError("envelope too short")
    blob = bytes(blob)
    if blob[: len(MAGIC)] != MAGIC:
        raise FieldCryptoError("bad magic — not a PFv1 envelope")
    nonce = blob[len(MAGIC) : len(MAGIC) + NONCE_LEN]
    ct = blob[len(MAGIC) + NONCE_LEN :]
    key = _derive_field_key(root_key, field_name)
    try:
        pt = AESGCM(key).decrypt(nonce, ct, aad)
    except Exception as exc:  # InvalidTag and friends
        raise FieldCryptoError("decryption failed (wrong key, tampered, or AAD mismatch)") from exc
    return pt.decode("utf-8")
