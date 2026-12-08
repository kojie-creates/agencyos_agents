"""
SnapshotReconstructor — WQ-267.

Read-only query interface over a snapshot store.  Exposes the three lookup
patterns an auditor needs: by snapshot ID, by decision ID, and a filtered list.

This component has no write path — it never modifies the store.  All mutations
go through ``SnapshotCapturer``.

Hard constraints:
  - Constructor injection only.
  - Do not import from capturer.py (no circular dependency).
"""

from __future__ import annotations

from typing import Optional

from .schema import SnapshotKind, SystemStateSnapshot


class SnapshotReconstructor:
    """
    Read-only query facade over an ``InMemorySnapshotStore`` (or compatible
    store).

    Constructor args:
        snapshot_store: An instance of ``InMemorySnapshotStore`` (or any object
                        implementing ``get()``, ``get_by_decision()``, and
                        ``list_all()``).  Must not be None.

    Usage::

        reconstructor = SnapshotReconstructor(snapshot_store=store)
        snapshot = reconstructor.get_snapshot("uuid4-here")
    """

    def __init__(self, snapshot_store: object) -> None:
        self._store = snapshot_store

    def get_snapshot(self, snapshot_id: str) -> Optional[SystemStateSnapshot]:
        """
        Retrieve a snapshot by its UUID4 snapshot_id.

        Args:
            snapshot_id: The UUID4 string assigned at capture time.

        Returns:
            The matching ``SystemStateSnapshot``, or None if not found.
        """
        return self._store.get(snapshot_id)

    def get_snapshot_for_decision(
        self, decision_id: str
    ) -> Optional[SystemStateSnapshot]:
        """
        Retrieve the snapshot associated with a specific governance decision.

        Delegates to ``snapshot_store.get_by_decision()``.

        Args:
            decision_id: The governance decision identifier.

        Returns:
            The matching ``SystemStateSnapshot``, or None if no snapshot was
            captured for this decision.
        """
        return self._store.get_by_decision(decision_id)

    def list_snapshots(
        self, kind: Optional[SnapshotKind] = None
    ) -> list[SystemStateSnapshot]:
        """
        Return all snapshots, optionally filtered by kind.

        Delegates to ``snapshot_store.list_all(kind=kind)``.

        Args:
            kind: When provided, only snapshots whose ``kind`` matches are
                  returned.  When None, all snapshots are returned.

        Returns:
            List of ``SystemStateSnapshot`` in insertion order.  Empty list
            when no records match.
        """
        return self._store.list_all(kind=kind)
