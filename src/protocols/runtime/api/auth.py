"""
runtime/api/auth.py -- WQ-UNI-220

Authentication layer for the Public API.
Supports API key (primary) and JWT Bearer (tier-1 only).

Design decisions:
- API key format: sk_live_<hex> or sk_test_<hex> (64 char hex after prefix)
- Keys are validated against tenant registry (mock in tests)
- JWT verification reuses Authenticator.verify_token() from runtime/auth/authenticator.py
- All auth failures raise typed errors; auth successes produce CallerContext
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.auth.authenticator import verify_token
from src.protocols.runtime.api.errors import (
    ExpiredTokenError,
    InvalidAPIKeyError,
    InvalidTokenError,
    MissingAPIKeyError,
)


# ---------------------------------------------------------------------------
# Tenant registry (mock interface; replace with real DB-backed store in production)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TenantKey:
    """
    Represents a tenant-scoped API key.

    Fields:
        key_prefix   -- first 8 chars of the key (for identification without hashing)
        org_id       -- the organization this key belongs to
        roles        -- tuple of role strings: "user", "manager", "admin"
        tier         -- tenant tier (WQ-UNI-217): "tier_1", "tier_2", "tier_3", "sandbox"
        is_active    -- False means the key is revoked
    """
    key_prefix: str
    org_id: str
    roles: tuple[str, ...]
    tier: str
    is_active: bool = True


# In-memory mock store. Replace with real tenant registry in production.
_TENANT_KEYS: dict[str, TenantKey] = {}


def register_tenant_key(
    raw_key: str,
    org_id: str,
    roles: tuple[str, ...],
    tier: str,
) -> None:
    """
    Register a tenant key for testing or provisioning.

    raw_key is stored as-is (caller is responsible for secure storage in production).
    """
    prefix = raw_key[:8]
    _TENANT_KEYS[raw_key] = TenantKey(
        key_prefix=prefix,
        org_id=org_id,
        roles=roles,
        tier=tier,
    )


# WQ-UNI-486 / REQ-486-003: Onboard Niti Logic as first-class tenant.
# Dedicated key prefix sk_niti_*, Tier 1 rate limits, admin role.
_NITI_DEFAULT_KEY = "sk_niti_test_dev_key_abc123def456"
register_tenant_key(
    raw_key=_NITI_DEFAULT_KEY,
    org_id="niti_logic",
    roles=("admin",),
    tier="tier_1",
)


def lookup_api_key(raw_key: str) -> Optional[TenantKey]:
    """Look up a tenant key by its raw value. Returns None if not found or inactive."""
    key = _TENANT_KEYS.get(raw_key)
    if key is None:
        return None
    if not key.is_active:
        return None
    return key


def clear_tenant_keys() -> None:
    """Clear all registered tenant keys. For testing only."""
    _TENANT_KEYS.clear()


# ---------------------------------------------------------------------------
# Caller context
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CallerContext:
    """
    Frozen dataclass representing the authenticated caller.

    Produced by get_caller_context() after successful authentication.
    Carried through the middleware chain for authorization and audit.

    Fields:
        org_id      -- the caller's organization
        tier        -- tenant tier (WQ-UNI-217)
        roles       -- tuple of AuthorizationRole values
        caller_key  -- the API key used (for audit and rate limiting)
        trace_id    -- caller-supplied trace ID or generated UUID
        auth_method -- "api_key" or "jwt"
    """
    org_id: str
    tier: str
    roles: tuple[str, ...]
    caller_key: str
    trace_id: str
    auth_method: str


# ---------------------------------------------------------------------------
# API Key authenticator
# ---------------------------------------------------------------------------

class APIKeyAuthenticator:
    """
    Validates X-API-Key header against the tenant registry.

    Usage:
        auth = APIKeyAuthenticator()
        tenant = auth.authenticate(request)  # raises on failure
    """

    def authenticate(self, api_key: str) -> TenantKey:
        """
        Validate an API key and return the associated TenantKey.

        Raises:
            InvalidAPIKeyError -- if key not found or inactive
        """
        if not api_key:
            raise MissingAPIKeyError()

        tenant = lookup_api_key(api_key)
        if tenant is None:
            raise InvalidAPIKeyError()

        return tenant


# ---------------------------------------------------------------------------
# JWT authenticator
# ---------------------------------------------------------------------------

class JWTAuthenticator:
    """
    Validates Bearer token via HMAC-SHA256 verification.

    Reuses runtime.auth.authenticator.verify_token() for the actual
    signature check. This class extracts org_id, tier, and roles from
    the token claims.

    Token claims expected (from src.protocols.runtime.auth.authenticator.generate_token):
        user_id, issued_unix, expires_unix, jti
    """

    def authenticate(self, token: str) -> dict:
        """
        Validate a Bearer token and return its claims dict.

        Raises:
            InvalidTokenError -- if token is malformed or signature is invalid
            ExpiredTokenError  -- if token has expired
        """
        try:
            claims = verify_token(token)
            return claims
        except Exception as exc:
            # verify_token raises InvalidTokenError on all failure modes
            if "expired" in str(exc).lower():
                raise ExpiredTokenError() from exc
            raise InvalidTokenError() from exc


# ---------------------------------------------------------------------------
# get_caller_context
# ---------------------------------------------------------------------------

def get_caller_context(
    headers: dict[str, str],
    *,
    trace_id_fn: Optional[callable] = None,
) -> CallerContext:
    """
    Extract and validate caller context from request headers.

    Tries API key first (X-API-Key), then JWT Bearer (Authorization).

    Args:
        headers       -- dict of header name -> value (lowercase keys)
        trace_id_fn   -- optional callable returning a trace_id string
                         (defaults to secrets.token_hex(16))

    Returns:
        CallerContext on success

    Raises:
        MissingAPIKeyError -- no credentials provided
        InvalidAPIKeyError -- API key not found
        InvalidTokenError  -- JWT malformed/invalid
        ExpiredTokenError  -- JWT expired
    """
    if trace_id_fn is None:
        trace_id_fn = lambda: secrets.token_hex(16)

    # Try API key first
    api_key = headers.get("x-api-key", "")
    if api_key:
        key_auth = APIKeyAuthenticator()
        tenant = key_auth.authenticate(api_key)
        trace_id = headers.get("x-trace-id", trace_id_fn())
        return CallerContext(
            org_id=tenant.org_id,
            tier=tenant.tier,
            roles=tenant.roles,
            caller_key=api_key,
            trace_id=trace_id,
            auth_method="api_key",
        )

    # Try JWT Bearer
    auth_header = headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        jwt_auth = JWTAuthenticator()
        claims = jwt_auth.authenticate(token)
        # For JWT auth, we need to extract org_id and tier from token claims
        # The token payload from generate_token only has user_id, issued_unix,
        # expires_unix, jti. In production, the org_id and tier would come
        # from a user store lookup or be embedded in the token.
        # For now, we require org_id and tier to be in a custom claim or
        # look them up from the user store.
        # This is a simplified implementation; production would need proper
        # token claim extraction.
        trace_id = headers.get("x-trace-id", trace_id_fn())
        return CallerContext(
            org_id=claims.get("org_id", "unknown"),
            tier=claims.get("tier", "tier_3"),
            roles=tuple(claims.get("roles", ["user"])),
            caller_key="jwt:" + claims.get("user_id", "unknown"),
            trace_id=trace_id,
            auth_method="jwt",
        )

    raise MissingAPIKeyError()