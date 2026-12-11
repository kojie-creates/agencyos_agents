"""
WQ-UNI-385 — eIDAS 2.0 Art 26(c) QSCD sole-control attestation tests.

Covers:
    1. QES with qscd_sole_control_attested=True signs successfully.
    2. QES without qscd_sole_control_attested raises SignatureError (Art 26(c)).
    3. QUALIFIED_SEAL without attestation raises SignatureError.
    4. Non-qualified signature types (SES/ADES/ADVANCED_SEAL) ignore the flag.
    5. Attestation flag is bound into deterministic_hash (tamper-evident).
    6. Attestation flag round-trips through to_dict/from_dict.
"""

from __future__ import annotations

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


_CERT_INFO = {"serial": "SN-385", "issuer": "Test-CA"}
_DOC = {"id": "doc-385", "payload": "art26c"}


def _make_engine(tmp_path):
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    return QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
    ), store


# 1. QES with attestation succeeds.
def test_qes_with_attestation_signs_successfully(tmp_path):
    engine, store = _make_engine(tmp_path)
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-385",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        qscd_sole_control_attested=True,
    )
    assert record.qscd_sole_control_attested is True
    assert record.verification_state == SignatureVerificationState.PENDING_VERIFICATION


# 2. QES without attestation raises SignatureError with Art 26(c) reference.
def test_qes_without_attestation_raises(tmp_path):
    engine, store = _make_engine(tmp_path)
    with pytest.raises(SignatureError, match=r"Art 26\(c\)"):
        engine.sign_document(
            document_or_action=_DOC,
            signer_identity_id="id-385",
            signature_type=SignatureType.QES,
            key_type=KeyType.RSA_3072,
            hash_algorithm=HashAlgorithm.SHA256,
            signed_by="tester",
            certificate_info=_CERT_INFO,
            # qscd_sole_control_attested omitted -> defaults False
        )
    # Nothing persisted.
    assert store.get_all() == []


# 3. QUALIFIED_SEAL without attestation raises.
def test_qualified_seal_without_attestation_raises(tmp_path):
    engine, store = _make_engine(tmp_path)
    with pytest.raises(SignatureError, match=r"Art 26\(c\)"):
        engine.sign_document(
            document_or_action=_DOC,
            signer_identity_id="id-385",
            signature_type=SignatureType.QUALIFIED_SEAL,
            key_type=KeyType.RSA_3072,
            hash_algorithm=HashAlgorithm.SHA256,
            signed_by="tester",
            certificate_info=_CERT_INFO,
            qscd_sole_control_attested=False,
        )


# 4. Non-qualified signature types ignore the attestation flag.
@pytest.mark.parametrize(
    "sig_type,key_type",
    [
        (SignatureType.SES, KeyType.RSA_2048),
        (SignatureType.ADES, KeyType.RSA_2048),
        (SignatureType.ADVANCED_SEAL, KeyType.RSA_2048),
    ],
)
def test_non_qualified_ignores_attestation(sig_type, key_type, tmp_path):
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    # Default WallClockProvider is fine for non-qualified signature types.
    engine = QualifiedSignatureEngine(store=store)
    # Missing / False attestation must NOT raise for non-qualified types.
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-385",
        signature_type=sig_type,
        key_type=key_type,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        # qscd_sole_control_attested defaults False
    )
    assert record.qscd_sole_control_attested is False
    assert record.verification_state == SignatureVerificationState.PENDING_VERIFICATION


# 5. Attestation flag is bound into deterministic_hash.
def test_attestation_flag_binds_deterministic_hash(tmp_path):
    engine, store = _make_engine(tmp_path)
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-385",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        qscd_sole_control_attested=True,
    )
    # Tamper with the attestation flag post-sign and re-compute the hash.
    mutated_dict = record.to_dict()
    mutated_dict["qscd_sole_control_attested"] = False
    mutated = SignatureRecord.from_dict(mutated_dict)
    assert engine._compute_hash(mutated) != record.deterministic_hash


# 6. Attestation flag survives dict round-trip.
def test_attestation_flag_roundtrip(tmp_path):
    engine, store = _make_engine(tmp_path)
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="id-385",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        qscd_sole_control_attested=True,
    )
    reloaded = SignatureRecord.from_dict(record.to_dict())
    assert reloaded.qscd_sole_control_attested is True
    assert reloaded.deterministic_hash == record.deterministic_hash

    # from_dict default when key missing: legacy records (pre-385) default False.
    legacy_dict = record.to_dict()
    del legacy_dict["qscd_sole_control_attested"]
    legacy = SignatureRecord.from_dict(legacy_dict)
    assert legacy.qscd_sole_control_attested is False
