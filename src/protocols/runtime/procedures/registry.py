"""
Procedure Registry — WQ-308.

In-memory registry for ProcedureRecord definitions.
Thread-safe. Supports registration, lookup, and listing.

Design constraints:
    - Procedures are registered by procedure_id.
    - Re-registering the same procedure_id raises ProcedureAlreadyExistsError.
    - No persistence: registry is rebuilt from application startup code.
    - No I/O in this module.
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from .schema import ProcedureRecord, ProcedureType


class ProcedureAlreadyExistsError(Exception):
    """Raised when attempting to register a duplicate procedure_id."""


class ProcedureNotFoundError(Exception):
    """Raised when a requested procedure_id is not in the registry."""


class ProcedureRegistry:
    """
    In-memory registry for operational procedure definitions.

    Thread-safe via a reentrant lock.

    Methods
    -------
    register(procedure)
        Add a procedure to the registry. Raises ProcedureAlreadyExistsError
        if procedure_id already exists.

    get(procedure_id) -> ProcedureRecord
        Retrieve a procedure by ID. Raises ProcedureNotFoundError if absent.

    list_all() -> List[ProcedureRecord]
        Return all registered procedures (unordered snapshot).

    get_by_event(event_type) -> List[ProcedureRecord]
        Return all procedures whose trigger_events include event_type.

    get_by_type(procedure_type) -> List[ProcedureRecord]
        Return all procedures matching the given ProcedureType.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._store: Dict[str, ProcedureRecord] = {}

    def register(self, procedure: ProcedureRecord) -> None:
        with self._lock:
            if procedure.procedure_id in self._store:
                raise ProcedureAlreadyExistsError(
                    f"Procedure '{procedure.procedure_id}' is already registered."
                )
            self._store[procedure.procedure_id] = procedure

    def get(self, procedure_id: str) -> ProcedureRecord:
        with self._lock:
            if procedure_id not in self._store:
                raise ProcedureNotFoundError(
                    f"Procedure '{procedure_id}' not found in registry."
                )
            return self._store[procedure_id]

    def list_all(self) -> List[ProcedureRecord]:
        with self._lock:
            return list(self._store.values())

    def get_by_event(self, event_type: str) -> List[ProcedureRecord]:
        with self._lock:
            return [
                p for p in self._store.values()
                if event_type in p.trigger_events
            ]

    def get_by_type(self, procedure_type: ProcedureType) -> List[ProcedureRecord]:
        with self._lock:
            return [
                p for p in self._store.values()
                if p.procedure_type == procedure_type
            ]
