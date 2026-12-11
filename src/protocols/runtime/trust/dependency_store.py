"""
trust/dependency_store.py -- WQ-314: External Dependency Trust Validation.

Provides DependencyStore: persists and retrieves DependencyRegistry objects.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.protocols.runtime.trust.schema import (
    DependencyRecord,
    DependencyRegistry,
    DependencyType,
    TrustLevel,
)


def _record_to_dict(r: DependencyRecord) -> dict:
    return {
        "dep_id": r.dep_id,
        "dep_type": r.dep_type.value,
        "name": r.name,
        "description": r.description,
        "trust_level": r.trust_level.value,
        "trust_rationale": r.trust_rationale,
        "enforcement_ack": r.enforcement_ack,
        "data_integrity_ok": r.data_integrity_ok,
        "declared_at": r.declared_at.isoformat(),
        "declared_by": r.declared_by,
    }


def _record_from_dict(d: dict) -> DependencyRecord:
    return DependencyRecord(
        dep_id=d["dep_id"],
        dep_type=DependencyType(d["dep_type"]),
        name=d["name"],
        description=d["description"],
        trust_level=TrustLevel(d["trust_level"]),
        trust_rationale=d.get("trust_rationale"),
        enforcement_ack=d["enforcement_ack"],
        data_integrity_ok=d.get("data_integrity_ok"),
        declared_at=datetime.fromisoformat(d["declared_at"]),
        declared_by=d["declared_by"],
    )


def _registry_to_dict(reg: DependencyRegistry) -> dict:
    return {
        "org_id": reg.org_id,
        "dependencies": [_record_to_dict(r) for r in reg.dependencies],
        "declared_at": reg.declared_at.isoformat(),
        "version": reg.version,
    }


def _registry_from_dict(d: dict) -> DependencyRegistry:
    return DependencyRegistry(
        org_id=d["org_id"],
        dependencies=tuple(_record_from_dict(r) for r in d["dependencies"]),
        declared_at=datetime.fromisoformat(d["declared_at"]),
        version=d["version"],
    )


class DependencyStore:
    """
    Persists DependencyRegistry records keyed by org_id.

    Later registrations for the same org replace earlier ones (last-write wins).
    """

    def __init__(self, store_path: Path) -> None:
        self._path = Path(store_path)
        self._data: dict[str, dict] = {}
        if self._path.exists():
            with open(self._path) as f:
                self._data = json.load(f)

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(self._data, f, indent=2)

    def register(self, registry: DependencyRegistry) -> None:
        """Store a registry for the given org_id, replacing any prior entry."""
        self._data[registry.org_id] = _registry_to_dict(registry)
        self._save()

    def get(self, org_id: str) -> Optional[DependencyRegistry]:
        """Return the current registry for org_id, or None if not found."""
        d = self._data.get(org_id)
        if d is None:
            return None
        return _registry_from_dict(d)

    def list_untrusted(self, org_id: str) -> list:
        """Return all DependencyRecord items whose trust_level is untrusted."""
        reg = self.get(org_id)
        if reg is None:
            return []
        return [r for r in reg.dependencies if r.trust_level == TrustLevel.untrusted]

    def list_trust_gaps(self, org_id: str) -> list:
        """
        Return records that represent trust gaps:
        - trust_level is untrusted or conditional, AND
        - enforcement_ack is False.
        These represent dependencies where the risk is known but unacknowledged.
        """
        reg = self.get(org_id)
        if reg is None:
            return []
        return [
            r for r in reg.dependencies
            if r.trust_level in (TrustLevel.untrusted, TrustLevel.conditional)
            and not r.enforcement_ack
        ]

    def list_integrity_failures(self, org_id: str) -> list:
        """Return records where data_integrity_ok is explicitly False."""
        reg = self.get(org_id)
        if reg is None:
            return []
        return [r for r in reg.dependencies if r.data_integrity_ok is False]
