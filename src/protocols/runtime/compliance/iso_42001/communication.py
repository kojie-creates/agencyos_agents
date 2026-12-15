"""ISO 42001 Clause 7.4 -- Communication.

WQ-UNI-3528: Internal and external communications relevant to the AIMS,
specifying what, when, with whom, and how per ISO 42001 7.4.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class CommunicationType(str, enum.Enum):
    internal_reporting = "internal_reporting"
    external_stakeholder = "external_stakeholder"
    incident = "incident"
    policy_update = "policy_update"
    audit_response = "audit_response"


class CommunicationTrigger(str, enum.Enum):
    scheduled = "scheduled"
    event_driven = "event_driven"
    ad_hoc = "ad_hoc"


class CommunicationStatus(str, enum.Enum):
    draft = "draft"
    sent = "sent"
    acknowledged = "acknowledged"
    escalated = "escalated"


@dataclass(frozen=True)
class AIMSCommunication:
    comm_id: str
    what: str
    comm_type: CommunicationType
    with_whom: str
    how: str
    when_trigger: CommunicationTrigger
    frequency: Optional[str]
    owner_role: str
    status: CommunicationStatus
    created_at: str
    delivered_at: Optional[str]

    def to_dict(self) -> dict:
        return {
            "comm_id": self.comm_id,
            "what": self.what,
            "comm_type": self.comm_type.value,
            "with_whom": self.with_whom,
            "how": self.how,
            "when_trigger": self.when_trigger.value,
            "frequency": self.frequency,
            "owner_role": self.owner_role,
            "status": self.status.value,
            "created_at": self.created_at,
            "delivered_at": self.delivered_at,
        }


class CommunicationStore:
    """In-memory, thread-safe store for AIMS communications."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._communications: dict[str, AIMSCommunication] = {}

    def add_communication(self, comm: AIMSCommunication) -> None:
        with self._lock:
            self._communications[comm.comm_id] = comm

    def get_communication(self, comm_id: str) -> Optional[AIMSCommunication]:
        with self._lock:
            return self._communications.get(comm_id)

    def list_all(self) -> List[AIMSCommunication]:
        with self._lock:
            return list(self._communications.values())

    def list_by_type(self, comm_type: CommunicationType) -> List[AIMSCommunication]:
        with self._lock:
            return [c for c in self._communications.values() if c.comm_type == comm_type]

    def list_by_audience(self, with_whom: str) -> List[AIMSCommunication]:
        with self._lock:
            return [c for c in self._communications.values() if c.with_whom == with_whom]


class CommunicationEngine:
    """Orchestrates AIMS communications per ISO 42001 Clause 7.4."""

    def __init__(self, store: Optional[CommunicationStore] = None) -> None:
        self._store = store or CommunicationStore()

    def define_communication(
        self,
        what: str,
        comm_type: CommunicationType,
        with_whom: str,
        how: str,
        when_trigger: CommunicationTrigger,
        owner_role: str,
        frequency: Optional[str] = None,
        comm_id: Optional[str] = None,
    ) -> AIMSCommunication:
        comm_id = comm_id or f"COMM-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        comm = AIMSCommunication(
            comm_id=comm_id,
            what=what,
            comm_type=comm_type,
            with_whom=with_whom,
            how=how,
            when_trigger=when_trigger,
            frequency=frequency,
            owner_role=owner_role,
            status=CommunicationStatus.draft,
            created_at=now,
            delivered_at=None,
        )
        self._store.add_communication(comm)
        return comm

    def record_delivery(self, comm_id: str) -> Optional[AIMSCommunication]:
        comm = self._store.get_communication(comm_id)
        if comm is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        updated = AIMSCommunication(
            comm_id=comm.comm_id,
            what=comm.what,
            comm_type=comm.comm_type,
            with_whom=comm.with_whom,
            how=comm.how,
            when_trigger=comm.when_trigger,
            frequency=comm.frequency,
            owner_role=comm.owner_role,
            status=CommunicationStatus.sent,
            created_at=comm.created_at,
            delivered_at=now,
        )
        self._store.add_communication(updated)
        return updated

    def acknowledge(self, comm_id: str) -> Optional[AIMSCommunication]:
        comm = self._store.get_communication(comm_id)
        if comm is None:
            return None
        updated = AIMSCommunication(
            comm_id=comm.comm_id,
            what=comm.what,
            comm_type=comm.comm_type,
            with_whom=comm.with_whom,
            how=comm.how,
            when_trigger=comm.when_trigger,
            frequency=comm.frequency,
            owner_role=comm.owner_role,
            status=CommunicationStatus.acknowledged,
            created_at=comm.created_at,
            delivered_at=comm.delivered_at,
        )
        self._store.add_communication(updated)
        return updated

    def list_pending(self) -> List[AIMSCommunication]:
        return [
            c for c in self._store.list_all()
            if c.status in (CommunicationStatus.draft, CommunicationStatus.sent)
        ]

    def list_by_type(self, comm_type: CommunicationType) -> List[AIMSCommunication]:
        return self._store.list_by_type(comm_type)

    def list_by_audience(self, with_whom: str) -> List[AIMSCommunication]:
        return self._store.list_by_audience(with_whom)

    def list_all(self) -> List[AIMSCommunication]:
        return self._store.list_all()

    def get_communication(self, comm_id: str) -> Optional[AIMSCommunication]:
        return self._store.get_communication(comm_id)
