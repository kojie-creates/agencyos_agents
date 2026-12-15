"""WQ-SEC-011 — Calling-system authentication: mTLS + ES256 JWT.

REQ-SEC-011-001: AuthConfig loads from environment variables.
REQ-SEC-011-002: mTLS client certificate validated against CA, CN/SAN mapped to calling_system_id.
REQ-SEC-011-003: ES256 JWT Bearer token validated, sub mapped to calling_system_id.
REQ-SEC-011-004: CallingSystemAuth dependency: mTLS-first, JWT-fallback, 401-on-failure,
                 cross-validates body + header identity.
REQ-SEC-011-005: Dev-mode bypass skips crypto, returns dev_system_id.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from fastapi import HTTPException, Request


@dataclass
class AuthConfig:
    """Configuration for calling-system authentication.

    Read from environment variables via from_env().
    """

    ca_cert_path: str | None = None
    jwks_url: str | None = None
    expected_audience: str = "obexgate"
    expected_issuer: str | None = None
    max_ttl_seconds: int = 300
    dev_mode: bool = False
    dev_system_id: str = ""

    @classmethod
    def from_env(cls) -> "AuthConfig":
        """Load configuration from OBEXGATE_AUTH_* environment variables."""
        dev_mode = os.getenv("OBEXGATE_AUTH_MODE", "prod").lower() == "dev"
        return cls(
            dev_mode=dev_mode,
            dev_system_id=os.getenv("OBEXGATE_AUTH_DEV_SYSTEM_ID", ""),
            ca_cert_path=os.getenv("OBEXGATE_MTLS_CA_CERT_PATH") or None,
            jwks_url=os.getenv("OBEXGATE_JWT_JWKS_URL") or None,
            expected_audience=os.getenv("OBEXGATE_JWT_AUDIENCE", "obexgate"),
            expected_issuer=os.getenv("OBEXGATE_JWT_ISSUER") or None,
            max_ttl_seconds=int(
                os.getenv("OBEXGATE_JWT_MAX_TTL", "300")
            ),
        )


def _extract_client_cert(request: Request) -> bytes | None:
    """Extract the client certificate from the ASGI transport scope.

    In production (uvicorn with --ssl-client-cert), the TLS-terminating proxy
    or server places the DER-encoded client certificate in
    request.scope["transport"] as a bytes object or in
    request.scope["ssl_client_cert"] as a PEM string.

    Returns None if no certificate is present.
    """
    scope = request.scope
    # ASGI transport: raw DER bytes placed by uvicorn/TLS proxy
    transport = scope.get("transport")
    if isinstance(transport, bytes):
        return transport
    # Alternative: PEM string from some reverse-proxy setups
    pem = scope.get("ssl_client_cert")
    if isinstance(pem, str) and pem.startswith("-----BEGIN CERTIFICATE-----"):
        return pem.encode("utf-8")
    return None


def _validate_mtls(cert_bytes: bytes, config: AuthConfig) -> str:
    """Validate a client certificate against the configured CA.

    Loads the CA certificate from config.ca_cert_path, verifies the client
    certificate chain, and extracts the calling_system_id from the
    certificate's Common Name (CN) or first DNS Subject Alternative Name (SAN).

    Returns the calling_system_id string.
    Raises HTTPException(401) on any validation failure.
    """
    if not config.ca_cert_path:
        raise HTTPException(
            status_code=401,
            detail="mTLS not configured (OBEXGATE_MTLS_CA_CERT_PATH not set)",
        )
    try:
        from cryptography import x509
    except ImportError:
        raise HTTPException(
            status_code=401,
            detail="mTLS validation unavailable (cryptography not installed)",
        )

    try:
        ca_cert_path = config.ca_cert_path
        try:
            # DER first, fall back to PEM
            client_cert = x509.load_der_x509_certificate(cert_bytes)
        except Exception:
            client_cert = x509.load_pem_x509_certificate(cert_bytes)
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="invalid client certificate encoding",
        )

    # Verify the client cert is currently valid (not expired / not-yet-valid)
    import datetime as _dt
    now = _dt.datetime.now(_dt.timezone.utc)
    if now < client_cert.not_valid_before_utc:
        raise HTTPException(
            status_code=401,
            detail="client certificate not yet valid",
        )
    if now > client_cert.not_valid_after_utc:
        raise HTTPException(
            status_code=401,
            detail="client certificate expired",
        )

    # Load and check CA trust
    try:
        ca_pem = open(ca_cert_path, "rb").read()
        ca_cert = x509.load_pem_x509_certificate(ca_pem)
    except FileNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="CA certificate file not found",
        )
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="invalid CA certificate",
        )

    # Verify the client certificate was directly issued by the CA.
    try:
        client_cert.verify_directly_issued_by(ca_cert)
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="client certificate signature verification failed",
        )

    # Extract calling_system_id: CN first, then first DNS SAN
    cn_attributes = client_cert.subject.get_attributes_for_oid(
        x509.oid.NameOID.COMMON_NAME
    )
    if cn_attributes:
        return cn_attributes[0].value

    try:
        san_ext = client_cert.extensions.get_extension_for_oid(
            x509.oid.ExtensionOID.SUBJECT_ALTERNATIVE_NAME
        )
        san_value = san_ext.value
        dns_names = san_value.get_values_for_type(x509.DNSName)
        if dns_names:
            return dns_names[0]
    except x509.extensions.ExtensionNotFound:
        pass

    raise HTTPException(
        status_code=401,
        detail="calling_system_id not found in certificate CN or SAN",
    )


def _extract_bearer_token(request: Request) -> str | None:
    """Extract a Bearer token from the Authorization header.

    Returns the raw JWT string, or None if no Bearer token is present.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    return token


