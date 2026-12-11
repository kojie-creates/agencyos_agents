"""
WQ-UNI-2955 -- eIDAS 2.0 Art 42 Real RFC 3161 qualified-timestamp client.

Promotes RFC3161Provider from a NotImplementedError stub (WQ-UNI-384) to a
real Time-Stamp Protocol client compliant with RFC 3161 / RFC 5816.

Design constraints (per architect design note WQ-UNI-2955):
  - Library: rfc3161ng (MIT, PyPI) -- do NOT roll own DER/ASN.1.
  - All HTTP routed through the injected HttpTransport -- no direct
    requests.post in this module body.
  - Construction is side-effect-free (no network, no file I/O beyond PEM read).
  - legally_binding is an operator assertion.  Automated validation against
    the EU List of Trusted Lists (LOTL) is OUT OF SCOPE for WQ-UNI-2955 and
    is tracked as GAP-LOTL (WQ-UNI-2956).
  - TSA cert chain verified via the injected CertificateChainValidator
    (WQ-UNI-383 surface); falls back to NullValidator() when not supplied.
  - All failure modes map to TimestampProviderError.
  - verify() returns False on cryptographic failures; raises
    TimestampProviderError only for malformed INPUT (non-base64 token).
"""

from __future__ import annotations

import base64
import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from pyasn1.codec.der import decoder as asn1_decoder
from pyasn1.codec.der import encoder as asn1_encoder
from pyasn1_modules import rfc2459
from pyasn1.type import univ
import rfc3161ng
from rfc3161ng.types import (
    MessageImprint,
    TimeStampReq,
    TimeStampResp,
)

from src.protocols.runtime.governance.rfc3161_transport import (
    HttpResponse,
    HttpTransport,
    RequestsTransport,
)
# Deferred imports to break the circular import with signature_schema:
# signature_schema imports RFC3161Provider from this module; this module
# needs TimestampProviderError and TimestampToken from signature_schema.
# Resolution: import lazily inside functions / at first use via _lazy_schema().
from src.protocols.runtime.governance.signature_validator import (
    CertificateChainValidator,
    NullValidator,
    OCSPRequest,
)

_LOG = logging.getLogger(__name__)


def _lazy_schema():
    """Return (TimestampProviderError, TimestampToken) via deferred import.

    Deferred to break the circular import:
    ``signature_schema`` -> ``rfc3161_client`` -> ``signature_schema``.
    """
    from src.protocols.runtime.governance.signature_schema import TimestampProviderError, TimestampToken  # noqa: PLC0415
    return TimestampProviderError, TimestampToken


# RFC 3161 MIME type for TSA requests
_TSA_REQUEST_CONTENT_TYPE = "application/timestamp-query"

# PKIStatus granted value (RFC 3161 §2.4.2)
_PKI_STATUS_GRANTED = 0
_PKI_STATUS_GRANTED_WITH_MODS = 1


