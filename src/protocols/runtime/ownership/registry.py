"""
Ownership Registry — WQ-UNI-3058.

File-backed store of ownership mappings. Supports temporal queries for audit.
Ownership records are resolved at runtime, not caller-supplied.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


@dataclass(frozen=True)
class OwnershipRecord:
    """A resolved ownership binding."""

    record_id: str
    system_id: str
    action_type: str
    context_key: str  # Canonicalised context discriminator
    consequence_owner: str
    accountable_role: str
    ownership_basis: str  # e.g. "contractual", "regulatory", "organisational"
    resolved_at: str  # ISO8601 UTC
    valid_from: str  # ISO8601 UTC
    valid_until: str | None = None  # None = no expiry


class OwnershipRegistry:
    """File-backed, append-only ownership registry.

    Supports temporal queries: current binding at a point in time.
    Entries are never deleted — only superseded by newer records with
    overlapping validity windows.
    """

    def __init__(self, store_path: str | Path) -> None:
        self._store_path = Path(store_path)
        self._records: list[OwnershipRecord] = []
        self._load()

    def _load(self) -> None:
        if not self._store_path.exists():
            return
        with open(self._store_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                self._records.append(OwnershipRecord(**json.loads(line)))

    def _append(self, record: OwnershipRecord) -> None:
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(asdict(record)) + "\n"
        with open(self._store_path, "a") as f:
            f.write(line)
        self._records.append(record)

    def register(
        self,
        system_id: str,
        action_type: str,
        context_key: str,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
        *,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ) -> OwnershipRecord:
        """Register a new ownership binding."""
        record = OwnershipRecord(
            record_id=str(uuid.uuid4()),
            system_id=system_id,
            action_type=action_type,
            context_key=context_key,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            ownership_basis=ownership_basis,
            resolved_at=datetime.now(timezone.utc).isoformat(),
            valid_from=valid_from or datetime.now(timezone.utc).isoformat(),
            valid_until=valid_until,
        )
        self._append(record)
        return record

    def resolve(
        self,
        system_id: str,
        action_type: str,
        context_key: str,
        *,
        at_time: str | None = None,
    ) -> OwnershipRecord | None:
        """Resolve current ownership binding for (system_id, action_type, context).

        Returns the most recent valid record matching the key. None if no
        binding exists.
        """
        now = at_time or datetime.now(timezone.utc).isoformat()
        candidates = [
            r
            for r in self._records
            if r.system_id == system_id
            and r.action_type == action_type
            and r.context_key == context_key
            and r.valid_from <= now
            and (r.valid_until is None or r.valid_until >= now)
        ]
        if not candidates:
            return None
        # Most recent by resolved_at
        return max(candidates, key=lambda r: r.resolved_at)

    def resolve_temporal(
        self,
        system_id: str,
        action_type: str,
        context_key: str,
        as_of: str,
    ) -> list[OwnershipRecord]:
        """Return all ownership bindings valid at a given point in time."""
        return [
            r
            for r in self._records
            if r.system_id == system_id
            and r.action_type == action_type
            and r.context_key == context_key
            and r.valid_from <= as_of
            and (r.valid_until is None or r.valid_until >= as_of)
        ]

    @property
    def all_records(self) -> list[OwnershipRecord]:
        return list(self._records)

    def has_binding(self, system_id: str, action_type: str) -> bool:
        return any(
            r.system_id == system_id and r.action_type == action_type
            for r in self._records
        )
