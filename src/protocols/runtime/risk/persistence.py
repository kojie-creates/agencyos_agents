"""RiskSnapshotStore — SQLite persistence for risk measurement snapshots.

REQ IDs: 013, 014, 015

Stores timestamped risk-score snapshots and registry snapshots in SQLite.
Thread-safe via ``threading.Lock``; uses WAL mode for multi-process safety.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

BUSY_TIMEOUT_MS = 3000

# Default database path relative to project root (two levels up from this file).
_DEFAULT_DB_DIR = Path(__file__).resolve().parents[1] / "runtime_state" / "risk"
_DEFAULT_DB_PATH = _DEFAULT_DB_DIR / "risk_snapshots.db"


class RiskSnapshotStore:
    """SQLite-backed store for risk measurement snapshots.

    Parameters
    ----------
    db_path : str or None
        Filesystem path to the SQLite database. If ``None``, defaults to
        ``<repo_root>/runtime_state/risk/risk_snapshots.db``.  Use ``":memory:"``
        for tests.
    """

    def __init__(self, db_path: str | None = None) -> None:
        resolved = _resolve_db_path(db_path)
        self._db_path = resolved
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(resolved), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_connection()
        self._create_tables()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save_snapshot(self, scores: list[dict[str, Any]]) -> str:
        """Persist a timestamped risk-score snapshot.

        Parameters
        ----------
        scores : list[dict]
            Score dictionaries.  Each dict should contain at minimum
            ``"domain"`` and ``"score"`` keys; the store accepts any
            JSON-serialisable dict.

        Returns
        -------
        str
            The UUID assigned to this snapshot.
        """
        snapshot_id = str(uuid.uuid4())
        computed_at = datetime.now(timezone.utc).isoformat()
        scores_json = json.dumps(scores, default=str)

        with self._lock:
            self._conn.execute(
                "INSERT INTO risk_snapshots (snapshot_id, computed_at, scores_json) "
                "VALUES (?, ?, ?)",
                (snapshot_id, computed_at, scores_json),
            )
            self._conn.commit()

        return snapshot_id

    def get_latest(self) -> list[dict[str, Any]] | None:
        """Return the most recent risk-score snapshot.

        Returns
        -------
        list[dict] or None
            The most recent snapshot's scores, or ``None`` if the table is
            empty.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT scores_json FROM risk_snapshots "
                "ORDER BY computed_at DESC LIMIT 1"
            ).fetchone()

        if row is None:
            return None
        return json.loads(row["scores_json"])

    def get_previous(self) -> list[dict[str, Any]] | None:
        """Return the second-most-recent risk-score snapshot.

        Returns
        -------
        list[dict] or None
            The previous snapshot's scores, or ``None`` if fewer than two
            snapshots exist.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT scores_json FROM risk_snapshots "
                "ORDER BY computed_at DESC LIMIT 1 OFFSET 1"
            ).fetchone()

        if row is None:
            return None
        return json.loads(row["scores_json"])

    def get_snapshots_in_window(
        self, minutes: int
    ) -> list[list[dict[str, Any]]]:
        """Return all snapshots whose ``computed_at`` falls within the last
        *minutes* minutes.

        Results are ordered newest-first.

        Parameters
        ----------
        minutes : int
            Width of the lookback window in minutes.

        Returns
        -------
        list[list[dict]]
            Each element is the score list of a single snapshot.  Empty list
            if no snapshots fall within the window.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()

        with self._lock:
            rows = self._conn.execute(
                "SELECT scores_json FROM risk_snapshots "
                "WHERE computed_at >= ? "
                "ORDER BY computed_at DESC",
                (cutoff,),
            ).fetchall()

        return [json.loads(r["scores_json"]) for r in rows]

    def save_registry_snapshot(self, registry: dict[str, Any]) -> None:
        """Persist a snapshot of the current control-registry state.

        Each call replaces the previous registry snapshot (only the latest
        is retained).

        Parameters
        ----------
        registry : dict
            The registry state to persist.  Must be JSON-serialisable.
        """
        snapped_at = datetime.now(timezone.utc).isoformat()
        registry_json = json.dumps(registry, default=str)

        with self._lock:
            self._conn.execute(
                "INSERT INTO registry_snapshots "
                "(snapshot_id, snapped_at, registry_json) "
                "VALUES ('singleton', ?, ?) "
                "ON CONFLICT(snapshot_id) DO UPDATE SET "
                "  snapped_at=excluded.snapped_at, "
                "  registry_json=excluded.registry_json",
                (snapped_at, registry_json),
            )
            self._conn.commit()

    def get_registry_snapshot(self) -> dict[str, Any] | None:
        """Retrieve the most recent registry snapshot.

        Returns
        -------
        dict or None
            The registry snapshot dict, or ``None`` if no snapshot has been
            saved.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT registry_json FROM registry_snapshots "
                "ORDER BY snapped_at DESC LIMIT 1"
            ).fetchone()

        if row is None:
            return None
        return json.loads(row["registry_json"])

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _init_connection(self) -> None:
        """Apply connection-level PRAGMAs for safety and performance."""
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")

    def _create_tables(self) -> None:
        """Ensure the required tables exist and set schema version."""
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS risk_snapshots ("
                "  snapshot_id TEXT PRIMARY KEY,"
                "  computed_at TEXT NOT NULL,"
                "  scores_json TEXT NOT NULL"
                ")"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS registry_snapshots ("
                "  snapshot_id TEXT PRIMARY KEY,"
                "  snapped_at TEXT NOT NULL,"
                "  registry_json TEXT NOT NULL"
                ")"
            )
            self._conn.execute("PRAGMA user_version = 1")
            self._conn.commit()


def _resolve_db_path(db_path: str | None) -> str:
    """Resolve the database path, creating parent directories if needed."""
    if db_path is not None:
        return db_path

    result = _DEFAULT_DB_PATH
    result.parent.mkdir(parents=True, exist_ok=True)
    return str(result)
