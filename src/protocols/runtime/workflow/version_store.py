"""
Append-only workflow version history store — WQ-359.

Tracks workflow evolution by recording a new WorkflowVersionEntry each time a
workflow version is created or its lifecycle state changes.  Entries are
immutable once written; history grows monotonically.

Persistence: runtime/data/workflow_version_history.json
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Optional
import uuid

from .lifecycle import WorkflowState, validate_transition

# Resolve persistence path relative to the runtime/ package root.
_RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_HISTORY_PATH = os.path.join(
    _RUNTIME_DIR, "data", "workflow_version_history.json"
)


@dataclass(frozen=True)
class WorkflowVersionEntry:
    """Immutable record of a single point in a workflow's version history."""

    workflow_name: str
    version_id: str          # UUID4 — opaque, unique per entry
    workflow_version: str    # semver string, e.g. "1.0.0"
    lifecycle_state: WorkflowState
    timestamp: str           # ISO 8601 UTC
    author: Optional[str] = None
    description: Optional[str] = None


def _entry_to_dict(entry: WorkflowVersionEntry) -> dict:
    d = asdict(entry)
    d["lifecycle_state"] = entry.lifecycle_state.value
    return d


def _entry_from_dict(d: dict) -> WorkflowVersionEntry:
    return WorkflowVersionEntry(
        workflow_name=d["workflow_name"],
        version_id=d["version_id"],
        workflow_version=d["workflow_version"],
        lifecycle_state=WorkflowState(d["lifecycle_state"]),
        timestamp=d["timestamp"],
        author=d.get("author"),
        description=d.get("description"),
    )


class WorkflowVersionStore:
    """
    Append-only store for workflow version lifecycle entries.

    Thread-safe.  Loads existing history from disk on construction.
    Each entry is immutable; state transitions are validated against the
    same lifecycle graph used by the workflow module.
    """

    def __init__(self, history_path: Optional[str] = None) -> None:
        self._path = history_path or _DEFAULT_HISTORY_PATH
        self._lock = threading.Lock()
        self._entries: List[WorkflowVersionEntry] = []
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_entry(self, entry: WorkflowVersionEntry) -> None:
        """Append a new version entry.

        If a prior entry exists for (workflow_name, workflow_version), validates
        that the new lifecycle_state is a legal transition from the most recent
        state for that pair.
        """
        with self._lock:
            prior = self._latest_for_name_version(
                entry.workflow_name, entry.workflow_version
            )
            if prior is not None:
                validate_transition(prior.lifecycle_state, entry.lifecycle_state)
            self._entries.append(entry)
            self._persist()

    def record_version(
        self,
        workflow_name: str,
        workflow_version: str,
        lifecycle_state: WorkflowState,
        *,
        author: Optional[str] = None,
        description: Optional[str] = None,
        version_id: Optional[str] = None,
        timestamp: Optional[str] = None,
    ) -> WorkflowVersionEntry:
        """Convenience factory: build and append a WorkflowVersionEntry.

        Returns the created entry.
        """
        entry = WorkflowVersionEntry(
            workflow_name=workflow_name,
            version_id=version_id or str(uuid.uuid4()),
            workflow_version=workflow_version,
            lifecycle_state=lifecycle_state,
            timestamp=timestamp or _now_iso(),
            author=author,
            description=description,
        )
        self.add_entry(entry)
        return entry

    def get_current_version(
        self, workflow_name: str
    ) -> Optional[WorkflowVersionEntry]:
        """Return the most recent ACTIVE entry for workflow_name, or None."""
        with self._lock:
            active = [
                e
                for e in self._entries
                if e.workflow_name == workflow_name
                and e.lifecycle_state == WorkflowState.ACTIVE
            ]
            return active[-1] if active else None

    def get_history(self, workflow_name: str) -> List[WorkflowVersionEntry]:
        """Return all entries for workflow_name in chronological (insertion) order."""
        with self._lock:
            return [e for e in self._entries if e.workflow_name == workflow_name]

    def list_workflow_names(self) -> List[str]:
        """Return distinct workflow_name values in first-seen insertion order."""
        with self._lock:
            seen: dict[str, None] = {}
            for e in self._entries:
                seen.setdefault(e.workflow_name, None)
            return list(seen.keys())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _latest_for_name_version(
        self, workflow_name: str, workflow_version: str
    ) -> Optional[WorkflowVersionEntry]:
        matches = [
            e
            for e in self._entries
            if e.workflow_name == workflow_name
            and e.workflow_version == workflow_version
        ]
        return matches[-1] if matches else None

    def _persist(self) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        payload = [_entry_to_dict(e) for e in self._entries]
        with open(self._path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

    def _load(self) -> None:
        if not os.path.exists(self._path):
            return
        with open(self._path, "r", encoding="utf-8") as fh:
            try:
                raw = json.load(fh)
            except json.JSONDecodeError:
                raw = []
        self._entries = [_entry_from_dict(d) for d in raw]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
