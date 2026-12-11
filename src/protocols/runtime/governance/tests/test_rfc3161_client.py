"""
WQ-UNI-2955 -- Tests for the real RFC 3161 qualified-timestamp client.

Test contract (per architect design note):
  T1  test_rfc3161_stamp_round_trip_via_fake_transport
  T2  test_rfc3161_verify_round_trip
  T3  test_rfc3161_verify_imprint_mismatch_returns_false
  T4  test_rfc3161_malformed_response_raises_timestamp_provider_error
  T5  test_rfc3161_authority_unreachable_raises_timestamp_provider_error
  T6  test_rfc3161_integrates_with_qes_sign_path
  T7  test_rfc3161_chain_validator_revoked_fails_verify

No live network calls -- all tests use FakeTransport with canned DER or
mocked internal helpers.
"""

from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timezone
from typing import Optional, Tuple
from unittest.mock import MagicMock, patch

import pytest

from pyasn1.codec.der import decoder as asn1_decoder
from pyasn1.codec.der import encoder as asn1_encoder
from pyasn1.type import univ, useful, tag, namedtype
from pyasn1_modules import rfc2315, rfc2459
import rfc3161ng
from rfc3161ng.types import (
    MessageImprint,
    PKIStatus,
    PKIStatusInfo,
    TSTInfo,
    TimeStampReq,
    TimeStampResp,
)

