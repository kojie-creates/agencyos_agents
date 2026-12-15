"""WQ-UNI-2957 -- QueueBackend (GAP-RETRY).

Durable, bounded, FIFO offline queue for deferred TSA requests.

Architect design sec 2-4:
- One SQLite file per authority_id under knowledge/memory/tsa_queue/.
- Table pending_stamps keyed by signature_id (PK).
- Bounded: max_entries=1000, max_bytes=16 MiB. No eviction; full rejects.
- Sync, file-locked (sqlite3 stdlib default). No cross-process sharing.
- FIFO drain ordered by enqueue_time.
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Protocol, runtime_checkable

from src.protocols.runtime.governance.signature_schema import TimestampProviderError


DEFAULT_QUEUE_ROOT = Path("knowledge") / "memory" / "tsa_queue"
DEFAULT_MAX_ENTRIES = 1000
DEFAULT_MAX_BYTES = 16 * 1024 * 1024  # 16 MiB

_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")


def authority_slug(authority_id: str) -> str:
    """Filesystem-safe slug for ``authority_id``.

    Replaces any character outside ``[A-Za-z0-9._-]`` with ``_``. Empty
    results are rejected; that is a structural bug not a runtime path.
    """
    slug = _SLUG_RE.sub("_", authority_id).strip("_")
    if not slug:
        raise ValueError(f"authority_id produces empty slug: {authority_id!r}")
    return slug


@dataclass(frozen=True)
class QueueEntry:
    """A single pending stamp request (architect sec 2)."""

    signature_id: str
    payload_hash: str
    authority_id: str
    enqueue_time: str
    attempts: int = 0
    last_error: Optional[str] = None
    last_attempt_time: Optional[str] = None


@runtime_checkable
class QueueBackend(Protocol):
    """Pluggable queue backend (SQLite prod / InMemory tests)."""

    def enqueue(self, entry: QueueEntry) -> None: ...
    def peek(self, limit: int) -> List[QueueEntry]: ...
    def delete(self, signature_id: str) -> None: ...
    def mark_attempt(self, signature_id: str, error: Optional[str]) -> None: ...
    def size(self) -> int: ...
    def byte_size(self) -> int: ...


class InMemoryQueueBackend:
    """In-process backend for tests. FIFO via insertion order."""

    def __init__(
        self,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> None:
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._entries: "dict[str, QueueEntry]" = {}

    def _approx_bytes(self, entry: QueueEntry) -> int:
        return (
            len(entry.signature_id)
            + len(entry.payload_hash)
            + len(entry.authority_id)
            + len(entry.enqueue_time)
            + (len(entry.last_error) if entry.last_error else 0)
            + (len(entry.last_attempt_time) if entry.last_attempt_time else 0)
        )

    def enqueue(self, entry: QueueEntry) -> None:
        if entry.signature_id in self._entries:
            # Re-enqueue of same signature_id is a no-op overwrite (FIFO
            # order preserved by prior insertion; attempts counter is owned
            # by mark_attempt). Idempotent by design.
            self._entries[entry.signature_id] = entry
            return
        if len(self._entries) >= self._max_entries:
            raise TimestampProviderError(
                "TSA offline queue full (max_entries)", reason="queue_full"
            )
        projected = self.byte_size() + self._approx_bytes(entry)
        if projected > self._max_bytes:
            raise TimestampProviderError(
                "TSA offline queue full (max_bytes)", reason="queue_full"
            )
        self._entries[entry.signature_id] = entry

    def peek(self, limit: int) -> List[QueueEntry]:
        if limit <= 0:
            return []
        return list(self._entries.values())[:limit]

    def delete(self, signature_id: str) -> None:
        self._entries.pop(signature_id, None)

    def mark_attempt(self, signature_id: str, error: Optional[str]) -> None:
        existing = self._entries.get(signature_id)
        if existing is None:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        self._entries[signature_id] = QueueEntry(
            signature_id=existing.signature_id,
            payload_hash=existing.payload_hash,
            authority_id=existing.authority_id,
            enqueue_time=existing.enqueue_time,
            attempts=existing.attempts + 1,
            last_error=error,
            last_attempt_time=now_iso,
        )

    def size(self) -> int:
        return len(self._entries)

    def byte_size(self) -> int:
        return sum(self._approx_bytes(e) for e in self._entries.values())


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS pending_stamps (
    signature_id       TEXT PRIMARY KEY,
    payload_hash       TEXT NOT NULL,
    authority_id       TEXT NOT NULL,
    enqueue_time       TEXT NOT NULL,
    attempts           INTEGER NOT NULL DEFAULT 0,
    last_error         TEXT,
    last_attempt_time  TEXT
);
CREATE INDEX IF NOT EXISTS ix_pending_stamps_authority_time
    ON pending_stamps (authority_id, enqueue_time);
"""


