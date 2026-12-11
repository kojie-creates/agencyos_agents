"""
WQ-UNI-386 — eIDAS 2.0 Art 33 qualified validation-service façade tests.

Covers the five-case architect test contract:

    T1 happy_path_qes_valid_chain
        QES signature + NullValidator VALID + legally_binding=True
        => qualified_signature_valid=True; all sub-fields populated.

    T2 collect_all_aggregates_multiple_failures
        Invalid cryptographic signature (bytes tampered) + REVOKED chain
        => verify_signature AND chain both contribute failure_reasons;
        qualified_signature_valid=False.

    T3 validator_unavailable_collected_not_raised
        ValidatorUnavailableError => certificate_status="unavailable",
        reason collected, no exception escapes.

    T4 unknown_signature_id_raises
        Unknown signature_id => ValueError (domain precondition).

    T5 report_digest_deterministic_and_bound_to_fields
        Same inputs => identical body-canonical digest; mutating a covered
        field changes the digest.

Fence: we do NOT exercise report self-signing (deferred — recursive Art 33).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import pytest

from src.protocols.runtime.governance.signature_engine import QualifiedSignatureEngine
from src.protocols.runtime.governance.signature_schema import (
    HashAlgorithm,
    KeyType,
    SignatureType,
    TimestampToken,
)
from src.protocols.runtime.governance.signature_store import SignatureStore
from src.protocols.runtime.governance.signature_validation_service import (
    QualifiedValidationReport,
    QualifiedValidationService,
    _canonical_report_body,
)
from src.protocols.runtime.governance.signature_validator import (
    CertificateChainValidator,
    ChainValidationResult,
    ChainValidationStatus,
    NullValidator,
    OCSPRequest,
    ValidatorUnavailableError,
)


# --------------------------------------------------------------------------- #
# Test helpers
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _StubBindingTSA:
    """Qualified-timestamp provider stub (legally_binding=True)."""

    authority_id: str = "tsa:test-qtsp-386"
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


class _RevokedValidator(CertificateChainValidator):
    """Always-REVOKED chain validator (contract-only)."""

    @property
    def validator_id(self) -> str:
        return "revoked-stub"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        return ChainValidationResult(
            status=ChainValidationStatus.REVOKED,
            valid=False,
            checked_at=datetime.now(timezone.utc).isoformat(),
            validator_id=self.validator_id,
            failure_reasons=["certificate revoked by issuer CA"],
            issuer_verified=True,
            not_expired=True,
            not_revoked=False,
            integrity_verified=True,
        )


class _UnavailableValidator(CertificateChainValidator):
    """Always raises ValidatorUnavailableError."""

    @property
    def validator_id(self) -> str:
        return "unavailable-stub"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        raise ValidatorUnavailableError("OCSP responder unreachable (stub)")


_CERT_INFO = {"serial": "SN-386", "issuer": "Test-CA-386"}
_DOC = {"id": "doc-386", "payload": "art33"}
_FAR_FUTURE = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()


def _make_engine(tmp_path) -> QualifiedSignatureEngine:
    """Engine with qualified-binding TSA + default NullValidator."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    return QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
        chain_validator=NullValidator(),
    )


def _sign_qes(engine: QualifiedSignatureEngine, document_bytes: bytes):
    return engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="signer-386",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_bytes=document_bytes,
        expires_at=_FAR_FUTURE,
        qscd_sole_control_attested=True,
    )


# --------------------------------------------------------------------------- #
# T1 — happy path
# --------------------------------------------------------------------------- #


def test_happy_path_qes_with_null_validator_is_qualified_valid(tmp_path):
    engine = _make_engine(tmp_path)
    doc_bytes = b"the signed document bytes 386"
    record = _sign_qes(engine, doc_bytes)

    svc = QualifiedValidationService(engine, default_chain_validator=NullValidator())
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=doc_bytes,
    )

    assert isinstance(report, QualifiedValidationReport)
    assert report.qualified_signature_valid is True
    assert report.certificate_status == ChainValidationStatus.VALID.value
    assert report.signer_identity == "signer-386"
    assert report.timestamp_verified is True
    assert report.non_repudiation_binding is True
    assert report.validation_state == "valid"
    assert report.failure_reasons == []
    assert report.report_signature is None  # §5 fence — deferred
    assert len(report.report_digest) == 64   # sha256 hex
    assert report.report_id.startswith("qvr_")

    # to_dict / from_dict round-trip preserves fields.
    rehydrated = QualifiedValidationReport.from_dict(report.to_dict())
    assert rehydrated == report


