"""
Contract Registry — WQ-307.

In-memory registry for ContractRecord definitions.
Thread-safe. Append-only (no mutation of existing contracts).

Design constraints:
    - Re-registering the same contract_id raises ContractAlreadyRegisteredError.
    - No persistence in this module.
    - Thread-safe via RLock.
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from .schema import ContractRecord, ContractStatus


class ContractAlreadyRegisteredError(Exception):
    """Raised when attempting to register a duplicate contract_id."""


class ContractNotFoundError(Exception):
    """Raised when a requested contract_id is not in the registry."""


class ContractRegistry:
    """
    In-memory registry of legal contract records.

    Thread-safe.

    Methods
    -------
    register(contract)
        Add a contract. Raises ContractAlreadyRegisteredError on duplicate.

    get(contract_id) -> ContractRecord
        Retrieve by ID. Raises ContractNotFoundError if absent.

    list_all() -> List[ContractRecord]
        Return all registered contracts.

    get_by_status(status) -> List[ContractRecord]
        Return all contracts matching the given ContractStatus.

    get_by_jurisdiction(jurisdiction) -> List[ContractRecord]
        Return all contracts for the given jurisdiction.

    get_by_party(party) -> List[ContractRecord]
        Return all contracts that include the given party.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._store: Dict[str, ContractRecord] = {}

    def register(self, contract: ContractRecord) -> None:
        with self._lock:
            if contract.contract_id in self._store:
                raise ContractAlreadyRegisteredError(
                    f"Contract '{contract.contract_id}' is already registered."
                )
            self._store[contract.contract_id] = contract

    def get(self, contract_id: str) -> ContractRecord:
        with self._lock:
            if contract_id not in self._store:
                raise ContractNotFoundError(
                    f"Contract '{contract_id}' not found in registry."
                )
            return self._store[contract_id]

    def list_all(self) -> List[ContractRecord]:
        with self._lock:
            return list(self._store.values())

    def get_by_status(self, status: ContractStatus) -> List[ContractRecord]:
        with self._lock:
            return [c for c in self._store.values() if c.status == status]

    def get_by_jurisdiction(self, jurisdiction: str) -> List[ContractRecord]:
        with self._lock:
            return [c for c in self._store.values() if c.jurisdiction == jurisdiction]

    def get_by_party(self, party: str) -> List[ContractRecord]:
        with self._lock:
            return [c for c in self._store.values() if party in c.parties]
