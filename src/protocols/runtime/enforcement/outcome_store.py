"""
WQ-285 — Post-Execution Enforcement Verification Layer.

In-memory store for ExecutionOutcomeRecord instances.
Provides put, get_by_decision, and list_all — required by WQ-286 and WQ-289.
"""

from __future__ import annotations

import threading
from typing import Optional, Set

from .verification_schema import ExecutionOutcomeRecord


class OutcomeStore:
    """
    Thread-safe in-memory store for execution outcome records.

    Supports write, lookup by decision_id, and full listing.
    Intended for short-term accumulation; no persistence to disk.

    Usage::

        store = OutcomeStore()
        store.put(record)
        records = store.get_by_decision("gdec_1_1")
        all_records = store.list_all()

    For batch consumers (e.g. WQ-327 ComplianceMonitor), supports
    list_unprocessed() and mark_processed() to track which records
    have been consumed without double-processing.
    """

    def __init__(self) -> None:
        self._records: list[ExecutionOutcomeRecord] = []
        self._processed: Set[str] = set()  # outcome_ids already consumed
        self._lock = threading.Lock()

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def put(self, record: ExecutionOutcomeRecord) -> None:
        """
        Append an ExecutionOutcomeRecord to the store.

        Thread-safe.  Duplicates are allowed (multiple signals for same decision).
        """
        with self._lock:
            self._records.append(record)

    def get_by_decision(self, decision_id: str) -> list[ExecutionOutcomeRecord]:
        """
        Return all execution outcome records for a given decision_id.

        Returns a fresh list on every call.  Empty list when no records exist
        for the decision_id.

        Thread-safe.
        """
        with self._lock:
            return [r for r in self._records if r.decision_id == decision_id]

    def list_all(self) -> list[ExecutionOutcomeRecord]:
        """
        Return all execution outcome records in the store.

        Returns a fresh list on every call.  Empty list when store is empty.

        Thread-safe.
        """
        with self._lock:
            return list(self._records)

    def list_unprocessed(self) -> list[ExecutionOutcomeRecord]:
        """
        Return all records that have not yet been marked as processed.

        Thread-safe. Does not modify the processed set.
        """
        with self._lock:
            return [r for r in self._records if r.outcome_id not in self._processed]

    def mark_processed(self, outcome_id: str) -> None:
        """
        Mark an outcome_id as processed so it is excluded from future
        list_unprocessed() results.

        Thread-safe. Idempotent — marking the same outcome_id twice has no effect.
        """
        with self._lock:
            self._processed.add(outcome_id)