"""
Control Inventory Auto-Update — WQ-UNI-024.

Provides a persistent inventory of compliance controls with automatic status
tracking when regulatory frameworks are updated.  Follows the same
constructor-injection pattern as update_orchestrator.py.

Components:
  - ControlStatus         — enum: active / needs_review / deprecated
  - ControlEntry          — frozen dataclass describing a single control
  - UpdateReport          — frozen dataclass summarising a bulk-update run
  - ControlNotFoundError  — raised when a requested control does not exist
  - ControlInventoryStore — CRUD store keyed by control_id
  - ControlInventoryUpdater — reacts to framework changes; auto-updates inventory

Architecture constraints:
  - Constructor injection only. No module-level singletons.
  - All dataclasses are frozen and JSON-serializable.
  - ControlInventoryStore persists to runtime/data/control_inventory.json.
  - Does NOT modify any other runtime/ module.
"""

# WQ-UNI-024

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

_DEFAULT_INVENTORY_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "control_inventory.json"
)


# ---------------------------------------------------------------------------
# Enums and exceptions
# ---------------------------------------------------------------------------


class ControlStatus(str, Enum):
    """Lifecycle status for a compliance control."""

    active = "active"
    needs_review = "needs_review"
    deprecated = "deprecated"


class ControlNotFoundError(KeyError):
    """Raised when a requested control_id is not found in the inventory."""


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ControlEntry:
    """
    A single compliance control in the inventory.

    Fields:
        control_id          — Unique identifier (e.g. "CTRL-001").
        name                — Human-readable control name.
        framework_refs      — List of regulatory framework IDs this control maps to.
        last_updated        — ISO8601 datetime of the most recent mutation.
        version             — Semantic version string (e.g. "1.0.0").
        status              — Current lifecycle status (ControlStatus).
        framework_mappings  — Explicit framework mappings for CBOM output.
                              Falls back to framework_refs if empty.
        gap_score           — 0.0 (no gap) to 1.0 (complete gap); None = unassessed.
        excluded            — Explicitly excluded from compliance scope.
        exclusion_rationale — Reason for exclusion (required when excluded=True).
    """

    control_id: str
    name: str
    framework_refs: list[str]
    last_updated: str  # ISO8601
    version: str
    status: ControlStatus
    # MOCK-BR-001: AI CBOM fields
    framework_mappings: tuple[str, ...] = ()
    gap_score: float | None = None
    excluded: bool = False
    exclusion_rationale: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        # Ensure JSON-serializable types
        d["framework_mappings"] = list(self.framework_mappings)
        return d

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ControlEntry":
        raw = dict(raw)
        raw["status"] = ControlStatus(raw["status"])
        raw["framework_refs"] = list(raw.get("framework_refs", []))
        raw["framework_mappings"] = tuple(raw.get("framework_mappings", []))
        raw["gap_score"] = raw.get("gap_score")
        raw["excluded"] = bool(raw.get("excluded", False))
        raw["exclusion_rationale"] = raw.get("exclusion_rationale")
        return cls(**raw)

    def effective_framework_mappings(self) -> list[str]:
        """
        Return the framework mappings for CBOM output.

        If explicit framework_mappings are set, returns those.
        Otherwise falls back to framework_refs.
        """
        if self.framework_mappings:
            return list(self.framework_mappings)
        return list(self.framework_refs)


@dataclass(frozen=True)
class UpdateReport:
    """
    Summary of a bulk control-inventory update run.

    Fields:
        updated_count      — Number of controls whose status changed.
        needs_review_count — Number of controls now in needs_review state.
        update_log         — Human-readable log entries for each change.
    """

    updated_count: int
    needs_review_count: int
    update_log: list[str]


# ---------------------------------------------------------------------------
# ControlInventoryStore
# ---------------------------------------------------------------------------