from src.protocols.runtime.governance.rfc3161_client import (
    RFC3161Provider,
    _build_timestamp_request,
    _decode_tsr,
    _check_pki_status,
    _check_imprint,
    _check_policy,
    _extract_tsa_cert_info,
    _parse_generalized_time,
    _hex_to_bytes,
    _decode_tst_info,
)
from src.protocols.runtime.governance.rfc3161_transport import HttpResponse, HttpTransport
from src.protocols.runtime.governance.signature_schema import (
    TimestampProviderError,
    TimestampToken,
    TimestampProvider,
)
from src.protocols.runtime.governance.signature_validator import (
    CertificateChainValidator,
    ChainValidationResult,
    ChainValidationStatus,
    NullValidator,
    OCSPRequest,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PAYLOAD = b"hello world"
_PAYLOAD_HASH = hashlib.sha256(_PAYLOAD).hexdigest()
_HASH_BYTES = hashlib.sha256(_PAYLOAD).digest()
_OTHER_PAYLOAD_HASH = hashlib.sha256(b"different payload").hexdigest()


# ---------------------------------------------------------------------------
# Fixture DER builder
# ---------------------------------------------------------------------------

def _build_tst_info(hash_bytes: bytes) -> TSTInfo:
    """Build a TSTInfo pyasn1 object for the given hash bytes."""
    tst_info = TSTInfo()
    tst_info["version"] = 1
    tst_info["policy"] = univ.ObjectIdentifier((1, 2, 3, 4,))
    tst_info["serialNumber"] = 42

    alg_id = rfc2459.AlgorithmIdentifier()
    alg_id.setComponentByPosition(0, rfc3161ng.id_sha256)
    msg_imprint = MessageImprint()
    msg_imprint.setComponentByPosition(0, alg_id)
    msg_imprint.setComponentByPosition(1, hash_bytes)
    tst_info["messageImprint"] = msg_imprint

    tst_info["genTime"] = useful.GeneralizedTime("20240101120000Z")
    return tst_info


def _build_fake_tsr_with_mock_tst_info(hash_bytes: bytes, pki_status: int = 0) -> bytes:
    """Build a minimal TimeStampResp DER with the given PKIStatus.

    The timeStampToken is a minimal but parseable ContentInfo stub.  Tests
    that need TSTInfo access must patch _decode_tst_info.

    Strategy: build raw DER bytes that satisfy asn1_decoder.decode(raw,
    asn1Spec=TimeStampResp()) without error.  We use the PKIStatusInfo
    + a ContentInfo with no content (contentType only) for the token.
    """
    status_info = PKIStatusInfo()
    status_info["status"] = pki_status

    # Build a minimal ContentInfo with only contentType set.
    # TimeStampToken is ContentInfo; we set only the OID to avoid
    # tag-incompatibility on the content [0] EXPLICIT field.
    tst_token_der = _minimal_contentinfo_der()

    # Build the full TSR: SEQUENCE { PKIStatusInfo, TimeStampToken }
    # We use raw DER construction to avoid pyasn1 type-checking issues
    # with the optional timeStampToken field.
    status_der = asn1_encoder.encode(status_info)

    # Wrap tst_token_der in the TimeStampResp SEQUENCE
    inner = status_der + tst_token_der
    tsr_der = _wrap_sequence(inner)
    return tsr_der


def _minimal_contentinfo_der() -> bytes:
    """Return minimal ContentInfo DER: SEQUENCE { OID signedData }."""
    # SEQUENCE { OID(1.2.840.113549.1.7.2) }
    oid_der = asn1_encoder.encode(
        univ.ObjectIdentifier((1, 2, 840, 113549, 1, 7, 2))
    )
    return _wrap_sequence(oid_der)


def _wrap_sequence(content: bytes) -> bytes:
    """Wrap content bytes in a DER SEQUENCE tag+length."""
    length = len(content)
    if length < 0x80:
        length_bytes = bytes([length])
    elif length < 0x100:
        length_bytes = bytes([0x81, length])
    else:
        length_bytes = bytes([0x82, (length >> 8) & 0xFF, length & 0xFF])
    return b"\x30" + length_bytes + content


def _build_minimal_tsr_der(pki_status: int = 0) -> bytes:
    """Build the smallest possible valid TimeStampResp DER (status only).

    Tests that only need to check PKIStatus can use this.
    """
    status_info = PKIStatusInfo()
    status_info["status"] = pki_status
    tsr = TimeStampResp()
    tsr["status"] = status_info
    return asn1_encoder.encode(tsr)


# ---------------------------------------------------------------------------
# FakeTransport
# ---------------------------------------------------------------------------


class FakeTransport:
    """Test-only HttpTransport returning canned bytes."""

    def __init__(
        self,
        response_body: bytes,
        status: int = 200,
        raise_exc: Optional[Exception] = None,
    ) -> None:
        self._body = response_body
        self._status = status
        self._raise = raise_exc
        self.calls: list = []

    def post(
        self,
        url: str,
        data: bytes,
        content_type: str,
        timeout: float,
        auth: Optional[Tuple[str, str]] = None,
    ) -> HttpResponse:
        self.calls.append({"url": url, "data": data, "auth": auth})
        if self._raise is not None:
            raise self._raise
        return HttpResponse(
            status=self._status,
            body=self._body,
            content_type="application/timestamp-reply",
        )


class RevokedValidator(CertificateChainValidator):
    """Test chain validator that always returns REVOKED."""

    @property
    def validator_id(self) -> str:
        return "test:revoked"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        now = datetime.now(timezone.utc).isoformat()
        return ChainValidationResult(
            status=ChainValidationStatus.REVOKED,
            valid=False,
            checked_at=now,
            validator_id=self.validator_id,
            failure_reasons=["Certificate revoked (test)"],
            issuer_verified=True,
            not_expired=True,
            not_revoked=False,
            integrity_verified=True,
        )


# ---------------------------------------------------------------------------
# Helper: stamp provider with mocked internals
# ---------------------------------------------------------------------------


def _make_stamp_provider(hash_bytes=_HASH_BYTES, pki_status=0, **kwargs):
    """Return (provider, transport, fake_tst_info) for stamp tests."""
    body = _build_fake_tsr_with_mock_tst_info(hash_bytes, pki_status)
    transport = FakeTransport(response_body=body)
    tst_info = _build_tst_info(hash_bytes)
    provider = RFC3161Provider(http_transport=transport, **kwargs)
    return provider, transport, tst_info


# ---------------------------------------------------------------------------
# Unit tests -- helpers
# ---------------------------------------------------------------------------


class TestBuildTimestampRequest:
    def test_produces_decodable_tsq(self) -> None:
        tsq_der = _build_timestamp_request(_HASH_BYTES)
        tsq, remainder = asn1_decoder.decode(tsq_der, asn1Spec=TimeStampReq())
        assert not remainder
        imprint = tsq["messageImprint"]
        assert bytes(imprint["hashedMessage"]) == _HASH_BYTES

    def test_cert_req_set_true(self) -> None:
        tsq_der = _build_timestamp_request(_HASH_BYTES)
        tsq, _ = asn1_decoder.decode(tsq_der, asn1Spec=TimeStampReq())
        assert bool(tsq["certReq"]) is True


class TestDecodeHelpers:
    def test_decode_tsr_valid(self) -> None:
        body = _build_minimal_tsr_der()
        tsr = _decode_tsr(body)
        assert tsr is not None

    def test_decode_tsr_garbage_raises(self) -> None:
        with pytest.raises(Exception):
            _decode_tsr(b"\x00\x01\x02\x03 garbage bytes definitely not DER")

    def test_check_pki_status_granted_ok(self) -> None:
        body = _build_minimal_tsr_der(pki_status=0)
        tsr = _decode_tsr(body)
        _check_pki_status(tsr)  # should not raise

    def test_check_pki_status_granted_with_mods_ok(self) -> None:
        body = _build_minimal_tsr_der(pki_status=1)
        tsr = _decode_tsr(body)
        _check_pki_status(tsr)  # should not raise

    def test_check_pki_status_rejected_raises(self) -> None:
        body = _build_minimal_tsr_der(pki_status=2)
        tsr = _decode_tsr(body)
        with pytest.raises(TimestampProviderError, match="tsa rejected"):
            _check_pki_status(tsr)

    def test_parse_generalized_time_utc_z(self) -> None:
        result = _parse_generalized_time("20240101120000Z")
        assert "2024-01-01" in result

    def test_parse_generalized_time_fractional(self) -> None:
        result = _parse_generalized_time("20240101120000.000Z")
        assert "2024-01-01" in result

    def test_parse_generalized_time_utctime_short(self) -> None:
        result = _parse_generalized_time("240101120000Z")
        assert "2024-01-01" in result

    def test_parse_generalized_time_unparseable_passthrough(self) -> None:
        raw = "not-a-time"
        assert _parse_generalized_time(raw) == raw

    def test_hex_to_bytes_valid(self) -> None:
        assert _hex_to_bytes("deadbeef") == b"\xde\xad\xbe\xef"

    def test_hex_to_bytes_invalid_raises(self) -> None:
        with pytest.raises(ValueError):
            _hex_to_bytes("not-hex!")

    def test_extract_cert_info_no_tst_returns_none(self) -> None:
        body = _build_minimal_tsr_der()
        tsr = _decode_tsr(body)
        result = _extract_tsa_cert_info(tsr)
        assert result is None


class TestCheckHelpers:
    def _make_tst_info(self, hash_bytes: bytes = _HASH_BYTES) -> TSTInfo:
        return _build_tst_info(hash_bytes)

    def test_check_imprint_matching_ok(self) -> None:
        tst_info = self._make_tst_info()
        _check_imprint(tst_info, _HASH_BYTES)  # should not raise

    def test_check_imprint_mismatch_raises(self) -> None:
        tst_info = self._make_tst_info()
        with pytest.raises(TimestampProviderError, match="tsa imprint mismatch"):
            _check_imprint(tst_info, b"\x00" * 32)

    def test_check_policy_match_ok(self) -> None:
        tst_info = self._make_tst_info()
        _check_policy(tst_info, "1.2.3.4")  # should not raise

    def test_check_policy_mismatch_raises(self) -> None:
        tst_info = self._make_tst_info()
        with pytest.raises(TimestampProviderError, match="tsa policy mismatch"):
            _check_policy(tst_info, "9.9.9.9")


# ---------------------------------------------------------------------------
# Construction tests
# ---------------------------------------------------------------------------


class TestRFC3161ProviderConstruction:
    def test_default_attributes(self) -> None:
        p = RFC3161Provider()
        assert p.authority_id == "tsa:rfc3161"
        assert p.legally_binding is True
        assert p.algorithm == "rfc3161-sha256"

    def test_custom_attributes(self) -> None:
        p = RFC3161Provider(
            authority_id="tsa:custom",
            legally_binding=False,
            algorithm="rfc3161-sha512",
        )
        assert p.authority_id == "tsa:custom"
        assert p.legally_binding is False

    def test_satisfies_timestamp_provider_protocol(self) -> None:
        p = RFC3161Provider()
        assert isinstance(p, TimestampProvider)

    def test_construction_with_nonexistent_cert_bundle(self, tmp_path) -> None:
        p = RFC3161Provider(cert_bundle_path=str(tmp_path / "missing.pem"))
        assert p._cert_bundle is None

    def test_construction_with_existing_cert_bundle(self, tmp_path) -> None:
        pem_file = tmp_path / "bundle.pem"
        pem_file.write_bytes(b"-----BEGIN CERTIFICATE-----\n")
        p = RFC3161Provider(cert_bundle_path=str(pem_file))
        assert p._cert_bundle == b"-----BEGIN CERTIFICATE-----\n"

    def test_default_transport_is_requests_transport(self) -> None:
        from src.protocols.runtime.governance.rfc3161_transport import RequestsTransport
        p = RFC3161Provider()
        assert isinstance(p._transport, RequestsTransport)

    def test_default_chain_validator_is_null(self) -> None:
        p = RFC3161Provider()
        assert isinstance(p._chain_validator, NullValidator)

    def test_construction_cert_bundle_empty_string(self) -> None:
        p = RFC3161Provider(cert_bundle_path="")
        assert p._cert_bundle is None


# ---------------------------------------------------------------------------
# T1: stamp round-trip via FakeTransport
# ---------------------------------------------------------------------------


class TestStampRoundTrip:
    """T1 -- stamp() with FakeTransport and mocked _decode_tst_info returns
    a valid TimestampToken with legally_binding=True."""

    def test_stamp_returns_timestamp_token(self) -> None:
        provider, transport, tst_info = _make_stamp_provider()
        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            token = provider.stamp(_PAYLOAD_HASH)

        assert isinstance(token, TimestampToken)
        assert token.legally_binding is True
        assert token.algorithm == "rfc3161-sha256"
        assert token.authority_id == "tsa:rfc3161"
        assert token.token != ""
        assert "2024" in token.stamped_at

    def test_stamp_token_is_valid_base64(self) -> None:
        provider, transport, tst_info = _make_stamp_provider()
        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            token = provider.stamp(_PAYLOAD_HASH)

        decoded = base64.b64decode(token.token)
        assert len(decoded) > 0

    def test_stamp_get_timestamp_fallback_on_exception(self) -> None:
        provider, _, tst_info = _make_stamp_provider()
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", side_effect=ValueError("bad")),
        ):
            token = provider.stamp(_PAYLOAD_HASH)
        assert token.stamped_at  # non-empty fallback

    def test_stamp_passes_auth_to_transport(self) -> None:
        provider, transport, tst_info = _make_stamp_provider(auth=("user", "pass"))
        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            provider.stamp(_PAYLOAD_HASH)
        assert transport.calls[0]["auth"] == ("user", "pass")

    def test_stamp_with_policy_oid_match(self) -> None:
        provider, _, tst_info = _make_stamp_provider(policy_oid="1.2.3.4")
        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            token = provider.stamp(_PAYLOAD_HASH)
        assert token.token != ""

    def test_stamp_with_policy_oid_mismatch_raises(self) -> None:
        provider, _, tst_info = _make_stamp_provider(policy_oid="9.9.9.9")
        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            with pytest.raises(TimestampProviderError, match="tsa policy mismatch"):
                provider.stamp(_PAYLOAD_HASH)

    def test_stamp_tst_info_extraction_failure_raises(self) -> None:
        provider, _, _ = _make_stamp_provider()
        with patch(
            "runtime.governance.rfc3161_client._decode_tst_info",
            side_effect=ValueError("bad structure"),
        ):
            with pytest.raises(TimestampProviderError, match="tsa response parse error"):
                provider.stamp(_PAYLOAD_HASH)

    def test_stamp_gentime_without_tzinfo_gets_utc(self) -> None:
        """get_timestamp returning naive datetime gets UTC attached."""
        provider, _, tst_info = _make_stamp_provider()
        naive_dt = datetime(2024, 1, 1, 12, 0, 0)  # no tzinfo
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=naive_dt),
        ):
            token = provider.stamp(_PAYLOAD_HASH)
        assert "+00:00" in token.stamped_at


