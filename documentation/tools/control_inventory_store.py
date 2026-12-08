"""
Control Inventory Store — WQ-UNI-024.

Thread-safe, append-only governance store for control inventory.
Updates create new version files; existing entries are never mutated.

Validation:
    - All updates must pass external_origin_grounding validation
    - Provenance must contain at least one external source
    - External sources start with "external:" or are valid URLs

Usage:
    from tools.control_inventory_store import GovernanceControlInventoryStore

    store = GovernanceControlInventoryStore()
    store.add_control({...})
    control = store.get_control("CTRL-001")
    history = store.get_history("CTRL-001")
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml

from context.governance.control_inventory.control_inventory_schema import (
    ControlEntry,
    validate_control_entry,
)

# Path to control inventory directory
CONTROL_INVENTORY_DIR = (
    Path(__file__).parent.parent / "context" / "governance" / "control_inventory"
)

# Regex for URL detection
URL_PATTERN = re.compile(r"^https?://")

SCHEMA_VERSION = "1.0.0"


class GovernanceControlInventoryStore:
    """
    Thread-safe, append-only governance store for control inventory.

    Supports:
    - Load inventory from YAML files in control_inventory/
    - Add new controls (version incremented)
    - Update existing controls (append-only, creates new version file)
    - Get latest version of a control
    - List all latest-version controls
    - Get full version history for a control

    All updates are validated for external_origin_grounding before persisting.
    """

    def __init__(self, inventory_dir: Optional[str | Path] = None) -> None:
        self._inventory_dir = (
            Path(inventory_dir) if inventory_dir else CONTROL_INVENTORY_DIR
        )
        self._lock = threading.Lock()
        self._controls: dict[str, list[ControlEntry]] = (
            {}
        )  # control_id -> list of versions
        self._latest_version: dict[str, int] = {}  # control_id -> version number
        self._current_inventory_version: int = 1
        self._load()

    # ---------------------------------------------------------------------- #
    # Persistence
    # ---------------------------------------------------------------------- #

    def _load(self) -> None:
        """Load all inventory versions from YAML files."""
        if not self._inventory_dir.exists():
            self._inventory_dir.mkdir(parents=True, exist_ok=True)
            self._controls = {}
            self._latest_version = {}
            self._current_inventory_version = 1
            return

        # Find all inventory_v{N}.yaml files
        inventory_files = sorted(
            self._inventory_dir.glob("inventory_v*.yaml"),
            key=lambda p: int(re.search(r"inventory_v(\d+)\.yaml", p.name).group(1)),
        )

        if not inventory_files:
            self._controls = {}
            self._latest_version = {}
            self._current_inventory_version = 1
            return

        # Parse each file
        all_entries: list[ControlEntry] = []
        max_inventory_version = 1

        for inv_file in inventory_files:
            version_match = re.search(r"inventory_v(\d+)\.yaml", inv_file.name)
            if version_match:
                file_version = int(version_match.group(1))
                max_inventory_version = max(max_inventory_version, file_version)

            with open(inv_file, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh)

            if not data or "controls" not in data:
                continue

            for ctrl in data.get("controls", []):
                entry = ControlEntry.from_dict(ctrl)
                all_entries.append(entry)

        # Build version index
        self._controls = {}
        for entry in all_entries:
            if entry.control_id not in self._controls:
                self._controls[entry.control_id] = []
            self._controls[entry.control_id].append(entry)

        # Track latest version per control
        self._latest_version = {}
        for ctrl_id, versions in self._controls.items():
            # Sort by version number extracted from version string
            versioned = sorted(versions, key=lambda e: self._parse_version(e.version))
            self._controls[ctrl_id] = versioned
            self._latest_version[ctrl_id] = len(versioned)

        self._current_inventory_version = max_inventory_version

    def _parse_version(self, version_str: str) -> tuple:
        """Parse a semantic version string into comparable tuple."""
        parts = version_str.lstrip("v").split(".")
        return tuple(int(p) for p in parts if p.isdigit())

    def _save_version(self, inventory_version: int) -> None:
        """Save current state to a new inventory version file."""
        version_file = self._inventory_dir / f"inventory_v{inventory_version}.yaml"

        all_controls = []
        for ctrl_id, versions in self._controls.items():
            for entry in versions:
                all_controls.append(entry.to_dict())

        data = {
            "schema_version": SCHEMA_VERSION,
            "inventory_version": str(inventory_version),
            "last_updated": self._utc_now(),
            "controls": all_controls,
        }

        with open(version_file, "w", encoding="utf-8") as fh:
            yaml.dump(
                data, fh, default_flow_style=False, sort_keys=False, allow_unicode=True
            )

    def _save(self) -> None:
        """Save current state (creates new version file)."""
        self._current_inventory_version += 1
        self._save_version(self._current_inventory_version)

    # ---------------------------------------------------------------------- #
    # Validation
    # ---------------------------------------------------------------------- #

    def _validate_external_origin_grounding(
        self, control_data: dict
    ) -> tuple[bool, str]:
        """
        Validate that control has external origin grounding via provenance.

        External provenance sources:
        - Start with "external:" prefix
        - Are valid URLs (http:// or https://)

        Returns (is_valid, error_message).
        """
        provenance = control_data.get("provenance", [])

        if not provenance:
            return False, "provenance must contain at least one source"

        has_external = False
        for source in provenance:
            if isinstance(source, str):
                if source.startswith("external:") or URL_PATTERN.match(source):
                    has_external = True
                    break

        if not has_external:
            return (
                False,
                "provenance must contain at least one external source (external: prefix or URL)",
            )

        return True, ""

    # ---------------------------------------------------------------------- #
    # Public API
    # ---------------------------------------------------------------------- #

    def add_control(self, control_dict: dict) -> tuple[bool, str]:
        """
        Add a new control to the inventory.

        Args:
            control_dict: Dictionary with control fields (see schema)

        Returns:
            (success, error_message)
        """
        # Validate structure
        valid, err = validate_control_entry(control_dict)
        if not valid:
            return False, f"Invalid control entry: {err}"

        # Validate external origin grounding
        valid, err = self._validate_external_origin_grounding(control_dict)
        if not valid:
            return False, f"Validation failed: {err}"

        control_id = control_dict["control_id"]

        with self._lock:
            if control_id in self._controls:
                return (
                    False,
                    f"Control {control_id} already exists. Use update_control() instead.",
                )

            # Create entry
            entry = ControlEntry.from_dict(control_dict)
            self._controls[control_id] = [entry]
            self._latest_version[control_id] = 1
            self._save()

        return True, ""

    def update_control(self, control_id: str, updates: dict) -> tuple[bool, str]:
        """
        Update an existing control (append-only, creates new version).

        Args:
            control_id: ID of control to update
            updates: Dictionary of fields to update

        Returns:
            (success, error_message)
        """
        # Validate external origin grounding on the update
        valid, err = self._validate_external_origin_grounding(updates)
        if not valid:
            return False, f"Validation failed: {err}"

        with self._lock:
            if control_id not in self._controls:
                return False, f"Control {control_id} not found"

            # Get current latest entry
            current_versions = self._controls[control_id]
            latest = current_versions[-1]

            # Increment version
            old_parts = self._parse_version(latest.version)
            new_parts = (*old_parts[:-1], old_parts[-1] + 1)
            new_version = "v" + ".".join(str(p) for p in new_parts)

            # Build new entry
            updated_data = latest.to_dict()
            updated_data.update(updates)
            updated_data["version"] = new_version
            updated_data["updated_at"] = self._utc_now()
            # Preserve created_at from original
            updated_data["created_at"] = latest.created_at

            # Validate updated entry
            valid, err = validate_control_entry(updated_data)
            if not valid:
                return False, f"Invalid updated control: {err}"

            # Append new version (append-only)
            new_entry = ControlEntry.from_dict(updated_data)
            self._controls[control_id].append(new_entry)
            self._latest_version[control_id] = len(self._controls[control_id])
            self._save()

        return True, ""

    def get_control(self, control_id: str) -> Optional[dict]:
        """
        Get the latest version of a control.

        Args:
            control_id: ID of control to retrieve

        Returns:
            Control dictionary or None if not found
        """
        with self._lock:
            if control_id not in self._controls:
                return None
            versions = self._controls[control_id]
            return versions[-1].to_dict()

    def list_controls(self) -> list[dict]:
        """
        List all latest-version controls.

        Returns:
            List of control dictionaries (latest version only)
        """
        with self._lock:
            result = []
            for ctrl_id, versions in self._controls.items():
                result.append(versions[-1].to_dict())
            return result

    def get_history(self, control_id: str) -> list[dict]:
        """
        Get all versions of a control.

        Args:
            control_id: ID of control

        Returns:
            List of control dictionaries (all versions, oldest first)
        """
        with self._lock:
            if control_id not in self._controls:
                return []
            return [v.to_dict() for v in self._controls[control_id]]

    # ---------------------------------------------------------------------- #
    # Helpers
    # ---------------------------------------------------------------------- #

    @staticmethod
    def _utc_now() -> str:
        """Return current UTC time in ISO8601 format."""
        return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- #
# Module-level convenience functions
# --------------------------------------------------------------------------- #

_DEFAULT_STORE: Optional[GovernanceControlInventoryStore] = None
_DEFAULT_STORE_LOCK = threading.Lock()


def get_default_store() -> GovernanceControlInventoryStore:
    """Get or create the default store instance."""
    global _DEFAULT_STORE
    with _DEFAULT_STORE_LOCK:
        if _DEFAULT_STORE is None:
            _DEFAULT_STORE = GovernanceControlInventoryStore()
        return _DEFAULT_STORE


def add_control(control_dict: dict) -> tuple[bool, str]:
    """Convenience function: add a control using default store."""
    return get_default_store().add_control(control_dict)


def update_control(control_id: str, updates: dict) -> tuple[bool, str]:
    """Convenience function: update a control using default store."""
    return get_default_store().update_control(control_id, updates)


def get_control(control_id: str) -> Optional[dict]:
    """Convenience function: get a control using default store."""
    return get_default_store().get_control(control_id)


def list_controls() -> list[dict]:
    """Convenience function: list all controls using default store."""
    return get_default_store().list_controls()


def get_history(control_id: str) -> list[dict]:
    """Convenience function: get control history using default store."""
    return get_default_store().get_history(control_id)
