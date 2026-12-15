"""
runtime/auth/session_resolver.py -- WQ-342

Resolves an AuthToken to a (user_id, org_id, roles) tuple for injection
into ActionAuthorizer.authorize().

Design decisions:
- SessionResolver stores active tokens in an in-memory dict keyed by token
  string. Token registration is explicit: the caller must call register_token()
  after Authenticator.authenticate() issues it. This keeps SessionResolver
  decoupled from Authenticator.
- Token expiry is enforced on every resolve() call. Expired tokens are removed
  lazily on access; they are never proactively purged (acceptable for this
  in-memory implementation).
- Revocation is supported via revoke(token): removes the token immediately.
- resolve() raises AuthenticationError (not a new exception type) on:
    - unknown token
    - expired token
    - user not found in store (defensive)
    - inactive user account
- The return value is a plain tuple (user_id, org_id, roles) so the caller
  can pass user_id directly as actor_id to ActionAuthorizer.authorize() and
  pass roles as actor_roles. This preserves the ActionAuthorizer contract
  without modification.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from src.protocols.runtime.auth.schema import AuthenticationError, AuthToken, User
from src.protocols.runtime.auth.user_store import UserStore
from src.protocols.runtime.authorization.schema import AuthorizationRole


class SessionResolver:
    """
    Maps active AuthTokens to user identity tuples.

    Constructor args:
      user_store -- UserStore instance used to validate user state on resolve

    Usage:
        resolver = SessionResolver(store)
        resolver.register_token(auth_token)

        user_id, org_id, roles = resolver.resolve(token_string)
        decision = authorizer.authorize(
            actor_id=user_id,
            action=AuthorizationAction.CREATE_RULE,
            actor_roles=roles,
        )
    """

    def __init__(self, user_store: UserStore) -> None:
        self._store = user_store
        self._tokens: Dict[str, AuthToken] = {}

    def register_token(self, token: AuthToken) -> None:
        """
        Register an AuthToken so it can be resolved.

        Args:
          token -- the AuthToken issued by Authenticator.authenticate()
        """
        self._tokens[token.token] = token

    def resolve(
        self, token_string: str
    ) -> Tuple[str, str, Tuple[AuthorizationRole, ...]]:
        """
        Resolve a token string to (user_id, org_id, roles).

        Validates that the token is known, not expired, and maps to an
        active user. Removes expired tokens on access.

        Args:
          token_string -- the raw token value from AuthToken.token

        Returns:
          Tuple of (user_id: str, org_id: str, roles: tuple[AuthorizationRole])
          Caller passes user_id as actor_id and roles as actor_roles to
          ActionAuthorizer.authorize().

        Raises:
          AuthenticationError -- if token is unknown, expired, or user is inactive
        """
        token: Optional[AuthToken] = self._tokens.get(token_string)

        if token is None:
            raise AuthenticationError()

        # Enforce expiry.
        now = datetime.now(timezone.utc)
        expires_at = datetime.fromisoformat(token.expires_at)
        if now >= expires_at:
            # Lazy removal of expired token.
            del self._tokens[token_string]
            raise AuthenticationError()

        # Validate user is still active.
        user: Optional[User] = self._store.get_by_id(token.user_id)
        if user is None or not user.is_active:
            del self._tokens[token_string]
            raise AuthenticationError()

        # Resolve org_id: priority-ordered per WQ-UNI-3056 Option C.
        # Priority 1: user.org_id (explicit primary org, set by admin on create/bind).
        if user.org_id:
            return (user.user_id, user.org_id, user.roles)

        # Priority 2: sole OrgMembership (user was added to exactly one org).
        memberships = self._store.get_memberships_for_user(user.user_id)
        if len(memberships) == 1:
            return (user.user_id, memberships[0].org_id, user.roles)

        # Priority 3: no resolvable org — fail closed.
        raise AuthenticationError("User has no org binding and no sole membership.")

    def revoke(self, token_string: str) -> None:
        """
        Revoke an active token immediately.

        No-op if the token is not registered (idempotent).

        Args:
          token_string -- the raw token value to revoke
        """
        self._tokens.pop(token_string, None)