# ---------------------------------------------------------------------------
# T2: verify round-trip
# ---------------------------------------------------------------------------


class TestVerifyRoundTrip:
    """T2 -- verify(token, payload_hash) returns True for a valid token."""

    def _make_token(self) -> str:
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        return base64.b64encode(body).decode("ascii")

    def test_verify_returns_true_on_valid_token(self) -> None:
        token = self._make_token()
        tst_info = _build_tst_info(_HASH_BYTES)
        provider = RFC3161Provider()
        with patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is True

    def test_verify_with_null_validator_passes(self) -> None:
        token = self._make_token()
        tst_info = _build_tst_info(_HASH_BYTES)
        provider = RFC3161Provider(chain_validator=NullValidator())
        with patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is True

    def test_verify_with_cert_info_and_valid_chain(self) -> None:
        """verify returns True when chain_validator returns VALID."""
        token = self._make_token()
        tst_info = _build_tst_info(_HASH_BYTES)
        fake_cert_info = ("serial-1", "CN=TSA", "2099-01-01T00:00:00+00:00")
        provider = RFC3161Provider(chain_validator=NullValidator())
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client._extract_tsa_cert_info", return_value=fake_cert_info),
        ):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is True


# ---------------------------------------------------------------------------
# T3: imprint mismatch
# ---------------------------------------------------------------------------


