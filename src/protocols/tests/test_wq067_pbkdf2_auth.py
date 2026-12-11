"""
tests/test_wq067_pbkdf2_auth.py -- WQ-UNI-067

Validates that credentials are hashed with PBKDF2-HMAC-SHA256 (600,000 iterations)
and that verify_credential correctly authenticates matching / non-matching inputs.

Success criteria (from WQ-UNI-067 / CBOM-017):
  1. hash_credential output uses the pbkdf2sha256$600000$ prefix.
  2. hash_credential is non-deterministic (salt is randomised per call).
  3. verify_credential returns True for the correct password.
  4. verify_credential returns False for an incorrect password.
  5. verify_credential works without any environment variable (PBKDF2 uses no env var).
"""

from __future__ import annotations

from src.protocols.runtime.auth.authenticator import Authenticator  # WQ-UNI-067


# ---------------------------------------------------------------------------
# Test 1: hash_credential output starts with pbkdf2sha256$600000$
# ---------------------------------------------------------------------------

class TestHashCredentialFormat:
    def test_hash_credential_produces_pbkdf2_format(self):  # WQ-UNI-067
        """
        hash_credential must return a string beginning with 'pbkdf2sha256$600000$',
        confirming that PBKDF2-HMAC-SHA256 at 600,000 iterations is used.
        """
        hashed = Authenticator.hash_credential("my-secret-password")

        assert hashed.startswith("pbkdf2sha256$600000$"), (
            f"Expected PBKDF2 prefix 'pbkdf2sha256$600000$', got: {hashed[:40]!r}"
        )
        # Structure: pbkdf2sha256$600000$<salt_hex>$<hash_hex>
        parts = hashed.split("$")
        assert len(parts) == 4, f"Expected 4 '$'-delimited parts, got {len(parts)}"


# ---------------------------------------------------------------------------
# Test 2: Same password produces different hashes (non-deterministic salt)
# ---------------------------------------------------------------------------

class TestHashCredentialNondeterministic:
    def test_hash_credential_is_nondeterministic(self):  # WQ-UNI-067
        """
        Two calls to hash_credential with the same password must produce different
        stored values because a fresh random salt is generated each time.
        """
        password = "same-password-every-time"
        hash_a = Authenticator.hash_credential(password)
        hash_b = Authenticator.hash_credential(password)

        assert hash_a != hash_b, (
            "hash_credential returned identical values for two calls — "
            "salt must be random per call."
        )


# ---------------------------------------------------------------------------
# Test 3: verify_credential returns True for the correct password
# ---------------------------------------------------------------------------

class TestVerifyCredentialCorrect:
    def test_verify_credential_correct_password(self):  # WQ-UNI-067
        """
        verify_credential must return True when the raw credential matches the
        stored PBKDF2 hash.
        """
        raw = "correct-horse-battery-staple"
        stored = Authenticator.hash_credential(raw)

        result = Authenticator.verify_credential(raw, stored)

        assert result is True, "verify_credential returned False for the correct password."


# ---------------------------------------------------------------------------
# Test 4: verify_credential returns False for a wrong password
# ---------------------------------------------------------------------------

class TestVerifyCredentialWrong:
    def test_verify_credential_wrong_password(self):  # WQ-UNI-067
        """
        verify_credential must return False when the supplied credential does not
        match the stored PBKDF2 hash.
        """
        stored = Authenticator.hash_credential("the-real-password")

        result = Authenticator.verify_credential("definitely-wrong-password", stored)

        assert result is False, "verify_credential returned True for the wrong password."


# ---------------------------------------------------------------------------
# Test 5: verify_credential works without any environment variable
# ---------------------------------------------------------------------------

class TestVerifyCredentialNoEnvVar:
    def test_verify_credential_missing_env_var_not_needed(self, monkeypatch):  # WQ-UNI-067
        """
        PBKDF2 credential hashing/verification is self-contained and must not
        require INNERLIGHT_MASTER_KEY or any other environment variable.
        Removing all relevant env vars must not prevent a successful verification.
        """
        monkeypatch.delenv("INNERLIGHT_MASTER_KEY", raising=False)
        monkeypatch.delenv("INNERLIGHT_SECRET_KEY", raising=False)

        raw = "no-env-var-needed"
        stored = Authenticator.hash_credential(raw)

        result = Authenticator.verify_credential(raw, stored)

        assert result is True, (
            "verify_credential failed when env vars were absent — "
            "PBKDF2 must not depend on any environment variable."
        )
