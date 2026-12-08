"""
runtime/auth/user_tombstones.py — WQ-UNI-2992.

Append-only JSONL tombstone log for hard-deleted users. When a user
record is removed (GDPR Art 17 erasure / admin hard-delete), a
tombstone entry is persisted here so that historical decision traces
can still resolve the ``user_id`` to a display shim
(``deleted-<uuid-prefix>``) rather than silently rendering blank.

Design:
- JSONL append-only (one tombstone per line). No in-place edit; never
  rewrite. Matches the audit-integrity pattern used for
  ``runtime_state/access_log.jsonl`` and control_violations.
- Each tombstone carries ``user_id``, ``org_id``, ``deleted_by``,
  ``deleted_at`` (UTC ISO-8601), plus the last-known ``email`` and
  ``name`` for display resolver context. No ``hashed_credential``.
- The display resolver reads this file lazily. For a user_id that is
  neither live in ``UserStore`` nor present here, the resolver falls
  back to the raw id — a never-existed id.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


DEFAULT_TOMBSTONE_PATH = "runtime_state/auth/user_tombstones.jsonl"


@dataclass(frozen=True)
class UserTombstone:
    user_id: str
    org_id: str
    email: str
    name: str
    deleted_by: str
    deleted_at: str

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "org_id": self.org_id,
            "email": self.email,
            "name": self.name,
            "deleted_by": self.deleted_by,
            "deleted_at": self.deleted_at,
        }


class UserTombstoneLog:
    """Append-only JSONL log of hard-deleted users."""

    def __init__(self, path: str | Path = DEFAULT_TOMBSTONE_PATH) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def append(
        self,
        *,
        user_id: str,
        org_id: str,
        email: str,
        name: str,
        deleted_by: str,
        deleted_at: Optional[str] = None,
    ) -> UserTombstone:
        ts = UserTombstone(
            user_id=user_id,
            org_id=org_id,
            email=email,
            name=name,
            deleted_by=deleted_by,
            deleted_at=deleted_at or datetime.now(timezone.utc).isoformat(),
        )
        os.makedirs(self._path.parent, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ts.to_dict()) + "\n")
        return ts

    def read_all(self) -> list[UserTombstone]:
        if not self._path.exists():
            return []
        out: list[UserTombstone] = []
        with self._path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                out.append(UserTombstone(
                    user_id=d["user_id"],
                    org_id=d["org_id"],
                    email=d.get("email", ""),
                    name=d.get("name", ""),
                    deleted_by=d["deleted_by"],
                    deleted_at=d["deleted_at"],
                ))
        return out

    def resolve_display(self, user_id: str) -> Optional[str]:
        """Return the display shim for a hard-deleted user_id, or None.

        Format: ``deleted-<first 8 of user_id>``. Used by trace/history
        renderers to avoid blank attributions on erased users.
        """
        for ts in self.read_all():
            if ts.user_id == user_id:
                short = user_id.split("-")[0] if "-" in user_id else user_id[:8]
                return f"deleted-{short}"
        return None
