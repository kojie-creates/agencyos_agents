"""
memory_core.indexer — Rebuildable SQLite index for raw events.

Index contract:
  - The index is derived from raw JSONL files. It is NEVER a source of truth.
  - Raw write success does NOT depend on index state.
  - The index can be deleted and fully rebuilt at any time via rebuild_index().
  - index_event() is informational: failures are caught and returned as IndexStatus,
    never propagated to the caller. A failed index write never affects raw durability.
  - No dual-write success coupling: index_event() called only after raw append succeeds.

Index location defaults to:
    $INNERLIGHT_ROOT/index/raw_event_index.db
    or, if INNERLIGHT_ROOT is unset:
    <project_root>/index/raw_event_index.db

Schema:
    See memory_core/schema.sql for column definitions and indexes.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from knowledge.memory.types import IndexStatus, WriteResult


# ---------------------------------------------------------------------------
# Default path resolution
# ---------------------------------------------------------------------------

def _default_index_db_path() -> Path:
    if "INNERLIGHT_ROOT" in os.environ:
        return Path(os.environ["INNERLIGHT_ROOT"]) / "index" / "raw_event_index.db"
    return Path(__file__).resolve().parent.parent / "index" / "raw_event_index.db"


def _schema_sql_path() -> Path:
    return Path(__file__).resolve().parent / "schema.sql"


# ---------------------------------------------------------------------------
# Connection and schema initialization
# ---------------------------------------------------------------------------

# Per-path connection locks prevent concurrent schema initialization races.
_DB_INIT_LOCK = threading.Lock()
_DB_INITIALIZED: set[str] = set()


def _get_connection(db_path: Path) -> sqlite3.Connection:
    """
    Open a SQLite connection to db_path and ensure schema is applied.

    The connection is opened with check_same_thread=False for multi-threaded use.
    Callers are responsible for closing the connection.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    db_key = str(db_path)
    with _DB_INIT_LOCK:
        if db_key not in _DB_INITIALIZED:
            _apply_schema(conn)
            _DB_INITIALIZED.add(db_key)

    return conn


