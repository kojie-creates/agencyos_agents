"""
WQ-UNI-384 — eIDAS 2.0 Art 42 qualified-timestamp surface tests.

Covers:
    1. happy_qualified_path — binding TSA + QES accepted, legally_binding=True.
    2. non_binding_provider_rejected_for_qes — WallClockProvider + QES raises
       SignatureError and nothing is persisted.
    3. token_roundtrip — timestamp_token/authority survive to_dict/from_dict
       and the deterministic_hash binds the token.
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
    TimestampProvider,
    TimestampProviderError,
    TimestampToken,
    WallClockProvider,
    RFC3161Provider,
    QUALIFIED_SIGNATURE_TYPES,
)
from src.protocols.runtime.governance.signature_store import SignatureStore


@dataclass(frozen=True)
class _StubBindingTSA:
    """Test-only binding provider. Deterministic token value."""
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
        return token.startswith("b64token::")


_CERT_INFO = {"serial": "SN-1", "issuer": "Test-CA"}


def _doc() -> dict:
    return {"id": "doc-384-1", "payload": "hello"}


# ---------------------------------------------------------------------------
# 1. happy qualified path
# ---------------------------------------------------------------------------

def test_happy_qualified_path_binding_tsa_accepted_for_qes(tmp_path):
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
    )
    record = engine.sign_document(
        document_or_action=_doc(),
        signer_identity_id="id-1",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        qscd_sole_control_attested=True,
    )
    assert record.timestamp_token is not None
    assert record.timestamp_token.startswith("b64token::")
    assert record.timestamp_authority == "tsa:test-qtsp"
    assert record.verification_state == SignatureVerificationState.PENDING_VERIFICATION

    proof = engine.validate_non_repudiation(record.signature_id)
    assert proof.legally_binding is True
    assert proof.proof_type == "cryptographic"


def test_validate_non_repudiation_qes_without_token_is_not_binding(tmp_path):
    """Predicate tightening: record with qualified signature_type but no token
    is NOT legally_binding. Guards against records loaded from persistence
    that predate the Art 42 contract."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    # Hand-craft a QES record with no timestamp_token (pre-384 persistence shape).
    record = SignatureRecord(
        signature_id="sig_legacy",
        document_or_action_id="doc-legacy",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        verification_state=SignatureVerificationState.PENDING_VERIFICATION,
        signer_identity_id="id-legacy",
        signature_value="sigval",
        signature_timestamp="2026-01-01T00:00:00+00:00",
        certificate_serial="SN-0",
        certificate_issuer="Legacy-CA",
    )
    store.append(record)
    engine = QualifiedSignatureEngine(store=store, timestamp_provider=WallClockProvider())
    proof = engine.validate_non_repudiation("sig_legacy")
    assert proof.legally_binding is False


def test_validate_non_repudiation_missing_signature_returns_non_binding(tmp_path):
    engine = QualifiedSignatureEngine(store=SignatureStore(storage_path=tmp_path / "sigs.jsonl"))
    proof = engine.validate_non_repudiation("sig_does_not_exist")
    assert proof.legally_binding is False
    assert proof.proof_type == "none"


# ---------------------------------------------------------------------------
# 2. non-binding provider rejected for QES
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "sig_type",
    sorted(QUALIFIED_SIGNATURE_TYPES, key=lambda s: s.value),
)
def test_non_binding_provider_rejected_for_qualified(sig_type, tmp_path):
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=WallClockProvider(),  # legally_binding=False
    )
    with pytest.raises(SignatureError, match="Art 42"):
        engine.sign_document(
            document_or_action=_doc(),
            signer_identity_id="id-1",
            signature_type=sig_type,
            key_type=KeyType.RSA_3072,
            hash_algorithm=HashAlgorithm.SHA256,
            signed_by="tester",
            certificate_info=_CERT_INFO,
            qscd_sole_control_attested=True,
        )
    # Nothing persisted.
    assert store.get_all() == []


