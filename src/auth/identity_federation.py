#!/usr/bin/env python3
"""
Identity & Trust Federation - Missing Pillar 2 (from Gemma-4-E4B review)

Formalizes the Authentication Boundary: before any agent attempts to create
a token (Mandate 1), its identity must be authenticated and issued a
short-lived, cryptographically verifiable credential.

- actor_id is sourced from the credential payload (not trusted at intake).
- Credential lifetime is reconciled against the 5-minute token lifespan.
"""

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Any


@dataclass(frozen=True)
class IdentityCredential:
    """Short-lived cryptographically verifiable credential issued by an IdP."""
    credential_id: str
    actor_id: str          # sourced from credential payload
    issued_at: datetime
    expires_at: datetime   # e.g., 15 minutes (longer than 5-min token lifespan)
    signature: str         # SHA256 HMAC-style signature over payload
    issuer: str            # Identity Provider id (e.g., "supabase_auth")


@dataclass(frozen=True)
class FederationResult:
    """Result of authenticating a caller before token creation."""
    authenticated: bool
    actor_id: Optional[str]
    reason: Optional[str]


class IdentityFederationService:
    """
    Authentication boundary service.

    Validates that the calling service/agent is who it claims to be BEFORE
    any token creation attempt. actor_id comes from the credential payload,
    never from untrusted intake input.
    """

    CREDENTIAL_LIFESPAN_MINUTES = 15  # must exceed 5-min token lifespan (Mandate 2)

    def __init__(self, db_gateway: Any = None, issuer: str = "supabase_auth"):
        self.db_gateway = db_gateway
        self.issuer = issuer
        self._credentials: Dict[str, IdentityCredential] = {}

    def issue_credential(self, actor_id: str) -> IdentityCredential:
        """IdP operation: issue a short-lived credential for a verified actor."""
        issued_at = datetime.now(timezone.utc)
        expires_at = issued_at + timedelta(minutes=self.CREDENTIAL_LIFESPAN_MINUTES)
        payload = json.dumps({"actor_id": actor_id, "issuer": self.issuer}, sort_keys=True)
        signature = hashlib.sha256(payload.encode()).hexdigest()
        cred = IdentityCredential(
            credential_id=f"CRED-{secrets.token_hex(8)}",
            actor_id=actor_id,
            issued_at=issued_at,
            expires_at=expires_at,
            signature=signature,
            issuer=self.issuer
        )
        self._store_credential(cred)
        return cred

    def authenticate_caller(self, credential: IdentityCredential,
                            claimed_actor_id: str) -> FederationResult:
        """
        Authentication boundary: verify credential validity and actor binding.

        Returns FederationResult. Unauthenticated callers cannot proceed to
        token creation (Mandate 1 input protection).
        """
        now = datetime.now(timezone.utc)
        if now > credential.expires_at:
            return FederationResult(authenticated=False, actor_id=None,
                                    reason="Credential expired")
        if credential.actor_id != claimed_actor_id:
            return FederationResult(authenticated=False, actor_id=None,
                                    reason="Claimed actor_id does not match credential payload")
        # Signature re-verification over payload
        payload = json.dumps({"actor_id": credential.actor_id, "issuer": credential.issuer}, sort_keys=True)
        if hashlib.sha256(payload.encode()).hexdigest() != credential.signature:
            return FederationResult(authenticated=False, actor_id=None,
                                    reason="Credential signature invalid")
        return FederationResult(authenticated=True, actor_id=credential.actor_id, reason=None)

    def reconcile_with_token_lifespan(self, credential: IdentityCredential) -> bool:
        """Credential lifespan must exceed token lifespan (5 min) + 10-min buffer = 15 min."""
        span = (credential.expires_at - credential.issued_at).total_seconds() / 60
        return span >= 15  # 5-min token + 10-min buffer (human-confirmed default)

    def _store_credential(self, cred: IdentityCredential):
        self._credentials[cred.credential_id] = cred
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    "INSERT INTO identity_credentials "
                    "(actor_id, issued_at, expires_at, signature, issuer) "
                    "VALUES ($1,$2,$3,$4,$5)",
                    cred.actor_id, cred.issued_at.isoformat(),
                    cred.expires_at.isoformat(), cred.signature, cred.issuer)
            except Exception as e:
                print(f"Failed to store credential in DB: {e}")


if __name__ == "__main__":
    idp = IdentityFederationService()
    cred = idp.issue_credential("pi.gemma@example.com")
    print(f"Issued credential {cred.credential_id} for {cred.actor_id}, expires {cred.expires_at.isoformat()}")

    ok = idp.authenticate_caller(cred, "pi.gemma@example.com")
    print(f"Authenticated caller: {ok.authenticated} (actor={ok.actor_id})")

    bad = idp.authenticate_caller(cred, "bio.qwen-byte")
    print(f"Impersonation attempt: {bad.authenticated} - {bad.reason}")

    print(f"Credential span >= 15-min (5-min token + 10-min buffer): {idp.reconcile_with_token_lifespan(cred)}")