def _apply_schema(conn: sqlite3.Connection) -> None:
    """Apply schema.sql to the open connection."""
    schema_path = _schema_sql_path()
    try:
        schema_sql = schema_path.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        conn.commit()
    except OSError as exc:
        raise RuntimeError(
            f"indexer: failed to read schema from {schema_path}: {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# Public API: index_event
# ---------------------------------------------------------------------------

def index_event(
    write_result: WriteResult,
    envelope: dict[str, Any],
    index_db_path: Path | str | None = None,
) -> IndexStatus:
    """
    Insert one event record into the index after a successful raw append.

    This function is informational: it catches all exceptions and returns
    an IndexStatus. It never raises. Raw write success is unaffected.

    Args:
        write_result:   WriteResult returned by writer.append().
        envelope:       The event envelope dict (provides timestamp from payload.when).
        index_db_path:  Override for the index DB path. Defaults to
                        $INNERLIGHT_ROOT/index/raw_event_index.db.

    Returns:
        "indexed"  — record inserted successfully.
        "failed"   — insert failed; details are suppressed (raw write unaffected).
    """
    db_path = Path(index_db_path) if index_db_path is not None else _default_index_db_path()

    try:
        timestamp = None
        try:
            timestamp = envelope.get("payload", {}).get("when")
        except (AttributeError, TypeError):
            pass

        conn = _get_connection(db_path)
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO raw_event_index
                    (event_id, session_id, user_id, timestamp, sequence, file_path, byte_offset)
                VALUES
                    (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    write_result.event_id,
                    write_result.session_id,
                    write_result.user_id,
                    timestamp,
                    write_result.sequence,
                    write_result.file_path,
                    write_result.byte_offset,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return "indexed"

    except Exception:  # noqa: BLE001 — intentionally broad; index failure must not propagate
        return "failed"


# ---------------------------------------------------------------------------
# Public API: rebuild_index
# ---------------------------------------------------------------------------

def rebuild_index(
    raw_root: Path | str | None = None,
    index_db_path: Path | str | None = None,
) -> dict[str, int]:
    """
    Rebuild the raw event index from scratch by scanning all JSONL partition files.

    The existing index DB is deleted and recreated. This operation is safe to run
    at any time — it reads only raw JSONL files and never modifies them.

    Args:
        raw_root:       Root of the raw partition tree
                        (e.g. /path/to/raw). Defaults to $INNERLIGHT_ROOT/raw or
                        <project_root>/raw.
        index_db_path:  Override for the index DB path.

    Returns:
        Dict with:
            "files_scanned"   — number of JSONL files processed.
            "events_indexed"  — number of event records inserted.
            "parse_errors"    — number of lines that could not be parsed.

    Raises:
        RuntimeError: If the raw_root directory does not exist.
    """
    from knowledge.memory.pathing import _default_raw_root  # local import avoids circular

    resolved_raw = Path(raw_root) if raw_root is not None else _default_raw_root()
    db_path = Path(index_db_path) if index_db_path is not None else _default_index_db_path()

    if not resolved_raw.exists():
        raise RuntimeError(
            f"indexer.rebuild_index: raw_root does not exist: {resolved_raw}"
        )

    # Delete existing DB so we start clean.
    if db_path.exists():
        db_path.unlink()
    # Clear init cache so schema is reapplied.
    with _DB_INIT_LOCK:
        _DB_INITIALIZED.discard(str(db_path))

    conn = _get_connection(db_path)
    files_scanned = 0
    events_indexed = 0
    parse_errors = 0

    try:
        # Walk the raw partition tree: raw/users/{user_id}/{YYYY-MM}/*.jsonl
        for jsonl_path in sorted(resolved_raw.rglob("*.jsonl")):
            files_scanned += 1
            byte_offset = 0

            try:
                with jsonl_path.open("rb") as fh:
                    for raw_line in fh:
                        line_start = byte_offset
                        byte_offset += len(raw_line)

                        stripped = raw_line.strip()
                        if not stripped:
                            continue

                        try:
                            record = json.loads(stripped)
                        except (json.JSONDecodeError, ValueError):
                            parse_errors += 1
                            continue

                        event_id = record.get("event_id")
                        session_id = record.get("session_id")
                        user_id = record.get("user_id")
                        sequence = record.get("sequence")
                        payload = record.get("payload") or {}
                        timestamp = payload.get("when") if isinstance(payload, dict) else None

                        # Skip records missing required fields.
                        if not all([event_id, session_id, user_id, isinstance(sequence, int)]):
                            parse_errors += 1
                            continue

                        conn.execute(
                            """
                            INSERT OR IGNORE INTO raw_event_index
                                (event_id, session_id, user_id, timestamp,
                                 sequence, file_path, byte_offset)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                event_id,
                                session_id,
                                user_id,
                                timestamp,
                                sequence,
                                str(jsonl_path),
                                line_start,
                            ),
                        )
                        events_indexed += 1

            except OSError:
                # Unreadable file — count as parse error, continue scanning.
                parse_errors += 1
                continue

        conn.commit()
    finally:
        conn.close()

    return {
        "files_scanned": files_scanned,
        "events_indexed": events_indexed,
        "parse_errors": parse_errors,
    }


# ---------------------------------------------------------------------------
# Public API: locate_event
# ---------------------------------------------------------------------------

def locate_event(
    event_id: str,
    index_db_path: Path | str | None = None,
) -> tuple[str, int] | None:
    """
    Look up the file path and byte offset for a single event by event_id.

    The index is used only as a locator — not as authority. The caller must
    read from the returned (file_path, byte_offset) to get the actual record.

    Args:
        event_id:       UUID4 string to look up.
        index_db_path:  Override for the index DB path.

    Returns:
        (file_path, byte_offset) tuple if found, or None if not indexed.
    """
    db_path = Path(index_db_path) if index_db_path is not None else _default_index_db_path()

    if not db_path.exists():
        return None

    conn = _get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT file_path, byte_offset FROM raw_event_index WHERE event_id = ?",
            (event_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None
    return (row["file_path"], row["byte_offset"])
