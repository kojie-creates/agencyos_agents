"""Semantic Register — records agent interpretations of state.

Part of WQ-UNI-3063 (Semantic Binding Gate). The semantic register is
a collective record of all agents' interpretations of a state snapshot,
enabling convergence checks per the Witness tetrad pattern.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class SemanticRegisterEntry:
    """An agent's recorded interpretation of a field's meaning."""

    agent_id: str
    field_id: str
    interpreted_value: Any
    semantic_type: str
    confidence: str  # "high" | "medium" | "low"
    interpretation_timestamp: str
    provenance_ref: str | None = None
    entry_id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass(frozen=True)
class SemanticConflict:
    """A detected conflict between agent interpretations."""

    field_id: str
    agent_ids: tuple[str, ...]
    values: tuple[Any, ...]
    description: str


@dataclass(frozen=True)
class SemanticRegister:
    """Collective record of all agents' interpretations of a state snapshot."""

    snapshot_id: str
    entries: tuple[SemanticRegisterEntry, ...] = ()
    conflicts: tuple[SemanticConflict, ...] = ()


class SemanticRegisterStore:
    """In-memory semantic register store.

    MVP uses in-memory dict; production should back with Supabase.
    """

    def __init__(self) -> None:
        self._registers: dict[str, SemanticRegister] = {}

    def create(self, snapshot_id: str) -> SemanticRegister:
        """Create an empty register for a snapshot."""
        reg = SemanticRegister(snapshot_id=snapshot_id)
        self._registers[snapshot_id] = reg
        return reg

    def get(self, snapshot_id: str) -> SemanticRegister | None:
        return self._registers.get(snapshot_id)

    def add_entry(self, snapshot_id: str, entry: SemanticRegisterEntry) -> SemanticRegister:
        """Append an entry and detect conflicts. Returns updated register."""
        reg = self._registers.get(snapshot_id)
        if reg is None:
            reg = self.create(snapshot_id)

        new_entries = reg.entries + (entry,)
        conflicts = list(reg.conflicts)

        # Detect convergence conflicts (MR-002)
        for existing in reg.entries:
            if (
                existing.field_id == entry.field_id
                and existing.agent_id != entry.agent_id
                and existing.interpreted_value != entry.interpreted_value
            ):
                conflicts.append(SemanticConflict(
                    field_id=entry.field_id,
                    agent_ids=(existing.agent_id, entry.agent_id),
                    values=(existing.interpreted_value, entry.interpreted_value),
                    description=(
                        f"Agent {existing.agent_id} interpreted "
                        f"'{entry.field_id}' as {existing.interpreted_value!r} "
                        f"but agent {entry.agent_id} interpreted it as "
                        f"{entry.interpreted_value!r}"
                    ),
                ))

        updated = SemanticRegister(
            snapshot_id=snapshot_id,
            entries=tuple(new_entries),
            conflicts=tuple(conflicts),
        )
        self._registers[snapshot_id] = updated
        return updated

    def resolve_conflicts(self, snapshot_id: str, resolved_ids: set[str]) -> SemanticRegister:
        """Remove resolved conflicts by field_id. Returns updated register."""
        reg = self._registers.get(snapshot_id)
        if reg is None:
            return SemanticRegister(snapshot_id=snapshot_id)
        remaining = tuple(c for c in reg.conflicts if c.field_id not in resolved_ids)
        updated = SemanticRegister(
            snapshot_id=snapshot_id,
            entries=reg.entries,
            conflicts=remaining,
        )
        self._registers[snapshot_id] = updated
        return updated

    def record_interpretation(
        self,
        snapshot_id: str,
        agent_id: str,
        field_id: str,
        interpreted_value: Any,
        semantic_type: str,
        confidence: str,
        provenance_ref: str | None = None,
    ) -> SemanticRegister:
        """Convenience: create entry + add to register in one call."""
        entry = SemanticRegisterEntry(
            agent_id=agent_id,
            field_id=field_id,
            interpreted_value=interpreted_value,
            semantic_type=semantic_type,
            confidence=confidence,
            interpretation_timestamp=datetime.now(timezone.utc).isoformat(),
            provenance_ref=provenance_ref,
        )
        return self.add_entry(snapshot_id, entry)
