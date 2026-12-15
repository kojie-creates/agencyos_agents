"""
WQ-UNI-147 — Action Attribution & Accountability Tracking.

Implements an action attribution and accountability tracking system.
Provides recording and retrieval of attribution records for actors and targets.

Reference Pattern: runtime/compliance/hipaa_npp.py

Admissibility rules enforced:
  1. All dataclasses frozen for immutability and determinism.
  2. All timestamps are ISO8601 UTC format.
  3. context defaults to empty dict if None provided.
  4. In-memory store matching hipaa_npp pattern.
  5. All records carry record_id (uuid4) for unique identification.
  6. Actor and target identifiers are opaque strings — no semantic interpretation.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AttributionRecord:
    """
    Immutable record of an action attribution event.

    Records that a specific actor performed a specific action on a target.
    Carries optional context dictionary for additional metadata.

    Fields:
        record_id:    Unique identifier for this attribution event (uuid4).
        actor_id:     Opaque identifier of the actor who performed the action.
        action:       The action that was performed (e.g. "create", "update", "delete").
        target_id:    Opaque identifier of the target the action was performed on.
        context:      Optional dictionary of additional metadata about the action.
        recorded_at:  ISO8601 UTC timestamp of the attribution event.
    """
    record_id: str
    actor_id: str
    action: str
    target_id: str
    context: Dict
    recorded_at: str

    def to_dict(self) -> dict:
        """Convert the record to a dictionary representation."""
        return {
            "record_id": self.record_id,
            "actor_id": self.actor_id,
            "action": self.action,
            "target_id": self.target_id,
            "context": self.context,
            "recorded_at": self.recorded_at,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class AttributionStore:
    """
    In-memory, thread-safe store for AttributionRecord entries.

    Supports write and lookup by actor_id and target_id.
    No persistence layer — in-memory only, matching the hipaa_npp pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[AttributionRecord] = []

    def add_record(self, record: AttributionRecord) -> None:
        """Store an attribution record."""
        with self._lock:
            self._records.append(record)

    def get_by_actor(self, actor_id: str) -> List[AttributionRecord]:
        """Return all attribution records for the given actor."""
        with self._lock:
            return [r for r in self._records if r.actor_id == actor_id]

    def get_by_target(self, target_id: str) -> List[AttributionRecord]:
        """Return all attribution records for the given target."""
        with self._lock:
            return [r for r in self._records if r.target_id == target_id]

    def list_all(self) -> List[AttributionRecord]:
        """Return all attribution records."""
        with self._lock:
            return list(self._records)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class AttributionTracker:
    """
    Orchestrates action attribution recording and retrieval for accountability
    tracking.

    Responsibilities:
      - record(): Record that an actor performed an action on a target.
      - get_actor_history(): Retrieve all actions performed by a specific actor.
      - get_target_history(): Retrieve all actions performed on a specific target.

    All operations write to and read from the provided AttributionStore.
    Actor and target IDs are opaque identifiers — no semantic interpretation
    is applied.

    Thread-safe: All operations are protected by a lock in the underlying store.
    """

    def __init__(self, store: Optional[AttributionStore] = None) -> None:
        """
        Initialize the AttributionTracker.

        Args:
            store: Optional AttributionStore instance. If None, a new store
                   is created internally.
        """
        self._store = store if store is not None else AttributionStore()

    def record(
        self,
        actor_id: str,
        action: str,
        target_id: str,
        context: Optional[Dict] = None,
    ) -> AttributionRecord:
        """
        Record that an actor performed an action on a target.

        Args:
            actor_id:  Opaque identifier of the actor (e.g. user ID, system ID).
            action:    The action performed (e.g. "create", "update", "delete").
            target_id: Opaque identifier of the target (e.g. resource ID).
            context:   Optional dictionary of additional metadata. Defaults to
                       empty dict if None.

        Returns:
            The persisted AttributionRecord with generated record_id and
            recorded_at timestamp.
        """
        record = AttributionRecord(
            record_id=str(uuid.uuid4()),
            actor_id=actor_id,
            action=action,
            target_id=target_id,
            context=context if context is not None else {},
            recorded_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_record(record)
        return record

    def get_actor_history(self, actor_id: str) -> List[AttributionRecord]:
        """
        Retrieve all actions performed by a specific actor.

        Args:
            actor_id: The actor identifier to retrieve history for.

        Returns:
            List of AttributionRecord entries for the given actor, ordered
            chronologically by recorded_at (earliest first).
        """
        records = self._store.get_by_actor(actor_id)
        return sorted(records, key=lambda r: r.recorded_at)

    def get_target_history(self, target_id: str) -> List[AttributionRecord]:
        """
        Retrieve all actions performed on a specific target.

        Args:
            target_id: The target identifier to retrieve history for.

        Returns:
            List of AttributionRecord entries for the given target, ordered
            chronologically by recorded_at (earliest first).
        """
        records = self._store.get_by_target(target_id)
        return sorted(records, key=lambda r: r.recorded_at)
