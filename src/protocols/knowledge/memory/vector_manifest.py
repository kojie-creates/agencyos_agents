"""
memory_core.vector_manifest — Vector embedding manifest and storage.

Manages the lifecycle of vector embeddings derived from projections.

Invariants:
  - Embeddings are generated ONLY from derived projections, never from raw events.
  - Each embedding record links back to its source projection_id.
  - Rebuild of the source projection invalidates associated embeddings.
  - Invalid embeddings must not be used for retrieval.
  - No circular embedding of retrieval views.

Storage:
  vector_manifest is a SQLite table in the derived projections DB
  (same DB as derived_projections and staleness_log).

Embedding states:
  valid       — embedding is current and usable for retrieval
  invalidated — source projection was rebuilt; embedding is stale
  failed      — embedding generation failed; not usable

Public API:
  write_embedding(embedding_id, projection_id, user_id, projection_type,
                  source_content_hash, embedding_vector, model_id, ...) -> dict
  invalidate_by_projection(projection_id, ...) -> int
  get_embedding(embedding_id, ...) -> dict | None
  get_valid_embeddings(user_id, projection_type=None, ...) -> list[dict]
  delete_embedding(embedding_id, ...) -> bool
  mark_failed(embedding_id, failure_detail, ...) -> dict
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Valid states
# ---------------------------------------------------------------------------

VALID_STATES: frozenset[str] = frozenset({"valid", "invalidated", "failed"})


# ---------------------------------------------------------------------------
# DB path (same derived DB as derived_store and staleness)
# ---------------------------------------------------------------------------

def _default_derived_db_path() -> Path:
    if "INNERLIGHT_ROOT" in os.environ:
        return Path(os.environ["INNERLIGHT_ROOT"]) / "derived" / "derived_projections.db"
    return Path(__file__).resolve().parent.parent / "derived" / "derived_projections.db"


# ---------------------------------------------------------------------------
# Schema DDL
# ---------------------------------------------------------------------------

_VECTOR_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS vector_manifest (
    embedding_id        TEXT    NOT NULL PRIMARY KEY,
    projection_id       TEXT    NOT NULL,
    user_id             TEXT    NOT NULL,
    projection_type     TEXT    NOT NULL,
    source_content_hash TEXT    NOT NULL,
    embedding_vector    TEXT    NOT NULL,
    model_id            TEXT    NOT NULL,
    state               TEXT    NOT NULL DEFAULT 'valid',
    failure_detail      TEXT,
    created_at          TEXT    NOT NULL,
    invalidated_at      TEXT
);

CREATE INDEX IF NOT EXISTS idx_vector_projection
    ON vector_manifest (projection_id);

CREATE INDEX IF NOT EXISTS idx_vector_user
    ON vector_manifest (user_id);

CREATE INDEX IF NOT EXISTS idx_vector_state
    ON vector_manifest (state);

CREATE INDEX IF NOT EXISTS idx_vector_user_type_state
    ON vector_manifest (user_id, projection_type, state);
"""


# ---------------------------------------------------------------------------
# Connection management
# ---------------------------------------------------------------------------

_DB_INIT_LOCK = threading.Lock()
_VECTOR_INITIALIZED: set[str] = set()


