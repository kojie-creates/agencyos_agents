"""
WQ-UNI-382 — eIDAS 2.0 Art 26(d) document-byte integrity tests.

Covers:
    1. happy_roundtrip_document_bytes — document_bytes stored as document_hash,
       survives to_dict/from_dict, verify with same bytes passes.
    2. post_sign_mutation_detected — verify with mutated bytes fails with
       Art 26(d) failure reason and invalid status.
    3. document_hash_mismatch_rejected_at_sign_time — passing both
       document_bytes and a non-matching document_hash raises SignatureError.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.governance.signature_engine import QualifiedSignatureEngine
from src.protocols.runtime.governance.signature_schema import (
    HashAlgorithm,
    KeyType,
    SignatureError,
    SignatureRecord,
    SignatureType,
    SignatureVerificationState,
    TimestampToken,
    WallClockProvider,
)
from src.protocols.runtime.governance.signature_store import SignatureStore


@dataclass(frozen=True)
class _StubBindingTSA:
    authority_id: str = "tsa:test-qtsp"
    legally_binding: bool = True
    algorithm: str = "rfc3161-sha256"

    def stamp(self, payload_hash: str) -> TimestampToken:
        return TimestampToken(
            token=f"b64token::{payload_hash[:12]}",
            authority_id=self.authority_id,
            legally_binding=self.legally_binding,
            algorithm=self.algorithm,
            stamped_at=datetime(2026, 4, 21, 0, 0, 0, tzinfo=timezone.utc).isoformat(),
        )

    def verify(self, token: str, payload_hash: str) -> bool:
        return True


_CERT_INFO = {"serial": "SN-382", "issuer": "Test-CA"}
_DOC = {"id": "doc-382", "payload": "art26d"}


def test_document_bytes_roundtrip_and_verify_matches(tmp_path):
    """Art 26(d) happy path: document_bytes hashed at sign, re-hashed at verify
    produces valid status; document_hash round-trips through to_dict/from_dict."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
    )
    doc_bytes = b"the signed document bytes"
    expected_hash = hashlib.sha256(doc_bytes).hexdigest()

    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-382",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_bytes=doc_bytes,
        qscd_sole_control_attested=True,
    )
    assert record.document_hash == expected_hash

    # Round-trip through dict preserves document_hash.
    reloaded = SignatureRecord.from_dict(record.to_dict())
    assert reloaded.document_hash == expected_hash

    # Verify with matching bytes: no Art 26(d) failure reason.
    result = engine.verify_signature(
        record.signature_id, "auditor", document_bytes=doc_bytes
    )
    assert not any("Art 26(d)" in r for r in result.failure_reasons)


def test_post_sign_document_mutation_detected_at_verify(tmp_path):
    """Art 26(d) tamper detection: verify with bytes differing from the signed
    document surfaces an Art 26(d) failure reason and invalid status."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
    )
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-382",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_bytes=b"original document",
        qscd_sole_control_attested=True,
    )

    result = engine.verify_signature(
        record.signature_id, "auditor", document_bytes=b"tampered document"
    )
    assert result.validation_status == "invalid"
    assert any("Art 26(d)" in r and "tampering" in r for r in result.failure_reasons)


def test_document_bytes_hash_mismatch_rejected_at_sign_time(tmp_path):
    """Art 26(d) sign-time guard: explicit document_hash must match the SHA-256
    of document_bytes when both are supplied."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=WallClockProvider(),
    )
    with pytest.raises(SignatureError, match="Art 26\\(d\\)"):
        engine.sign_document(
            document_or_action=_DOC,
            signer_identity_id="id-382",
            signature_type=SignatureType.SES,
            key_type=KeyType.RSA_2048,
            hash_algorithm=HashAlgorithm.SHA256,
            signed_by="tester",
            certificate_info=_CERT_INFO,
            document_bytes=b"real bytes",
            document_hash="deadbeef" * 8,  # 64-char hex but wrong
        )
    # Nothing persisted.
    assert store.get_all() == []


def test_precomputed_document_hash_accepted_at_sign_time(tmp_path):
    """Art 26(d): caller may supply a pre-computed document_hash (no bytes).
    Covers the document_hash-only branch."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=WallClockProvider(),
    )
    precomputed = "a" * 64
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-382",
        signature_type=SignatureType.SES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_hash=precomputed,
    )
    assert record.document_hash == precomputed


def test_verify_legacy_record_without_document_hash_fails_when_bytes_supplied(tmp_path):
    """Art 26(d): verify_signature with document_bytes against a legacy record
    (document_hash=None) surfaces the missing-hash failure reason."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    legacy = SignatureRecord(
        signature_id="sig_legacy_382",
        document_or_action_id="doc-legacy",
        signature_type=SignatureType.SES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        verification_state=SignatureVerificationState.PENDING_VERIFICATION,
        signer_identity_id="id-legacy",
        signature_value="sigval",
        signature_timestamp="2026-01-01T00:00:00+00:00",
        certificate_serial="SN-0",
        certificate_issuer="Legacy-CA",
    )
    store.append(legacy)
    engine = QualifiedSignatureEngine(store=store, timestamp_provider=WallClockProvider())
    result = engine.verify_signature(
        "sig_legacy_382", "auditor", document_bytes=b"some bytes"
    )
    assert result.validation_status == "invalid"
    assert any(
        "Art 26(d)" in r and "no document_hash" in r for r in result.failure_reasons
    )
