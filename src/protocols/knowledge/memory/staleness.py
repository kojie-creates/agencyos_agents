"""
memory_core.staleness — Staleness detection and state tracking for derived projections.

Staleness states:
  fresh      — projection is current; inputs match stored hash
  stale      — one or more staleness conditions detected
  rebuilding — a rebuild is currently in progress
  failed     — last rebuild attempt failed; projection remains stale

Staleness conditions (reason values):
  new_events      — raw event IDs differ from stored derived_from
  version_bump    — projection version is behind expected
  hash_mismatch   — recomputed content hash does not match stored hash
  rebuild_error   — last rebuild attempt failed

Storage:
  staleness_log is stored in the derived projections DB alongside derived_projections.
  Both tables share the same SQLite file at the default or overridden derived_db_path.

Public API:
  mark_stale(projection_id, session_id, projection_type, reason, ...)
  mark_rebuilding(projection_id, session_id, projection_type, ...)
  mark_fresh(projection_id, ...)
  mark_failed(projection_id, failure_detail, ...)
  register_fresh(projection_id, session_id, projection_type, ...)
  get_status(projection_id, ...) -> dict | None
  check_staleness(projection_id, session_id, projection_type,
                  current_event_ids, current_content_hash,
                  stored_derived_from, stored_content_hash, ...) -> dict
"""

from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Valid state and reason values
# ---------------------------------------------------------------------------

VALID_STATUSES: frozenset[str] = frozenset({"fresh", "stale", "rebuilding", "failed"})
VALID_REASONS: frozenset[str | None] = frozenset(
    {"new_events", "version_bump", "hash_mismatch", "rebuild_error", None}
)
_STALE_REASONS: frozenset[str] = frozenset({"new_events", "version_bump", "hash_mismatch"})


# ---------------------------------------------------------------------------
# DB path (same derived DB as derived_store)
# ---------------------------------------------------------------------------

def _default_derived_db_path() -> Path:
    if "INNERLIGHT_ROOT" in os.environ:
        return Path(os.environ["INNERLIGHT_ROOT"]) / "derived" / "derived_projections.db"
    return Path(__file__).resolve().parent.parent / "derived" / "derived_projections.db"


# ---------------------------------------------------------------------------
# Schema DDL
# ---------------------------------------------------------------------------

_STALENESS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS staleness_log (
    projection_id   TEXT    NOT NULL PRIMARY KEY,
    session_id      TEXT    NOT NULL,
    projection_type TEXT    NOT NULL,
    status          TEXT    NOT NULL,
    reason          TEXT,
    detected_at     TEXT    NOT NULL,
    resolved_at     TEXT,
    failure_detail  TEXT
);

CREATE INDEX IF NOT EXISTS idx_staleness_session
    ON staleness_log (session_id);

CREATE INDEX IF NOT EXISTS idx_staleness_status
    ON staleness_log (status);

CREATE INDEX IF NOT EXISTS idx_staleness_session_type
    ON staleness_log (session_id, projection_type);
"""


# ---------------------------------------------------------------------------
# Connection management
# ---------------------------------------------------------------------------

_DB_INIT_LOCK = threading.Lock()
_STALENESS_INITIALIZED: set[str] = set()


def _get_connection(db_path: Path) -> sqlite3.Connection:
    """
    Open a SQLite connection to db_path and ensure staleness_log schema is applied.

    Callers are responsible for closing the connection.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    db_key = f"staleness:{db_path}"
    with _DB_INIT_LOCK:
        if db_key not in _STALENESS_INITIALIZED:
            conn.executescript(_STALENESS_SCHEMA_SQL)
            conn.commit()
            _STALENESS_INITIALIZED.add(db_key)

    return conn


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def mark_stale(
    projection_id: str,
    session_id: str,
    projection_type: str,
    reason: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Record that a projection is stale.

    Args:
        projection_id:   The projection to mark.
        session_id:      Session the projection belongs to.
        projection_type: Type of projection (e.g. "session_summary").
        reason:          One of: new_events, version_bump, hash_mismatch.
        derived_db_path: Override for DB path.

    Returns:
        Dict: projection_id, status, reason, detected_at.

    Raises:
        ValueError: If reason is not a valid staleness reason.
    """
    if reason not in _STALE_REASONS:
        raise ValueError(
            f"staleness: invalid reason {reason!r}; "
            f"must be one of: {sorted(_STALE_REASONS)}"
        )

    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    now = _now_iso()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            INSERT INTO staleness_log
                (projection_id, session_id, projection_type, status, reason,
                 detected_at, resolved_at, failure_detail)
            VALUES (?, ?, ?, 'stale', ?, ?, NULL, NULL)
            ON CONFLICT(projection_id) DO UPDATE SET
                status         = 'stale',
                reason         = excluded.reason,
                detected_at    = excluded.detected_at,
                resolved_at    = NULL,
                failure_detail = NULL
            """,
            (projection_id, session_id, projection_type, reason, now),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "projection_id": projection_id,
        "status": "stale",
        "reason": reason,
        "detected_at": now,
    }


