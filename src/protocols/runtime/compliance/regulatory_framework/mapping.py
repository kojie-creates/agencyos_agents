# WQ-UNI-3545
"""
MappingEngine — map framework controls to internal governance rules.

All mutation creates MappingVersion records for audit trail.
In-memory storage only.  No persistence.

Usage::

    engine = MappingEngine()
    engine.create_mapping(mapping)
    engine.update_mapping(mapping_id, new_internal_rule_id="...", changed_by="...")
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.regulatory_framework.schema import (
    ControlMapping,
    MappingType,
    MappingVersion,
    StalenessStatus,
)


def _mk_ts() -> str:
    return datetime.now(timezone.utc).isoformat()


class MappingEngine:
    """
    Manages mappings between framework controls and internal governance rules.

    All mutations create MappingVersion audit records.
    """

    def __init__(self) -> None:
        self._mappings: dict[str, ControlMapping] = {}
        # mapping_id → list[MappingVersion]  (oldest first)
        self._history: dict[str, list[MappingVersion]] = {}

    # -- CRUD ------------------------------------------------------------------

    def create_mapping(self, mapping: ControlMapping) -> ControlMapping:
        """Create a new control-to-rule mapping.

        Raises ValueError if mapping_id already exists.
        """
        if mapping.mapping_id in self._mappings:
            raise ValueError(
                f"Mapping '{mapping.mapping_id}' already exists."
            )
        self._mappings[mapping.mapping_id] = mapping
        self._history[mapping.mapping_id] = []
        return mapping

    def get_mapping(self, mapping_id: str) -> ControlMapping:
        """Retrieve a mapping. Raises KeyError if not found."""
        if mapping_id not in self._mappings:
            raise KeyError(f"Mapping '{mapping_id}' not found.")
        return self._mappings[mapping_id]

    def get_mappings_for_framework(
        self,
        framework_id: str,
        version_id: str | None = None,
    ) -> tuple[ControlMapping, ...]:
        """Get all mappings for a framework, optionally scoped to a version.

        If version_id is None, returns all mappings for that framework_id
        across all versions.
        """
        result = tuple(
            m
            for m in self._mappings.values()
            if m.framework_id == framework_id
            and (version_id is None or m.version_id == version_id)
        )
        return result

    def get_mappings_for_rule(
        self, internal_rule_id: str
    ) -> tuple[ControlMapping, ...]:
        """Reverse lookup: find all framework controls mapped to an internal rule."""
        return tuple(
            m
            for m in self._mappings.values()
            if m.internal_rule_id == internal_rule_id
        )

    def list_mappings(
        self,
        staleness: StalenessStatus | None = None,
        mapping_type: MappingType | None = None,
    ) -> tuple[ControlMapping, ...]:
        """List all mappings, optionally filtered."""
        result = self._mappings.values()
        if staleness is not None:
            result = (m for m in result if m.staleness == staleness)
        if mapping_type is not None:
            result = (m for m in result if m.mapping_type == mapping_type)
        return tuple(result)

    # -- Mutation ---------------------------------------------------------------

    def update_mapping(
        self,
        mapping_id: str,
        *,
        new_internal_rule_id: str | None = None,
        new_mapping_type: MappingType | None = None,
        new_rationale: str | None = None,
        changed_by: str,
    ) -> ControlMapping:
        """Update a mapping, creating a MappingVersion audit record.

        Only changed fields need to be provided. The prior state is
        snapshotted into a MappingVersion before the update is applied.

        Raises KeyError if mapping_id not found.
        """
        if mapping_id not in self._mappings:
            raise KeyError(f"Mapping '{mapping_id}' not found.")

        old = self._mappings[mapping_id]

        # Snapshot prior state
        version_num = len(self._history[mapping_id]) + 1
        snapshot = MappingVersion(
            mapping_version_id=f"MV_{mapping_id}_v{version_num:04d}",
            mapping_id=mapping_id,
            version_number=version_num,
            change_description="",
            previous_snapshot=old.to_dict(),
            changed_by=changed_by,
            changed_at=_mk_ts(),
        )

        # Build new ControlMapping with updated fields
        new_rid = (
            new_internal_rule_id
            if new_internal_rule_id is not None
            else old.internal_rule_id
        )
        new_mt = new_mapping_type if new_mapping_type is not None else old.mapping_type
        new_rationale_val = (
            new_rationale if new_rationale is not None else old.rationale
        )

        # Build change description
        changes: list[str] = []
        if new_internal_rule_id is not None:
            changes.append(
                f"internal_rule_id: '{old.internal_rule_id}' → "
                f"'{new_internal_rule_id}'"
            )
        if new_mapping_type is not None:
            changes.append(
                f"mapping_type: '{old.mapping_type.value}' → "
                f"'{new_mapping_type.value}'"
            )
        if new_rationale is not None:
            changes.append("rationale updated")
        change_desc = "; ".join(changes) if changes else "no changes"

        # Rebuild snapshot with change description
        snapshot = MappingVersion(
            mapping_version_id=snapshot.mapping_version_id,
            mapping_id=snapshot.mapping_id,
            version_number=snapshot.version_number,
            change_description=change_desc,
            previous_snapshot=snapshot.previous_snapshot,
            changed_by=snapshot.changed_by,
            changed_at=snapshot.changed_at,
        )

        updated = ControlMapping(
            mapping_id=mapping_id,
            framework_id=old.framework_id,
            version_id=old.version_id,
            control_id=old.control_id,
            internal_rule_id=new_rid,
            mapping_type=new_mt,
            rationale=new_rationale_val,
            mapped_by=old.mapped_by,
            staleness=old.staleness,
            created_at=old.created_at,
            updated_at=_mk_ts(),
        )

        self._mappings[mapping_id] = updated
        self._history[mapping_id].append(snapshot)
        return updated

    def get_mapping_history(
        self, mapping_id: str
    ) -> tuple[MappingVersion, ...]:
        """Return the full audit trail for a mapping, oldest first."""
        return tuple(self._history.get(mapping_id, []))

    def bump_mapping_to_latest_version(
        self, mapping_id: str, new_version_id: str
    ) -> ControlMapping:
        """Re-target an existing mapping to a newer framework version.

        Creates a MappingVersion record of the change.
        The caller must verify semantic validity — this is a mechanical rebase.
        """
        if mapping_id not in self._mappings:
            raise KeyError(f"Mapping '{mapping_id}' not found.")

        old = self._mappings[mapping_id]
        if old.version_id == new_version_id:
            # No-op: already at the requested version
            return old

        # Snapshot prior state
        version_num = len(self._history[mapping_id]) + 1
        snapshot = MappingVersion(
            mapping_version_id=f"MV_{mapping_id}_v{version_num:04d}",
            mapping_id=mapping_id,
            version_number=version_num,
            change_description=(
                f"version_id rebased: '{old.version_id}' → '{new_version_id}'"
            ),
            previous_snapshot=old.to_dict(),
            changed_by="bump_mapping_to_latest_version",
            changed_at=_mk_ts(),
        )

        # Create new mapping with updated version_id
        updated = ControlMapping(
            mapping_id=old.mapping_id,
            framework_id=old.framework_id,
            version_id=new_version_id,
            control_id=old.control_id,
            internal_rule_id=old.internal_rule_id,
            mapping_type=old.mapping_type,
            rationale=old.rationale,
            mapped_by=old.mapped_by,
            staleness=StalenessStatus.CURRENT,
            created_at=old.created_at,
            updated_at=_mk_ts(),
        )

        self._mappings[mapping_id] = updated
        self._history[mapping_id].append(snapshot)
        return updated
