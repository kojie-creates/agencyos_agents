"""
runtime/auth/user_store.py -- WQ-342

In-memory user registry with lookup by user_id and by email.
Optionally persists to a JSON file (write-through on every mutation).

Design decisions:
- Append-only for User records: once registered, a user is never deleted.
  Deactivation is supported by replacing the User with an is_active=False
  copy (since User is frozen, a new object is stored under the same user_id).
- Duplicate user_id or email raises ValueError at registration time.
- Thread safety is not guaranteed in this implementation; callers are
  responsible for external locking if used in concurrent contexts.
- OrgMembership records are stored separately and are also append-only.
- persist_path: if provided, the store loads from this JSON file on init
  and writes back on every mutating operation.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Optional

from src.protocols.runtime.auth.schema import AuthToken, OrgMembership, User
from src.protocols.runtime.authorization.schema import AuthorizationRole


# ---------- serialization helpers ----------

def _user_to_dict(user: User) -> dict:
    return {
        "user_id": user.user_id,
        "name": user.name,
        "email": user.email,
        "org_id": user.org_id,
        "hashed_credential": user.hashed_credential,
        "roles": [r.value for r in user.roles],
        "created_at": user.created_at,
        "is_active": user.is_active,
    }


def _user_from_dict(d: dict) -> User:
    return User(
        user_id=d["user_id"],
        name=d.get("name", d["email"].split("@")[0]),  # back-compat for records without name
        email=d["email"],
        org_id=d["org_id"],
        hashed_credential=d["hashed_credential"],
        roles=tuple(AuthorizationRole(r) for r in d.get("roles", [])),
        created_at=d["created_at"],
        is_active=d.get("is_active", True),
    )


def _membership_to_dict(m: OrgMembership) -> dict:
    return {
        "org_id": m.org_id,
        "user_id": m.user_id,
        "role": m.role.value,
        "joined_at": m.joined_at,
    }


def _membership_from_dict(d: dict) -> OrgMembership:
    return OrgMembership(
        org_id=d["org_id"],
        user_id=d["user_id"],
        role=AuthorizationRole(d["role"]),
        joined_at=d["joined_at"],
    )


# ---------- store ----------

class UserStore:
    """
    In-memory registry for User and OrgMembership records.

    Usage:
        store = UserStore()                              # in-memory only
        store = UserStore(persist_path="users.json")    # load + write-through

        store.register(user)
        user = store.get_by_id("user-001")
        user = store.get_by_email("alice@example.com")
        users = store.list_all()
        store.deactivate("user-001")
        store.update_credential("user-001", new_hashed)
        store.update_roles("user-001", (AuthorizationRole.ADMIN,))
        store.add_membership(membership)
        memberships = store.get_memberships_for_user("user-001")
    """

    def __init__(self, persist_path: str | None = None) -> None:
        self._persist_path = persist_path
        self._by_id: Dict[str, User] = {}
        self._by_email: Dict[str, str] = {}  # email -> user_id
        self._memberships: Dict[str, list[OrgMembership]] = {}  # user_id -> list
        if persist_path and os.path.exists(persist_path):
            self._load()

    # ---------- reads ----------

    def get_by_id(self, user_id: str) -> Optional[User]:
        return self._by_id.get(user_id)

    def get_by_email(self, email: str) -> Optional[User]:
        user_id = self._by_email.get(email)
        if user_id is None:
            return None
        return self._by_id.get(user_id)

    def list_all(self) -> list[User]:
        """Return all registered users."""
        return list(self._by_id.values())

    def get_memberships_for_user(self, user_id: str) -> list[OrgMembership]:
        return list(self._memberships.get(user_id, []))

    # ---------- mutations ----------

    def register(self, user: User) -> None:
        """
        Register a new User.

        Raises:
          ValueError -- if user_id or email already exists in the store
        """
        if user.user_id in self._by_id:
            raise ValueError(f"UserStore: user_id '{user.user_id}' is already registered.")
        if user.email in self._by_email:
            raise ValueError(f"UserStore: email '{user.email}' is already registered.")
        self._by_id[user.user_id] = user
        self._by_email[user.email] = user.user_id
        self._persist()

    def deactivate(self, user_id: str) -> None:
        """
        Deactivate a user account (is_active=False). Raises ValueError if not found.
        """
        existing = self._by_id.get(user_id)
        if existing is None:
            raise ValueError(f"UserStore: user_id '{user_id}' not found; cannot deactivate.")
        import dataclasses
        self._by_id[user_id] = dataclasses.replace(existing, is_active=False)
        self._persist()

    def update_credential(self, user_id: str, new_hashed_credential: str) -> None:
        """Replace the hashed credential for a user. Raises ValueError if not found."""
        existing = self._by_id.get(user_id)
        if existing is None:
            raise ValueError(f"UserStore: user_id '{user_id}' not found.")
        import dataclasses
        self._by_id[user_id] = dataclasses.replace(existing, hashed_credential=new_hashed_credential)
        self._persist()

    def update_roles(self, user_id: str, roles: tuple[AuthorizationRole, ...]) -> None:
        """Replace the roles tuple for a user. Raises ValueError if not found."""
        existing = self._by_id.get(user_id)
        if existing is None:
            raise ValueError(f"UserStore: user_id '{user_id}' not found.")
        import dataclasses
        self._by_id[user_id] = dataclasses.replace(existing, roles=roles)
        self._persist()

    def update_profile(
        self,
        user_id: str,
        *,
        name: str | None = None,
        email: str | None = None,
        is_active: bool | None = None,
        org_id: str | None = None,
    ) -> None:
        """Update editable profile fields on a user.

        WQ-UNI-2992: Edit path for PATCH /api/users/{id}. Any subset of
        ``name`` / ``email`` / ``is_active`` may be supplied. Email
        collisions against another user raise ``ValueError``. Role
        changes continue to go through ``update_roles``.

        WQ-UNI-3056: ``org_id`` may be set (non-empty string to rebind)
        or cleared (empty string to remove from org). ``None`` leaves
        the field unchanged.
        """
        existing = self._by_id.get(user_id)
        if existing is None:
            raise ValueError(f"UserStore: user_id '{user_id}' not found.")
        if email is not None and email != existing.email:
            holder = self._by_email.get(email)
            if holder is not None and holder != user_id:
                raise ValueError(
                    f"UserStore: email '{email}' is already registered."
                )
        import dataclasses
        updates: dict = {}
        if name is not None:
            updates["name"] = name
        if email is not None:
            updates["email"] = email
        if is_active is not None:
            updates["is_active"] = is_active
        if org_id is not None:
            updates["org_id"] = org_id
        if not updates:
            return
        new_user = dataclasses.replace(existing, **updates)
        if email is not None and email != existing.email:
            self._by_email.pop(existing.email, None)
            self._by_email[email] = user_id
        self._by_id[user_id] = new_user
        self._persist()

    def delete(self, user_id: str) -> "User":
        """Hard-delete a user from the in-memory registry and persist.

        WQ-UNI-2992: Used by DELETE /api/users/{id} after a tombstone
        has been written by the caller. Returns the removed ``User``
        so the caller can stamp a tombstone entry. Raises ``ValueError``
        if the user_id is unknown.
        """
        existing = self._by_id.get(user_id)
        if existing is None:
            raise ValueError(f"UserStore: user_id '{user_id}' not found.")
        self._by_id.pop(user_id, None)
        self._by_email.pop(existing.email, None)
        self._memberships.pop(user_id, None)
        self._persist()
        return existing

    def add_membership(self, membership: OrgMembership) -> None:
        entries = self._memberships.setdefault(membership.user_id, [])
        entries.append(membership)

    def clear_memberships(self, user_id: str) -> None:
        """WQ-UNI-3056 — remove all OrgMembership records for a user.

        No-op if the user has no memberships. Does NOT delete the user
        record itself. The caller should also update ``user.org_id``
        (via ``update_profile(..., org_id=\"\")``) when clearing the
        primary org binding.
        """
        self._memberships.pop(user_id, None)
        self._persist()

    # ---------- persistence ----------

    def _persist(self) -> None:
        if not self._persist_path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self._persist_path)), exist_ok=True)
        data = {
            "users": [_user_to_dict(u) for u in self._by_id.values()],
            "memberships": {
                uid: [_membership_to_dict(m) for m in mlist]
                for uid, mlist in self._memberships.items()
            },
        }
        with open(self._persist_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _load(self) -> None:
        with open(self._persist_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for d in data.get("users", []):
            user = _user_from_dict(d)
            self._by_id[user.user_id] = user
            self._by_email[user.email] = user.user_id
        for uid, mlist in data.get("memberships", {}).items():
            self._memberships[uid] = [_membership_from_dict(m) for m in mlist]