def mark_rebuilding(
    projection_id: str,
    session_id: str,
    projection_type: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Record that a rebuild is in progress for a projection.

    Args:
        projection_id:   The projection being rebuilt.
        session_id:      Session the projection belongs to.
        projection_type: Type of projection.
        derived_db_path: Override for DB path.

    Returns:
        Dict: projection_id, status, detected_at.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    now = _now_iso()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            INSERT INTO staleness_log
                (projection_id, session_id, projection_type, status, reason,
                 detected_at, resolved_at, failure_detail)
            VALUES (?, ?, ?, 'rebuilding', NULL, ?, NULL, NULL)
            ON CONFLICT(projection_id) DO UPDATE SET
                status = 'rebuilding'
            """,
            (projection_id, session_id, projection_type, now),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "projection_id": projection_id,
        "status": "rebuilding",
        "detected_at": now,
    }


def mark_fresh(
    projection_id: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Record that a projection is fresh (rebuild completed or no staleness detected).

    Only updates existing staleness_log records. If the projection has no record,
    this is a no-op (projection was never tracked as stale).

    Args:
        projection_id:   The projection to mark.
        derived_db_path: Override for DB path.

    Returns:
        Dict: projection_id, status, resolved_at.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    now = _now_iso()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            UPDATE staleness_log
            SET status = 'fresh', resolved_at = ?, failure_detail = NULL
            WHERE projection_id = ?
            """,
            (now, projection_id),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "projection_id": projection_id,
        "status": "fresh",
        "resolved_at": now,
    }


def mark_failed(
    projection_id: str,
    failure_detail: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Record that a rebuild attempt failed.

    Args:
        projection_id:   The projection whose rebuild failed.
        failure_detail:  Human-readable description of the failure.
        derived_db_path: Override for DB path.

    Returns:
        Dict: projection_id, status, reason, failure_detail, detected_at.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    now = _now_iso()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            UPDATE staleness_log
            SET status         = 'failed',
                reason         = 'rebuild_error',
                failure_detail = ?,
                resolved_at    = NULL
            WHERE projection_id = ?
            """,
            (failure_detail, projection_id),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "projection_id": projection_id,
        "status": "failed",
        "reason": "rebuild_error",
        "failure_detail": failure_detail,
        "detected_at": now,
    }


def register_fresh(
    projection_id: str,
    session_id: str,
    projection_type: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Insert a staleness_log record for a new or rebuilt projection in 'fresh' state.

    Used after a successful rebuild to register the new projection_id as fresh
    without implying a prior stale condition.

    Args:
        projection_id:   New projection UUID to register.
        session_id:      Session the projection belongs to.
        projection_type: Type of projection.
        derived_db_path: Override for DB path.

    Returns:
        Dict: projection_id, status, detected_at.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()
    now = _now_iso()

    conn = _get_connection(db_path)
    try:
        conn.execute(
            """
            INSERT INTO staleness_log
                (projection_id, session_id, projection_type, status, reason,
                 detected_at, resolved_at, failure_detail)
            VALUES (?, ?, ?, 'fresh', NULL, ?, ?, NULL)
            ON CONFLICT(projection_id) DO NOTHING
            """,
            (projection_id, session_id, projection_type, now, now),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "projection_id": projection_id,
        "status": "fresh",
        "detected_at": now,
    }


def get_status(
    projection_id: str,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """
    Return the current staleness record for a projection, or None if not tracked.

    Args:
        projection_id:   The projection to look up.
        derived_db_path: Override for DB path.

    Returns:
        Staleness record dict or None.
    """
    db_path = Path(derived_db_path) if derived_db_path is not None else _default_derived_db_path()

    if not db_path.exists():
        return None

    conn = _get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM staleness_log WHERE projection_id = ?",
            (projection_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    return dict(row)


def check_staleness(
    projection_id: str,
    session_id: str,
    projection_type: str,
    current_event_ids: list[str],
    current_content_hash: str,
    stored_derived_from: list[str],
    stored_content_hash: str,
    current_version: int | None = None,
    stored_version: int | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Check whether a projection is stale and record the condition if detected.

    Staleness conditions (checked in priority order):
      1. new_events    — current_event_ids set differs from stored_derived_from set
      2. version_bump  — current_version > stored_version (when both are provided)
      3. hash_mismatch — current_content_hash != stored_content_hash

    If stale: writes a staleness_log record and returns status='stale'.
    If fresh: returns status='fresh' without writing any record.

    Stale projections are NEVER silently treated as fresh. Callers must inspect
    the returned status before using projection content.

    Args:
        projection_id:        Projection to evaluate.
        session_id:           Session the projection belongs to.
        projection_type:      Type of projection.
        current_event_ids:    Event IDs currently in the raw layer for this session.
        current_content_hash: Hash recomputed from current raw inputs.
        stored_derived_from:  Event IDs the projection was originally built from.
        stored_content_hash:  Hash stored in the projection record.
        current_version:      Current expected version integer (optional).
                              When provided alongside stored_version, enables
                              version_bump detection.
        stored_version:       Version integer stored in the projection record
                              (optional). version_bump is detected when
                              current_version > stored_version.
        derived_db_path:      Override for DB path.

    Returns:
        Dict with:
            projection_id: str
            status:        'fresh' | 'stale'
            reason:        staleness reason string, or None if fresh
    """
    reason: str | None = None

    if sorted(current_event_ids) != sorted(stored_derived_from):
        reason = "new_events"
    elif (
        current_version is not None
        and stored_version is not None
        and current_version > stored_version
    ):
        reason = "version_bump"
    elif current_content_hash != stored_content_hash:
        reason = "hash_mismatch"

    if reason is not None:
        mark_stale(
            projection_id=projection_id,
            session_id=session_id,
            projection_type=projection_type,
            reason=reason,
            derived_db_path=derived_db_path,
        )
        return {"projection_id": projection_id, "status": "stale", "reason": reason}

    return {"projection_id": projection_id, "status": "fresh", "reason": None}