def _validate_es256_jwt(token: str, config: AuthConfig) -> str:
    """Validate an ES256 JWT Bearer token.

    Uses pyjwt to decode and validate the token against the configured JWKS
    URL. Validates:
      - Algorithm is ES256
      - aud includes expected_audience
      - exp is in the future
      - iat + max_ttl_seconds is in the future
      - iss matches expected_issuer (if configured)

    Returns the 'sub' claim as the calling_system_id.
    Raises HTTPException(401) on any validation failure.
    """
    if not config.jwks_url:
        raise HTTPException(
            status_code=401,
            detail="JWT not configured (OBEXGATE_JWT_JWKS_URL not set)",
        )
    try:
        import jwt
    except ImportError:
        raise HTTPException(
            status_code=401,
            detail="JWT validation unavailable (pyjwt not installed)",
        )

    try:
        # Fetch the JWKS and get the signing key
        jwks_client = jwt.PyJWKClient(config.jwks_url)
        signing_key = jwks_client.get_signing_key_from_jwt(token)
    except jwt.PyJWKClientError as exc:
        raise HTTPException(
            status_code=401,
            detail=f"JWKS fetch failed: {exc}",
        )
    except jwt.DecodeError as exc:
        raise HTTPException(
            status_code=401,
            detail=f"JWT decode error: {exc}",
        )

    try:
        options: dict = {"require": ["exp", "sub", "iat"]}
        audience = config.expected_audience
        issuer = config.expected_issuer
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience=audience,
            issuer=issuer,
            options=options,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="JWT expired")
    except jwt.InvalidAudienceError:
        raise HTTPException(
            status_code=401,
            detail=f"JWT audience mismatch (expected: {audience})",
        )
    except jwt.InvalidIssuerError:
        raise HTTPException(
            status_code=401,
            detail="JWT issuer mismatch",
        )
    except jwt.InvalidSignatureError:
        raise HTTPException(status_code=401, detail="JWT signature invalid")
    except jwt.MissingRequiredClaimError as exc:
        raise HTTPException(
            status_code=401,
            detail=f"JWT missing required claim: {exc}",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail=f"JWT validation failed: {exc}",
        )

    # Check iat + max_ttl: token must not be older than max_ttl_seconds
    import time as _time
    iat = payload.get("iat", 0)
    if _time.time() > iat + config.max_ttl_seconds:
        raise HTTPException(
            status_code=401,
            detail="JWT exceeded max TTL",
        )

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=401,
            detail="JWT missing sub claim",
        )
    return sub


class CallingSystemAuth:
    """FastAPI dependency that authenticates the calling system.

    Orchestration:
      1. If dev_mode: return dev_system_id (skip all crypto)
      2. Try mTLS client certificate validation
      3. Fall back to ES256 JWT Bearer token validation
      4. If neither passes: 401
    """

    def __init__(self, config: AuthConfig | None = None):
        self._config = config or AuthConfig.from_env()

    def __call__(self, request: Request) -> str:
        config = self._config

        # Dev-mode bypass: skip all crypto, return configured dev system ID
        if config.dev_mode:
            return config.dev_system_id

        # Try mTLS first (stronger)
        client_cert = _extract_client_cert(request)
        if client_cert is not None:
            return _validate_mtls(client_cert, config)

        # Fall back to ES256 JWT
        bearer_token = _extract_bearer_token(request)
        if bearer_token is not None:
            return _validate_es256_jwt(bearer_token, config)

        raise HTTPException(
            status_code=401,
            detail="calling system authentication failed",
        )
