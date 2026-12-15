"""
runtime/auth/schema.py -- WQ-342

Core types for the user identity and authentication layer.

Design decisions:
- User is frozen; once created, fields are immutable except is_active (managed
  by UserStore, not User itself — User is a value object).
- Credentials are stored as hashed_credential (hex digest of SHA-256). Raw
  credentials never appear in this layer after registration.
- AuthToken carries an expiry timestamp; session_resolver enforces it.
- OrgMembership binds a user to an org with a scoped AuthorizationRole.
- AuthenticationError is raised on invalid credentials or inactive accounts.
  It intentionally carries no detail about which check failed (no oracle).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.protocols.runtime.authorization.schema import AuthorizationRole


@dataclass(frozen=True)
class User:
    """
    Represents a registered InnerLight user.

    Fields:
      user_id            -- canonical unique identifier (UUID string)
      name               -- display name
      email              -- unique login email
      org_id             -- the organization this user belongs to
      hashed_credential  -- SHA-256 hex digest of the user's secret credential;
                           raw credential is never stored
      roles              -- tuple of AuthorizationRole values assigned to this user
      created_at         -- ISO 8601 UTC timestamp of registration
      is_active          -- False means the account is suspended; auth is denied
    """

    user_id: str
    name: str
    email: str
    org_id: str
    hashed_credential: str
    roles: tuple[AuthorizationRole, ...]
    created_at: str
    is_active: bool = True


@dataclass(frozen=True)
class AuthToken:
    """
    Issued to a user after successful authentication.

    Fields:
      token      -- opaque bearer token string (UUID or signed value)
      user_id    -- the authenticated user's canonical identifier
      issued_at  -- ISO 8601 UTC timestamp of issuance
      expires_at -- ISO 8601 UTC timestamp after which the token is invalid
    """

    token: str
    user_id: str
    issued_at: str
    expires_at: str


@dataclass(frozen=True)
class OrgMembership:
    """
    Records a user's membership in an organization and their org-scoped role.

    A user belongs to exactly one org (via User.org_id), but OrgMembership
    holds the auditable record of when they joined and what role they hold
    within the org for governance scoping.

    Fields:
      org_id    -- the organization identifier
      user_id   -- the user's canonical identifier
      role      -- the AuthorizationRole granted to this user within the org
      joined_at -- ISO 8601 UTC timestamp of membership creation
    """

    org_id: str
    user_id: str
    role: AuthorizationRole
    joined_at: str


class AuthenticationError(Exception):
    """
    Raised when authentication fails.

    Intentionally carries no detail about which specific check failed
    (credential mismatch vs. inactive account) to prevent oracle attacks.

    Carries a generic message only. Upstream handlers may log the reason
    internally but must not surface it to the caller.
    """

    def __init__(self, message: str = "Authentication failed.") -> None:
        super().__init__(message)