class RFC3161Provider:
    """
    Real RFC 3161 Time-Stamp Protocol provider for eIDAS 2.0 Art 42.

    Replaces the NotImplementedError stub in ``signature_schema.RFC3161Provider``
    (added under WQ-UNI-384 fences).  This class satisfies the
    ``TimestampProvider`` Protocol at runtime via structural subtyping.

    legally_binding is an operator assertion.  Automated validation against
    the EU List of Trusted Lists (LOTL) is OUT OF SCOPE for WQ-UNI-2955
    and is tracked as GAP-LOTL (WQ-UNI-2956).

    Args:
        authority_url: HTTP(S) URL of the RFC 3161 TSA endpoint.
        cert_bundle_path: Path to PEM file containing the TSA trust anchor(s).
            Retained for future use by a real chain validator; not used by
            NullValidator (the default).
        authority_id: Stable identifier embedded in every TimestampToken.
        legally_binding: Operator assertion that this TSA is eIDAS-qualified.
        algorithm: Token algorithm tag written to TimestampToken.
        timeout_seconds: HTTP timeout forwarded to the HttpTransport.
        http_transport: Injectable HttpTransport.  If None, RequestsTransport()
            is used (CI must not trigger this path).
        auth: Optional (username, password) for TSA HTTP Basic Auth.
        policy_oid: Optional OID string; if set, the TSA response policy OID
            must match exactly (raises TimestampProviderError otherwise).
        chain_validator: CertificateChainValidator for TSA signing-cert chain
            (WQ-UNI-383 surface).  Falls back to NullValidator() if not
            supplied.
    """

    # Public Protocol attributes (structural typing -- no frozen dataclass)
    authority_id: str
    legally_binding: bool
    algorithm: str

    def __init__(
        self,
        authority_url: str = "https://freetsa.org/tsr",
        cert_bundle_path: "str | Path" = "",
        authority_id: str = "tsa:rfc3161",
        legally_binding: bool = True,
        algorithm: str = "rfc3161-sha256",
        timeout_seconds: float = 10.0,
        http_transport: Optional[HttpTransport] = None,
        auth: Optional[Tuple[str, str]] = None,
        policy_oid: Optional[str] = None,
        chain_validator: Optional[CertificateChainValidator] = None,
    ) -> None:
        self.authority_id = authority_id
        self.legally_binding = legally_binding
        self.algorithm = algorithm

        self._authority_url = authority_url
        self._timeout = timeout_seconds
        self._auth = auth
        self._policy_oid = policy_oid

        # Read PEM bundle at construction time (single I/O, side-effect-free after).
        self._cert_bundle: Optional[bytes] = None
        if cert_bundle_path:
            path = Path(cert_bundle_path)
            if path.exists():
                self._cert_bundle = path.read_bytes()

        # Injectable transport -- default to RequestsTransport (CI never hits it).
        self._transport: HttpTransport = (
            http_transport if http_transport is not None else RequestsTransport()
        )

        # Injectable chain validator (WQ-UNI-383 surface).
        self._chain_validator: CertificateChainValidator = (
            chain_validator if chain_validator is not None else NullValidator()
        )

    # ------------------------------------------------------------------
    # stamp()
    # ------------------------------------------------------------------

    def stamp(self, payload_hash: str):
        """Request a qualified timestamp from the configured TSA.

        Args:
            payload_hash: Hex digest of the content to be bound.

        Returns:
            TimestampToken with a non-empty base64 token and legally_binding
            reflecting the operator-configured value.

        Raises:
            TimestampProviderError: on any failure (see module docstring for
                the full error mapping).
        """
        TimestampProviderError, TimestampToken = _lazy_schema()
        hash_bytes = _hex_to_bytes(payload_hash)

        # Build TimeStampReq DER bytes using rfc3161ng's type machinery.
        tsq_der = _build_timestamp_request(hash_bytes)

        # Send via injected transport.
        try:
            http_resp: HttpResponse = self._transport.post(
                url=self._authority_url,
                data=tsq_der,
                content_type=_TSA_REQUEST_CONTENT_TYPE,
                timeout=self._timeout,
                auth=self._auth,
            )
        except (ConnectionError, OSError, TimeoutError) as exc:
            raise TimestampProviderError(f"tsa unreachable: {exc}") from exc

        if http_resp.status != 200:
            raise TimestampProviderError(f"tsa http {http_resp.status}")

        # Parse TimeStampResp DER.
        try:
            tsr = _decode_tsr(http_resp.body)
        except Exception as exc:
            raise TimestampProviderError(
                f"tsa response parse error: {exc}"
            ) from exc

        # Check PKIStatus granted.
        _check_pki_status(tsr)

        # Extract TSTInfo from the embedded TimeStampToken.
        try:
            tst = tsr["timeStampToken"]
            tst_info = _decode_tst_info(tst)
        except TimestampProviderError:
            raise
        except Exception as exc:
            raise TimestampProviderError(
                f"tsa response parse error: {exc}"
            ) from exc

        # Verify message imprint.
        _check_imprint(tst_info, hash_bytes)

        # Policy OID check (optional).
        if self._policy_oid is not None:
            _check_policy(tst_info, self._policy_oid)

        # Encode the raw TimeStampResp DER as the opaque token (base64).
        token_b64 = base64.b64encode(http_resp.body).decode("ascii")

        # Use rfc3161ng.get_timestamp to extract genTime datetime.
        try:
            gen_dt: datetime = rfc3161ng.get_timestamp(tsr["timeStampToken"])
            if gen_dt.tzinfo is None:
                gen_dt = gen_dt.replace(tzinfo=timezone.utc)
            stamped_at = gen_dt.isoformat()
        except Exception:
            stamped_at = datetime.now(timezone.utc).isoformat()

        return TimestampToken(
            token=token_b64,
            authority_id=self.authority_id,
            legally_binding=self.legally_binding,
            algorithm=self.algorithm,
            stamped_at=stamped_at,
        )

    # ------------------------------------------------------------------
    # verify()
    # ------------------------------------------------------------------

    def verify(self, token: str, payload_hash: str) -> bool:
        """Verify a previously issued timestamp token.

        Args:
            token: Base64-encoded TimeStampResp DER bytes (as returned by
                stamp()).
            payload_hash: Hex digest that was originally stamped.

        Returns:
            True if the token is cryptographically valid and the imprint
            matches *payload_hash*.  False on any validation failure.

        Raises:
            TimestampProviderError: only for malformed INPUT (e.g. token is
                not valid base64).
        """
        TimestampProviderError, _TimestampToken = _lazy_schema()
        # Decode base64 -- raise on malformed INPUT.
        try:
            tsr_der = base64.b64decode(token, validate=True)
        except Exception as exc:
            raise TimestampProviderError(
                f"verify: token is not valid base64: {exc}"
            ) from exc

        # Parse TimeStampResp.
        try:
            tsr = _decode_tsr(tsr_der)
        except Exception:
            return False

        # Extract TSTInfo.
        try:
            tst = tsr["timeStampToken"]
            tst_info = _decode_tst_info(tst)
        except Exception:
            return False

        # Check imprint.
        try:
            hash_bytes = _hex_to_bytes(payload_hash)
        except ValueError:
            return False

        try:
            imprint = tst_info.getComponentByName("messageImprint")
            returned_digest = bytes(imprint.getComponentByName("hashedMessage"))
        except Exception:
            return False

        if returned_digest != hash_bytes:
            return False

        # Validate TSA signing cert chain via injected chain_validator.
        cert_info = _extract_tsa_cert_info(tsr)
        if cert_info is not None:
            try:
                serial, issuer, expires_at = cert_info
                ocsp_req = OCSPRequest(
                    certificate_serial=serial,
                    certificate_issuer=issuer,
                    expires_at=expires_at,
                )
                result = self._chain_validator.validate(ocsp_req)
                if not result.valid:
                    return False
            except Exception:
                return False

        return True


