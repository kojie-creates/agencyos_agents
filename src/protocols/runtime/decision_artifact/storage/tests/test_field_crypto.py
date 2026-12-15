"""Unit tests for runtime.decision_artifact.storage.field_crypto."""
from __future__ import annotations

import secrets

import pytest

from src.protocols.runtime.decision_artifact.storage.field_crypto import (
    MAGIC,
    NONCE_LEN,
    FieldCryptoError,
    decrypt_field,
    encrypt_field,
)


@pytest.fixture
def root_key() -> bytes:
    return secrets.token_bytes(32)


def test_roundtrip_payload(root_key: bytes) -> None:
    pt = '{"old_status":"draft","new_status":"local_provisional"}'
    blob = encrypt_field(b"payload", pt, aad=b"q-123", root_key=root_key)
    assert blob.startswith(MAGIC)
    assert decrypt_field(b"payload", blob, aad=b"q-123", root_key=root_key) == pt


def test_roundtrip_decision_reason(root_key: bytes) -> None:
    pt = "policy:auth_v3:line=22"
    blob = encrypt_field(b"decision_reason", pt, aad=b"r-1", root_key=root_key)
    assert decrypt_field(b"decision_reason", blob, aad=b"r-1", root_key=root_key) == pt


def test_envelope_layout(root_key: bytes) -> None:
    blob = encrypt_field(b"payload", "x", aad=b"a", root_key=root_key)
    # 4 magic + 12 nonce + at least 1 byte ct + 16 tag
    assert len(blob) >= len(MAGIC) + NONCE_LEN + 1 + 16
    assert blob[:4] == MAGIC


def test_bad_magic_rejected(root_key: bytes) -> None:
    blob = encrypt_field(b"payload", "x", aad=b"a", root_key=root_key)
    bad = b"XXXX" + blob[4:]
    with pytest.raises(FieldCryptoError, match="bad magic"):
        decrypt_field(b"payload", bad, aad=b"a", root_key=root_key)


def test_short_envelope_rejected(root_key: bytes) -> None:
    with pytest.raises(FieldCryptoError, match="too short"):
        decrypt_field(b"payload", b"PFv1abc", aad=b"a", root_key=root_key)


def test_aad_mismatch_rejected(root_key: bytes) -> None:
    blob = encrypt_field(b"payload", "x", aad=b"correct", root_key=root_key)
    with pytest.raises(FieldCryptoError, match="decryption failed"):
        decrypt_field(b"payload", blob, aad=b"wrong", root_key=root_key)


def test_wrong_key_rejected(root_key: bytes) -> None:
    blob = encrypt_field(b"payload", "x", aad=b"a", root_key=root_key)
    other = secrets.token_bytes(32)
    with pytest.raises(FieldCryptoError, match="decryption failed"):
        decrypt_field(b"payload", blob, aad=b"a", root_key=other)


def test_field_name_separation(root_key: bytes) -> None:
    """Same plaintext + AAD encrypted under different field names must not interchange."""
    blob = encrypt_field(b"payload", "shared", aad=b"a", root_key=root_key)
    with pytest.raises(FieldCryptoError):
        decrypt_field(b"decision_reason", blob, aad=b"a", root_key=root_key)


def test_root_key_too_short_rejected() -> None:
    with pytest.raises(FieldCryptoError, match=">= 16 bytes"):
        encrypt_field(b"payload", "x", aad=b"a", root_key=b"short")


def test_plaintext_must_be_str(root_key: bytes) -> None:
    with pytest.raises(FieldCryptoError, match="plaintext must be str"):
        encrypt_field(b"payload", b"bytes", aad=b"a", root_key=root_key)  # type: ignore[arg-type]


def test_nonce_is_unique(root_key: bytes) -> None:
    """Two encryptions of the same input produce different envelopes (fresh nonce)."""
    b1 = encrypt_field(b"payload", "x", aad=b"a", root_key=root_key)
    b2 = encrypt_field(b"payload", "x", aad=b"a", root_key=root_key)
    assert b1 != b2