def test_non_qualified_signature_accepts_wallclock_provider(tmp_path):
    """SES/ADES/ADVANCED_SEAL must still work with the default WallClockProvider."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(store=store)  # default WallClockProvider
    record = engine.sign_document(
        document_or_action=_doc(),
        signer_identity_id="id-1",
        signature_type=SignatureType.ADES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
    )
    assert record.timestamp_authority == "wallclock:local"
    assert record.timestamp_token is None  # wall-clock produces empty token

    proof = engine.validate_non_repudiation(record.signature_id)
    assert proof.legally_binding is False


def test_failing_provider_on_qes_raises_signature_error(tmp_path):
    @dataclass(frozen=True)
    class _BindingButFailing:
        authority_id: str = "tsa:binding-failing"
        legally_binding: bool = True
        algorithm: str = "rfc3161-sha256"

        def stamp(self, payload_hash: str) -> TimestampToken:
            raise TimestampProviderError("transient TSA failure")

        def verify(self, token, payload_hash):  # pragma: no cover
            return False

    engine2 = QualifiedSignatureEngine(
        store=SignatureStore(storage_path=tmp_path / "sigs.jsonl"),
        timestamp_provider=_BindingButFailing(),
    )
    with pytest.raises(SignatureError, match="TimestampProvider failed"):
        engine2.sign_document(
            document_or_action=_doc(),
            signer_identity_id="id-1",
            signature_type=SignatureType.QES,
            key_type=KeyType.RSA_3072,
            hash_algorithm=HashAlgorithm.SHA256,
            signed_by="tester",
            certificate_info=_CERT_INFO,
            qscd_sole_control_attested=True,
        )


def test_failing_provider_on_non_qualified_falls_back_to_wallclock(tmp_path):
    @dataclass(frozen=True)
    class _BindingButFailing:
        authority_id: str = "tsa:binding-failing"
        legally_binding: bool = True
        algorithm: str = "rfc3161-sha256"

        def stamp(self, payload_hash: str) -> TimestampToken:
            raise TimestampProviderError("transient TSA failure")

        def verify(self, token, payload_hash):  # pragma: no cover
            return False

    engine = QualifiedSignatureEngine(
        store=SignatureStore(storage_path=tmp_path / "sigs.jsonl"),
        timestamp_provider=_BindingButFailing(),
    )
    record = engine.sign_document(
        document_or_action=_doc(),
        signer_identity_id="id-1",
        signature_type=SignatureType.SES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
    )
    assert record.timestamp_authority == "wallclock:local"


# ---------------------------------------------------------------------------
# 3. round-trip + deterministic hash binds token
# ---------------------------------------------------------------------------

def test_token_roundtrip_and_hash_binds_token(tmp_path):
    engine = QualifiedSignatureEngine(
        store=SignatureStore(storage_path=tmp_path / "sigs.jsonl"),
        timestamp_provider=_StubBindingTSA(),
    )
    record = engine.sign_document(
        document_or_action=_doc(),
        signer_identity_id="id-1",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        qscd_sole_control_attested=True,
    )

    # Round-trip via dict.
    reloaded = SignatureRecord.from_dict(record.to_dict())
    assert reloaded.timestamp_token == record.timestamp_token
    assert reloaded.timestamp_authority == record.timestamp_authority
    assert reloaded.deterministic_hash == record.deterministic_hash

    # Hash binds token: flipping the token changes the hash.
    mutated = SignatureRecord(
        **{**record.to_dict(),
           "signature_type": record.signature_type,
           "key_type": record.key_type,
           "hash_algorithm": record.hash_algorithm,
           "verification_state": record.verification_state,
           "timestamp_token": "b64token::tampered"}
    )
    # Reconstruct via from_dict for correct enum hydration.
    mutated_dict = record.to_dict()
    mutated_dict["timestamp_token"] = "b64token::tampered"
    mutated = SignatureRecord.from_dict(mutated_dict)
    assert engine._compute_hash(mutated) != record.deterministic_hash


# ---------------------------------------------------------------------------
# Provider-surface coverage
# ---------------------------------------------------------------------------

def test_wallclock_provider_stamps_and_verifies():
    p = WallClockProvider()
    tok = p.stamp("deadbeef")
    assert tok.authority_id == "wallclock:local"
    assert tok.legally_binding is False
    assert tok.algorithm == "wallclock"
    assert tok.token == ""
    assert p.verify(tok.token, "deadbeef") is True


def test_rfc3161_provider_is_real_client():
    # WQ-UNI-2955: RFC3161Provider is now the real TSA client, not the stub.
    # It no longer raises NotImplementedError; it raises TimestampProviderError
    # when the transport fails (no live network in CI).
    p = RFC3161Provider()
    assert p.legally_binding is True
    # stamp without a transport raises TimestampProviderError (unreachable TSA)
    from src.protocols.runtime.governance.signature_schema import TimestampProviderError
    with pytest.raises((TimestampProviderError, Exception)):
        p.stamp("deadbeef")
    # verify with malformed base64 raises TimestampProviderError
    with pytest.raises(TimestampProviderError, match="not valid base64"):
        p.verify("!!!not-base64!!!", "deadbeef")


def test_timestamp_provider_protocol_runtime_check():
    assert isinstance(WallClockProvider(), TimestampProvider)
    assert isinstance(RFC3161Provider(), TimestampProvider)
    assert isinstance(_StubBindingTSA(), TimestampProvider)