def _get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection and ensure vector_manifest schema is applied."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    db_key = f"vector:{db_path}"
    with _DB_INIT_LOCK:
        if db_key not in _VECTOR_INITIALIZED:
            conn.executescript(_VECTOR_SCHEMA_SQL)
            conn.commit()
            _VECTOR_INITIALIZED.add(db_key)

    return conn


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a Row to dict, parsing embedding_vector back to list."""
    d = dict(row)
    try:
        d["embedding_vector"] = json.loads(d["embedding_vector"])
    except (json.JSONDecodeError, TypeError):
        pass
    return d


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def write_embedding(
    embedding_id: str,
    projection_id: str,
    user_id: str,
    projection_type: str,
    source_content_hash: str,
    embedding_vector: list[float],
    model_id: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Write a new embedding record to the vector manifest.

    The embedding must be derived from a projection (not raw events).
    source_content_hash links the embedding to the exact projection content
    it was generated from — used for invalidation detection.

    Args:
        embedding_id:        UUID4 identifier for this embedding.
        projection_id:       Source projection this embedding was generated from.
        user_id:             User the embedding belongs to.
        projection_type:     Type of the source projection.
        source_content_hash: SHA-256 of the projection content at embed time.
        embedding_vector:    The embedding vector as a list of floats.
        model_id:            Identifier of the embedding model used.
        derived_db_path:     Override for DB path.

    Returns:
        Dict with embedding_id, projection_id, state, created_at.

    Raises:
        ValueError: If required fields are empty or vector is not a list.
    """
    for field_name, value in [
        ("embedding_id", embedding_id),
        ("projection_id", projection_id),
        ("user_id", user_id),
        ("projection_type", projection_type),
        ("source_content_hash", source_content_hash),
        ("model_id", model_id),
    ]:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"vector_manifest: field '{field_name}' must be a non-empty string"
            )

    if not isinstance(embedding_vector, list) or len(embedding_vector) == 0:
        raise ValueError(
            "vector_manifest: embedding_vector must be a non-empty list of floats"
        )

    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    now = _now_iso()
    vector_json = json.dumps(embedding_vector, ensure_ascii=False)

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO vector_manifest
                (embedding_id, projection_id, user_id, projection_type,
                 source_content_hash, embedding_vector, model_id,
                 state, failure_detail, created_at, invalidated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'valid', NULL, ?, NULL)
            """,
            (
                embedding_id, projection_id, user_id, projection_type,
                source_content_hash, vector_json, model_id, now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "embedding_id": embedding_id,
        "projection_id": projection_id,
        "state": "valid",
        "created_at": now,
    }


def invalidate_by_projection(
    projection_id: str,
    derived_db_path: Path | str | None = None,
) -> int:
    """
    Invalidate all embeddings derived from a specific projection.

    Called when a projection is rebuilt — any embeddings generated from the
    old content are no longer valid and must not be used for retrieval.

    Args:
        projection_id:   Source projection whose embeddings should be invalidated.
        derived_db_path: Override for DB path.

    Returns:
        Number of embeddings invalidated.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return 0

    now = _now_iso()
    conn = _get_connection(db_path)
    try:
        cursor = conn.execute(
            """
            UPDATE vector_manifest
            SET state = 'invalidated', invalidated_at = ?
            WHERE projection_id = ? AND state = 'valid'
            """,
            (now, projection_id),
        )
        count = cursor.rowcount
        conn.commit()
    finally:
        conn.close()

    return count


def get_embedding(
    embedding_id: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """
    Retrieve a single embedding by ID.

    Returns the embedding dict or None if not found.
    Callers MUST check the `state` field — only 'valid' embeddings
    should be used for retrieval.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return None

    conn = _get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM vector_manifest WHERE embedding_id = ?",
            (embedding_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    return _row_to_dict(row)


def get_valid_embeddings(
    user_id: str,
    projection_type: str | None = None,
    derived_db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """
    Retrieve all valid embeddings for a user, optionally filtered by projection type.

    Only returns embeddings with state='valid'. Invalid or failed embeddings
    are never returned — they must not be used for retrieval.

    Args:
        user_id:         User to query.
        projection_type: Optional filter by projection type.
        derived_db_path: Override for DB path.

    Returns:
        List of embedding dicts with state='valid'.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return []

    conn = _get_connection(db_path)
    try:
        if projection_type is not None:
            rows = conn.execute(
                """
                SELECT * FROM vector_manifest
                WHERE user_id = ? AND projection_type = ? AND state = 'valid'
                ORDER BY created_at ASC
                """,
                (user_id, projection_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM vector_manifest
                WHERE user_id = ? AND state = 'valid'
                ORDER BY created_at ASC
                """,
                (user_id,),
            ).fetchall()
    finally:
        conn.close()

    return [_row_to_dict(row) for row in rows]


def delete_embedding(
    embedding_id: str,
    derived_db_path: Path | str | None = None,
) -> bool:
    """
    Delete an embedding record from the manifest.

    Args:
        embedding_id:    Embedding to delete.
        derived_db_path: Override for DB path.

    Returns:
        True if a record was deleted, False if not found.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return False

    conn = _get_connection(db_path)
    try:
        cursor = conn.execute(
            "DELETE FROM vector_manifest WHERE embedding_id = ?",
            (embedding_id,),
        )
        deleted = cursor.rowcount > 0
        conn.commit()
    finally:
        conn.close()

    return deleted


def mark_failed(
    embedding_id: str,
    failure_detail: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Mark an embedding as failed.

    Used when embedding generation fails — the record is kept for
    diagnostic purposes but must not be used for retrieval.

    Args:
        embedding_id:    Embedding that failed.
        failure_detail:  Human-readable description of the failure.
        derived_db_path: Override for DB path.

    Returns:
        Dict with embedding_id, state, failure_detail.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            UPDATE vector_manifest
            SET state = 'failed', failure_detail = ?
            WHERE embedding_id = ?
            """,
            (failure_detail, embedding_id),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "embedding_id": embedding_id,
        "state": "failed",
        "failure_detail": failure_detail,
    }