class TestVerifyImprintMismatch:
    """T3 -- verify returns False when payload_hash does not match the token."""

    def test_imprint_mismatch_returns_false(self) -> None:
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        tst_info = _build_tst_info(_HASH_BYTES)
        provider = RFC3161Provider()
        with patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info):
            result = provider.verify(token, _OTHER_PAYLOAD_HASH)
        assert result is False

    def test_verify_imprint_extraction_failure_returns_false(self) -> None:
        """If imprint access raises, verify returns False."""
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        bad_tst_info = MagicMock()
        bad_tst_info.getComponentByName.side_effect = Exception("no field")
        provider = RFC3161Provider()
        with patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=bad_tst_info):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is False


# ---------------------------------------------------------------------------
# T4: malformed response
# ---------------------------------------------------------------------------


class TestMalformedResponse:
    """T4 -- malformed response bytes raise TimestampProviderError."""

    def test_garbage_body_raises_timestamp_provider_error(self) -> None:
        transport = FakeTransport(response_body=b"\xde\xad\xbe\xef garbage")
        provider = RFC3161Provider(http_transport=transport)
        with pytest.raises(TimestampProviderError, match="tsa response parse error"):
            provider.stamp(_PAYLOAD_HASH)

    def test_verify_garbage_base64_token_returns_false(self) -> None:
        garbage = base64.b64encode(b"\xde\xad\xbe\xef").decode("ascii")
        provider = RFC3161Provider()
        assert provider.verify(garbage, _PAYLOAD_HASH) is False

    def test_verify_invalid_base64_raises(self) -> None:
        provider = RFC3161Provider()
        with pytest.raises(TimestampProviderError, match="not valid base64"):
            provider.verify("!!!not-base64!!!", _PAYLOAD_HASH)

    def test_http_non_200_raises(self) -> None:
        transport = FakeTransport(response_body=b"", status=503)
        provider = RFC3161Provider(http_transport=transport)
        with pytest.raises(TimestampProviderError, match="tsa http 503"):
            provider.stamp(_PAYLOAD_HASH)

    def test_rejected_pki_status_raises_during_stamp(self) -> None:
        body = _build_minimal_tsr_der(pki_status=2)
        transport = FakeTransport(response_body=body)
        provider = RFC3161Provider(http_transport=transport)
        with pytest.raises(TimestampProviderError, match="tsa rejected"):
            provider.stamp(_PAYLOAD_HASH)

    def test_imprint_mismatch_raises_during_stamp(self) -> None:
        wrong_hash_bytes = hashlib.sha256(b"wrong").digest()
        # TSA returns token for wrong_hash but we request _PAYLOAD_HASH
        wrong_tst_info = _build_tst_info(wrong_hash_bytes)
        provider, _, _ = _make_stamp_provider()
        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=wrong_tst_info),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            with pytest.raises(TimestampProviderError, match="tsa imprint mismatch"):
                provider.stamp(_PAYLOAD_HASH)

    def test_verify_decode_failure_returns_false(self) -> None:
        """If _decode_tsr raises inside verify, returns False."""
        garbage_token = base64.b64encode(b"definitely not DER at all here").decode()
        provider = RFC3161Provider()
        assert provider.verify(garbage_token, _PAYLOAD_HASH) is False

    def test_verify_tst_info_extraction_failure_returns_false(self) -> None:
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        provider = RFC3161Provider()
        with patch(
            "runtime.governance.rfc3161_client._decode_tst_info",
            side_effect=ValueError("bad tst"),
        ):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is False