class SQLiteQueueBackend:
    """Durable SQLite-backed queue. One file per authority_id."""

    def __init__(
        self,
        authority_id: str,
        *,
        root: Optional[Path] = None,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> None:
        self._authority_id = authority_id
        self._root = Path(root) if root is not None else DEFAULT_QUEUE_ROOT
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._root.mkdir(parents=True, exist_ok=True)
        self._db_path = self._root / f"{authority_slug(authority_id)}.sqlite"
        # WAL gives us safe single-writer concurrency inside a process; still
        # not a cross-process queue (fence).
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            conn.execute("PRAGMA journal_mode=WAL;")

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def enqueue(self, entry: QueueEntry) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT signature_id FROM pending_stamps WHERE signature_id = ?",
                (entry.signature_id,),
            ).fetchone()
            if row is not None:
                conn.execute(
                    """UPDATE pending_stamps SET payload_hash=?, authority_id=?,
                       enqueue_time=?, attempts=?, last_error=?, last_attempt_time=?
                       WHERE signature_id=?""",
                    (
                        entry.payload_hash,
                        entry.authority_id,
                        entry.enqueue_time,
                        entry.attempts,
                        entry.last_error,
                        entry.last_attempt_time,
                        entry.signature_id,
                    ),
                )
                return
            count = conn.execute(
                "SELECT COUNT(*) FROM pending_stamps"
            ).fetchone()[0]
            if count >= self._max_entries:
                raise TimestampProviderError(
                    "TSA offline queue full (max_entries)", reason="queue_full"
                )
            current_bytes = self._db_path.stat().st_size if self._db_path.exists() else 0
            if current_bytes >= self._max_bytes:
                raise TimestampProviderError(
                    "TSA offline queue full (max_bytes)", reason="queue_full"
                )
            conn.execute(
                """INSERT INTO pending_stamps (signature_id, payload_hash,
                       authority_id, enqueue_time, attempts, last_error,
                       last_attempt_time)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    entry.signature_id,
                    entry.payload_hash,
                    entry.authority_id,
                    entry.enqueue_time,
                    entry.attempts,
                    entry.last_error,
                    entry.last_attempt_time,
                ),
            )

    def peek(self, limit: int) -> List[QueueEntry]:
        if limit <= 0:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT signature_id, payload_hash, authority_id, enqueue_time,
                          attempts, last_error, last_attempt_time
                   FROM pending_stamps
                   WHERE authority_id = ?
                   ORDER BY enqueue_time ASC
                   LIMIT ?""",
                (self._authority_id, limit),
            ).fetchall()
        return [
            QueueEntry(
                signature_id=r["signature_id"],
                payload_hash=r["payload_hash"],
                authority_id=r["authority_id"],
                enqueue_time=r["enqueue_time"],
                attempts=r["attempts"],
                last_error=r["last_error"],
                last_attempt_time=r["last_attempt_time"],
            )
            for r in rows
        ]

    def delete(self, signature_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM pending_stamps WHERE signature_id = ?",
                (signature_id,),
            )

    def mark_attempt(self, signature_id: str, error: Optional[str]) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """UPDATE pending_stamps
                   SET attempts = attempts + 1,
                       last_error = ?,
                       last_attempt_time = ?
                   WHERE signature_id = ?""",
                (error, now_iso, signature_id),
            )

    def size(self) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM pending_stamps"
            ).fetchone()[0]

    def byte_size(self) -> int:
        if not self._db_path.exists():
            return 0
        return os.path.getsize(self._db_path)
