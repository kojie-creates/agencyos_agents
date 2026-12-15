"""
Append-only store for FrameworkMappingValidationRecords.

Persists to runtime_state/framework_mapping_validations.json relative to
the package root. All records are immutable after creation — no updates.
New records are added when mappings change; existing records are preserved
for full audit traceability.

Design constraints:
    - Append-only: no mutation of existing records.
    - No I/O in this module (persistence is fire-and-forget).
    - Thread-safe: uses a lock for all in-memory operations.
    - All entries are FrameworkMappingValidationRecord frozen dataclasses.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict
from typing import Dict, List, Optional

from .framework_mapping_validation_schema import (
    FrameworkMappingValidationRecord,
    FrameworkMappingValidationState,
)

# Resolve persistence path relative to the runtime/ package root.
_RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_STORE_PATH = os.path.join(
    os.path.dirname(_RUNTIME_DIR),  # go up from runtime/ to Orin/
    "runtime_state",
    "framework_mapping_validations.json",
)


class FrameworkMappingValidationStore:
    """
    Append-only store for framework mapping validation records.

    Thread-safe. Loads existing records from disk on construction.

    Lookup strategies:
        get(validation_id)                     — single record by ID
        list_by_framework(framework)            — all records for a framework
        list_by_policy(policy_id)               — all records for a policy
        list_by_rule(rule_id)                   — all records for a rule
        list_by_state(state)                    — all records in a given state
        list_active_for_decision(framework, rule_id) — APPROVED record for a
                                                      specific framework+rule
        get_version_chain(validation_id)        — full chain via previous_validation_id
    """

    def __init__(self, store_path: Optional[str] = None) -> None:
        self._path = store_path or _DEFAULT_STORE_PATH
        self._lock = threading.Lock()
        self._entries: List[FrameworkMappingValidationRecord] = []
        self._id_index: Dict[str, int] = {}  # validation_id -> list index
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add(self, record: FrameworkMappingValidationRecord) -> None:
        """
        Append a new validation record.

        Records are immutable once added — this operation is append-only.
        Fire-and-forget: any persistence error is silently suppressed.
        """
        with self._lock:
            idx = len(self._entries)
            self._entries.append(record)
            self._id_index[record.validation_id] = idx
            self._persist()

    def get(self, validation_id: str) -> Optional[FrameworkMappingValidationRecord]:
        """Return the record with the given validation_id, or None if not found."""
        with self._lock:
            idx = self._id_index.get(validation_id)
            return self._entries[idx] if idx is not None else None

    def list_by_framework(self, framework: str) -> List[FrameworkMappingValidationRecord]:
        """Return all records for a given framework identifier."""
        with self._lock:
            return [e for e in self._entries if e.framework == framework]

    def list_by_policy(self, policy_id: str) -> List[FrameworkMappingValidationRecord]:
        """Return all records for a given policy identifier."""
        with self._lock:
            return [e for e in self._entries if e.policy_id == policy_id]

    def list_by_rule(self, rule_id: str) -> List[FrameworkMappingValidationRecord]:
        """Return all records for a given rule identifier."""
        with self._lock:
            return [e for e in self._entries if e.rule_id == rule_id]

    def list_by_state(
        self, state: FrameworkMappingValidationState
    ) -> List[FrameworkMappingValidationRecord]:
        """Return all records in a given validation state."""
        with self._lock:
            return [e for e in self._entries if e.state == state]

    def list_all(self) -> List[FrameworkMappingValidationRecord]:
        """Return all records in insertion order."""
        with self._lock:
            return list(self._entries)

    def get_version_chain(
        self, validation_id: str
    ) -> List[FrameworkMappingValidationRecord]:
        """
        Return the full version chain for a given validation_id.

        Follows previous_validation_id links back to the root record.
        Returns records in order from oldest to newest.
        """
        with self._lock:
            idx = self._id_index.get(validation_id)
            if idx is None:
                return []
            chain: List[FrameworkMappingValidationRecord] = []
            current = self._entries[idx]
            while current is not None:
                chain.append(current)
                prev_id = current.previous_validation_id
                if prev_id is None:
                    current = None
                else:
                    prev_idx = self._id_index.get(prev_id)
                    current = self._entries[prev_idx] if prev_idx is not None else None
            return list(reversed(chain))

    def get_active_for_decision(
        self, framework: str, rule_id: str
    ) -> Optional[FrameworkMappingValidationRecord]:
        """
        Return the most recent APPROVED record for a (framework, rule_id) pair.

        Used at decision-artifact generation time to attach the active
        framework validation reference to the artifact.

        Returns None if no APPROVED mapping exists — callers must handle
        this case explicitly (gap is detectable, not silently skipped).
        """
        with self._lock:
            candidates = [
                e
                for e in self._entries
                if e.framework == framework
                and e.rule_id == rule_id
                and e.state == FrameworkMappingValidationState.APPROVED
            ]
            return candidates[-1] if candidates else None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        """Write current in-memory records to disk. Fire-and-forget."""
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            payload = [asdict(e) for e in self._entries]
            with open(self._path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
        except Exception:
            pass

    def _load(self) -> None:
        """Load records from disk into memory. Missing file → empty store."""
        if not os.path.exists(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except Exception:
            raw = []
        self._entries = []
        self._id_index.clear()
        for i, d in enumerate(raw):
            try:
                d["state"] = FrameworkMappingValidationState(d["state"])
                record = FrameworkMappingValidationRecord(**d)
                self._entries.append(record)
                self._id_index[record.validation_id] = i
            except (KeyError, TypeError, ValueError):
                continue