# ---------------------------------------------------------------------------
# T5: authority unreachable
# ---------------------------------------------------------------------------


class TestAuthorityUnreachable:
    """T5 -- transport raises -> TimestampProviderError."""

    def test_connection_error_raises(self) -> None:
        transport = FakeTransport(response_body=b"", raise_exc=ConnectionError("down"))
        provider = RFC3161Provider(http_transport=transport)
        with pytest.raises(TimestampProviderError, match="tsa unreachable"):
            provider.stamp(_PAYLOAD_HASH)

    def test_os_error_raises(self) -> None:
        transport = FakeTransport(response_body=b"", raise_exc=OSError("network down"))
        provider = RFC3161Provider(http_transport=transport)
        with pytest.raises(TimestampProviderError, match="tsa unreachable"):
            provider.stamp(_PAYLOAD_HASH)

    def test_timeout_error_raises(self) -> None:
        transport = FakeTransport(response_body=b"", raise_exc=TimeoutError("timed out"))
        provider = RFC3161Provider(http_transport=transport)
        with pytest.raises(TimestampProviderError, match="tsa unreachable"):
            provider.stamp(_PAYLOAD_HASH)


# ---------------------------------------------------------------------------
# T6: QES integration
# ---------------------------------------------------------------------------


class TestQESIntegration:
    """T6 -- Engine + RFC3161Provider stamps QES; validate returns
    legally_binding=True."""

    def test_qes_sign_and_validate_legally_binding(self) -> None:
        from src.protocols.runtime.governance.signature_engine import QualifiedSignatureEngine
        from src.protocols.runtime.governance.signature_schema import (
            SignatureType,
            KeyType,
            HashAlgorithm,
        )
        from src.protocols.runtime.governance.signature_store import SignatureStore

        tst_info = _build_tst_info(_HASH_BYTES)
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        transport = FakeTransport(response_body=body)
        tsa_provider = RFC3161Provider(http_transport=transport, legally_binding=True)

        store = SignatureStore()
        engine = QualifiedSignatureEngine(
            store=store,
            timestamp_provider=tsa_provider,
        )

        gen_dt = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client._check_imprint"),
            patch("runtime.governance.rfc3161_client.rfc3161ng.get_timestamp", return_value=gen_dt),
        ):
            record = engine.sign_document(
                document_or_action={"action": "test", "content": "hello"},
                signer_identity_id="test-signer",
                signature_type=SignatureType.QES,
                key_type=KeyType.RSA_4096,
                hash_algorithm=HashAlgorithm.SHA256,
                signed_by="test-signer",
                certificate_info={
                    "serial": "1234",
                    "issuer": "CN=Test",
                    "expires_at": "2099-01-01T00:00:00+00:00",
                },
                qscd_sole_control_attested=True,
            )

        assert record.timestamp_token is not None and record.timestamp_token != ""

        result = engine.validate_non_repudiation(record.signature_id)
        assert result.legally_binding is True


