"""
runtime/auth/authenticator.py -- WQ-342, WQ-UNI-067, WQ-UNI-068

Credential validation and AuthToken issuance.

Design decisions:
- Authenticator accepts a raw credential string, hashes it with
  PBKDF2-HMAC-SHA256 (600,000 iterations, random 16-byte salt), and
  compares it against the stored hashed_credential using hmac.compare_digest
  to prevent timing-based oracle attacks (WQ-UNI-067). Raw credentials
  never persist beyond the scope of the authenticate() call.
- Stored credential format: pbkdf2sha256$600000$<salt_hex>$<hash_hex>
- Legacy SHA-256 hashes (plain 64-char hex) are detected and verified
  transparently for migration purposes.
- Token value is an HMAC-SHA256 signed token (WQ-UNI-068).
  Format: <payload_b64>.<hmac_b64>
  Payload (base64url of pipe-delimited): user_id|issued_unix|expires_unix|jti
  where jti is a 16-byte random nonce (hex) for uniqueness.
  Signing key: HMAC-SHA256(INNERLIGHT_MASTER_KEY, "auth-token") — domain-separated.
  When INNERLIGHT_MASTER_KEY is absent a per-process dev key is generated with a
  warning. Tokens are unforgeable without the signing key and verifiable without
  a database lookup.
- Token lifetime is 1 hour by default, configurable at construction time.
- AuthenticationError is raised with a generic message on any failure:
  user not found, credential mismatch, or inactive account. No oracle.
- InvalidTokenError is raised by verify_token when signature or structure is bad.
- Authenticator is stateless with respect to issued tokens; the caller
  must store tokens in SessionResolver for subsequent resolution.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from src.protocols.runtime.auth.schema import AuthenticationError, AuthToken, User
from src.protocols.runtime.auth.user_store import UserStore

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# PBKDF2 credential hashing constants (WQ-UNI-067)
# ---------------------------------------------------------------------------

_PBKDF2_ITERATIONS = 600_000
_PBKDF2_SALT_BYTES = 16
_PBKDF2_PREFIX = "pbkdf2sha256"

# ---------------------------------------------------------------------------
# Domain-separated signing key
# ---------------------------------------------------------------------------

_DOMAIN_LABEL = b"auth-token"
_DEV_KEY: Optional[bytes] = None


def _get_signing_key() -> bytes:
    """
    Return a 32-byte signing key for HMAC-SHA256 token signatures.

    Production: derives key as HMAC-SHA256(INNERLIGHT_MASTER_KEY, "auth-token").
    Dev fallback: generates a random per-process key with a logged warning.
    """
    global _DEV_KEY
    master = os.environ.get("INNERLIGHT_MASTER_KEY", "")
    if master:
        return hmac.new(
            master.encode("utf-8"), _DOMAIN_LABEL, "sha256"
        ).digest()
    # Dev fallback
    if _DEV_KEY is None:
        _DEV_KEY = secrets.token_bytes(32)
        _log.warning(
            "INNERLIGHT_MASTER_KEY not set — using ephemeral dev signing key. "
            "Tokens will not survive process restarts."
        )
    return _DEV_KEY


# ---------------------------------------------------------------------------
# Token errors
# ---------------------------------------------------------------------------

class InvalidTokenError(Exception):
    """
    Raised by verify_token when a token's signature is invalid, its structure
    is malformed, or it has expired.

    Intentionally carries no detail about which check failed.
    """

    def __init__(self, message: str = "Invalid token.") -> None:
        super().__init__(message)


# ---------------------------------------------------------------------------
# Low-level token primitives (static, no Authenticator instance required)
# ---------------------------------------------------------------------------

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    # Restore padding
    padding = 4 - len(s) % 4
    if padding != 4:
        s += "=" * padding
    return base64.urlsafe_b64decode(s)


def generate_token(user_id: str, issued_unix: int, expires_unix: int) -> str:
    """
    Generate a signed HMAC-SHA256 auth token.

    Format: <payload_b64url>.<hmac_b64url>
    Payload: base64url( user_id | issued_unix | expires_unix | jti )
    where jti is a fresh 16-byte random hex nonce.

    Args:
      user_id      -- the user's canonical identifier
      issued_unix  -- token issuance time as a Unix timestamp (int)
      expires_unix -- token expiry time as a Unix timestamp (int)

    Returns:
      str -- the signed token string
    """
    jti = secrets.token_hex(16)
    raw_payload = f"{user_id}|{issued_unix}|{expires_unix}|{jti}".encode("utf-8")
    payload_b64 = _b64url_encode(raw_payload)
    key = _get_signing_key()
    sig = hmac.new(key, payload_b64.encode("ascii"), "sha256").digest()
    sig_b64 = _b64url_encode(sig)
    return f"{payload_b64}.{sig_b64}"


def verify_token(token: str) -> dict:
    """
    Verify a signed HMAC-SHA256 auth token and return its claims.

    Args:
      token -- the signed token string produced by generate_token

    Returns:
      dict with keys: user_id (str), issued_unix (int), expires_unix (int), jti (str)

    Raises:
      InvalidTokenError -- if the token is malformed, the signature is wrong,
                           or the token has expired
    """
    try:
        payload_b64, sig_b64 = token.rsplit(".", 1)
    except (ValueError, AttributeError):
        raise InvalidTokenError()

    # Verify signature
    key = _get_signing_key()
    expected_sig = hmac.new(key, payload_b64.encode("ascii"), "sha256").digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
    except Exception:
        raise InvalidTokenError()

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise InvalidTokenError()

    # Decode payload
    try:
        raw_payload = _b64url_decode(payload_b64).decode("utf-8")
        parts = raw_payload.split("|")
        if len(parts) != 4:
            raise ValueError
        user_id, issued_str, expires_str, jti = parts
        issued_unix = int(issued_str)
        expires_unix = int(expires_str)
    except Exception:
        raise InvalidTokenError()

    # Check expiry
    now_unix = int(datetime.now(timezone.utc).timestamp())
    if now_unix > expires_unix:
        raise InvalidTokenError()

    return {
        "user_id": user_id,
        "issued_unix": issued_unix,
        "expires_unix": expires_unix,
        "jti": jti,
    }


# ---------------------------------------------------------------------------
# Authenticator
# ---------------------------------------------------------------------------

class Authenticator:
    """
    Issues AuthTokens in exchange for valid credentials.

    Constructor args:
      user_store       -- UserStore instance to look up users by email
      token_lifetime_s -- token lifetime in seconds (default 3600 = 1 hour)

    Usage:
        auth = Authenticator(store)
        token = auth.authenticate(email="alice@example.com", raw_credential="secret")
        # token.user_id == alice's user_id
        # token.expires_at == now + 1 hour
        # token.token is an HMAC-SHA256 signed string verifiable via verify_token()
    """

    def __init__(
        self,
        user_store: UserStore,
        token_lifetime_s: int = 3600,
    ) -> None:
        self._store = user_store
        self._lifetime = timedelta(seconds=token_lifetime_s)

    @staticmethod
    def hash_credential(raw_credential: str) -> str:
        """
        Hash a raw credential string with PBKDF2-HMAC-SHA256.

        Generates a fresh random 16-byte salt on every call. The result is
        non-deterministic; two calls with the same input produce different
        stored values. Use verify_credential() to validate.

        Format: pbkdf2sha256$600000$<salt_hex>$<hash_hex>

        Args:
          raw_credential -- the plaintext credential to hash

        Returns:
          str -- encoded PBKDF2 credential string
        """
        salt = os.urandom(_PBKDF2_SALT_BYTES)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            raw_credential.encode("utf-8"),
            salt,
            _PBKDF2_ITERATIONS,
        )
        return f"{_PBKDF2_PREFIX}${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"

    @staticmethod
    def verify_credential(raw_credential: str, stored: str) -> bool:
        """
        Verify a raw credential against a stored hash.

        Supports both PBKDF2-HMAC-SHA256 (pbkdf2sha256$...) and legacy
        SHA-256 (plain 64-char hex) formats to allow incremental migration.

        Args:
          raw_credential -- the plaintext credential to verify
          stored         -- the stored hash string (PBKDF2 or legacy SHA-256)

        Returns:
          bool -- True if the credential matches, False otherwise
        """
        if stored.startswith(_PBKDF2_PREFIX + "$"):
            # Format: pbkdf2sha256$<iterations>$<salt_hex>$<hash_hex>
            parts = stored.split("$")
            if len(parts) != 4:
                return False
            _, iterations_str, salt_hex, stored_hash_hex = parts
            try:
                iterations = int(iterations_str)
                salt = bytes.fromhex(salt_hex)
                stored_hash = bytes.fromhex(stored_hash_hex)
            except (ValueError, TypeError):
                return False
            dk = hashlib.pbkdf2_hmac(
                "sha256",
                raw_credential.encode("utf-8"),
                salt,
                iterations,
            )
            return hmac.compare_digest(dk, stored_hash)
        else:
            # Legacy SHA-256: plain 64-char hex digest
            legacy_hash = hashlib.sha256(raw_credential.encode("utf-8")).hexdigest()
            return hmac.compare_digest(legacy_hash.encode(), stored.encode())

    def authenticate(self, email: str, raw_credential: str) -> AuthToken:
        """
        Validate credentials and issue an HMAC-signed AuthToken.

        Looks up the user by email, verifies the credential against the
        stored PBKDF2 hash (or legacy SHA-256 for migration), checks that
        the account is active, then issues a new HMAC-SHA256 signed AuthToken.

        Args:
          email          -- the user's registered email address
          raw_credential -- the plaintext credential (verified internally)

        Returns:
          AuthToken -- valid signed token for this user

        Raises:
          AuthenticationError -- if email not found, credential is wrong,
                                 or account is inactive
        """
        user: Optional[User] = self._store.get_by_email(email)

        # Deliberate: all failure paths raise the same generic error.
        if user is None:
            raise AuthenticationError()

        if not self.verify_credential(raw_credential, user.hashed_credential):
            raise AuthenticationError()

        if not user.is_active:
            raise AuthenticationError()

        now = datetime.now(timezone.utc)
        expires = now + self._lifetime
        issued_unix = int(now.timestamp())
        expires_unix = int(expires.timestamp())

        signed_token = generate_token(user.user_id, issued_unix, expires_unix)

        return AuthToken(
            token=signed_token,
            user_id=user.user_id,
            issued_at=now.isoformat(),
            expires_at=expires.isoformat(),
        )
