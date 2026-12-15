"""
WQ-UNI-335 — Article 12 Decision Transparency Store.

Append-only store for DecisionTransparencyRecord instances.
Thread-safe, in-memory storage with query by trace_id, decision_id, and system_id.

Integration:
  - Stores DecisionTransparencyRecord from art12_transparency_schema.
  - No persistence layer — in-memory only (audit trail persistence handled by event log).
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from .art12_transparency_schema import DecisionTransparencyRecord


class DecisionTransparencyStore:
    """
    Thread-safe in-memory store for DecisionTransparencyRecord instances.

    Supports lookup by record_id, trace_id, and decision_id.
    No persistence layer — in-memory only.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: Dict[str, DecisionTransparencyRecord] = {}
        self._by_trace_id: Dict[str, List[DecisionTransparencyRecord]] = {}
        self._by_decision_id: Dict[str, List[DecisionTransparencyRecord]] = {}

    def store(self, record: DecisionTransparencyRecord) -> None:
        """
        Store a DecisionTransparencyRecord.

        Args:
            record: The DecisionTransparencyRecord to store.
        """
        with self._lock:
            self._records[record.record_id] = record

            # Index by trace_id
            self._by_trace_id.setdefault(record.trace_id, []).append(record)

            # Index by decision_id
            self._by_decision_id.setdefault(record.decision_id, []).append(record)

    def get_by_record_id(self, record_id: str) -> Optional[DecisionTransparencyRecord]:
        """
        Retrieve a transparency record by its record_id.

        Args:
            record_id: The unique record identifier.

        Returns:
            DecisionTransparencyRecord if found, else None.
        """
        with self._lock:
            return self._records.get(record_id)

    def get_by_trace_id(self, trace_id: str) -> List[DecisionTransparencyRecord]:
        """
        Retrieve all transparency records for a given trace_id.

        Args:
            trace_id: The trace identifier.

        Returns:
            List of DecisionTransparencyRecord (may be empty).
        """
        with self._lock:
            return list(self._by_trace_id.get(trace_id, []))

    def get_by_decision_id(self, decision_id: str) -> List[DecisionTransparencyRecord]:
        """
        Retrieve all transparency records for a given decision_id.

        Args:
            decision_id: The governance decision identifier.

        Returns:
            List of DecisionTransparencyRecord (may be empty).
        """
        with self._lock:
            return list(self._by_decision_id.get(decision_id, []))

    def list_all(self) -> List[DecisionTransparencyRecord]:
        """
        List all stored transparency records.

        Returns:
            List of all DecisionTransparencyRecord instances.
        """
        with self._lock:
            return list(self._records.values())

    def count(self) -> int:
        """Return the total number of stored records."""
        with self._lock:
            return len(self._records)