# ---------------------------------------------------------------------------
# T7: revoked chain validator
# ---------------------------------------------------------------------------


class TestChainValidatorRevoked:
    """T7 -- RevokedValidator makes verify() return False."""

    def test_revoked_validator_verify_returns_false(self) -> None:
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        tst_info = _build_tst_info(_HASH_BYTES)
        fake_cert_info = ("serial-123", "CN=TestCA", "2099-01-01T00:00:00+00:00")
        provider = RFC3161Provider(chain_validator=RevokedValidator())
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client._extract_tsa_cert_info", return_value=fake_cert_info),
        ):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is False

    def test_null_validator_verify_returns_true(self) -> None:
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        tst_info = _build_tst_info(_HASH_BYTES)
        provider = RFC3161Provider(chain_validator=NullValidator())
        with patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is True

    def test_chain_validator_exception_returns_false(self) -> None:
        """If chain_validator.validate raises, verify returns False."""
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        tst_info = _build_tst_info(_HASH_BYTES)
        fake_cert_info = ("serial-123", "CN=TestCA", "2099-01-01T00:00:00+00:00")
        bad_validator = MagicMock()
        bad_validator.validate.side_effect = RuntimeError("validator error")
        provider = RFC3161Provider(chain_validator=bad_validator)
        with (
            patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info),
            patch("runtime.governance.rfc3161_client._extract_tsa_cert_info", return_value=fake_cert_info),
        ):
            result = provider.verify(token, _PAYLOAD_HASH)
        assert result is False


# ---------------------------------------------------------------------------
# Transport Protocol conformance
# ---------------------------------------------------------------------------


