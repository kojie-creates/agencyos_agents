"""
Regulatory Engagement Store — WQ-384.

Append-only, thread-safe in-memory stores for RegulatorEngagement,
EngagementArtifactLink, and EngagementStatusEvent records.

Design constraints:
    - Append-only: no mutation of existing records.
    - Thread-safe via per-store locks.
    - No I/O in this module.
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from .schema import (
    EngagementArtifactLink,
    EngagementStatus,
    EngagementStatusEvent,
    EngagementType,
    RegulatorEngagement,
)


class EngagementStore:
    """
    Append-only, in-memory store for RegulatorEngagement records.

    Methods
    -------
    add(engagement)
        Append a new engagement record.

    get(engagement_id) -> Optional[RegulatorEngagement]
        Return the record by ID, or None if not found.

    list_all() -> List[RegulatorEngagement]
        Return all records.

    list_by_type(engagement_type) -> List[RegulatorEngagement]
        Return all records of the given EngagementType.

    list_by_status(status) -> List[RegulatorEngagement]
        Return all records in the given EngagementStatus.

    list_by_regulator(regulator) -> List[RegulatorEngagement]
        Return all records from the given regulator.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[RegulatorEngagement] = []
        self._id_index: Dict[str, int] = {}

    def add(self, engagement: RegulatorEngagement) -> None:
        with self._lock:
            idx = len(self._records)
            self._records.append(engagement)
            self._id_index[engagement.engagement_id] = idx

    def get(self, engagement_id: str) -> Optional[RegulatorEngagement]:
        with self._lock:
            idx = self._id_index.get(engagement_id)
            if idx is None:
                return None
            return self._records[idx]

    def list_all(self) -> List[RegulatorEngagement]:
        with self._lock:
            return list(self._records)

    def list_by_type(self, engagement_type: EngagementType) -> List[RegulatorEngagement]:
        with self._lock:
            return [r for r in self._records if r.engagement_type == engagement_type]

    def list_by_status(self, status: EngagementStatus) -> List[RegulatorEngagement]:
        with self._lock:
            return [r for r in self._records if r.status == status]

    def list_by_regulator(self, regulator: str) -> List[RegulatorEngagement]:
        with self._lock:
            return [r for r in self._records if r.regulator == regulator]


class EngagementArtifactLinkStore:
    """
    Append-only, in-memory store for EngagementArtifactLink records.

    Methods
    -------
    add(link)
        Append a new artifact link.

    get(link_id) -> Optional[EngagementArtifactLink]
        Return the link by ID, or None if not found.

    list_all() -> List[EngagementArtifactLink]
        Return all links.

    list_by_engagement(engagement_id) -> List[EngagementArtifactLink]
        Return all links for a given engagement.

    list_by_artifact(artifact_id) -> List[EngagementArtifactLink]
        Return all links for a given artifact.

    list_by_decision(decision_id) -> List[EngagementArtifactLink]
        Return all links for a given decision_id.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[EngagementArtifactLink] = []
        self._id_index: Dict[str, int] = {}

    def add(self, link: EngagementArtifactLink) -> None:
        with self._lock:
            idx = len(self._records)
            self._records.append(link)
            self._id_index[link.link_id] = idx

    def get(self, link_id: str) -> Optional[EngagementArtifactLink]:
        with self._lock:
            idx = self._id_index.get(link_id)
            if idx is None:
                return None
            return self._records[idx]

    def list_all(self) -> List[EngagementArtifactLink]:
        with self._lock:
            return list(self._records)

    def list_by_engagement(self, engagement_id: str) -> List[EngagementArtifactLink]:
        with self._lock:
            return [r for r in self._records if r.engagement_id == engagement_id]

    def list_by_artifact(self, artifact_id: str) -> List[EngagementArtifactLink]:
        with self._lock:
            return [r for r in self._records if r.artifact_id == artifact_id]

    def list_by_decision(self, decision_id: str) -> List[EngagementArtifactLink]:
        with self._lock:
            return [
                r for r in self._records
                if r.decision_id == decision_id
            ]


class EngagementStatusEventStore:
    """
    Append-only, in-memory store for EngagementStatusEvent records.

    Methods
    -------
    add(event)
        Append a status transition event.

    list_by_engagement(engagement_id) -> List[EngagementStatusEvent]
        Return all status events for a given engagement, in insertion order.

    list_all() -> List[EngagementStatusEvent]
        Return all status events.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[EngagementStatusEvent] = []

    def add(self, event: EngagementStatusEvent) -> None:
        with self._lock:
            self._records.append(event)

    def list_by_engagement(self, engagement_id: str) -> List[EngagementStatusEvent]:
        with self._lock:
            return [r for r in self._records if r.engagement_id == engagement_id]

    def list_all(self) -> List[EngagementStatusEvent]:
        with self._lock:
            return list(self._records)
