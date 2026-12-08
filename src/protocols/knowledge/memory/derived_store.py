"""
memory_core.derived_store — SQLite-backed store for derived projections.

Derived projections are computed from raw events and are NEVER authoritative.
They can be deleted and rebuilt at any time from the raw event layer.

Storage contract:
  - Projections are stored in a separate SQLite DB (not raw_event_index).
  - Each projection records its source event_ids via derived_from (JSON array).
  - Each projection records its rebuild_policy: "eager" | "lazy" | "warn_stale".
  - Deleting and rebuilding from the same raw inputs must produce identical content_hash.
  - No projection data is written back into raw event files.

Default location:
    $INNERLIGHT_ROOT/derived/derived_projections.db
    or, if INNERLIGHT_ROOT is unset:
    <project_root>/derived/derived_projections.db
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Default path resolution
# ---------------------------------------------------------------------------

def _default_derived_db_path() -> Path:
    if "INNERLIGHT_ROOT" in os.environ:
        return Path(os.environ["INNERLIGHT_ROOT"]) / "derived" / "derived_projections.db"
    return Path(__file__).resolve().parent.parent / "derived" / "derived_projections.db"


# ---------------------------------------------------------------------------
# Schema DDL
# ---------------------------------------------------------------------------

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS derived_projections (
    projection_id   TEXT    NOT NULL PRIMARY KEY,
    session_id      TEXT    NOT NULL,
    user_id         TEXT    NOT NULL,
    projection_type TEXT    NOT NULL,
    content         TEXT    NOT NULL,
    derived_from    TEXT    NOT NULL,
    content_hash    TEXT    NOT NULL,
    rebuild_policy  TEXT    NOT NULL,
    version         INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_derived_session
    ON derived_projections (session_id);

CREATE INDEX IF NOT EXISTS idx_derived_user
    ON derived_projections (user_id);

CREATE INDEX IF NOT EXISTS idx_derived_type
    ON derived_projections (projection_type);

CREATE INDEX IF NOT EXISTS idx_derived_session_type
    ON derived_projections (session_id, projection_type);
"""

# Valid rebuild policy values.
_VALID_REBUILD_POLICIES = frozenset({"eager", "lazy", "warn_stale"})


# ---------------------------------------------------------------------------
# Connection management
# ---------------------------------------------------------------------------

_DB_INIT_LOCK = threading.Lock()
_DB_INITIALIZED: set[str] = set()


def _get_connection(db_path: Path) -> sqlite3.Connection:
    """
    Open a SQLite connection to db_path and ensure schema is applied.

    Callers are responsible for closing the connection.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    db_key = str(db_path)
    with _DB_INIT_LOCK:
        if db_key not in _DB_INITIALIZED:
            conn.executescript(_SCHEMA_SQL)
            conn.commit()
            _DB_INITIALIZED.add(db_key)

    return conn


# ---------------------------------------------------------------------------
# Public utilities
# ---------------------------------------------------------------------------

def compute_content_hash(content: str) -> str:
    """Return SHA-256 hex digest of content string."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def write_projection(
    projection_id: str,
    session_id: str,
    user_id: str,
    projection_type: str,
    content: str,
    derived_from: list[str],
    rebuild_policy: str,
    version: int = 1,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Write a derived projection record.

    Uses INSERT OR REPLACE — if a projection_id already exists it is replaced.

    Args:
        projection_id:   UUID4 identifier for this projection.
        session_id:      Session this projection is derived from.
        user_id:         User this projection belongs to.
        projection_type: Logical type (e.g. "session_summary").
        content:         Serialized projection content (deterministic).
        derived_from:    List of raw event_ids this projection was computed from.
        rebuild_policy:  "eager" | "lazy" | "warn_stale".
        version:         Monotonic version counter. Defaults to 1.
        derived_db_path: Override for the DB path.

    Returns:
        Dict with: projection_id, content_hash, created_at.

    Raises:
        TypeError:  If derived_from is not a list.
        ValueError: If required string fields are empty or rebuild_policy is invalid.
    """
    if not isinstance(derived_from, list):
        raise TypeError("derived_store: derived_from must be a list of event_ids")

    for field_name, value in [
        ("projection_id", projection_id),
        ("session_id", session_id),
        ("user_id", user_id),
        ("projection_type", projection_type),
        ("content", content),
        ("rebuild_policy", rebuild_policy),
    ]:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"derived_store: field '{field_name}' must be a non-empty string"
            )

    if rebuild_policy not in _VALID_REBUILD_POLICIES:
        raise ValueError(
            f"derived_store: invalid rebuild_policy {rebuild_policy!r}; "
            f"must be one of {sorted(_VALID_REBUILD_POLICIES)}"
        )

    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    derived_from_json = json.dumps(derived_from, ensure_ascii=False)
    chash = compute_content_hash(content)
    created_at = datetime.now(timezone.utc).isoformat()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO derived_projections
                (projection_id, session_id, user_id, projection_type,
                 content, derived_from, content_hash, rebuild_policy, version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                projection_id,
                session_id,
                user_id,
                projection_type,
                content,
                derived_from_json,
                chash,
                rebuild_policy,
                version,
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "projection_id": projection_id,
        "content_hash": chash,
        "created_at": created_at,
    }


def read_projection(
    projection_id: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """
    Read a single derived projection by projection_id.

    Returns the projection dict (derived_from as a parsed list) or None if not found.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return None

    conn = _get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM derived_projections WHERE projection_id = ?",
            (projection_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    result = dict(row)
    result["derived_from"] = json.loads(result["derived_from"])
    return result


def read_session_projections(
    session_id: str,
    projection_type: str | None = None,
    derived_db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """
    Read all derived projections for a session, optionally filtered by type.

    Returns a list of projection dicts (derived_from as parsed lists).
    Returns empty list if no projections exist or the DB does not yet exist.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return []

    conn = _get_connection(db_path)
    try:
        if projection_type is not None:
            rows = conn.execute(
                """
                SELECT * FROM derived_projections
                WHERE session_id = ? AND projection_type = ?
                ORDER BY version ASC
                """,
                (session_id, projection_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM derived_projections
                WHERE session_id = ?
                ORDER BY projection_type ASC, version ASC
                """,
                (session_id,),
            ).fetchall()
    finally:
        conn.close()

    result = []
    for row in rows:
        rec = dict(row)
        rec["derived_from"] = json.loads(rec["derived_from"])
        result.append(rec)
    return result


def delete_session_projections(
    session_id: str,
    projection_type: str | None = None,
    derived_db_path: Path | str | None = None,
) -> int:
    """
    Delete all derived projections for a session, optionally filtered by type.

    Returns the number of records deleted.
    Safe to call when no projections exist or the DB does not yet exist.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return 0

    conn = _get_connection(db_path)
    try:
        if projection_type is not None:
            cursor = conn.execute(
                "DELETE FROM derived_projections WHERE session_id = ? AND projection_type = ?",
                (session_id, projection_type),
            )
        else:
            cursor = conn.execute(
                "DELETE FROM derived_projections WHERE session_id = ?",
                (session_id,),
            )
        deleted = cursor.rowcount
        conn.commit()
    finally:
        conn.close()

    return deleted
