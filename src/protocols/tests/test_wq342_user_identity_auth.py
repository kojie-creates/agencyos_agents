"""
tests/test_wq342_user_identity_auth.py -- WQ-342

Validates the user identity and authentication layer (runtime/auth/).

Success criteria (from WQ-342):
  1. Actions attributable to users -- actor_id passed to ActionAuthorizer equals
     user.user_id after session resolution.
  2. Org access not API-key only -- User model carries org_id and credential-based
     authentication flow is functional.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.auth.schema import (
    AuthenticationError,
    AuthToken,
    OrgMembership,
    User,
)
from src.protocols.runtime.auth.authenticator import Authenticator
from src.protocols.runtime.auth.session_resolver import SessionResolver
from src.protocols.runtime.auth.user_store import UserStore
from src.protocols.runtime.authorization.schema import AuthorizationRole as AR


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(
    name: str = "Test User",
    email: str = "alice@example.com",
    org_id: str = "org-001",
    roles: tuple = (AR.USER,),
    raw_credential: str = "secret-pass",
    is_active: bool = True,
) -> User:
    hashed = Authenticator.hash_credential(raw_credential)
    return User(
        user_id=str(uuid.uuid4()),
        name=name,
        email=email,
        org_id=org_id,
        hashed_credential=hashed,
        roles=roles,
        created_at=datetime.now(timezone.utc).isoformat(),
        is_active=is_active,
    )


def _make_store_and_auth(user: User):
    store = UserStore()
    store.register(user)
    auth = Authenticator(store)
    return store, auth


# ---------------------------------------------------------------------------
# User schema
# ---------------------------------------------------------------------------

class TestUserSchema:
    def test_user_is_frozen(self):
        user = _make_user()
        with pytest.raises((AttributeError, TypeError)):
            user.email = "other@example.com"

    def test_user_carries_org_id(self):
        user = _make_user(org_id="org-xyz")
        assert user.org_id == "org-xyz"

    def test_auth_token_is_frozen(self):
        token = AuthToken(
            token="tok",
            user_id="u1",
            issued_at="2026-01-01T00:00:00+00:00",
            expires_at="2026-01-01T01:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            token.token = "other"

    def test_org_membership_carries_role(self):
        m = OrgMembership(
            org_id="org-001",
            user_id="u-1",
            role=AR.ADMIN,
            joined_at=datetime.now(timezone.utc).isoformat(),
        )
        assert m.role == AR.ADMIN


# ---------------------------------------------------------------------------
# UserStore
# ---------------------------------------------------------------------------

class TestUserStore:
    def test_register_and_get_by_id(self):
        user = _make_user()
        store = UserStore()
        store.register(user)
        assert store.get_by_id(user.user_id) is user

    def test_get_by_email(self):
        user = _make_user(email="bob@example.com")
        store = UserStore()
        store.register(user)
        assert store.get_by_email("bob@example.com") is user

    def test_duplicate_user_id_raises(self):
        user = _make_user()
        store = UserStore()
        store.register(user)
        with pytest.raises(ValueError, match="user_id"):
            store.register(user)

    def test_duplicate_email_raises(self):
        user1 = _make_user(email="same@example.com")
        # Different user_id, same email
        hashed = Authenticator.hash_credential("pass")
        user2 = User(
            user_id=str(uuid.uuid4()),
            name="Test User",
            email="same@example.com",
            org_id="org-002",
            hashed_credential=hashed,
            roles=(AR.USER,),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        store = UserStore()
        store.register(user1)
        with pytest.raises(ValueError, match="email"):
            store.register(user2)

    def test_get_by_id_returns_none_for_unknown(self):
        store = UserStore()
        assert store.get_by_id("nonexistent") is None

    def test_get_by_email_returns_none_for_unknown(self):
        store = UserStore()
        assert store.get_by_email("missing@example.com") is None

    def test_deactivate(self):
        user = _make_user()
        store = UserStore()
        store.register(user)
        store.deactivate(user.user_id)
        assert store.get_by_id(user.user_id).is_active is False

    def test_deactivate_unknown_raises(self):
        store = UserStore()
        with pytest.raises(ValueError, match="not found"):
            store.deactivate("ghost-id")

    def test_org_membership_stored_and_retrieved(self):
        user = _make_user()
        store = UserStore()
        store.register(user)
        m = OrgMembership(
            org_id=user.org_id,
            user_id=user.user_id,
            role=AR.MANAGER,
            joined_at=datetime.now(timezone.utc).isoformat(),
        )
        store.add_membership(m)
        memberships = store.get_memberships_for_user(user.user_id)
        assert len(memberships) == 1
        assert memberships[0].role == AR.MANAGER


# ---------------------------------------------------------------------------
# Authenticator
# ---------------------------------------------------------------------------

class TestAuthenticator:
    def test_valid_credentials_return_token(self):
        user = _make_user(raw_credential="my-secret")
        store, auth = _make_store_and_auth(user)
        token = auth.authenticate(email=user.email, raw_credential="my-secret")
        assert token.user_id == user.user_id
        assert token.token  # non-empty

    def test_wrong_credential_raises(self):
        user = _make_user(raw_credential="correct")
        store, auth = _make_store_and_auth(user)
        with pytest.raises(AuthenticationError):
            auth.authenticate(email=user.email, raw_credential="wrong")

    def test_unknown_email_raises(self):
        user = _make_user()
        store, auth = _make_store_and_auth(user)
        with pytest.raises(AuthenticationError):
            auth.authenticate(email="nobody@example.com", raw_credential="x")

    def test_inactive_user_raises(self):
        user = _make_user(is_active=False)
        store, auth = _make_store_and_auth(user)
        with pytest.raises(AuthenticationError):
            auth.authenticate(email=user.email, raw_credential="secret-pass")

    def test_token_carries_expiry(self):
        user = _make_user()
        store, auth = _make_store_and_auth(user)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        expires = datetime.fromisoformat(token.expires_at)
        issued = datetime.fromisoformat(token.issued_at)
        delta = expires - issued
        assert delta.total_seconds() == pytest.approx(3600, abs=5)

    def test_hash_credential_produces_pbkdf2_format(self):
        # PBKDF2 output is non-deterministic (random salt each call);
        # verify the stored string has the expected format prefix instead.
        h = Authenticator.hash_credential("same")
        assert h.startswith("pbkdf2sha256$600000$")
        parts = h.split("$")
        assert len(parts) == 4, "Expected pbkdf2sha256$<iters>$<salt_hex>$<hash_hex>"

    def test_different_credentials_produce_different_hashes(self):
        h1 = Authenticator.hash_credential("aaa")
        h2 = Authenticator.hash_credential("bbb")
        assert h1 != h2

    def test_token_values_are_unique_per_call(self):
        """Each authenticate() call produces a distinct token."""
        user = _make_user()
        store, auth = _make_store_and_auth(user)
        t1 = auth.authenticate(email=user.email, raw_credential="secret-pass")
        t2 = auth.authenticate(email=user.email, raw_credential="secret-pass")
        assert t1.token != t2.token


# ---------------------------------------------------------------------------
# SessionResolver
# ---------------------------------------------------------------------------

class TestSessionResolver:
    def test_resolve_returns_user_id_org_id_roles(self):
        user = _make_user(org_id="org-001", roles=(AR.ADMIN,))
        store, auth = _make_store_and_auth(user)
        resolver = SessionResolver(store)

        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        user_id, org_id, roles = resolver.resolve(token.token)
        assert user_id == user.user_id
        assert org_id == "org-001"
        assert AR.ADMIN in roles

    def test_unknown_token_raises(self):
        store = UserStore()
        resolver = SessionResolver(store)
        with pytest.raises(AuthenticationError):
            resolver.resolve("nonexistent-token")

    def test_expired_token_raises(self):
        user = _make_user()
        store, auth = _make_store_and_auth(user)
        # Token lifetime of 0 seconds — immediately expired.
        short_auth = Authenticator(store, token_lifetime_s=0)
        token = short_auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver = SessionResolver(store)
        resolver.register_token(token)
        with pytest.raises(AuthenticationError):
            resolver.resolve(token.token)

    def test_deactivated_user_denied_on_resolve(self):
        user = _make_user()
        store, auth = _make_store_and_auth(user)
        resolver = SessionResolver(store)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)
        # Deactivate after token issuance.
        store.deactivate(user.user_id)
        with pytest.raises(AuthenticationError):
            resolver.resolve(token.token)

    def test_revoke_removes_token(self):
        user = _make_user()
        store, auth = _make_store_and_auth(user)
        resolver = SessionResolver(store)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)
        resolver.revoke(token.token)
        with pytest.raises(AuthenticationError):
            resolver.resolve(token.token)

    def test_revoke_unknown_token_is_noop(self):
        store = UserStore()
        resolver = SessionResolver(store)
        # Must not raise.
        resolver.resolve_result = None
        resolver.revoke("ghost-token")

    # ------------------------------------------------------------------
    # WQ-UNI-3056 — OrgMembership fallback (4 branches)
    # ------------------------------------------------------------------

    def test_resolve_uses_org_membership_when_user_org_id_empty(self):
        """Priority 2: user.org_id empty but sole OrgMembership exists."""
        user = _make_user(org_id="")
        store, auth = _make_store_and_auth(user)
        store.add_membership(OrgMembership(
            org_id="org-from-membership",
            user_id=user.user_id,
            role=AR.USER,
            joined_at=datetime.now(timezone.utc).isoformat(),
        ))
        resolver = SessionResolver(store)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        _uid, org_id, _roles = resolver.resolve(token.token)
        assert org_id == "org-from-membership"

    def test_resolve_raises_when_no_org_id_and_no_memberships(self):
        """Priority 3: no user.org_id and no OrgMemberships -> 401."""
        user = _make_user(org_id="")
        store, auth = _make_store_and_auth(user)
        resolver = SessionResolver(store)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        with pytest.raises(AuthenticationError):
            resolver.resolve(token.token)

    def test_resolve_raises_when_multiple_memberships_and_no_org_id(self):
        """Priority 3: multiple memberships with no primary org -> 401."""
        user = _make_user(org_id="")
        store, auth = _make_store_and_auth(user)
        now = datetime.now(timezone.utc).isoformat()
        store.add_membership(OrgMembership(org_id="org-a", user_id=user.user_id, role=AR.USER, joined_at=now))
        store.add_membership(OrgMembership(org_id="org-b", user_id=user.user_id, role=AR.USER, joined_at=now))
        resolver = SessionResolver(store)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        with pytest.raises(AuthenticationError):
            resolver.resolve(token.token)

    def test_resolve_user_org_id_takes_priority_over_membership(self):
        """Priority 1: explicit user.org_id wins over OrgMembership."""
        user = _make_user(org_id="primary-org")
        store, auth = _make_store_and_auth(user)
        store.add_membership(OrgMembership(
            org_id="membership-org",
            user_id=user.user_id,
            role=AR.USER,
            joined_at=datetime.now(timezone.utc).isoformat(),
        ))
        resolver = SessionResolver(store)
        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        _uid, org_id, _roles = resolver.resolve(token.token)
        assert org_id == "primary-org"


# ---------------------------------------------------------------------------
# WQ-342 Success Criteria
# ---------------------------------------------------------------------------

class TestWQ342SuccessCriteria:
    """
    Direct assertion of WQ-342 acceptance criteria.
    """

    def test_actions_attributable_to_users(self):
        """
        actor_id passed to ActionAuthorizer equals user.user_id after session
        resolution. The actor_id in governance decisions is the authenticated
        user's canonical identifier, not an arbitrary caller-supplied string.
        """
        user = _make_user(roles=(AR.MANAGER,))
        store, auth = _make_store_and_auth(user)
        resolver = SessionResolver(store)

        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        resolved_user_id, _org_id, _roles = resolver.resolve(token.token)
        # The resolved user_id is exactly what the caller passes as actor_id.
        assert resolved_user_id == user.user_id

    def test_org_access_not_api_key_only(self):
        """
        Org access is gated by credential-authenticated user identity, not
        an unvalidated API key string. The User carries org_id; the resolved
        tuple exposes org_id to the governance layer.
        """
        user = _make_user(org_id="enterprise-org-42")
        store, auth = _make_store_and_auth(user)
        resolver = SessionResolver(store)

        token = auth.authenticate(email=user.email, raw_credential="secret-pass")
        resolver.register_token(token)

        _user_id, org_id, _roles = resolver.resolve(token.token)
        assert org_id == "enterprise-org-42"

    def test_unauthenticated_access_denied(self):
        """
        Without a valid token, resolution fails. Governance actions cannot
        proceed with an unresolved actor.
        """
        store = UserStore()
        resolver = SessionResolver(store)
        with pytest.raises(AuthenticationError):
            resolver.resolve("fake-api-key-string")
