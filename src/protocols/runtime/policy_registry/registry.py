"""
Policy Object Registry — WQ-306.

Stores and retrieves organizational PolicyObject records.
Tracks policy versions via PolicyVersionEntry records (append-only version log).

Design constraints:
    - All PolicyObjects are immutable after registration (frozen dataclasses).
    - Version history is append-only; existing entries are never mutated.
    - Duplicate policy_id registration raises PolicyAlreadyRegisteredError.
    - No I/O in this module.
    - Thread-safe via RLock.
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from src.protocols.runtime.governance.policy_schema import (
    PolicyLifecycleState,
    PolicyObject,
    PolicyVersionEntry,
)


class PolicyAlreadyRegisteredError(Exception):
    """Raised when attempting to register a policy_id that already exists."""


class PolicyNotFoundError(Exception):
    """Raised when a requested policy_id is not in the registry."""


class PolicyObjectRegistry:
    """
    In-memory registry of organizational PolicyObject records.

    Thread-safe.

    Methods
    -------
    register(policy)
        Register a new policy. Raises PolicyAlreadyRegisteredError on duplicate.

    get(policy_id) -> PolicyObject
        Retrieve policy by ID. Raises PolicyNotFoundError if absent.

    list_all() -> List[PolicyObject]
        Return all registered policies.

    get_by_jurisdiction(jurisdiction) -> List[PolicyObject]
        Return all policies matching the given jurisdiction string.

    add_version(version_entry)
        Append a PolicyVersionEntry to the version history for a policy.

    get_versions(policy_id) -> List[PolicyVersionEntry]
        Return all version entries for a policy, in insertion order.

    get_active_policies() -> List[PolicyObject]
        Return policies whose latest version entry has state ACTIVE.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._policies: Dict[str, PolicyObject] = {}
        self._versions: Dict[str, List[PolicyVersionEntry]] = {}

    def register(self, policy: PolicyObject) -> None:
        with self._lock:
            if policy.policy_id in self._policies:
                raise PolicyAlreadyRegisteredError(
                    f"Policy '{policy.policy_id}' is already registered."
                )
            self._policies[policy.policy_id] = policy
            self._versions[policy.policy_id] = []

    def get(self, policy_id: str) -> PolicyObject:
        with self._lock:
            if policy_id not in self._policies:
                raise PolicyNotFoundError(
                    f"Policy '{policy_id}' not found in registry."
                )
            return self._policies[policy_id]

    def list_all(self) -> List[PolicyObject]:
        with self._lock:
            return list(self._policies.values())

    def get_by_jurisdiction(self, jurisdiction: str) -> List[PolicyObject]:
        with self._lock:
            return [
                p for p in self._policies.values()
                if p.jurisdiction == jurisdiction
            ]

    def add_version(self, version_entry: PolicyVersionEntry) -> None:
        with self._lock:
            if version_entry.policy_id not in self._policies:
                raise PolicyNotFoundError(
                    f"Cannot add version: policy '{version_entry.policy_id}' not registered."
                )
            self._versions[version_entry.policy_id].append(version_entry)

    def get_versions(self, policy_id: str) -> List[PolicyVersionEntry]:
        with self._lock:
            if policy_id not in self._policies:
                raise PolicyNotFoundError(
                    f"Policy '{policy_id}' not found in registry."
                )
            return list(self._versions[policy_id])

    def get_active_policies(self) -> List[PolicyObject]:
        """Return policies whose most recent version entry has state ACTIVE."""
        with self._lock:
            result = []
            for policy_id, policy in self._policies.items():
                versions = self._versions.get(policy_id, [])
                if versions and versions[-1].lifecycle_state == PolicyLifecycleState.ACTIVE:
                    result.append(policy)
            return result
