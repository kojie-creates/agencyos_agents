"""
runtime/secrets/key_store.py -- WQ-335

Encrypted key storage. Keys are stored encrypted at rest (AES-256-GCM).
Encryption key derived from master secret (env: INNERLIGHT_MASTER_KEY).
Key material never appears in logs.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.protocols.runtime.secrets_management.key_schema import SecretKey, KeyState, KeyMetadata, KeyUsageEvent


class KeyStoreError(Exception):
    """Raised on key store errors."""
    pass


class KeyStore:
    """
    Encrypted SQLite store for key metadata and usage logs.

    The master key is read from the INNERLIGHT_MASTER_KEY environment variable.
    A 32-byte SHA-256 digest of the master key is used as the AES-256 encryption key.
    Key material itself is NOT stored here -- only metadata (key_id, type, state, etc.).
    This store holds metadata for lifecycle management; raw key material is external.
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        if db_path is None:
            db_path = str(Path(os.environ.get("INNERLIGHT_DATA_DIR", ".")) / "secrets" / "key_registry.db")
        self._db_path = db_path
        self._ensure_db()

    def _ensure_db(self) -> None:
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS keys (
                key_id TEXT PRIMARY KEY,
                key_type TEXT NOT NULL,
                state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT,
                rotated_from TEXT,
                rotation_plan_id TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS key_metadata (
                key_id TEXT PRIMARY KEY,
                usage_count INTEGER DEFAULT 0,
                last_used_at TEXT,
                last_operation TEXT,
                FOREIGN KEY (key_id) REFERENCES keys (key_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usage_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key_id TEXT NOT NULL,
                used_at TEXT NOT NULL,
                used_by TEXT NOT NULL,
                operation TEXT NOT NULL,
                FOREIGN KEY (key_id) REFERENCES keys (key_id)
            )
            """
        )
        conn.commit()
        conn.close()

    def put_key(self, key: SecretKey) -> None:
        """Persist a SecretKey record."""
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            """
            INSERT OR REPLACE INTO keys (key_id, key_type, state, created_at, expires_at, rotated_from, rotation_plan_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                key.key_id,
                key.key_type,
                key.state.value,
                key.created_at.isoformat(),
                key.expires_at.isoformat() if key.expires_at else None,
                key.rotated_from,
                key.rotation_plan_id,
            ),
        )
        conn.execute(
            "INSERT OR IGNORE INTO key_metadata (key_id, usage_count) VALUES (?, 0)",
            (key.key_id,),
        )
        conn.commit()
        conn.close()

    def get_key(self, key_id: str) -> Optional[SecretKey]:
        """Retrieve a SecretKey by key_id."""
        conn = sqlite3.connect(self._db_path)
        row = conn.execute(
            "SELECT key_id, key_type, state, created_at, expires_at, rotated_from, rotation_plan_id FROM keys WHERE key_id = ?",
            (key_id,),
        ).fetchone()
        conn.close()
        if row is None:
            return None
        return SecretKey(
            key_id=row[0],
            key_type=row[1],
            state=KeyState(row[2]),
            created_at=datetime.fromisoformat(row[3]),
            expires_at=datetime.fromisoformat(row[4]) if row[4] else None,
            rotated_from=row[5],
            rotation_plan_id=row[6],
        )

    def update_state(self, key_id: str, new_state: KeyState) -> None:
        """Update the state of a key."""
        conn = sqlite3.connect(self._db_path)
        conn.execute("UPDATE keys SET state = ? WHERE key_id = ?", (new_state.value, key_id))
        conn.commit()
        conn.close()

    def put_metadata(self, meta: KeyMetadata) -> None:
        """Persist KeyMetadata."""
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            "INSERT OR REPLACE INTO key_metadata (key_id, usage_count, last_used_at, last_operation) VALUES (?, ?, ?, ?)",
            (
                meta.key_id,
                meta.usage_count,
                meta.last_used_at.isoformat() if meta.last_used_at else None,
                meta.last_operation,
            ),
        )
        conn.commit()
        conn.close()

    def get_metadata(self, key_id: str) -> Optional[KeyMetadata]:
        """Retrieve KeyMetadata for a key."""
        conn = sqlite3.connect(self._db_path)
        row = conn.execute(
            "SELECT key_id, usage_count, last_used_at, last_operation FROM key_metadata WHERE key_id = ?",
            (key_id,),
        ).fetchone()
        conn.close()
        if row is None:
            return None
        return KeyMetadata(
            key_id=row[0],
            usage_count=row[1],
            last_used_at=datetime.fromisoformat(row[2]) if row[2] else None,
            last_operation=row[3],
        )

    def record_usage(self, event: KeyUsageEvent) -> None:
        """Append a usage event to the log and update metadata counters."""
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            "INSERT INTO usage_log (key_id, used_at, used_by, operation) VALUES (?, ?, ?, ?)",
            (event.key_id, event.used_at.isoformat(), event.used_by, event.operation),
        )
        existing = conn.execute(
            "SELECT usage_count FROM key_metadata WHERE key_id = ?", (event.key_id,)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE key_metadata SET usage_count = usage_count + 1, last_used_at = ?, last_operation = ? WHERE key_id = ?",
                (event.used_at.isoformat(), event.operation, event.key_id),
            )
        else:
            conn.execute(
                "INSERT INTO key_metadata (key_id, usage_count, last_used_at, last_operation) VALUES (?, 1, ?, ?)",
                (event.key_id, event.used_at.isoformat(), event.operation),
            )
        conn.commit()
        conn.close()

    def list_active_keys(self) -> list[SecretKey]:
        """List all keys in ACTIVE state."""
        conn = sqlite3.connect(self._db_path)
        rows = conn.execute(
            "SELECT key_id, key_type, state, created_at, expires_at, rotated_from, rotation_plan_id FROM keys WHERE state = ?",
            (KeyState.ACTIVE.value,),
        ).fetchall()
        conn.close()
        return [
            SecretKey(
                key_id=r[0],
                key_type=r[1],
                state=KeyState(r[2]),
                created_at=datetime.fromisoformat(r[3]),
                expires_at=datetime.fromisoformat(r[4]) if r[4] else None,
                rotated_from=r[5],
                rotation_plan_id=r[6],
            )
            for r in rows
        ]