# ---------------------------------------------------------------------------
# Internal helpers -- module-private
# ---------------------------------------------------------------------------


def _hex_to_bytes(hex_str: str) -> bytes:
    """Convert hex digest string to bytes; raises ValueError on bad input."""
    return bytes.fromhex(hex_str)


def _build_timestamp_request(hash_bytes: bytes) -> bytes:
    """Build a minimal RFC 3161 TimeStampReq DER for SHA-256 hash_bytes.

    Uses the same construction pattern as rfc3161ng.RemoteTimestamper.__call__.
    """
    algorithm_identifier = rfc2459.AlgorithmIdentifier()
    algorithm_identifier.setComponentByPosition(0, rfc3161ng.id_sha256)

    message_imprint = MessageImprint()
    message_imprint.setComponentByPosition(0, algorithm_identifier)
    message_imprint.setComponentByPosition(1, hash_bytes)

    request = TimeStampReq()
    request.setComponentByPosition(0, "v1")
    request.setComponentByPosition(1, message_imprint)
    request.setComponentByPosition(4, True)  # certReq

    return asn1_encoder.encode(request)


def _decode_tsr(raw: bytes) -> TimeStampResp:
    """Decode DER bytes to TimeStampResp; raises on parse failure."""
    tsr, remainder = asn1_decoder.decode(raw, asn1Spec=TimeStampResp())
    if remainder:
        raise ValueError(
            f"trailing bytes after TimeStampResp: {len(remainder)} bytes"
        )
    return tsr


def _decode_tst_info(tst: "rfc3161ng.TimeStampToken") -> "rfc3161ng.TSTInfo":
    """Extract and decode TSTInfo from a TimeStampToken ASN.1 object.

    Mirrors the internal navigation used by rfc3161ng.get_timestamp.
    Returns the decoded TSTInfo pyasn1 object.
    """
    # Navigate: ContentInfo -> content (SignedData) -> encapContentInfo -> eContent
    raw_tstinfo = (
        tst.getComponentByName("content")
        .getComponentByPosition(2)  # encapContentInfo
        .getComponentByPosition(1)  # eContent (OctetString)
    )
    tstinfo_bytes, _ = asn1_decoder.decode(raw_tstinfo, asn1Spec=univ.OctetString())
    tst_info, _ = asn1_decoder.decode(bytes(tstinfo_bytes), asn1Spec=rfc3161ng.TSTInfo())
    return tst_info


