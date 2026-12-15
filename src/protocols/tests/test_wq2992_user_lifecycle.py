"""
tests/test_wq2992_user_lifecycle.py — WQ-UNI-2992.

Unit coverage for the user-lifecycle (edit / deactivate / delete)
surfaces:

1. ``UserStore.update_profile`` — name / email / is_active partial
   updates, email-collision rejection, email index rebinding.
2. ``UserStore.delete`` — hard removal + _by_email/_memberships cleanup.
3. ``UserTombstoneLog`` — append, read_all, display-shim resolver.

HTTP-level coverage for the PATCH / deactivate / delete endpoints is
exercised by QA via the dashboard integration harness; these unit
tests lock the persistence + audit-tombstone contract the handlers
depend on.
"""

from __future__ import annotations

import json

import pytest

from src.protocols.runtime.auth.schema import User
from src.protocols.runtime.auth.user_store import UserStore
from src.protocols.runtime.auth.user_tombstones import UserTombstoneLog
from src.protocols.runtime.authorization.schema import AuthorizationRole


def _mk_user(uid: str, email: str, *, org="o1", active=True) -> User:
    return User(
        user_id=uid,
        name=f"user-{uid}",
        email=email,
        org_id=org,
        hashed_credential="x" * 64,
        roles=(AuthorizationRole.ADMIN,),
        created_at="2026-04-24T00:00:00+00:00",
        is_active=active,
    )


# ----------------- UserStore.update_profile ---------------------------------


def test_update_profile_name_only(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    store.register(_mk_user("u1", "a@x.com"))
    store.update_profile("u1", name="Renamed")
    assert store.get_by_id("u1").name == "Renamed"
    assert store.get_by_id("u1").email == "a@x.com"  # untouched


def test_update_profile_email_rebinds_index(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    store.register(_mk_user("u1", "old@x.com"))
    store.update_profile("u1", email="new@x.com")
    assert store.get_by_email("new@x.com").user_id == "u1"
    assert store.get_by_email("old@x.com") is None


def test_update_profile_email_collision_rejected(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    store.register(_mk_user("u1", "a@x.com"))
    store.register(_mk_user("u2", "b@x.com"))
    with pytest.raises(ValueError):
        store.update_profile("u2", email="a@x.com")


def test_update_profile_is_active_flip(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    store.register(_mk_user("u1", "a@x.com"))
    store.update_profile("u1", is_active=False)
    assert store.get_by_id("u1").is_active is False


def test_update_profile_unknown_user(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    with pytest.raises(ValueError):
        store.update_profile("missing", name="x")


def test_update_profile_persists_to_disk(isolated_runtime_state):
    path = isolated_runtime_state["users"]
    store = UserStore(persist_path=path)
    store.register(_mk_user("u1", "a@x.com"))
    store.update_profile("u1", name="Renamed", is_active=False)
    # Round-trip through a fresh store
    store2 = UserStore(persist_path=path)
    u = store2.get_by_id("u1")
    assert u.name == "Renamed"
    assert u.is_active is False


# ----------------- UserStore.delete -----------------------------------------


def test_delete_removes_user_and_email_index(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    store.register(_mk_user("u1", "a@x.com"))
    removed = store.delete("u1")
    assert removed.user_id == "u1"
    assert store.get_by_id("u1") is None
    assert store.get_by_email("a@x.com") is None


def test_delete_unknown_user_raises(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    with pytest.raises(ValueError):
        store.delete("nope")


def test_delete_persists_to_disk(isolated_runtime_state):
    path = isolated_runtime_state["users"]
    store = UserStore(persist_path=path)
    store.register(_mk_user("u1", "a@x.com"))
    store.register(_mk_user("u2", "b@x.com"))
    store.delete("u1")
    raw = json.loads(open(path, encoding="utf-8").read())
    ids = [u["user_id"] for u in raw["users"]]
    assert ids == ["u2"]


def test_register_after_delete_reuses_email(isolated_runtime_state):
    store = UserStore(persist_path=isolated_runtime_state["users"])
    store.register(_mk_user("u1", "a@x.com"))
    store.delete("u1")
    # Previously reserved email is now free
    store.register(_mk_user("u2", "a@x.com"))
    assert store.get_by_email("a@x.com").user_id == "u2"


# ----------------- UserTombstoneLog -----------------------------------------


def test_tombstone_append_and_read(tmp_path):
    path = tmp_path / "user_tombstones.jsonl"
    log = UserTombstoneLog(path)
    ts = log.append(
        user_id="u1",
        org_id="o1",
        email="a@x.com",
        name="Alice",
        deleted_by="user:admin-1",
    )
    assert ts.user_id == "u1"
    assert ts.org_id == "o1"
    entries = log.read_all()
    assert len(entries) == 1
    assert entries[0].email == "a@x.com"
    assert entries[0].deleted_by == "user:admin-1"


def test_tombstone_append_is_append_only(tmp_path):
    path = tmp_path / "user_tombstones.jsonl"
    log = UserTombstoneLog(path)
    log.append(user_id="u1", org_id="o1", email="a@x.com", name="A", deleted_by="admin")
    log.append(user_id="u2", org_id="o1", email="b@x.com", name="B", deleted_by="admin")
    assert len(log.read_all()) == 2
    # File has exactly 2 JSON lines
    with path.open(encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip()]
    assert len(lines) == 2


def test_tombstone_resolve_display_known(tmp_path):
    path = tmp_path / "user_tombstones.jsonl"
    log = UserTombstoneLog(path)
    log.append(
        user_id="abc12345-0000-0000-0000-000000000000",
        org_id="o1",
        email="a@x.com",
        name="A",
        deleted_by="admin",
    )
    assert log.resolve_display("abc12345-0000-0000-0000-000000000000") == "deleted-abc12345"


def test_tombstone_resolve_display_unknown(tmp_path):
    log = UserTombstoneLog(tmp_path / "user_tombstones.jsonl")
    assert log.resolve_display("never-existed") is None


def test_tombstone_carries_org_id(tmp_path):
    """Per WQ-UNI-2993 convention — every persistent tombstone record
    MUST carry ``org_id`` so it can be retrieved by org scope."""
    path = tmp_path / "user_tombstones.jsonl"
    log = UserTombstoneLog(path)
    log.append(user_id="u1", org_id="org-42", email="a@x.com", name="A", deleted_by="admin")
    raw = json.loads(path.read_text(encoding="utf-8").strip())
    assert raw["org_id"] == "org-42"
    assert "deleted_at" in raw and raw["deleted_at"]