# --------------------------------------------------------------------------- #
# T2 — collect-all on multiple failures
# --------------------------------------------------------------------------- #


def test_collect_all_aggregates_crypto_and_chain_failures(tmp_path):
    """Bad document bytes + REVOKED chain both contribute failure_reasons."""
    engine = _make_engine(tmp_path)
    doc_bytes = b"original doc"
    record = _sign_qes(engine, doc_bytes)

    svc = QualifiedValidationService(engine)
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=b"TAMPERED DOCUMENT",  # Art 26(d) mismatch
        chain_validator=_RevokedValidator(),
    )

    assert report.qualified_signature_valid is False
    assert report.certificate_status == ChainValidationStatus.REVOKED.value
    # Crypto-integrity failure is present...
    assert any("Art 26(d)" in r for r in report.failure_reasons)
    # ...and the chain failure is present too — collect-all, not fail-fast.
    assert any("revoked" in r.lower() for r in report.failure_reasons)
    assert report.validation_state != "valid"


# --------------------------------------------------------------------------- #
# T3 — ValidatorUnavailableError is caught, not raised
# --------------------------------------------------------------------------- #


def test_validator_unavailable_surfaces_as_status_not_exception(tmp_path):
    engine = _make_engine(tmp_path)
    doc_bytes = b"doc for unavailability test"
    record = _sign_qes(engine, doc_bytes)

    svc = QualifiedValidationService(engine)
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=doc_bytes,
        chain_validator=_UnavailableValidator(),
    )

    assert report.certificate_status == "unavailable"
    assert report.qualified_signature_valid is False
    assert any("unavailable" in r.lower() for r in report.failure_reasons)


def test_no_chain_validator_yields_not_checked(tmp_path):
    """Coverage for the certificate_status='not_checked' branch."""
    # Engine without a default chain validator is fine here; the service
    # explicitly uses the injected one, and we pass None.
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
        chain_validator=NullValidator(),  # engine.verify_signature still needs one
    )
    doc_bytes = b"doc for not_checked branch"
    record = _sign_qes(engine, doc_bytes)

    svc = QualifiedValidationService(engine)  # no default_chain_validator
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=doc_bytes,
        chain_validator=None,
    )
    assert report.certificate_status == "not_checked"
    # Not gated on chain; still qualified-valid because crypto + timestamp +
    # non-repudiation hold.
    assert report.qualified_signature_valid is True


# --------------------------------------------------------------------------- #
# T4 — unknown signature_id raises
# --------------------------------------------------------------------------- #


def test_unknown_signature_id_raises_value_error(tmp_path):
    engine = _make_engine(tmp_path)
    svc = QualifiedValidationService(engine)
    with pytest.raises(ValueError, match="sig_does_not_exist"):
        svc.validate_qualified_signature(
            signature_id="sig_does_not_exist",
            verified_by="qa",
        )


def test_engine_without_store_attribute_raises_value_error():
    """Defensive guard: lookup must fail loudly if the engine has no store."""

    class _StorelessEngine:
        pass

    svc = QualifiedValidationService(_StorelessEngine())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="no attached store"):
        svc.validate_qualified_signature(
            signature_id="sig_whatever",
            verified_by="qa",
        )


# --------------------------------------------------------------------------- #
# T5 — report digest is deterministic and bound to report fields
# --------------------------------------------------------------------------- #


class _ExpiredNoReasonsValidator(CertificateChainValidator):
    """Chain validator reporting invalid WITHOUT failure_reasons — exercises
    the synthesised 'Art 32: chain status=...' fallback reason branch."""

    @property
    def validator_id(self) -> str:
        return "expired-noreasons-stub"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        return ChainValidationResult(
            status=ChainValidationStatus.EXPIRED,
            valid=False,
            checked_at=datetime.now(timezone.utc).isoformat(),
            validator_id=self.validator_id,
            failure_reasons=[],
            issuer_verified=True,
            not_expired=False,
            not_revoked=True,
            integrity_verified=True,
        )


def test_chain_invalid_without_reasons_uses_status_fallback(tmp_path):
    engine = _make_engine(tmp_path)
    doc_bytes = b"doc for no-reasons chain branch"
    record = _sign_qes(engine, doc_bytes)

    svc = QualifiedValidationService(engine)
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=doc_bytes,
        chain_validator=_ExpiredNoReasonsValidator(),
    )
    assert report.certificate_status == ChainValidationStatus.EXPIRED.value
    assert any("Art 32: chain status=expired" in r for r in report.failure_reasons)
    assert report.qualified_signature_valid is False


