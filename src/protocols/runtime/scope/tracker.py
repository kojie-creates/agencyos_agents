"""
WorkflowScopeTracker — WQ-294.

Tracks the relationship between submitted workflows and their declared governance
scope entries.  When a workflow is submitted, it is registered against a specific
ScopeDeclaration entry (by name).  Workflows that have no such registration are
considered "ungoverned".

Storage contract
---------------
- Persists to runtime_state/workflow_scope_tracker.json as a JSON object keyed
  by org_id.
- Each value is a dict mapping workflow_id -> scope_entry_name that the workflow
  was registered against.
- The file is written atomically: load -> mutate in-memory -> write full file.
- Thread safety is NOT guaranteed in this stub.

Design constraints
-----------------
- A workflow may only be registered against one scope entry at a time.
- Removing a scope declaration does NOT automatically remove workflow registrations;
  those remain as historical record.
- Registration does NOT enforce scope — it only tracks declared intent.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


# Resolved at import time so the tracker works regardless of cwd.
_TRACKER_PATH = (
    Path(__file__).resolve().parents[2] / "runtime_state" / "workflow_scope_tracker.json"
)


@dataclass(frozen=True)
class WorkflowScopeRegistration:
    """
    Record of a workflow's registration against a scope entry.

    Fields
    ------
    workflow_id   : Identifier of the submitted workflow.
    org_id        : Organisation that submitted the workflow.
    scope_entry_name: Name of the ScopeEntry this workflow was registered against.
    registered_at : UTC timestamp of registration.
    registered_by : Identity (user or service account) that performed registration.
    """

    workflow_id: str
    org_id: str
    scope_entry_name: str
    registered_at: datetime
    registered_by: str


def _registration_to_dict(reg: WorkflowScopeRegistration) -> dict:
    d = asdict(reg)
    d["registered_at"] = reg.registered_at.isoformat()
    return d


def _registration_from_dict(d: dict) -> WorkflowScopeRegistration:
    return WorkflowScopeRegistration(
        workflow_id=d["workflow_id"],
        org_id=d["org_id"],
        scope_entry_name=d["scope_entry_name"],
        registered_at=datetime.fromisoformat(d["registered_at"]),
        registered_by=d["registered_by"],
    )


class WorkflowScopeTracker:
    """
    Persistent store mapping submitted workflows to their declared governance
    scope entries.

    Tracks governed vs ungoverned workflows by maintaining a registry of
    which workflow maps to which scope entry.  Workflows present in the tracker
    are governed (they declared intent against a scope entry).  Workflows absent
    from the tracker are ungoverned.
    """

    def __init__(self, tracker_path: Path = _TRACKER_PATH) -> None:
        self._path = tracker_path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self) -> dict[str, dict[str, dict]]:
        """
        Load the full tracker store.

        Structure: { org_id: { workflow_id: registration_dict } }
        """
        if not self._path.exists():
            return {}
        with self._path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _save(self, store: dict[str, dict[str, dict]]) -> None:
        with self._path.open("w", encoding="utf-8") as fh:
            json.dump(store, fh, indent=2)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def register(
        self,
        workflow_id: str,
        org_id: str,
        scope_entry_name: str,
        registered_by: str,
    ) -> None:
        """
        Register a workflow against a named scope entry.

        Replaces any prior registration for the same (org_id, workflow_id) pair.
        """
        store = self._load()
        store.setdefault(org_id, {})
        store[org_id][workflow_id] = _registration_to_dict(
            WorkflowScopeRegistration(
                workflow_id=workflow_id,
                org_id=org_id,
                scope_entry_name=scope_entry_name,
                registered_at=datetime.now(timezone.utc),
                registered_by=registered_by,
            )
        )
        self._save(store)

    def get_registration(
        self, org_id: str, workflow_id: str
    ) -> Optional[WorkflowScopeRegistration]:
        """
        Return the current registration for (org_id, workflow_id), or None.
        """
        store = self._load()
        raw = store.get(org_id, {}).get(workflow_id)
        if raw is None:
            return None
        return _registration_from_dict(raw)

    def list_governed_workflows(self, org_id: str) -> list[WorkflowScopeRegistration]:
        """
        Return all workflow registrations for org_id.
        """
        store = self._load()
        return [
            _registration_from_dict(r)
            for r in store.get(org_id, {}).values()
        ]

    def list_ungoverned_workflow_ids(
        self, org_id: str, all_workflow_ids: list[str]
    ) -> list[str]:
        """
        Return workflow IDs from all_workflow_ids that have no scope registration.

        This is the primary mechanism for detecting ungoverned workflows.
        """
        store = self._load()
        registered = set(store.get(org_id, {}).keys())
        return [wid for wid in all_workflow_ids if wid not in registered]

    def revoke(self, org_id: str, workflow_id: str) -> bool:
        """
        Remove the registration for (org_id, workflow_id).

        Returns True if a registration was removed, False if none existed.
        """
        store = self._load()
        if org_id not in store or workflow_id not in store[org_id]:
            return False
        del store[org_id][workflow_id]
        if not store[org_id]:
            del store[org_id]
        self._save(store)
        return True
