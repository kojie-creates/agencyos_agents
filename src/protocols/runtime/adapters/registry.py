"""
Adapter Registry - WQ-UNI-3258.

In-memory registry of AdapterContract records. Thread-safe via RLock.
"""

from __future__ import annotations

import threading
from typing import List

from src.protocols.runtime.adapters.capability import (
    AdapterCapability,
    CapabilityFlag,
)
from src.protocols.runtime.adapters.errors import AdapterAlreadyRegistered, AdapterNotRegistered
from src.protocols.runtime.adapters.schema import (
    AdapterContract,
    AdapterContractManifest,
    AdapterIndustry,
)


class AdapterRegistry:
    """
    In-memory registry of AdapterContract records.

    Thread-safe.

    Methods
    -------
    register(contract)
        Register a new adapter contract. Raises AdapterAlreadyRegistered
        if adapter_id already exists.

    get(adapter_id) -> AdapterContract
        Retrieve contract by adapter_id. Raises AdapterNotRegistered if absent.

    list_all() -> list[AdapterContract]
        Return all registered contracts.

    list_summaries() -> list[AdapterContractManifest]
        Return lightweight manifest for every registered contract.

    lookup_by_industry(industry) -> list[AdapterContract]
        Return contracts matching the given industry.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._contracts: dict[str, AdapterContract] = {}

    def register(self, contract: AdapterContract) -> None:
        with self._lock:
            if contract.adapter_id in self._contracts:
                raise AdapterAlreadyRegistered(
                    f"Adapter '{contract.adapter_id}' is already registered."
                )
            self._contracts[contract.adapter_id] = contract

    def get(self, adapter_id: str) -> AdapterContract:
        with self._lock:
            if adapter_id not in self._contracts:
                raise AdapterNotRegistered(
                    f"Adapter '{adapter_id}' not found in registry."
                )
            return self._contracts[adapter_id]

    def list_all(self) -> List[AdapterContract]:
        with self._lock:
            return list(self._contracts.values())

    def list_summaries(self) -> List[AdapterContractManifest]:
        with self._lock:
            return [
                AdapterContractManifest(
                    adapter_id=c.adapter_id,
                    name=c.name,
                    version=c.version,
                    industry=c.industry,
                    source_system_type=c.source_system_type,
                    runtime_enforcement_mode=c.runtime_enforcement_mode,
                )
                for c in self._contracts.values()
            ]

    def lookup_by_industry(self, industry: AdapterIndustry) -> List[AdapterContract]:
        with self._lock:
            return [
                c for c in self._contracts.values() if c.industry == industry
            ]

    def get_capability(self, adapter_id: str) -> AdapterCapability:
        """Return capability report for a registered adapter.

        Registered adapters report SUPPORTED by default. Adapters not in
        the registry raise AdapterNotRegistered -- they are NOT reported
        as NOT_IMPLEMENTED because absence from the registry is not the
        same as confirmed non-existence.

        Raises
        ------
        AdapterNotRegistered
            If adapter_id is not in the registry.
        """
        from datetime import datetime, timezone

        self.get(adapter_id)  # raises AdapterNotRegistered if absent
        return AdapterCapability(
            adapter_id=adapter_id,
            capability=CapabilityFlag.SUPPORTED,
            detail=None,
            checked_at=datetime.now(timezone.utc).isoformat(),
        )


_DEFAULT_REGISTRY: AdapterRegistry | None = None


def default_registry() -> AdapterRegistry:
    """Return the module-level singleton AdapterRegistry."""
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = AdapterRegistry()
    return _DEFAULT_REGISTRY
