"""
WQ-UNI-140 — EVF Session Persistence & Resume.

Implements session persistence and resume functionality for EVF (Enterprise Verification
Framework) onboarding sessions. Provides save/load/delete operations for intake sessions
with resumability detection based on session completeness.

Depends on: WQ-UNI-139 (Guided EVF Intake Session Engine — evf_intake.py)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All dataclasses are frozen for immutability guarantee.
  5. All timestamps are ISO8601 UTC.
  6. In-memory storage only — matching hipaa_npp pattern.
  7. Resumable flag determined by session completeness state.

Integration:
  - IntakeSession: Imported from evf_intake.py (WQ-UNI-139).
  - Session store: In-memory, thread-safe store matching ComplianceStore pattern.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.onboarding.evf_intake import IntakeSession


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SessionSnapshot:
    """
    Immutable snapshot of a persisted EVF intake session.

    Captures the session state at a point in time for persistence and resume.

    Fields:
        session_id:  Unique identifier for the session (uuid4).
        state:       Full session state as a dict (answers, complete, system_id).
        saved_at:    ISO8601 UTC timestamp of when this snapshot was saved.
        resumable:   Whether this session can be resumed (not complete).
    """
    session_id: str
    state: dict
    saved_at: str
    resumable: bool


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class SessionPersistenceStore:
    """
    In-memory, thread-safe store for SessionSnapshot records.

    Supports write and lookup by session_id.
    No persistence layer — in-memory only, matching the hipaa_npp pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snapshots: Dict[str, SessionSnapshot] = {}

    def save_snapshot(self, snapshot: SessionSnapshot) -> None:
        """Store or update a snapshot."""
        with self._lock:
            self._snapshots[snapshot.session_id] = snapshot

    def get_snapshot(self, session_id: str) -> Optional[SessionSnapshot]:
        """Return the snapshot for the given session_id, or None."""
        with self._lock:
            return self._snapshots.get(session_id)

    def delete_snapshot(self, session_id: str) -> bool:
        """Delete a snapshot. Return True if deleted, False if not found."""
        with self._lock:
            if session_id in self._snapshots:
                del self._snapshots[session_id]
                return True
            return False

    def list_all_snapshots(self) -> List[SessionSnapshot]:
        """Return all snapshots."""
        with self._lock:
            return list(self._snapshots.values())

    def list_resumable_snapshots(self) -> List[SessionSnapshot]:
        """Return all snapshots that are resumable (not complete)."""
        with self._lock:
            return [s for s in self._snapshots.values() if s.resumable]


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class EVFSessionPersistenceEngine:
    """
    Orchestrates session persistence and resume for EVF intake sessions.

    Responsibilities:
      - save(): Persist a session snapshot.
      - load(): Retrieve a session snapshot.
      - list_resumable(): List all sessions that can be resumed.
      - delete(): Remove a session snapshot.

    All operations write to the provided SessionPersistenceStore.
    Sessions are persisted as immutable SessionSnapshot records.

    Admissibility rules:
      - All snapshots are frozen dataclasses.
      - saved_at is always ISO8601 UTC.
      - resumable is True if and only if the session is not complete.
    """

    def __init__(self, store: Optional[SessionPersistenceStore] = None) -> None:
        self._store = store or SessionPersistenceStore()

    def save(self, session: IntakeSession) -> SessionSnapshot:
        """
        Persist a session snapshot.

        Captures the current state of the session and stores it with a
        timestamp. The resumable flag is set based on session completeness.

        Args:
            session: The IntakeSession to persist.

        Returns:
            The persisted SessionSnapshot.
        """
        saved_at = datetime.now(timezone.utc).isoformat()
        state = {
            "system_id": session.system_id,
            "answers": dict(session.answers),
            "complete": session.complete,
            "started_at": session.started_at,
        }
        resumable = not session.complete

        snapshot = SessionSnapshot(
            session_id=session.session_id,
            state=state,
            saved_at=saved_at,
            resumable=resumable,
        )
        self._store.save_snapshot(snapshot)
        return snapshot

    def load(self, session_id: str) -> Optional[SessionSnapshot]:
        """
        Retrieve a session snapshot by ID.

        Args:
            session_id: The session ID to look up.

        Returns:
            The SessionSnapshot if found, None otherwise.
        """
        return self._store.get_snapshot(session_id)

    def list_resumable(self) -> List[SessionSnapshot]:
        """
        List all sessions that can be resumed.

        A session is resumable if and only if it is not marked complete.

        Returns:
            List of SessionSnapshot records where resumable=True.
        """
        return self._store.list_resumable_snapshots()

    def delete(self, session_id: str) -> bool:
        """
        Delete a session snapshot.

        Args:
            session_id: The session ID to delete.

        Returns:
            True if the snapshot was deleted, False if it did not exist.
        """
        return self._store.delete_snapshot(session_id)
