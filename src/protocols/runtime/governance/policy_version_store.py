"""
Append-only policy version history store.

Persists to runtime/data/policy_version_history.json relative to the package root.
All version records are immutable after creation; lifecycle transitions append new entries.

Mirrors the RuleVersionStore pattern from WQ-287 for consistent audit semantics.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Optional

from .policy_schema import (
    PolicyLifecycleState,
    PolicyVersionEntry,
    validate_policy_transition,
)

# Resolve persistence path relative to the runtime/ package root.
_RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_HISTORY_PATH = os.path.join(_RUNTIME_DIR, "data", "policy_version_history.json")


def _entry_to_dict(entry: PolicyVersionEntry) -> dict:
    d = asdict(entry)
    d["lifecycle_state"] = entry.lifecycle_state.value
    return d


def _entry_from_dict(d: dict) -> PolicyVersionEntry:
    return PolicyVersionEntry(
        policy_id=d["policy_id"],
        version=d["version"],
        lifecycle_state=PolicyLifecycleState(d["lifecycle_state"]),
        timestamp=d["timestamp"],
        author=d.get("author"),
        approver=d.get("approver"),
    )


class PolicyVersionStore:
    """
    Append-only store for policy version lifecycle entries.

    Thread-safe. Loads existing history from disk on construction.
    """

    def __init__(self, history_path: Optional[str] = None) -> None:
        self._path = history_path or _DEFAULT_HISTORY_PATH
        self._lock = threading.Lock()
        self._entries: List[PolicyVersionEntry] = []
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_entry(self, entry: PolicyVersionEntry) -> None:
        """
        Append a new version entry.

        If a prior entry exists for (policy_id, version), validates that the new
        lifecycle_state is a legal transition from the most recent state for that pair.
        """
        with self._lock:
            prior = self._latest_for_id_version(entry.policy_id, entry.version)
            if prior is not None:
                validate_policy_transition(prior.lifecycle_state, entry.lifecycle_state)
            self._entries.append(entry)
            self._persist()

    def submit(self, envelope, *, sod_enforcer=None) -> None:
        """
        WQ-325 — Gated entry point.

        Admit the envelope and append a PolicyVersionEntry built from payload.
        Payload must contain policy_id, version, lifecycle_state (as string or
        PolicyLifecycleState), timestamp; author and approver are optional.
        """
        from src.protocols.runtime.isolation.input_gate import admit
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        lifecycle_state = payload["lifecycle_state"]
        if not isinstance(lifecycle_state, PolicyLifecycleState):
            lifecycle_state = PolicyLifecycleState(lifecycle_state)
        entry = PolicyVersionEntry(
            policy_id=payload["policy_id"],
            version=payload["version"],
            lifecycle_state=lifecycle_state,
            timestamp=payload["timestamp"],
            author=payload.get("author"),
            approver=payload.get("approver"),
        )
        return self.add_entry(entry)

    def get_current_version(self, policy_id: str) -> Optional[PolicyVersionEntry]:
        """Return the most recent ACTIVE entry for policy_id, or None."""
        with self._lock:
            active = [
                e for e in self._entries
                if e.policy_id == policy_id and e.lifecycle_state == PolicyLifecycleState.ACTIVE
            ]
            return active[-1] if active else None

    def get_history(self, policy_id: str) -> List[PolicyVersionEntry]:
        """Return all entries for policy_id in chronological order (insertion order)."""
        with self._lock:
            return [e for e in self._entries if e.policy_id == policy_id]

    def list_policy_ids(self) -> List[str]:
        """Return distinct policy_id values in first-seen insertion order."""
        with self._lock:
            seen: dict[str, None] = {}
            for e in self._entries:
                seen.setdefault(e.policy_id, None)
            return list(seen.keys())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _latest_for_id_version(
        self, policy_id: str, version: str
    ) -> Optional[PolicyVersionEntry]:
        """Return the most recently appended entry matching policy_id + version."""
        matches = [
            e for e in self._entries if e.policy_id == policy_id and e.version == version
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