"""
Tests for WQ-UNI-017 Cryptographic Attestation Layer.

Covers:
  - CryptoAttestationEngine.attest() / verify()
  - CryptoAttestationStore.append() / verify_chain()
  - Pluggable ProofScheme (HMAC-SHA256 default)
  - PQC-ready scheme interface
  - Durable JSONL append with fsync
  - Chain integrity verification
"""

import json
import os
import tempfile

import pytest

from src.protocols.runtime.encryption.crypto_attestation import (
    CryptoAttestationEngine,
    CryptoAttestationRecord,
    CryptoOperationType,
    HMACProofScheme,
    ProofScheme,
    GENESIS_HASH,
)
from src.protocols.runtime.encryption.crypto_attestation_store import (
    CryptoAttestationStore,
    CryptoAttestationStoreError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_TEST_KEY = "test-crypto-attestation-key-for-wq-uni-017"


@pytest.fixture(autouse=True)
def set_env_key(monkeypatch):
    monkeypatch.setenv("ORIN_CRYPTO_ATTESTATION_KEY", _TEST_KEY)


@pytest.fixture
def store(tmp_path):
    return CryptoAttestationStore(path=tmp_path / "attestations.jsonl")


@pytest.fixture
def engine(store):
    return CryptoAttestationEngine(store=store)


# ---------------------------------------------------------------------------
# CryptoAttestationRecord — to_dict / from_dict round-trip
# ---------------------------------------------------------------------------

def test_record_to_dict_round_trip():
    record = CryptoAttestationRecord(
        attestation_id="test-id-001",
        operation=CryptoOperationType.ENCRYPTION,
        algorithm="AES-256-GCM",
        key_id="key-42",
        timestamp="2026-04-17T12:00:00+00:00",
        proof="abcdef123456",
        previous_hash=GENESIS_HASH,
        link_hash="link789",
        chain_position=5,
        scheme_id="HMAC-SHA256",
    )
    d = record.to_dict()
    restored = CryptoAttestationRecord.from_dict(d)
    assert restored.attestation_id == record.attestation_id
    assert restored.operation == record.operation
    assert restored.algorithm == record.algorithm
    assert restored.key_id == record.key_id
    assert restored.timestamp == record.timestamp
    assert restored.proof == record.proof
    assert restored.previous_hash == record.previous_hash
    assert restored.link_hash == record.link_hash
    assert restored.chain_position == record.chain_position
    assert restored.scheme_id == record.scheme_id


def test_record_from_dict_backward_compat():
    """Records written without scheme_id / link_hash / previous_hash restore correctly."""
    d = {
        "attestation_id": "legacy-001",
        "operation": "SIGNING",
        "algorithm": "Ed25519",
        "key_id": "key-99",
        "timestamp": "2026-04-17T12:00:00+00:00",
        "proof": "oldproof",
    }
    record = CryptoAttestationRecord.from_dict(d)
    assert record.scheme_id == "HMAC-SHA256"
    assert record.previous_hash == GENESIS_HASH
    assert record.chain_position == 0


# ---------------------------------------------------------------------------
# HMACProofScheme
# ---------------------------------------------------------------------------

def test_hmac_proof_scheme_id():
    scheme = HMACProofScheme(b"test-key")
    assert scheme.scheme_id == "HMAC-SHA256"


def test_hmac_proof_deterministic():
    scheme = HMACProofScheme(b"test-key")
    p1 = scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-1", "2026-04-17T12:00:00+00:00")
    p2 = scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-1", "2026-04-17T12:00:00+00:00")
    assert p1 == p2


def test_hmac_proof_different_inputs_differ():
    scheme = HMACProofScheme(b"test-key")
    p1 = scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-1", "2026-04-17T12:00:00+00:00")
    p2 = scheme.compute(CryptoOperationType.SIGNING, "Ed25519", "key-1", "2026-04-17T12:00:00+00:00")
    assert p1 != p2


# ---------------------------------------------------------------------------
# CryptoAttestationEngine — attest / verify
# ---------------------------------------------------------------------------

def test_engine_attest_returns_record(engine):
    record = engine.attest(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-1")
    assert record.attestation_id
    assert record.operation == CryptoOperationType.ENCRYPTION
    assert record.algorithm == "AES-256-GCM"
    assert record.key_id == "key-1"
    assert record.timestamp
    assert record.proof
    assert record.scheme_id == "HMAC-SHA256"


def test_engine_verify_valid_proof(engine):
    record = engine.attest(CryptoOperationType.SIGNING, "Ed25519", "key-2")
    assert engine.verify(record) is True


def test_engine_verify_tampered_record_fails(engine):
    record = engine.attest(CryptoOperationType.MAC, "HMAC-SHA256", "key-3")
    tampered = CryptoAttestationRecord(
        attestation_id=record.attestation_id,
        operation=record.operation,
        algorithm=record.algorithm,
        key_id="key-3-tampered",
        timestamp=record.timestamp,
        proof=record.proof,
        previous_hash=record.previous_hash,
        link_hash=record.link_hash,
        chain_position=record.chain_position,
        scheme_id=record.scheme_id,
    )
    assert engine.verify(tampered) is False


def test_engine_verify_unknown_scheme_fails(engine):
    record = engine.attest(CryptoOperationType.KEY_DERIVATION, "HKDF", "key-4")
    unknown = CryptoAttestationRecord(
        attestation_id=record.attestation_id,
        operation=record.operation,
        algorithm=record.algorithm,
        key_id=record.key_id,
        timestamp=record.timestamp,
        proof=record.proof,
        previous_hash=record.previous_hash,
        link_hash=record.link_hash,
        chain_position=record.chain_position,
        scheme_id="CRYSTALS-Dilithium",  # not supported yet
    )
    assert engine.verify(unknown) is False


def test_engine_get_attestations_filtered(engine):
    enc_record = engine.attest(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-1")
    sig_record = engine.attest(CryptoOperationType.SIGNING, "Ed25519", "key-2")
    records = engine.get_attestations()
    assert len(records) == 2
    enc_only = engine.get_attestations(CryptoOperationType.ENCRYPTION)
    assert len(enc_only) == 1
    assert enc_only[0].attestation_id == enc_record.attestation_id


# ---------------------------------------------------------------------------
# CryptoAttestationStore — append / durability
# ---------------------------------------------------------------------------

def test_store_append_writes_jsonl(tmp_path):
    s = CryptoAttestationStore(path=tmp_path / "chain.jsonl")
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    record = CryptoAttestationRecord(
        attestation_id="store-test-001",
        operation=CryptoOperationType.ENCRYPTION,
        algorithm="AES-256-GCM",
        key_id="key-store-1",
        timestamp="2026-04-17T12:00:00+00:00",
        proof=scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-store-1", "2026-04-17T12:00:00+00:00"),
    )
    appended = s.append(record)
    assert appended.link_hash is not None
    assert appended.chain_position == 1
    assert appended.previous_hash == GENESIS_HASH

    lines = (tmp_path / "chain.jsonl").read_text().strip().split("\n")
    assert len(lines) == 1
    stored = CryptoAttestationRecord.from_dict(json.loads(lines[0]))
    assert stored.attestation_id == record.attestation_id
    assert stored.link_hash == appended.link_hash


def test_store_head_position(tmp_path):
    s = CryptoAttestationStore(path=tmp_path / "chain.jsonl")
    assert s.head_position() == 0
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    for i in range(3):
        record = CryptoAttestationRecord(
            attestation_id=f"pos-test-{i}",
            operation=CryptoOperationType.KDF,
            algorithm="HKDF-SHA256",
            key_id="key-pos",
            timestamp="2026-04-17T12:00:00+00:00",
            proof=scheme.compute(CryptoOperationType.KDF, "HKDF-SHA256", "key-pos", "2026-04-17T12:00:00+00:00"),
        )
        s.append(record)
    assert s.head_position() == 3


def test_store_get_all(tmp_path):
    s = CryptoAttestationStore(path=tmp_path / "chain.jsonl")
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    records = []
    for i in range(5):
        record = CryptoAttestationRecord(
            attestation_id=f"all-test-{i}",
            operation=CryptoOperationType.SIGNING,
            algorithm="Ed25519",
            key_id="key-all",
            timestamp="2026-04-17T12:00:00+00:00",
            proof=scheme.compute(CryptoOperationType.SIGNING, "Ed25519", "key-all", "2026-04-17T12:00:00+00:00"),
        )
        records.append(s.append(record))
    all_recs = s.get_all()
    assert len(all_recs) == 5
    positions = [r.chain_position for r in all_recs]
    assert positions == [1, 2, 3, 4, 5]


def test_store_get_latest(tmp_path):
    s = CryptoAttestationStore(path=tmp_path / "chain.jsonl")
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    assert s.get_latest() is None
    for i in range(4):
        record = CryptoAttestationRecord(
            attestation_id=f"latest-test-{i}",
            operation=CryptoOperationType.ENCRYPTION,
            algorithm="AES-256-GCM",
            key_id="key-latest",
            timestamp="2026-04-17T12:00:00+00:00",
            proof=scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-latest", "2026-04-17T12:00:00+00:00"),
        )
        s.append(record)
    latest = s.get_latest()
    assert latest is not None
    assert latest.attestation_id == "latest-test-3"
    assert latest.chain_position == 4


# ---------------------------------------------------------------------------
# Chain integrity verification
# ---------------------------------------------------------------------------

def test_verify_chain_empty(store):
    assert CryptoAttestationStore.verify_chain([]) is True


def test_verify_chain_single_record(store):
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    record = CryptoAttestationRecord(
        attestation_id="chain-single",
        operation=CryptoOperationType.ENCRYPTION,
        algorithm="AES-256-GCM",
        key_id="key-single",
        timestamp="2026-04-17T12:00:00+00:00",
        proof=scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-single", "2026-04-17T12:00:00+00:00"),
    )
    appended = store.append(record)
    records = store.get_all()
    assert CryptoAttestationStore.verify_chain(records) is True
    assert appended.previous_hash == GENESIS_HASH


def test_verify_chain_multiple_records(store):
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    ids = []
    for i in range(4):
        record = CryptoAttestationRecord(
            attestation_id=f"chain-multi-{i}",
            operation=CryptoOperationType.SIGNING,
            algorithm="Ed25519",
            key_id="key-multi",
            timestamp="2026-04-17T12:00:00+00:00",
            proof=scheme.compute(CryptoOperationType.SIGNING, "Ed25519", "key-multi", "2026-04-17T12:00:00+00:00"),
        )
        appended = store.append(record)
        ids.append(appended.attestation_id)

    records = store.get_all()
    assert CryptoAttestationStore.verify_chain(records) is True
    # Verify chaining
    assert records[0].previous_hash == GENESIS_HASH
    assert records[1].previous_hash == records[0].link_hash
    assert records[2].previous_hash == records[1].link_hash
    assert records[3].previous_hash == records[2].link_hash


def test_verify_chain_tampered_link_fails(store):
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    for i in range(3):
        record = CryptoAttestationRecord(
            attestation_id=f"tamper-{i}",
            operation=CryptoOperationType.MAC,
            algorithm="HMAC-SHA256",
            key_id="key-tamper",
            timestamp="2026-04-17T12:00:00+00:00",
            proof=scheme.compute(CryptoOperationType.MAC, "HMAC-SHA256", "key-tamper", "2026-04-17T12:00:00+00:00"),
        )
        store.append(record)

    records = store.get_all()
    # Tamper with middle record's previous_hash
    tampered = CryptoAttestationRecord(
        attestation_id=records[1].attestation_id,
        operation=records[1].operation,
        algorithm=records[1].algorithm,
        key_id=records[1].key_id,
        timestamp=records[1].timestamp,
        proof=records[1].proof,
        previous_hash="tampered_hash_value",
        link_hash=records[1].link_hash,
        chain_position=records[1].chain_position,
        scheme_id=records[1].scheme_id,
    )
    tampered_list = [records[0], tampered, records[2]]
    assert CryptoAttestationStore.verify_chain(tampered_list) is False


def test_verify_chain_gap_fails(store):
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    records = []
    for i in range(2):
        record = CryptoAttestationRecord(
            attestation_id=f"gap-{i}",
            operation=CryptoOperationType.KDF,
            algorithm="HKDF-SHA256",
            key_id="key-gap",
            timestamp="2026-04-17T12:00:00+00:00",
            proof=scheme.compute(CryptoOperationType.KDF, "HKDF-SHA256", "key-gap", "2026-04-17T12:00:00+00:00"),
        )
        appended = store.append(record)
        records.append(appended)

    # Create a fake record at position 5 (gap at 2,3,4)
    fake = CryptoAttestationRecord(
        attestation_id="fake-gap",
        operation=CryptoOperationType.ENCRYPTION,
        algorithm="AES-256-GCM",
        key_id="key-gap",
        timestamp="2026-04-17T12:00:00+00:00",
        proof="fakeproof",
        previous_hash=records[1].link_hash,
        link_hash="fakelink",
        chain_position=5,
        scheme_id="HMAC-SHA256",
    )
    assert CryptoAttestationStore.verify_chain([records[0], fake]) is False


# ---------------------------------------------------------------------------
# Engine + store integration
# ---------------------------------------------------------------------------

def test_engine_store_integration(engine, store):
    """Engine.attest() persists to store and records are retrievable."""
    r1 = engine.attest(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-int-1")
    r2 = engine.attest(CryptoOperationType.SIGNING, "Ed25519", "key-int-2")

    records = engine.get_attestations()
    ids = [r.attestation_id for r in records]
    assert r1.attestation_id in ids
    assert r2.attestation_id in ids
    assert engine.verify(r1) is True
    assert engine.verify(r2) is True


def test_engine_store_chain_verifiable(engine, store):
    """Full chain from engine.attest() verifies cleanly."""
    for i in range(3):
        engine.attest(CryptoOperationType.KEY_DERIVATION, "HKDF-SHA256", f"key-chain-{i}")

    records = store.get_all()
    assert CryptoAttestationStore.verify_chain(records) is True


# ---------------------------------------------------------------------------
# Pluggable proof scheme interface
# ---------------------------------------------------------------------------

def test_proof_scheme_interface():
    """ProofScheme is an ABC — cannot be instantiated directly."""
    with pytest.raises(TypeError):
        ProofScheme()  # type: ignore


# ---------------------------------------------------------------------------
# Store error handling
# ---------------------------------------------------------------------------

def test_store_append_error(tmp_path):
    """Appending to a directory (not a file path) raises CryptoAttestationStoreError."""
    raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "").encode()
    scheme = HMACProofScheme(raw_key)
    record = CryptoAttestationRecord(
        attestation_id="error-test",
        operation=CryptoOperationType.ENCRYPTION,
        algorithm="AES-256-GCM",
        key_id="key-err",
        timestamp="2026-04-17T12:00:00+00:00",
        proof=scheme.compute(CryptoOperationType.ENCRYPTION, "AES-256-GCM", "key-err", "2026-04-17T12:00:00+00:00"),
    )
    # Use a directory path instead of a file path — append will fail
    store = CryptoAttestationStore(path=tmp_path)  # tmp_path is a directory
    with pytest.raises(CryptoAttestationStoreError):
        store.append(record)