class ControlInventoryStore:
    """
    Persistent store for ControlEntry records.

    Persists to runtime/data/control_inventory.json.
    Thread-safety: not guaranteed — single-process use only.
    """

    def __init__(self, data_path: Path = _DEFAULT_INVENTORY_PATH) -> None:
        self._path = data_path
        self._records: dict[str, dict[str, Any]] = {}
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_control(self, entry: ControlEntry) -> None:
        """Add or overwrite a ControlEntry in the store."""
        self._records[entry.control_id] = entry.to_dict()
        self._save()

    def get_control(self, control_id: str) -> ControlEntry:
        """
        Return the ControlEntry for control_id.

        Raises:
            ControlNotFoundError: if control_id does not exist.
        """
        raw = self._records.get(control_id)
        if raw is None:
            raise ControlNotFoundError(
                f"control_id not found in inventory: {control_id!r}"
            )
        return ControlEntry.from_dict(raw)

    def list_by_framework(self, framework_id: str) -> list[ControlEntry]:
        """
        Return all controls that reference framework_id, sorted by control_id.
        """
        results = [
            ControlEntry.from_dict(r)
            for r in self._records.values()
            if framework_id in r.get("framework_refs", [])
        ]
        return sorted(results, key=lambda e: e.control_id)

    def mark_needs_review(self, control_id: str) -> ControlEntry:
        """
        Set a control's status to needs_review and update last_updated timestamp.

        Raises:
            ControlNotFoundError: if control_id does not exist.
        """
        raw = self._records.get(control_id)
        if raw is None:
            raise ControlNotFoundError(
                f"control_id not found in inventory: {control_id!r}"
            )
        updated = dict(raw)
        updated["status"] = ControlStatus.needs_review.value
        updated["last_updated"] = datetime.now(timezone.utc).isoformat()
        self._records[control_id] = updated
        self._save()
        return ControlEntry.from_dict(updated)

    def list_all(self) -> list[ControlEntry]:
        """Return all controls sorted by control_id."""
        return sorted(
            (ControlEntry.from_dict(r) for r in self._records.values()),
            key=lambda e: e.control_id,
        )

    def generate_ai_cbom(self) -> list[dict[str, Any]]:
        """
        Iterate all controls and return CBOM-formatted entries with framework
        mappings, gap scores, and exclusions.

        Manual override fields (gap_score, excluded, exclusion_rationale) are
        flagged via a ``manual_overrides`` list in each entry.

        Returns:
            List of dicts, each representing a control in CBOM format.
        """
        entries: list[dict[str, Any]] = []
        for ctrl in self.list_all():
            manual_overrides: list[str] = []
            if ctrl.gap_score is not None:
                manual_overrides.append("gap_score")
            if ctrl.excluded:
                manual_overrides.append("excluded")
            if ctrl.exclusion_rationale is not None:
                manual_overrides.append("exclusion_rationale")

            entry: dict[str, Any] = {
                "control_id": ctrl.control_id,
                "name": ctrl.name,
                "framework_mappings": ctrl.effective_framework_mappings(),
                "status": ctrl.status.value,
                "gap_score": ctrl.gap_score,
                "excluded": ctrl.excluded,
                "last_updated": ctrl.last_updated,
            }
            if ctrl.exclusion_rationale is not None:
                entry["exclusion_rationale"] = ctrl.exclusion_rationale
            if manual_overrides:
                entry["manual_overrides"] = manual_overrides

            entries.append(entry)

        return entries

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._records = raw.get("controls", {})
        except (json.JSONDecodeError, KeyError):
            pass

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"controls": self._records}
        self._path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )


# ---------------------------------------------------------------------------
# ControlInventoryUpdater
# ---------------------------------------------------------------------------


class ControlInventoryUpdater:
    """
    Reacts to regulatory framework changes and keeps the control inventory
    consistent.

    Constructor args:
        store: ControlInventoryStore instance.
    """

    def __init__(self, store: ControlInventoryStore) -> None:
        self._store = store

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def on_framework_update(
        self,
        framework_id: str,
        change_type: str,
    ) -> list[str]:
        """
        Identify controls linked to framework_id that need review.

        For change_type "minor" the controls are flagged as needs_review.
        For change_type "major" or "deprecated" all linked controls are flagged.
        For change_type "patch" no controls are flagged (informational only).

        Args:
            framework_id: Regulatory framework that was updated.
            change_type:  One of "patch", "minor", "major", "deprecated".

        Returns:
            List of control_ids that were flagged as needs_review.
        """
        if change_type == "patch":
            return []

        linked = self._store.list_by_framework(framework_id)
        flagged: list[str] = []

        for entry in linked:
            if entry.status != ControlStatus.deprecated:
                self._store.mark_needs_review(entry.control_id)
                flagged.append(entry.control_id)

        return flagged

    def auto_update_inventory(
        self,
        framework_id: str,
        updated_controls: dict[str, Any],
    ) -> UpdateReport:
        """
        Apply a batch of control updates for a given framework.

        For each control_id in updated_controls:
          - If the control exists: update name, version, last_updated, and
            (optionally) status from the supplied dict; persist.
          - If the control does not exist: create a new ControlEntry with
            status "active" and persist it.

        Args:
            framework_id:     Framework context for the update batch.
            updated_controls: Mapping of control_id → partial ControlEntry dict.
                              Recognised keys: name, version, status,
                              framework_refs.  Missing keys retain their current
                              value (or sensible defaults for new controls).

        Returns:
            UpdateReport summarising the run.
        """
        log: list[str] = []
        needs_review_count = 0
        now_str = datetime.now(timezone.utc).isoformat()

        for control_id, patch in updated_controls.items():
            try:
                existing = self._store.get_control(control_id)
                # Merge patch onto existing record
                new_status_raw = patch.get("status", existing.status.value)
                new_status = ControlStatus(new_status_raw)
                updated_entry = ControlEntry(
                    control_id=control_id,
                    name=patch.get("name", existing.name),
                    framework_refs=patch.get("framework_refs", existing.framework_refs),
                    last_updated=now_str,
                    version=patch.get("version", existing.version),
                    status=new_status,
                )
                self._store.add_control(updated_entry)
                action = "updated"
            except ControlNotFoundError:
                # Create new control
                refs = patch.get("framework_refs", [framework_id])
                new_status = ControlStatus(patch.get("status", ControlStatus.active.value))
                new_entry = ControlEntry(
                    control_id=control_id,
                    name=patch.get("name", control_id),
                    framework_refs=refs,
                    last_updated=now_str,
                    version=patch.get("version", "1.0.0"),
                    status=new_status,
                )
                self._store.add_control(new_entry)
                action = "created"

            log.append(f"{action}: {control_id}")
            if new_status == ControlStatus.needs_review:
                needs_review_count += 1

        return UpdateReport(
            updated_count=len(updated_controls),
            needs_review_count=needs_review_count,
            update_log=log,
        )
