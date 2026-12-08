"""
WQ-UNI-043 — External Action Inventory: Core Store

Append-only inventory store for all external actions.

Design constraints:
  - Append-only: No modifications after execution
  - Complete: Every external action MUST be recorded
  - Traceable: Each action links to originating decision and causal trace
  - Queryable: Support lookup by integration_id, action_type, trace_id

Storage: runtime_state/admissibility/external_actions.jsonl (append-only JSONL)
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .external_action_schema import (
    ExternalActionRecord,
    ExternalActionType,
    ExternalActionInventorySummary,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_INVENTORY_PATH = _PROJECT_ROOT / "runtime_state" / "admissibility" / "external_actions.jsonl"


# ---------------------------------------------------------------------------
# Store implementation
# ---------------------------------------------------------------------------

class ExternalActionInventoryStore:
    """
    Append-only inventory store for external actions.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.

    Usage:
        store = ExternalActionInventoryStore()
        store.append(action_record)
        actions = store.query_by_integration("slack")
        summary = store.get_summary()
    """

    def __init__(self, storage_path: Path = _INVENTORY_PATH) -> None:
        """
        Initialize the inventory store.

        Args:
            storage_path: Path to JSONL storage file
        """
        self._path = storage_path
        self._lock = threading.Lock()
        self._actions: List[ExternalActionRecord] = []
        self._index_by_integration: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, int] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing actions from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    action = ExternalActionRecord(
                        action_id=raw["action_id"],
                        integration_id=raw["integration_id"],
                        action_type=ExternalActionType(raw["action_type"]),
                        action_description=raw["action_description"],
                        originating_decision_id=raw["originating_decision_id"],
                        input_state=raw.get("input_state", {}),
                        output_state=raw.get("output_state", {}),
                        affected_systems=raw.get("affected_systems", []),
                        affected_data=raw.get("affected_data", []),
                        stakeholders=raw.get("stakeholders", []),
                        executed_at=raw["executed_at"],
                        trace_id=raw["trace_id"],
                        hold_id=raw.get("hold_id"),
                        error=raw.get("error"),
                    )
                    self._actions.append(action)
                    self._index_action(idx)
                except (json.JSONDecodeError, KeyError):
                    continue  # skip malformed lines

    def _index_action(self, idx: int) -> None:
        """Index an action by integration_id, action_type, and trace_id."""
        action = self._actions[idx]

        # Index by integration
        if action.integration_id not in self._index_by_integration:
            self._index_by_integration[action.integration_id] = []
        self._index_by_integration[action.integration_id].append(idx)

        # Index by type
        type_key = action.action_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by trace_id (unique)
        self._index_by_trace[action.trace_id] = idx

    def append(self, action: ExternalActionRecord) -> None:
        """
        Append an action record to the inventory (append-only).

        Args:
            action: ExternalActionRecord to append

        Raises:
            ValueError: If action is None
        """
        if action is None:
            raise ValueError("ExternalActionInventoryStore.append: action cannot be None")

        with self._lock:
            idx = len(self._actions)
            self._actions.append(action)
            self._index_action(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(action.to_dict()) + "\n")

    def get_all(self) -> List[ExternalActionRecord]:
        """Return all actions in chronological order."""
        return list(self._actions)

    def get_by_integration(self, integration_id: str) -> List[ExternalActionRecord]:
        """Return all actions for a specific integration."""
        indices = self._index_by_integration.get(integration_id, [])
        return [self._actions[i] for i in indices]

    def get_by_type(self, action_type: ExternalActionType) -> List[ExternalActionRecord]:
        """Return all actions of a specific type."""
        indices = self._index_by_type.get(action_type.value, [])
        return [self._actions[i] for i in indices]

    def get_by_trace(self, trace_id: str) -> Optional[ExternalActionRecord]:
        """Return action by trace_id, or None if not found."""
        idx = self._index_by_trace.get(trace_id)
        if idx is None:
            return None
        return self._actions[idx]

    def get_summary(self) -> ExternalActionInventorySummary:
        """Return summary statistics for the inventory."""
        by_type: Dict[str, int] = {}
        by_integration: Dict[str, int] = {}
        with_errors = 0
        timestamps: List[str] = []

        for action in self._actions:
            # Count by type
            type_key = action.action_type.value
            by_type[type_key] = by_type.get(type_key, 0) + 1

            # Count by integration
            by_integration[action.integration_id] = by_integration.get(action.integration_id, 0) + 1

            # Count errors
            if action.error:
                with_errors += 1

            # Collect timestamps
            timestamps.append(action.executed_at)

        return ExternalActionInventorySummary(
            total_actions=len(self._actions),
            by_type=by_type,
            by_integration=by_integration,
            with_errors=with_errors,
            time_range_start=min(timestamps) if timestamps else None,
            time_range_end=max(timestamps) if timestamps else None,
        )

    def query(
        self,
        integration_id: Optional[str] = None,
        action_type: Optional[ExternalActionType] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> List[ExternalActionRecord]:
        """
        Query actions with optional filters.

        Args:
            integration_id: Filter by integration ID
            action_type: Filter by action type
            since: Filter actions executed after this ISO8601 timestamp
            until: Filter actions executed before this ISO8601 timestamp

        Returns:
            List of matching ExternalActionRecord
        """
        results = self._actions

        if integration_id:
            results = [a for a in results if a.integration_id == integration_id]

        if action_type:
            results = [a for a in results if a.action_type == action_type]

        if since:
            results = [a for a in results if a.executed_at >= since]

        if until:
            results = [a for a in results if a.executed_at <= until]

        return results


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_INVENTORY_STORE: ExternalActionInventoryStore = ExternalActionInventoryStore()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def record_external_action(action: ExternalActionRecord) -> None:
    """Record an external action in the inventory."""
    _INVENTORY_STORE.append(action)


def get_inventory_store() -> ExternalActionInventoryStore:
    """Get the inventory store singleton."""
    return _INVENTORY_STORE