class TestTransportProtocol:
    def test_fake_transport_satisfies_protocol(self) -> None:
        t = FakeTransport(response_body=b"")
        assert isinstance(t, HttpTransport)


# ---------------------------------------------------------------------------
# Coverage gap fillers
# ---------------------------------------------------------------------------


class TestCoverageGaps:
    """Tests targeting specific branches not covered by the main test contract."""

    def test_decode_tsr_trailing_bytes_raises(self) -> None:
        """_decode_tsr raises ValueError when DER has trailing bytes."""
        # Build valid TSR then append trailing bytes
        valid_der = _build_minimal_tsr_der()
        with_trailing = valid_der + b"\x00\x00"
        with pytest.raises(Exception):
            _decode_tsr(with_trailing)

    def test_stamp_decode_tst_info_raises_timestamp_provider_error_reraise(self) -> None:
        """stamp() re-raises TimestampProviderError from _decode_tst_info."""
        provider, _, _ = _make_stamp_provider()
        # _decode_tst_info raises TimestampProviderError -> stamp re-raises it
        with patch(
            "runtime.governance.rfc3161_client._decode_tst_info",
            side_effect=TimestampProviderError("inner tpe"),
        ):
            with pytest.raises(TimestampProviderError, match="inner tpe"):
                provider.stamp(_PAYLOAD_HASH)

    def test_verify_invalid_hex_payload_hash_returns_false(self) -> None:
        """verify() returns False when payload_hash is not valid hex."""
        body = _build_fake_tsr_with_mock_tst_info(_HASH_BYTES)
        token = base64.b64encode(body).decode("ascii")
        tst_info = _build_tst_info(_HASH_BYTES)
        provider = RFC3161Provider()
        with patch("runtime.governance.rfc3161_client._decode_tst_info", return_value=tst_info):
            result = provider.verify(token, "not-hex-at-all!")
        assert result is False

    def test_check_imprint_parse_error_raises(self) -> None:
        """_check_imprint raises TimestampProviderError when getComponentByName raises."""
        bad_info = MagicMock()
        bad_info.getComponentByName.side_effect = Exception("no field")
        with pytest.raises(TimestampProviderError, match="tsa response parse error"):
            _check_imprint(bad_info, _HASH_BYTES)

    def test_check_policy_exception_sets_empty_policy(self) -> None:
        """_check_policy handles tst_info.getComponentByName raising."""
        bad_info = MagicMock()
        bad_info.getComponentByName.side_effect = Exception("no policy field")
        # With empty resp_policy, mismatch against any non-empty OID
        with pytest.raises(TimestampProviderError, match="tsa policy mismatch"):
            _check_policy(bad_info, "1.2.3.4")

    def test_decode_tst_info_bad_tst_raises(self) -> None:
        """_decode_tst_info raises when tst is malformed."""
        bad_tst = MagicMock()
        bad_tst.getComponentByName.side_effect = Exception("no content")
        with pytest.raises(Exception):
            _decode_tst_info(bad_tst)

    def test_decode_tst_info_with_real_structure(self) -> None:
        """_decode_tst_info succeeds when given a properly structured mock tst."""
        # Build the DER that _decode_tst_info expects:
        # raw_tstinfo = OctetString(DER(TSTInfo))
        tst_info_obj = _build_tst_info(_HASH_BYTES)
        tst_info_der = asn1_encoder.encode(tst_info_obj)
        # Wrap in OctetString as the eContent payload
        oct_der = asn1_encoder.encode(univ.OctetString(tst_info_der))

        # Construct the mock tst:
        # tst.getComponentByName("content")
        #   .getComponentByPosition(2)   <- encapContentInfo
        #   .getComponentByPosition(1)   <- eContent raw bytes
        enc_content_info_mock = MagicMock()
        enc_content_info_mock.getComponentByPosition.return_value = univ.OctetString(oct_der)

        content_mock = MagicMock()
        content_mock.getComponentByPosition.return_value = enc_content_info_mock

        tst_mock = MagicMock()
        tst_mock.getComponentByName.return_value = content_mock

        result = _decode_tst_info(tst_mock)
        # result should be a TSTInfo with the correct messageImprint
        imprint = result.getComponentByName("messageImprint")
        assert bytes(imprint.getComponentByName("hashedMessage")) == _HASH_BYTES
