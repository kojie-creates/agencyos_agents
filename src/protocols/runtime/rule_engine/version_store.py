"""
Append-only rule version history store.

Persists to runtime/data/rule_version_history.json relative to the package root.
All version records are immutable after creation; lifecycle transitions append new entries.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Optional

from .lifecycle import RuleLifecycleState, validate_transition

# Resolve persistence path relative to the runtime/ package root (two levels up from this file).
_RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_HISTORY_PATH = os.path.join(_RUNTIME_DIR, "data", "rule_version_history.json")


@dataclass(frozen=True)
class RuleVersionEntry:
    rule_id: str
    version: str                          # semver string, e.g. "1.0.0"
    lifecycle_state: RuleLifecycleState
    timestamp: str                        # ISO 8601 string
    author: Optional[str] = None
    approver: Optional[str] = None        # actor_id of approver; None until APPROVED
    decided_at: Optional[str] = None      # ISO 8601 timestamp of approval/rejection decision


def _entry_to_dict(entry: RuleVersionEntry) -> dict:
    d = asdict(entry)
    d["lifecycle_state"] = entry.lifecycle_state.value
    return d


def _entry_from_dict(d: dict) -> RuleVersionEntry:
    return RuleVersionEntry(
        rule_id=d["rule_id"],
        version=d["version"],
        lifecycle_state=RuleLifecycleState(d["lifecycle_state"]),
        timestamp=d["timestamp"],
        author=d.get("author"),
        approver=d.get("approver"),
        decided_at=d.get("decided_at"),
    )


class RuleVersionStore:
    """
    Append-only store for rule version lifecycle entries.

    Thread-safe. Loads existing history from disk on construction.
    """

    def __init__(self, history_path: Optional[str] = None) -> None:
        self._path = history_path or _DEFAULT_HISTORY_PATH
        self._lock = threading.Lock()
        self._entries: List[RuleVersionEntry] = []
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_entry(self, entry: RuleVersionEntry) -> None:
        """
        Append a new version entry.

        If a prior entry exists for (rule_id, version), validates that the new
        lifecycle_state is a legal transition from the most recent state for that pair.
        """
        with self._lock:
            prior = self._latest_for_id_version(entry.rule_id, entry.version)
            if prior is not None:
                validate_transition(prior.lifecycle_state, entry.lifecycle_state)
            self._entries.append(entry)
            self._persist()

    def submit(self, envelope, *, sod_enforcer=None) -> None:
        """
        WQ-325 — Gated entry point.

        Admit the envelope and append a RuleVersionEntry built from payload.
        Payload fields: rule_id, version, lifecycle_state (string or enum),
        timestamp; author, approver, decided_at are optional.
        """
        from src.protocols.runtime.isolation.input_gate import admit
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        lifecycle_state = payload["lifecycle_state"]
        if not isinstance(lifecycle_state, RuleLifecycleState):
            lifecycle_state = RuleLifecycleState(lifecycle_state)
        entry = RuleVersionEntry(
            rule_id=payload["rule_id"],
            version=payload["version"],
            lifecycle_state=lifecycle_state,
            timestamp=payload["timestamp"],
            author=payload.get("author"),
            approver=payload.get("approver"),
            decided_at=payload.get("decided_at"),
        )
        return self.add_entry(entry)

    def get_current_version(self, rule_id: str) -> Optional[RuleVersionEntry]:
        """Return the most recent ACTIVE entry for rule_id, or None."""
        with self._lock:
            active = [
                e for e in self._entries
                if e.rule_id == rule_id and e.lifecycle_state == RuleLifecycleState.ACTIVE
            ]
            return active[-1] if active else None

    def get_history(self, rule_id: str) -> List[RuleVersionEntry]:
        """Return all entries for rule_id in chronological order (insertion order)."""
        with self._lock:
            return [e for e in self._entries if e.rule_id == rule_id]

    def list_rule_ids(self) -> List[str]:
        """Return distinct rule_id values in first-seen insertion order."""
        with self._lock:
            seen: dict[str, None] = {}
            for e in self._entries:
                seen.setdefault(e.rule_id, None)
            return list(seen.keys())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _latest_for_id_version(
        self, rule_id: str, version: str
    ) -> Optional[RuleVersionEntry]:
        """Return the most recently appended entry matching rule_id + version."""
        matches = [
            e for e in self._entries if e.rule_id == rule_id and e.version == version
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
