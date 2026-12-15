"""
Replay Result Store — WQ-292.

In-memory store for ReplayResultRecord.
Thread-unsafe (matches server model). Replace with persistent backend by
implementing the same interface.

Design: index by (decision_id, replay_id) for O(1) lookup, preserve insertion order.
"""

from __future__ import annotations

from typing import Optional

from .replay_schema import ReplayResultRecord


class ReplayResultStore:
    """
    Abstract store interface for ReplayResultRecord.

    Interface contract:
        put(record: ReplayResultRecord) -> None
        get(decision_id: str, replay_id: str) -> Optional[ReplayResultRecord]
        get_by_decision(decision_id: str) -> list[ReplayResultRecord]
        list_all() -> list[ReplayResultRecord]
    """

    def put(self, record: ReplayResultRecord) -> None:
        raise NotImplementedError

    def get(self, decision_id: str, replay_id: str) -> Optional[ReplayResultRecord]:
        raise NotImplementedError

    def get_by_decision(self, decision_id: str) -> list[ReplayResultRecord]:
        raise NotImplementedError

    def list_all(self) -> list[ReplayResultRecord]:
        raise NotImplementedError


class InMemoryReplayResultStore(ReplayResultStore):
    """
    In-process store for ReplayResultRecord.

    Indexed by (decision_id, replay_id) for O(1) lookups.
    Also indexed by decision_id for get_by_decision queries.
    Insertion order preserved.

    Usage::

        store = InMemoryReplayResultStore()
        store.put(record)
        retrieved = store.get(record.decision_id, record.replay_id)
        all_for_decision = store.get_by_decision(decision_id)
    """

    def __init__(self) -> None:
        # (decision_id, replay_id) -> ReplayResultRecord
        self._by_key: dict[tuple[str, str], ReplayResultRecord] = {}
        # decision_id -> list of replay_ids in insertion order
        self._by_decision: dict[str, list[str]] = {}
        self._insertion_order: list[tuple[str, str]] = []

    def put(self, record: ReplayResultRecord) -> None:
        if not record.decision_id or not record.replay_id:
            raise ValueError("Both decision_id and replay_id must be non-empty")
        key = (record.decision_id, record.replay_id)
        if key not in self._by_key:
            self._insertion_order.append(key)
        self._by_key[key] = record
        if record.decision_id not in self._by_decision:
            self._by_decision[record.decision_id] = []
        if record.replay_id not in self._by_decision[record.decision_id]:
            self._by_decision[record.decision_id].append(record.replay_id)

    def get(self, decision_id: str, replay_id: str) -> Optional[ReplayResultRecord]:
        return self._by_key.get((decision_id, replay_id))

    def get_by_decision(self, decision_id: str) -> list[ReplayResultRecord]:
        replay_ids = self._by_decision.get(decision_id, [])
        return [
            self._by_key[(decision_id, rid)]
            for rid in replay_ids
            if (decision_id, rid) in self._by_key
        ]

    def list_all(self) -> list[ReplayResultRecord]:
        return [
            self._by_key[key]
            for key in self._insertion_order
            if key in self._by_key
        ]