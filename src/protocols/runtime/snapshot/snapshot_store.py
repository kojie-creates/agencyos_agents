"""
In-memory snapshot store — WQ-267, WQ-331.

``InMemorySnapshotStore`` is the reference storage backend for
``SystemStateSnapshot`` records.  It is intentionally simple: all state lives
in process memory, survives only for the lifetime of the server process, and
requires no external dependencies.

Engineering may swap this for a persistent backend (e.g. JSONL, SQLite) by
implementing the same four-method interface and injecting the replacement into
``SnapshotCapturer`` and ``SnapshotReconstructor`` at startup.

Thread-safe: all operations are guarded by a single threading.RLock (WQ-331).
"""

from __future__ import annotations

import threading
from typing import Optional

from src.protocols.runtime.retention.schema import DataCategory
from src.protocols.runtime.retention.hold_registry import LegalHoldRegistry
from .schema import SnapshotKind, SystemStateSnapshot


class InMemorySnapshotStore:
    """
    In-process store for ``SystemStateSnapshot`` records.

    Indexed by both ``snapshot_id`` and ``decision_id`` for O(1) lookups on
    the two most common query paths.

    Thread-safe: all operations are guarded by a reentrant lock (WQ-331).

    Constructor args:
        hold_registry: Optional ``LegalHoldRegistry`` instance. When provided,
            ``put()`` will check whether the snapshot_id is under a legal hold
            (DataCategory.snapshot) and raise ``LegalHoldActiveError`` if so.

    Usage::

        store = InMemorySnapshotStore()
        store.put(snapshot)
        retrieved = store.get(snapshot.snapshot_id)
    """

    def __init__(
        self,
        hold_registry: Optional[LegalHoldRegistry] = None,
    ) -> None:
        self._by_id: dict[str, SystemStateSnapshot] = {}
        self._by_decision: dict[str, SystemStateSnapshot] = {}
        self._insertion_order: list[str] = []
        self._hold_registry: LegalHoldRegistry | None = hold_registry
        self._lock = threading.RLock()

    def put(self, snapshot: SystemStateSnapshot) -> None:
        """
        Store a snapshot, indexing by snapshot_id and (if set) decision_id.

        Thread-safe (WQ-331). All modifications are guarded by an RLock.

        Args:
            snapshot: The ``SystemStateSnapshot`` to store.  Must have a
                      non-empty ``snapshot_id``.  If ``decision_id`` is not
                      None, the store maps that decision_id -> snapshot for
                      later retrieval via ``get_by_decision()``.

        Raises:
            ValueError: if ``snapshot.snapshot_id`` is empty.
            LegalHoldActiveError: if the snapshot_id is under a legal hold
                (DataCategory.snapshot).

        Side-effects:
            Overwrites any prior snapshot with the same snapshot_id.
        """
        if not snapshot.snapshot_id:
            raise ValueError("snapshot.snapshot_id must not be empty")
        with self._lock:
            # WQ-303: guard against held snapshot_ids
            if self._hold_registry is not None and self._hold_registry.is_on_hold(
                DataCategory.snapshot, snapshot.snapshot_id
            ):
                from src.protocols.runtime.retention.schema import LegalHoldActiveError

                hold_id = self._hold_registry.find_hold_id(
                    DataCategory.snapshot, snapshot.snapshot_id
                ) or "unknown"
                raise LegalHoldActiveError(
                    hold_id=hold_id,
                    object_id=snapshot.snapshot_id,
                )
            if snapshot.snapshot_id not in self._by_id:
                self._insertion_order.append(snapshot.snapshot_id)
            self._by_id[snapshot.snapshot_id] = snapshot
            if snapshot.decision_id is not None:
                self._by_decision[snapshot.decision_id] = snapshot

    def get(self, snapshot_id: str) -> Optional[SystemStateSnapshot]:
        """
        Retrieve a snapshot by its UUID4 snapshot_id.

        Thread-safe (WQ-331).

        Args:
            snapshot_id: The UUID4 string assigned at capture time.

        Returns:
            The matching ``SystemStateSnapshot``, or None if not found.
        """
        with self._lock:
            return self._by_id.get(snapshot_id)

    def get_by_decision(self, decision_id: str) -> Optional[SystemStateSnapshot]:
        """
        Retrieve the snapshot anchored to a specific decision_id.

        Only snapshots captured with ``kind == SnapshotKind.decision_point``
        and a non-None ``decision_id`` are indexed here.

        Thread-safe (WQ-331).

        Args:
            decision_id: The governance decision identifier to look up.

        Returns:
            The matching ``SystemStateSnapshot``, or None if no snapshot was
            captured for this decision.
        """
        with self._lock:
            return self._by_decision.get(decision_id)

    def list_all(
        self, kind: Optional[SnapshotKind] = None
    ) -> list[SystemStateSnapshot]:
        """
        Return all stored snapshots, optionally filtered by kind.

        Thread-safe (WQ-331). Returns a new list each call.

        Args:
            kind: When provided, only snapshots whose ``kind`` matches are
                  returned.  When None, all snapshots are returned.

        Returns:
            List of ``SystemStateSnapshot`` in insertion order.  Empty list
            when the store is empty or no records match the filter.
        """
        with self._lock:
            snapshots = [self._by_id[sid] for sid in self._insertion_order if sid in self._by_id]
            if kind is not None:
                snapshots = [s for s in snapshots if s.kind == kind]
            return list(snapshots)