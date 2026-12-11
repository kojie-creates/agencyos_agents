"""
ScopeRegistry — WQ-276.

Persists and retrieves ScopeDeclaration objects.

Storage contract
----------------
- Persists to runtime_state/scope_registry.json as a JSON object keyed by org_id.
- Each value is the most-recent declaration for that org (latest declared_at wins).
- The file is written atomically: load → mutate in-memory → write full file.
- Thread safety is NOT guaranteed in this stub; callers that need concurrent
  writes must coordinate externally.

Stub boundaries
---------------
- declare()      : accept and persist a declaration.
- get_current()  : return the stored declaration for an org, or None.
- list_gaps()    : return ScopeEntry items that are excluded (included=False)
                   but carry no exclusion_reason — these are data-quality gaps,
                   not necessarily ungoverned assets.  Ungoverned assets (systems
                   that have never been declared at all) are detected by
                   ScopeGapDetector, not here.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.protocols.runtime.scope.schema import ScopeDeclaration, ScopeEntry, ScopeEntryType

# Resolved at import time so the registry works regardless of cwd.
_REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "runtime_state" / "scope_registry.json"
)


def _entry_to_dict(entry: ScopeEntry) -> dict:
    d = asdict(entry)
    d["entry_type"] = entry.entry_type.value
    d["declared_at"] = entry.declared_at.isoformat()
    return d


def _entry_from_dict(d: dict) -> ScopeEntry:
    return ScopeEntry(
        entry_id=d["entry_id"],
        entry_type=ScopeEntryType(d["entry_type"]),
        name=d["name"],
        description=d["description"],
        included=d["included"],
        exclusion_reason=d.get("exclusion_reason"),
        declared_at=datetime.fromisoformat(d["declared_at"]),
        declared_by=d["declared_by"],
    )


def _declaration_to_dict(decl: ScopeDeclaration) -> dict:
    return {
        "org_id": decl.org_id,
        "entries": [_entry_to_dict(e) for e in decl.entries],
        "declared_at": decl.declared_at.isoformat(),
        "version": decl.version,
    }


def _declaration_from_dict(d: dict) -> ScopeDeclaration:
    return ScopeDeclaration(
        org_id=d["org_id"],
        entries=tuple(_entry_from_dict(e) for e in d["entries"]),
        declared_at=datetime.fromisoformat(d["declared_at"]),
        version=d["version"],
    )


class ScopeRegistry:
    """
    Persistent store for governance scope declarations.

    One declaration per org is retained — the most recently declared version
    replaces any prior declaration on declare().
    """

    def __init__(self, registry_path: Path = _REGISTRY_PATH) -> None:
        self._path = registry_path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self) -> dict[str, dict]:
        if not self._path.exists():
            return {}
        with self._path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _save(self, store: dict[str, dict]) -> None:
        with self._path.open("w", encoding="utf-8") as fh:
            json.dump(store, fh, indent=2)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def declare(self, declaration: ScopeDeclaration) -> None:
        """
        Persist a scope declaration for an org.

        If a prior declaration exists for the same org_id it is replaced.
        Callers are responsible for versioning discipline (e.g. incrementing
        version before re-declaring).
        """
        store = self._load()
        store[declaration.org_id] = _declaration_to_dict(declaration)
        self._save(store)

    def get_current(self, org_id: str) -> Optional[ScopeDeclaration]:
        """
        Return the current scope declaration for org_id, or None if absent.
        """
        store = self._load()
        raw = store.get(org_id)
        if raw is None:
            return None
        return _declaration_from_dict(raw)

    def list_gaps(self) -> list[ScopeEntry]:
        """
        Return all ScopeEntry items across all orgs where included=False and
        exclusion_reason is None.

        These represent declaration data-quality gaps: the entry was excluded
        but no reason was recorded.  Engineering should surface these to the
        declaring org for remediation.
        """
        store = self._load()
        gaps: list[ScopeEntry] = []
        for raw in store.values():
            decl = _declaration_from_dict(raw)
            for entry in decl.entries:
                if not entry.included and not entry.exclusion_reason:
                    gaps.append(entry)
        return gaps
