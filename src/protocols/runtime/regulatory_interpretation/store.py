"""
Interpretation Store & Dispute Store — WQ-309.

In-memory, append-only stores for RegulatoryInterpretation and
InterpretationDispute records.

Design constraints:
    - Append-only: no mutation of existing records.
    - Thread-safe via locks.
    - No I/O in this module.
    - Version chain traversal via previous_interpretation_id.
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from .schema import (
    DisputeStatus,
    InterpretationDispute,
    InterpretationStatus,
    RegulatoryInterpretation,
)


class InterpretationStore:
    """
    Append-only, in-memory store for RegulatoryInterpretation records.

    Methods
    -------
    add(interpretation)
        Append a new interpretation record.

    get(interpretation_id) -> Optional[RegulatoryInterpretation]
        Return the record by ID, or None if not found.

    list_all() -> List[RegulatoryInterpretation]
        Return all records.

    list_by_framework(framework) -> List[RegulatoryInterpretation]
    list_by_policy(policy_id) -> List[RegulatoryInterpretation]
    list_by_rule(rule_id) -> List[RegulatoryInterpretation]
    list_by_status(status) -> List[RegulatoryInterpretation]

    get_version_chain(interpretation_id) -> List[RegulatoryInterpretation]
        Return all records in the version chain for the given interpretation_id,
        from root to the given record (inclusive).
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[RegulatoryInterpretation] = []
        self._id_index: Dict[str, int] = {}

    def add(self, interpretation: RegulatoryInterpretation) -> None:
        with self._lock:
            idx = len(self._records)
            self._records.append(interpretation)
            self._id_index[interpretation.interpretation_id] = idx

    def get(self, interpretation_id: str) -> Optional[RegulatoryInterpretation]:
        with self._lock:
            idx = self._id_index.get(interpretation_id)
            if idx is None:
                return None
            return self._records[idx]

    def list_all(self) -> List[RegulatoryInterpretation]:
        with self._lock:
            return list(self._records)

    def list_by_framework(self, framework: str) -> List[RegulatoryInterpretation]:
        with self._lock:
            return [r for r in self._records if r.framework == framework]

    def list_by_policy(self, policy_id: str) -> List[RegulatoryInterpretation]:
        with self._lock:
            return [r for r in self._records if r.policy_id == policy_id]

    def list_by_rule(self, rule_id: str) -> List[RegulatoryInterpretation]:
        with self._lock:
            return [r for r in self._records if r.rule_id == rule_id]

    def list_by_status(self, status: InterpretationStatus) -> List[RegulatoryInterpretation]:
        with self._lock:
            return [r for r in self._records if r.status == status]

    def get_version_chain(
        self, interpretation_id: str
    ) -> List[RegulatoryInterpretation]:
        """
        Return the version chain for the given interpretation_id.

        Traverses previous_interpretation_id links backward to find all
        ancestors, then returns them in chronological order (oldest first,
        given interpretation last).

        If the record is not found, returns an empty list.
        """
        with self._lock:
            # Build a forward lookup: previous_id -> record
            chain: List[RegulatoryInterpretation] = []
            current_id: Optional[str] = interpretation_id
            visited = set()

            while current_id is not None and current_id not in visited:
                visited.add(current_id)
                idx = self._id_index.get(current_id)
                if idx is None:
                    break
                record = self._records[idx]
                chain.append(record)
                current_id = record.previous_interpretation_id

            chain.reverse()
            return chain


class DisputeStore:
    """
    Append-only, in-memory store for InterpretationDispute records.

    Methods
    -------
    add(dispute)
        Append a new dispute record.

    get(dispute_id) -> Optional[InterpretationDispute]
        Return the dispute by ID, or None if not found.

    list_all() -> List[InterpretationDispute]
        Return all disputes.

    list_by_interpretation(interpretation_id) -> List[InterpretationDispute]
        Return all disputes for a given interpretation.

    list_by_status(status) -> List[InterpretationDispute]
        Return all disputes in a given state.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[InterpretationDispute] = []
        self._id_index: Dict[str, int] = {}

    def add(self, dispute: InterpretationDispute) -> None:
        with self._lock:
            idx = len(self._records)
            self._records.append(dispute)
            self._id_index[dispute.dispute_id] = idx

    def get(self, dispute_id: str) -> Optional[InterpretationDispute]:
        with self._lock:
            idx = self._id_index.get(dispute_id)
            if idx is None:
                return None
            return self._records[idx]

    def list_all(self) -> List[InterpretationDispute]:
        with self._lock:
            return list(self._records)

    def list_by_interpretation(
        self, interpretation_id: str
    ) -> List[InterpretationDispute]:
        with self._lock:
            return [
                r for r in self._records
                if r.interpretation_id == interpretation_id
            ]

    def list_by_status(self, status: DisputeStatus) -> List[InterpretationDispute]:
        with self._lock:
            return [r for r in self._records if r.status == status]
