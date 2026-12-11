"""WQ-UNI-2957 -- CacheBackend (GAP-RETRY).

Idempotency fixture cache keyed by (authority_id, payload_hash).

Architect design sec 5:
- Write-through on first successful stamp.
- Read-before-TSA on sign/drain (sign-path only; NOT authoritative for verify).
- No TTL / no auto-eviction.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol, Tuple, runtime_checkable

from src.protocols.runtime.governance.tsa_queue.queue_backend import (
    DEFAULT_QUEUE_ROOT,
    authority_slug,
)


@runtime_checkable
class CacheBackend(Protocol):
    """Pluggable cache backend (SQLite prod / InMemory tests)."""

    def get(self, authority_id: str, payload_hash: str) -> Optional[bytes]: ...
    def put(self, authority_id: str, payload_hash: str, token: bytes) -> None: ...
    def size(self) -> int: ...


class InMemoryCacheBackend:
    """In-process cache for tests."""

    def __init__(self) -> None:
        self._data: "dict[Tuple[str, str], bytes]" = {}

    def get(self, authority_id: str, payload_hash: str) -> Optional[bytes]:
        return self._data.get((authority_id, payload_hash))

    def put(self, authority_id: str, payload_hash: str, token: bytes) -> None:
        self._data[(authority_id, payload_hash)] = token

    def size(self) -> int:
        return len(self._data)


_CACHE_SCHEMA = """
CREATE TABLE IF NOT EXISTS stamp_cache (
    authority_id  TEXT NOT NULL,
    payload_hash  TEXT NOT NULL,
    token         BLOB NOT NULL,
    stamped_at    TEXT NOT NULL,
    cached_at     TEXT NOT NULL,
    PRIMARY KEY (authority_id, payload_hash)
);
"""


class SQLiteCacheBackend:
    """Durable SQLite cache. Colocated with the queue file for the authority.

    Shares the same SQLite file as the queue (different table) so a single
    per-authority file captures both pending and cached state.
    """

    def __init__(
        self,
        authority_id: str,
        *,
        root: Optional[Path] = None,
    ) -> None:
        self._authority_id = authority_id
        self._root = Path(root) if root is not None else DEFAULT_QUEUE_ROOT
        self._root.mkdir(parents=True, exist_ok=True)
        self._db_path = self._root / f"{authority_slug(authority_id)}.sqlite"
        with self._connect() as conn:
            conn.executescript(_CACHE_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def get(self, authority_id: str, payload_hash: str) -> Optional[bytes]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT token FROM stamp_cache
                   WHERE authority_id = ? AND payload_hash = ?""",
                (authority_id, payload_hash),
            ).fetchone()
        if row is None:
            return None
        return bytes(row["token"])

    def put(self, authority_id: str, payload_hash: str, token: bytes) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO stamp_cache
                       (authority_id, payload_hash, token, stamped_at, cached_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (authority_id, payload_hash, token, now_iso, now_iso),
            )

    def size(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM stamp_cache").fetchone()[0]
