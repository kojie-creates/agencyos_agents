"""
WQ-UNI-383 — eIDAS 2.0 Art 32 CertificateChainValidator: Test Suite.

Covers:
    1. Happy path — valid chain via NullValidator preset.
    2. Expired leaf — NullValidator surfaces EXPIRED + not_expired=False.
    3. Revoked via StubOCSPValidator — NotImplementedError bubbles; and
       a REVOKED-returning test double drives engine to validation_status='revoked'.
    4. Validator-unavailable fail-closed in production_mode.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

import pytest

from src.protocols.runtime.governance.signature_engine import (
    QualifiedSignatureEngine,
    get_qualified_signature_engine,
)
from src.protocols.runtime.governance.signature_schema import (
    HashAlgorithm,
    KeyType,
    SignatureType,
    SignatureVerificationState,
)
from src.protocols.runtime.governance.signature_store import SignatureStore
from src.protocols.runtime.governance.signature_validator import (
    CertificateChainValidator,
    ChainValidationResult,
    ChainValidationStatus,
    NullValidator,
    OCSPRequest,
    OCSPResponse,
    StubOCSPValidator,
    ValidatorUnavailableError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sign(engine: QualifiedSignatureEngine, *, expires_at: str | None) -> str:
    """Sign a minimal document and return its signature_id."""
    record = engine.sign_document(
        document_or_action={"id": "doc_1", "content": "hello"},
        signer_identity_id="id_test",
        signature_type=SignatureType.ADES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info={"serial": "ABC123", "issuer": "CN=Test CA"},
        expires_at=expires_at,
    )
    return record.signature_id


class _RevokingValidator(CertificateChainValidator):
    """Test double — always reports REVOKED."""

    @property
    def validator_id(self) -> str:
        return "test_revoker"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        return ChainValidationResult(
            status=ChainValidationStatus.REVOKED,
            valid=False,
            checked_at=datetime.now(timezone.utc).isoformat(),
            validator_id=self.validator_id,
            failure_reasons=["Certificate revoked by OCSP responder"],
            issuer_verified=True,
            not_expired=True,
            not_revoked=False,
            integrity_verified=True,
        )


class _UnavailableValidator(CertificateChainValidator):
    """Test double — raises ValidatorUnavailableError."""

    @property
    def validator_id(self) -> str:
        return "test_unavailable"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        raise ValidatorUnavailableError("OCSP responder unreachable")


# ---------------------------------------------------------------------------
# Dataclass & interface tests (fast unit coverage)
# ---------------------------------------------------------------------------

def test_null_validator_happy_path_non_expired_cert():
    """NullValidator returns VALID for a non-expired cert and marks all Art 32 booleans True."""
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    result = NullValidator().validate(
        OCSPRequest(
            certificate_serial="SER1",
            certificate_issuer="CN=Test",
            expires_at=future,
        )
    )
    assert result.valid is True
    assert result.status is ChainValidationStatus.VALID
    assert result.validator_id == "null"
    assert result.issuer_verified
    assert result.not_expired
    assert result.not_revoked
    assert result.integrity_verified
    assert result.failure_reasons == []


def test_null_validator_no_expires_at_treated_as_valid():
    """A missing expires_at defaults to not_expired=True."""
    result = NullValidator().validate(
        OCSPRequest(
            certificate_serial="SER1",
            certificate_issuer="CN=Test",
            expires_at=None,
        )
    )
    assert result.valid is True
    assert result.not_expired is True


def test_null_validator_expired_cert_returns_expired_status():
    """Expired cert yields EXPIRED, not_expired=False, with a failure reason."""
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    result = NullValidator().validate(
        OCSPRequest(
            certificate_serial="SER1",
            certificate_issuer="CN=Test",
            expires_at=past,
        )
    )
    assert result.valid is False
    assert result.status is ChainValidationStatus.EXPIRED
    assert result.not_expired is False
    assert "Certificate expired" in result.failure_reasons


def test_null_validator_unparseable_expires_at_flags_failure():
    """Garbage expires_at is reported as failure rather than silently trusted."""
    result = NullValidator().validate(
        OCSPRequest(
            certificate_serial="SER1",
            certificate_issuer="CN=Test",
            expires_at="not-a-date",
        )
    )
    assert result.valid is False
    assert result.not_expired is False
    assert any("Unparseable" in r for r in result.failure_reasons)


def test_null_validator_preset_is_returned_as_is():
    """A preset ChainValidationResult is returned verbatim (test-harness path)."""
    preset = ChainValidationResult(
        status=ChainValidationStatus.UNTRUSTED_ISSUER,
        valid=False,
        checked_at="1970-01-01T00:00:00+00:00",
        validator_id="null",
        failure_reasons=["untrusted"],
        issuer_verified=False,
        not_expired=True,
        not_revoked=True,
        integrity_verified=True,
    )
    assert NullValidator(preset=preset).validate(
        OCSPRequest(certificate_serial="X", certificate_issuer="Y", expires_at=None)
    ) is preset


def test_stub_ocsp_validator_raises_not_implemented():
    """StubOCSPValidator.validate raises NotImplementedError."""
    with pytest.raises(NotImplementedError):
        StubOCSPValidator().validate(
            OCSPRequest(certificate_serial="S", certificate_issuer="I", expires_at=None)
        )
    assert StubOCSPValidator().validator_id == "ocsp_stub"


def test_ocsp_response_dataclass_is_frozen_and_captures_mandatory_fields():
    """OCSPResponse carries the four mandatory fields and is immutable."""
    resp = OCSPResponse(
        serial="S1",
        status=ChainValidationStatus.VALID,
        produced_at="2026-04-20T00:00:00+00:00",
        responder_id="resp-1",
    )
    assert resp.serial == "S1"
    assert resp.status is ChainValidationStatus.VALID
    assert resp.produced_at == "2026-04-20T00:00:00+00:00"
    assert resp.responder_id == "resp-1"
    assert resp.next_update is None
    with pytest.raises(Exception):
        resp.serial = "S2"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Engine integration tests (the 4 prescribed scenarios)
# ---------------------------------------------------------------------------

def test_happy_path_valid_chain_via_null_validator():
    """Engine default NullValidator + non-expired cert -> certificate_chain_valid=True."""
    engine = QualifiedSignatureEngine(store=SignatureStore())
    sig_id = _sign(
        engine, expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    )
    result = engine.verify_signature(sig_id, verified_by="qa")
    assert result.certificate_chain_valid is True
    assert result.validation_status == "valid"


def test_expired_leaf_surfaced_as_expired():
    """Expired leaf via NullValidator -> validation_status='expired', chain_valid=False."""
    engine = QualifiedSignatureEngine(store=SignatureStore())
    sig_id = _sign(
        engine, expires_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    )
    result = engine.verify_signature(sig_id, verified_by="qa")
    assert result.certificate_chain_valid is False
    assert result.validation_status == "expired"
    assert any("expired" in r.lower() for r in result.failure_reasons)


def test_revoked_via_test_double_validator():
    """Revoking validator -> validation_status='revoked', chain_valid=False."""
    engine = QualifiedSignatureEngine(
        store=SignatureStore(), chain_validator=_RevokingValidator()
    )
    sig_id = _sign(
        engine, expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    )
    result = engine.verify_signature(sig_id, verified_by="qa")
    assert result.certificate_chain_valid is False
    assert result.validation_status == "revoked"
    assert any("revoked" in r.lower() for r in result.failure_reasons)


def test_stub_ocsp_validator_not_implemented_bubbles_from_engine():
    """StubOCSPValidator wired to engine -> NotImplementedError propagates on verify."""
    engine = QualifiedSignatureEngine(
        store=SignatureStore(), chain_validator=StubOCSPValidator()
    )
    sig_id = _sign(
        engine, expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    )
    with pytest.raises(NotImplementedError):
        engine.verify_signature(sig_id, verified_by="qa")


def test_validator_unavailable_production_mode_fail_closed():
    """production_mode=True with chain_validator=None -> refuse to validate."""
    engine = QualifiedSignatureEngine(
        store=SignatureStore(), chain_validator=None, production_mode=True
    )
    sig_id = _sign(
        engine, expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    )
    result = engine.verify_signature(sig_id, verified_by="qa")
    assert result.certificate_chain_valid is False
    assert result.validation_status == "invalid"
    assert any(
        "no chain validator configured" in r for r in result.failure_reasons
    )


def test_validator_unavailable_exception_mapped_to_validator_unavailable_status():
    """ValidatorUnavailableError raised by injected validator is caught and surfaced."""
    engine = QualifiedSignatureEngine(
        store=SignatureStore(), chain_validator=_UnavailableValidator()
    )
    sig_id = _sign(
        engine, expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    )
    result = engine.verify_signature(sig_id, verified_by="qa")
    assert result.certificate_chain_valid is False
    assert result.validation_status == "invalid"
    assert any("Validator unavailable" in r for r in result.failure_reasons)


def test_get_qualified_signature_engine_factory_passes_chain_validator_through():
    """Factory plumbs chain_validator and production_mode onto the engine."""
    validator = NullValidator()
    engine = get_qualified_signature_engine(
        chain_validator=validator, production_mode=True
    )
    assert engine._chain_validator is validator  # noqa: SLF001
    assert engine._production_mode is True  # noqa: SLF001


def test_engine_default_constructor_uses_null_validator():
    """Constructor with no args (non-production) installs NullValidator as default."""
    engine = QualifiedSignatureEngine(store=SignatureStore())
    assert isinstance(engine._chain_validator, NullValidator)  # noqa: SLF001
    assert engine._production_mode is False  # noqa: SLF001
