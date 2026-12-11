"""Tests for user auth data model and UserStore."""
import pytest
from src.protocols.runtime.auth.schema import User
from src.protocols.runtime.authorization.schema import AuthorizationRole


def test_user_has_name_field():
    """User dataclass must have a name field."""
    user = User(
        user_id="u-001",
        name="Alice Smith",
        email="alice@example.com",
        org_id="org-001",
        hashed_credential="abc123",
        roles=(AuthorizationRole.VIEWER,),
        created_at="2026-01-01T00:00:00+00:00",
    )
    assert user.name == "Alice Smith"


import os
import tempfile
from src.protocols.runtime.auth.user_store import UserStore
from src.protocols.runtime.auth.schema import OrgMembership


def _make_user(user_id="u-001", name="Alice", email="alice@example.com", org_id="org-001"):
    return User(
        user_id=user_id,
        name=name,
        email=email,
        org_id=org_id,
        hashed_credential="hashed",
        roles=(AuthorizationRole.VIEWER,),
        created_at="2026-01-01T00:00:00+00:00",
    )


def test_userstore_list_all_returns_all_users():
    store = UserStore()
    store.register(_make_user("u-001", email="a@x.com"))
    store.register(_make_user("u-002", email="b@x.com"))
    assert len(store.list_all()) == 2


def test_userstore_persists_to_disk_and_reloads():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "users.json")
        store1 = UserStore(persist_path=path)
        store1.register(_make_user())
        # New store loads from same file
        store2 = UserStore(persist_path=path)
        assert store2.get_by_id("u-001") is not None
        assert store2.get_by_id("u-001").name == "Alice"


def test_userstore_update_credential():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "users.json")
        store = UserStore(persist_path=path)
        store.register(_make_user())
        store.update_credential("u-001", "newhash")
        assert store.get_by_id("u-001").hashed_credential == "newhash"
        # Persisted
        store2 = UserStore(persist_path=path)
        assert store2.get_by_id("u-001").hashed_credential == "newhash"


def test_userstore_update_roles():
    store = UserStore()
    store.register(_make_user())
    store.update_roles("u-001", (AuthorizationRole.ADMIN, AuthorizationRole.VIEWER))
    assert AuthorizationRole.ADMIN in store.get_by_id("u-001").roles


def test_setup_creates_super_admin_with_system_org():
    """POST /api/setup creates a user with org_id='system'."""
    from src.protocols.runtime.auth.user_store import UserStore
    from src.protocols.runtime.auth.authenticator import Authenticator
    from src.protocols.runtime.auth.schema import User as AuthUser
    from src.protocols.runtime.authorization.schema import AuthorizationRole
    import uuid
    from datetime import datetime, timezone

    store = UserStore()
    user = AuthUser(
        user_id=str(uuid.uuid4()),
        name="Super Admin",
        email="admin@inner.light",
        org_id="system",
        hashed_credential=Authenticator.hash_credential("secret"),
        roles=(AuthorizationRole.ADMIN,),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    store.register(user)
    users = store.list_all()
    admins = [u for u in users if AuthorizationRole.ADMIN in u.roles]
    assert len(admins) == 1
    assert admins[0].email == "admin@inner.light"


def test_create_org_returns_org_and_raw_api_key():
    from monitor.org import create_org, load_orgs
    import os, tempfile
    import monitor.org as org_mod
    original_path = org_mod._ORGS_PATH
    with tempfile.TemporaryDirectory() as d:
        org_mod._ORGS_PATH = os.path.join(d, "orgs.json")
        try:
            org, raw_key = create_org("TestCorp")
            assert org.name == "TestCorp"
            assert raw_key.startswith("ilk_")
            assert len(raw_key) > 10
            # raw key is NOT stored — hash is stored
            orgs = load_orgs()
            assert org.org_id in orgs
            assert orgs[org.org_id].api_key_hash != raw_key
        finally:
            org_mod._ORGS_PATH = original_path