def test_non_qes_signature_flips_non_repudiation_binding_false(tmp_path):
    """AES (advanced) signature => legally_binding=False, aggregate False."""
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    engine = QualifiedSignatureEngine(
        store=store,
        timestamp_provider=_StubBindingTSA(),
        chain_validator=NullValidator(),
    )
    # ADES does not require qscd_sole_control_attested.
    record = engine.sign_document(
        document_or_action=_DOC,
        signer_identity_id="signer-386-ades",
        signature_type=SignatureType.ADES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_bytes=b"ades doc",
        expires_at=_FAR_FUTURE,
    )

    svc = QualifiedValidationService(engine, default_chain_validator=NullValidator())
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=b"ades doc",
    )
    assert report.non_repudiation_binding is False
    assert report.qualified_signature_valid is False
    assert any("not legally_binding" in r for r in report.failure_reasons)


def test_missing_timestamp_token_flips_timestamp_verified_false(tmp_path):
    """A record lacking a timestamp_token surfaces Art 42 failure at validate-time."""
    from dataclasses import replace

    engine = _make_engine(tmp_path)
    record = _sign_qes(engine, b"doc for ts strip")

    # Replace the stored record with one whose timestamp_token is None, to
    # exercise the validate-time Art 42 guard (sign-time prevents QES from
    # being issued this way, so we synthesise the post-persistence scenario).
    store = engine._store
    stripped = replace(record, timestamp_token=None)
    store._signatures = [stripped]  # type: ignore[attr-defined]

    svc = QualifiedValidationService(engine, default_chain_validator=NullValidator())
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=b"doc for ts strip",
    )
    assert report.timestamp_verified is False
    assert any("Art 42" in r for r in report.failure_reasons)
    assert report.qualified_signature_valid is False


def test_report_digest_is_deterministic_and_field_bound():
    """Same body => same digest; mutating any covered field => different digest."""
    base_kwargs = dict(
        report_id="qvr_fixed_id",
        signature_id="sig_fixed",
        qualified_signature_valid=True,
        certificate_status="valid",
        signer_identity="signer-x",
        timestamp_verified=True,
        non_repudiation_binding=True,
        validation_state="valid",
        failure_reasons=[],
        report_signed_at="2026-04-21T00:00:00+00:00",
    )

    body_a = _canonical_report_body(**base_kwargs)
    body_b = _canonical_report_body(**base_kwargs)
    assert body_a == body_b
    assert hashlib.sha256(body_a.encode()).hexdigest() == hashlib.sha256(body_b.encode()).hexdigest()

    mutated = dict(base_kwargs)
    mutated["qualified_signature_valid"] = False
    assert hashlib.sha256(_canonical_report_body(**mutated).encode()).hexdigest() \
        != hashlib.sha256(body_a.encode()).hexdigest()

    mutated2 = dict(base_kwargs)
    mutated2["failure_reasons"] = ["a new reason"]
    assert hashlib.sha256(_canonical_report_body(**mutated2).encode()).hexdigest() \
        != hashlib.sha256(body_a.encode()).hexdigest()


def test_report_digest_matches_canonical_body_in_live_report(tmp_path):
    """The digest emitted on a live report equals sha256 of its canonical body."""
    engine = _make_engine(tmp_path)
    doc_bytes = b"doc for digest binding"
    record = _sign_qes(engine, doc_bytes)

    svc = QualifiedValidationService(engine, default_chain_validator=NullValidator())
    report = svc.validate_qualified_signature(
        signature_id=record.signature_id,
        verified_by="qa",
        document_bytes=doc_bytes,
    )

    expected_body = _canonical_report_body(
        report_id=report.report_id,
        signature_id=report.signature_id,
        qualified_signature_valid=report.qualified_signature_valid,
        certificate_status=report.certificate_status,
        signer_identity=report.signer_identity,
        timestamp_verified=report.timestamp_verified,
        non_repudiation_binding=report.non_repudiation_binding,
        validation_state=report.validation_state,
        failure_reasons=report.failure_reasons,
        report_signed_at=report.report_signed_at,
    )
    assert report.report_digest == hashlib.sha256(expected_body.encode()).hexdigest()
