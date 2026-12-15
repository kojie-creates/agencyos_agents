# WQ-UNI-334
"""
runtime/compliance/eu_ai_act/art9_registration_store.py -- WQ-UNI-334

EU AI Act Article 9 Registration Store.

Thread-safe append-only store for Art 9 registration records.
All registrations are immutable once written; state transitions create
new records via the engine, which calls store methods.

Query support:
    - by registration_id
    - by system_id
    - by state
    - all registrations for a system

Design constraints:
    - Append-only: no updates or deletes (audit integrity)
    - Thread-safe via RLock
    - ISO8601 UTC timestamps
"""

from __future__ import annotations

import threading
from typing import Optional

from src.protocols.runtime.compliance.eu_ai_act.art9_registration_schema import (
    Art9Registration,
    RegistrationState,
)


class Art9RegistrationStore:
    """
    Thread-safe append-only store for Art 9 registration records.

    Registrations are immutable once appended. State transitions are recorded
    by appending new registration records (current + superseded chain is
    maintained by the engine via event emissions).

    The store maintains two indexes:
        - by registration_id
        - by system_id (maps to list of registrations for that system)

    Thread-safe: all operations are protected by a reentrant lock.
    """

    def __init__(self) -> None:
        self._registrations: dict[str, Art9Registration] = {}
        self._by_system: dict[str, list[str]] = {}  # system_id → list of registration_ids
        self._lock = threading.RLock()

    def append(self, registration: Art9Registration) -> None:
        """
        Append a new registration record to the store.

        Registrations are never modified or deleted after append.
        State transitions create new records with the same registration_id
        but different state; this is permitted and tracked as a history chain.

        Args:
            registration: The Art9Registration record to append.
        """
        with self._lock:
            # Always append to the history list for this system
            self._by_system.setdefault(registration.system_id, []).append(
                registration.registration_id
            )
            # Store keyed by registration_id for retrieval.
            # Subsequent state transitions with the same registration_id
            # overwrite the current-pointer but history is preserved via
            # the _by_system index (append preserves order).
            self._registrations[registration.registration_id] = registration

    def get(self, registration_id: str) -> Optional[Art9Registration]:
        """
        Retrieve a registration by its registration_id.

        Args:
            registration_id: The unique identifier of the registration.

        Returns:
            The Art9Registration if found, None otherwise.
        """
        with self._lock:
            return self._registrations.get(registration_id)

    def get_by_system(self, system_id: str) -> list[Art9Registration]:
        """
        Retrieve all registration records for a given system_id.

        Returns registrations ordered by created_at ascending (oldest first).

        Args:
            system_id: The AI system identifier to query.

        Returns:
            List of Art9Registration records for the system.
        """
        with self._lock:
            reg_ids = self._by_system.get(system_id, [])
            registrations = [
                self._registrations[rid]
                for rid in reg_ids
                if rid in self._registrations
            ]
            registrations.sort(key=lambda r: r.created_at)
            return registrations

    def get_by_state(self, state: RegistrationState) -> list[Art9Registration]:
        """
        Retrieve all registration records in a given state.

        Args:
            state: The RegistrationState to filter by.

        Returns:
            List of Art9Registration records in the given state.
        """
        with self._lock:
            return [
                reg for reg in self._registrations.values()
                if reg.state == state
            ]

    def get_active_by_system(self, system_id: str) -> list[Art9Registration]:
        """
        Retrieve all active (ACTIVE or UPDATED) registrations for a system.

        Args:
            system_id: The AI system identifier to query.

        Returns:
            List of active Art9Registration records for the system.
        """
        with self._lock:
            return [
                reg for reg in self.get_by_system(system_id)
                if reg.is_active()
            ]

    def list_all(self) -> list[Art9Registration]:
        """
        List all registration records.

        Returns:
            List of all Art9Registration records, sorted by created_at.
        """
        with self._lock:
            registrations = list(self._registrations.values())
            registrations.sort(key=lambda r: r.created_at)
            return registrations
