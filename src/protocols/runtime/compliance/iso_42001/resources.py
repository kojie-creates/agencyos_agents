"""ISO 42001 Clause 7.1 -- Resources.

WQ-UNI-3528: Determination and provision of resources for the AIMS,
including personnel, infrastructure, tooling, financial, and external
resources per ISO 42001 7.1.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class ResourceType(str, enum.Enum):
    personnel = "personnel"
    infrastructure = "infrastructure"
    tooling = "tooling"
    financial = "financial"
    external = "external"


class ResourceStatus(str, enum.Enum):
    allocated = "allocated"
    requested = "requested"
    insufficient = "insufficient"
    adequate = "adequate"


@dataclass(frozen=True)
class AIMSResource:
    resource_id: str
    resource_type: ResourceType
    description: str
    quantity: str
    provider: str
    allocated_to: str
    allocation_date: str
    review_date: str
    status: ResourceStatus

    def to_dict(self) -> dict:
        return {
            "resource_id": self.resource_id,
            "resource_type": self.resource_type.value,
            "description": self.description,
            "quantity": self.quantity,
            "provider": self.provider,
            "allocated_to": self.allocated_to,
            "allocation_date": self.allocation_date,
            "review_date": self.review_date,
            "status": self.status.value,
        }


@dataclass(frozen=True)
class ResourceAllocation:
    allocation_id: str
    resource_id: str
    wq_id: Optional[str]
    purpose: str
    priority: int
    allocated_by: str
    allocated_at: str
    expires_at: Optional[str]

    def __post_init__(self) -> None:
        if not 1 <= self.priority <= 5:
            raise ValueError(f"priority must be 1-5, got {self.priority}")


class ResourcesStore:
    """In-memory, thread-safe store for AIMS resources."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._resources: dict[str, AIMSResource] = {}
        self._allocations: dict[str, ResourceAllocation] = {}

    def add_resource(self, resource: AIMSResource) -> None:
        with self._lock:
            self._resources[resource.resource_id] = resource

    def get_resource(self, resource_id: str) -> Optional[AIMSResource]:
        with self._lock:
            return self._resources.get(resource_id)

    def list_all_resources(self) -> List[AIMSResource]:
        with self._lock:
            return list(self._resources.values())

    def list_by_type(self, resource_type: ResourceType) -> List[AIMSResource]:
        with self._lock:
            return [r for r in self._resources.values() if r.resource_type == resource_type]

    def add_allocation(self, allocation: ResourceAllocation) -> None:
        with self._lock:
            self._allocations[allocation.allocation_id] = allocation

    def list_all_allocations(self) -> List[ResourceAllocation]:
        with self._lock:
            return list(self._allocations.values())


class ResourcesEngine:
    """Orchestrates AIMS resources per ISO 42001 Clause 7.1."""

    def __init__(self, store: Optional[ResourcesStore] = None) -> None:
        self._store = store or ResourcesStore()

    def register_resource(
        self,
        resource_type: ResourceType,
        description: str,
        quantity: str,
        provider: str,
        allocated_to: str,
        status: ResourceStatus = ResourceStatus.adequate,
        review_date: Optional[str] = None,
        resource_id: Optional[str] = None,
    ) -> AIMSResource:
        resource_id = resource_id or f"RES-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        if review_date is None:
            from datetime import timedelta
            review_date = (datetime.now(timezone.utc) + timedelta(days=90)).date().isoformat()
        resource = AIMSResource(
            resource_id=resource_id,
            resource_type=resource_type,
            description=description,
            quantity=quantity,
            provider=provider,
            allocated_to=allocated_to,
            allocation_date=now,
            review_date=review_date,
            status=status,
        )
        self._store.add_resource(resource)
        return resource

    def allocate_resource(
        self,
        resource_id: str,
        purpose: str,
        priority: int,
        allocated_by: str,
        wq_id: Optional[str] = None,
        allocation_id: Optional[str] = None,
    ) -> ResourceAllocation:
        if self._store.get_resource(resource_id) is None:
            raise ValueError(f"Resource not found: {resource_id}")
        allocation_id = allocation_id or f"ALLOC-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        allocation = ResourceAllocation(
            allocation_id=allocation_id,
            resource_id=resource_id,
            wq_id=wq_id,
            purpose=purpose,
            priority=priority,
            allocated_by=allocated_by,
            allocated_at=now,
            expires_at=None,
        )
        self._store.add_allocation(allocation)
        return allocation

    def check_adequacy(self, resource_type: ResourceType) -> dict:
        resources = self._store.list_by_type(resource_type)
        adequate = sum(1 for r in resources if r.status == ResourceStatus.adequate)
        insufficient = sum(1 for r in resources if r.status == ResourceStatus.insufficient)
        return {
            "resource_type": resource_type.value,
            "total": len(resources),
            "adequate": adequate,
            "insufficient": insufficient,
            "is_adequate": insufficient == 0,
        }

    def list_under_resourced(self) -> List[AIMSResource]:
        return [r for r in self._store.list_all_resources() if r.status == ResourceStatus.insufficient]

    def list_by_type(self, resource_type: ResourceType) -> List[AIMSResource]:
        return self._store.list_by_type(resource_type)

    def list_all(self) -> List[AIMSResource]:
        return self._store.list_all_resources()

    def get_resource(self, resource_id: str) -> Optional[AIMSResource]:
        return self._store.get_resource(resource_id)