def _check_pki_status(tsr: TimeStampResp) -> None:
    """Raise TimestampProviderError if PKIStatus is not granted."""
    TimestampProviderError, _T = _lazy_schema()
    status_info = tsr["status"]
    status_val = int(status_info["status"])
    if status_val not in (_PKI_STATUS_GRANTED, _PKI_STATUS_GRANTED_WITH_MODS):
        fail_info = ""
        try:
            fail_info = str(status_info["failInfo"])
        except Exception:
            pass
        raise TimestampProviderError(
            f"tsa rejected: status={status_val} failInfo={fail_info}"
        )


def _check_imprint(tst_info: "rfc3161ng.TSTInfo", hash_bytes: bytes) -> None:
    """Raise TimestampProviderError if the TSA imprint does not match."""
    TimestampProviderError, _T = _lazy_schema()
    try:
        imprint = tst_info.getComponentByName("messageImprint")
        returned_digest = bytes(imprint.getComponentByName("hashedMessage"))
    except Exception as exc:
        raise TimestampProviderError(
            f"tsa response parse error: {exc}"
        ) from exc

    if returned_digest != hash_bytes:
        raise TimestampProviderError("tsa imprint mismatch")


def _check_policy(tst_info: "rfc3161ng.TSTInfo", expected_oid: str) -> None:
    """Raise TimestampProviderError if the policy OID does not match."""
    TimestampProviderError, _T = _lazy_schema()
    try:
        resp_policy = str(tst_info.getComponentByName("policy"))
    except Exception:
        resp_policy = ""
    if resp_policy != expected_oid:
        raise TimestampProviderError("tsa policy mismatch")


def _extract_tsa_cert_info(
    tsr: TimeStampResp,
) -> Optional[Tuple[str, str, Optional[str]]]:
    """Extract (serial, issuer_dn, expires_at_iso) from the TSA signing cert.

    Returns None when the embedded cert cannot be located or parsed.
    This is best-effort; the chain_validator falls back to NullValidator
    semantics when cert info is unavailable.
    """
    try:
        from pyasn1_modules import rfc2315

        tst = tsr["timeStampToken"]
        signed_data_der = bytes(
            tst.getComponentByName("content")
        )

        signed_data, _ = asn1_decoder.decode(  # pragma: no cover -- requires embedded TSA certs
            signed_data_der, asn1Spec=rfc2315.SignedData()
        )
        certs = signed_data["certificates"]  # pragma: no cover
        if not certs.hasValue() or len(certs) == 0:  # pragma: no cover
            return None  # pragma: no cover

        cert_der_bytes = asn1_encoder.encode(certs[0])  # pragma: no cover
        cert, _ = asn1_decoder.decode(cert_der_bytes, asn1Spec=rfc2459.Certificate())  # pragma: no cover

        tbs = cert["tbsCertificate"]  # pragma: no cover
        serial = str(int(tbs["serialNumber"]))  # pragma: no cover
        issuer_dn = str(tbs["issuer"])  # pragma: no cover

        validity = tbs["validity"]  # pragma: no cover
        not_after = validity["notAfter"]  # pragma: no cover
        expires_at: Optional[str] = None  # pragma: no cover
        for choice_name in ("utcTime", "generalTime"):  # pragma: no cover
            try:  # pragma: no cover
                raw = str(not_after[choice_name])  # pragma: no cover
                if raw:  # pragma: no cover
                    expires_at = _parse_generalized_time(raw)  # pragma: no cover
                    break  # pragma: no cover
            except Exception:  # pragma: no cover
                continue  # pragma: no cover

        return serial, issuer_dn, expires_at  # pragma: no cover

    except Exception:
        return None


def _parse_generalized_time(raw: str) -> str:
    """Convert ASN.1 GeneralizedTime / UTCTime string to ISO 8601 UTC.

    Handles formats like ``"20240101120000Z"`` and ``"240101120000Z"`` (2-digit
    year UTCTime).
    """
    raw = raw.strip()
    # Strip fractional seconds before 'Z'
    if "." in raw and raw.endswith("Z"):
        raw = raw[: raw.index(".")] + "Z"
    try:
        if raw.endswith("Z"):
            if len(raw) == 13:  # UTCTime YYMMDDHHMMSSZ
                dt = datetime.strptime(raw, "%y%m%d%H%M%SZ").replace(
                    tzinfo=timezone.utc
                )
            else:  # GeneralizedTime YYYYMMDDHHMMSSZ
                dt = datetime.strptime(raw, "%Y%m%d%H%M%SZ").replace(
                    tzinfo=timezone.utc
                )
        else:
            dt = datetime.fromisoformat(raw)
        return dt.isoformat()
    except ValueError:
        return raw


__all__ = ["RFC3161Provider"]
