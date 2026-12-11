# WQ-UNI-017
"""Tests for the Cryptographic Attestation Layer — WQ-UNI-017."""

from __future__ import annotations

import os

import pytest

# Ensure the env var is set before the module is imported inside tests.
os.environ["ORIN_CRYPTO_ATTESTATION_KEY"] = "test-key-32-bytes-long-padded!!"

from src.protocols.runtime.encryption.crypto_attestation import (  # noqa: E402
    CryptoAttestationEngine,
    CryptoAttestationRecord,
    CryptoOperationType,
)


# ---------------------------------------------------------------------------
# Minimal in-memory store for test isolation
# ---------------------------------------------------------------------------


class _InMemoryAttestationStore:
    """Lightweight in-memory store used by the engine fixture."""

    def __init__(self) -> None:
        self._records: list[CryptoAttestationRecord] = []

    def append(self, record: CryptoAttestationRecord) -> CryptoAttestationRecord:
        self._records.append(record)
        return record

    def get_all(self) -> list[CryptoAttestationRecord]:
        return list(self._records)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def engine() -> CryptoAttestationEngine:
    """Return a fresh engine with the test attestation key and an in-memory store."""
    os.environ["ORIN_CRYPTO_ATTESTATION_KEY"] = "test-key-32-bytes-long-padded!!"
    return CryptoAttestationEngine(store=_InMemoryAttestationStore())


# ---------------------------------------------------------------------------
# CryptoOperationType
# ---------------------------------------------------------------------------


def test_operation_type_members() -> None:
    members = {e.value for e in CryptoOperationType}
    assert members == {"KEY_DERIVATION", "ENCRYPTION", "SIGNING", "MAC", "KDF"}


# ---------------------------------------------------------------------------
# attest()
# ---------------------------------------------------------------------------


def test_attest_returns_record(engine: CryptoAttestationEngine) -> None:
    record = engine.attest(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-001")
    assert isinstance(record, CryptoAttestationRecord)


def test_attest_record_fields(engine: CryptoAttestationEngine) -> None:
    record = engine.attest(CryptoOperationType.SIGNING, "Ed25519", "key-002")
    assert record.operation == CryptoOperationType.SIGNING
    assert record.algorithm == "Ed25519"
    assert record.key_id == "key-002"
    assert record.attestation_id  # non-empty UUID string
    assert record.timestamp       # non-empty ISO8601 string
    assert record.proof           # non-empty hex string


def test_attest_unique_ids(engine: CryptoAttestationEngine) -> None:
    r1 = engine.attest(CryptoOperationType.MAC, "HMAC-SHA256", "key-003")
    r2 = engine.attest(CryptoOperationType.MAC, "HMAC-SHA256", "key-003")
    assert r1.attestation_id != r2.attestation_id


def test_attest_proof_is_hex(engine: CryptoAttestationEngine) -> None:
    record = engine.attest(CryptoOperationType.KDF, "HKDF-SHA256", "key-004")
    # SHA-256 HMAC hex digest is always 64 hex characters
    assert len(record.proof) == 64
    int(record.proof, 16)  # must not raise


# ---------------------------------------------------------------------------
# verify()
# ---------------------------------------------------------------------------


def test_verify_valid_record(engine: CryptoAttestationEngine) -> None:
    record = engine.attest(CryptoOperationType.KEY_DERIVATION, "PBKDF2", "key-005")
    assert engine.verify(record) is True


def test_verify_tampered_proof(engine: CryptoAttestationEngine) -> None:
    record = engine.attest(CryptoOperationType.ENCRYPTION, "ChaCha20", "key-006")
    tampered = CryptoAttestationRecord(
        attestation_id=record.attestation_id,
        operation=record.operation,
        algorithm=record.algorithm,
        key_id=record.key_id,
        timestamp=record.timestamp,
        proof="0" * 64,
    )
    assert engine.verify(tampered) is False


def test_verify_tampered_field(engine: CryptoAttestationEngine) -> None:
    record = engine.attest(CryptoOperationType.SIGNING, "RSA-PSS", "key-007")
    tampered = CryptoAttestationRecord(
        attestation_id=record.attestation_id,
        operation=record.operation,
        algorithm="RSA-PKCS1",   # changed
        key_id=record.key_id,
        timestamp=record.timestamp,
        proof=record.proof,
    )
    assert engine.verify(tampered) is False


# ---------------------------------------------------------------------------
# get_attestations()
# ---------------------------------------------------------------------------


def test_get_attestations_all(engine: CryptoAttestationEngine) -> None:
    engine.attest(CryptoOperationType.ENCRYPTION, "AES-128-CBC", "k1")
    engine.attest(CryptoOperationType.SIGNING, "ECDSA", "k2")
    records = engine.get_attestations()
    assert len(records) == 2


def test_get_attestations_filtered(engine: CryptoAttestationEngine) -> None:
    engine.attest(CryptoOperationType.ENCRYPTION, "AES-128-CBC", "k1")
    engine.attest(CryptoOperationType.SIGNING, "ECDSA", "k2")
    engine.attest(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "k3")
    enc_records = engine.get_attestations(CryptoOperationType.ENCRYPTION)
    assert len(enc_records) == 2
    assert all(r.operation == CryptoOperationType.ENCRYPTION for r in enc_records)


def test_get_attestations_empty_filter(engine: CryptoAttestationEngine) -> None:
    engine.attest(CryptoOperationType.ENCRYPTION, "AES-128-CBC", "k1")
    kdf_records = engine.get_attestations(CryptoOperationType.KDF)
    assert kdf_records == []


def test_get_attestations_returns_copy(engine: CryptoAttestationEngine) -> None:
    engine.attest(CryptoOperationType.MAC, "HMAC-SHA512", "k1")
    copy = engine.get_attestations()
    copy.clear()
    assert len(engine.get_attestations()) == 1


# ---------------------------------------------------------------------------
# Missing env var guard
# ---------------------------------------------------------------------------


def test_missing_env_var_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ORIN_CRYPTO_ATTESTATION_KEY", raising=False)
    with pytest.raises(ValueError, match="ORIN_CRYPTO_ATTESTATION_KEY"):
        CryptoAttestationEngine()
