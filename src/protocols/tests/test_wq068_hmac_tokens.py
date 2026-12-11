"""
tests/test_wq068_hmac_tokens.py -- WQ-UNI-068

Validates that auth tokens are HMAC-SHA256 signed and verifiable without a
database lookup.

Success criteria (from WQ-UNI-068):
  1. Tokens carry an integrity guarantee verifiable without a database lookup.
  2. Signing key sourced from key store (INNERLIGHT_MASTER_KEY env var).
  3. Token must be unforgeable without the signing key.
  4. Token must be verifiable at runtime without storing full token value.
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.auth.authenticator import (
    InvalidTokenError,
    generate_token,
    verify_token,
    Authenticator,
)
from src.protocols.runtime.auth.schema import AuthenticationError, AuthToken
from src.protocols.runtime.auth.user_store import UserStore
from src.protocols.runtime.authorization.schema import AuthorizationRole


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(raw_credential: str = "secret-pass"):
    from src.protocols.runtime.auth.schema import User
    hashed = Authenticator.hash_credential(raw_credential)
    return User(
        user_id=str(uuid.uuid4()),
        name="Test User",
        email=f"test-{uuid.uuid4().hex[:8]}@example.com",
        org_id="org-001",
        hashed_credential=hashed,
        roles=(AuthorizationRole.VIEWER,),
        created_at=datetime.now(timezone.utc).isoformat(),
        is_active=True,
    )


def _now_and_expires(lifetime_s: int = 3600):
    now = int(datetime.now(timezone.utc).timestamp())
    return now, now + lifetime_s


# ---------------------------------------------------------------------------
# Test 1: Token round-trip — generate then verify returns correct claims
# ---------------------------------------------------------------------------

class TestHmacTokenRoundTrip:
    def test_verify_returns_correct_user_id(self):
        """
        A token produced by generate_token can be verified by verify_token
        and returns the original user_id without any database lookup.
        """
        user_id = str(uuid.uuid4())
        issued, expires = _now_and_expires(3600)
        token = generate_token(user_id, issued, expires)

        claims = verify_token(token)

        assert claims["user_id"] == user_id
        assert claims["issued_unix"] == issued
        assert claims["expires_unix"] == expires
        assert "jti" in claims and claims["jti"]

    def test_authenticate_issues_verifiable_token(self):
        """
        Tokens issued via Authenticator.authenticate() are HMAC-signed and
        pass verify_token without a store lookup.
        """
        user = _make_user("my-pass")
        store = UserStore()
        store.register(user)
        auth = Authenticator(store)

        auth_token = auth.authenticate(email=user.email, raw_credential="my-pass")

        # Must verify without referencing the store
        claims = verify_token(auth_token.token)
        assert claims["user_id"] == user.user_id


# ---------------------------------------------------------------------------
# Test 2: Tampered payload is rejected
# ---------------------------------------------------------------------------

class TestTamperedTokenRejected:
    def test_tampered_payload_raises_invalid_token_error(self):
        """
        If any byte of the payload is modified after signing, verify_token
        must raise InvalidTokenError — the HMAC detects the tamper.
        """
        user_id = str(uuid.uuid4())
        issued, expires = _now_and_expires(3600)
        token = generate_token(user_id, issued, expires)

        payload_b64, sig_b64 = token.rsplit(".", 1)
        # Flip the last character of the payload to corrupt it
        corrupted_payload = payload_b64[:-1] + ("A" if payload_b64[-1] != "A" else "B")
        tampered_token = f"{corrupted_payload}.{sig_b64}"

        with pytest.raises(InvalidTokenError):
            verify_token(tampered_token)


# ---------------------------------------------------------------------------
# Test 3: Wrong signing key rejects token
# ---------------------------------------------------------------------------

class TestWrongKeyRejectsToken:
    def test_token_signed_with_different_key_is_rejected(self, monkeypatch):
        """
        A token signed under one INNERLIGHT_MASTER_KEY must be rejected when
        verify_token is called with a different key active. This confirms the
        token is unforgeable without the correct signing key.
        """
        import runtime.auth.authenticator as auth_mod

        monkeypatch.setenv("INNERLIGHT_MASTER_KEY", "key-alpha-secret")
        # Reset cached dev key so env var is picked up
        auth_mod._DEV_KEY = None

        user_id = str(uuid.uuid4())
        issued, expires = _now_and_expires(3600)
        token = generate_token(user_id, issued, expires)

        # Now switch to a different master key
        monkeypatch.setenv("INNERLIGHT_MASTER_KEY", "key-beta-different")
        auth_mod._DEV_KEY = None

        with pytest.raises(InvalidTokenError):
            verify_token(token)

        # Cleanup
        monkeypatch.delenv("INNERLIGHT_MASTER_KEY", raising=False)
        auth_mod._DEV_KEY = None


# ---------------------------------------------------------------------------
# Test 4: Forged token (no signing key knowledge) is rejected
# ---------------------------------------------------------------------------

class TestForgedTokenRejected:
    def test_arbitrarily_constructed_token_rejected(self):
        """
        A token constructed without knowledge of the signing key — even if it
        has the correct payload format — must be rejected by verify_token.
        """
        import base64

        user_id = str(uuid.uuid4())
        issued, expires = _now_and_expires(3600)
        # Build a syntactically valid payload
        raw = f"{user_id}|{issued}|{expires}|deadbeef00112233".encode("utf-8")
        payload_b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
        # Attach a random (wrong) signature
        import secrets
        fake_sig = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
        forged_token = f"{payload_b64}.{fake_sig}"

        with pytest.raises(InvalidTokenError):
            verify_token(forged_token)
