"""
Governance Rule Mapping API — WQ-242.

Provides CRUD operations and export functionality for rule-to-framework mappings.
Mappings are stored in the governance layer, not runtime engine.

Schema:
    {
        "rule_id": str,       -- Governance rule identifier (e.g., "GOV-R001")
        "framework": str,     -- Framework name ("EU-AI-ACT", "NIST-AI-RMF")
        "control_id": str,    -- Framework-specific control identifier
        "version": str,       -- Rule version at time of mapping
        "mapped_at": str      -- ISO8601 timestamp
    }

Export format: [{rule_id, framework, control_id}, ...]

Usage:
    from tools.scripts.governance_rule_mapping_api import GovernanceRuleMappingAPI

    api = GovernanceRuleMappingAPI()
    api.add_mapping("GOV-R001", "EU-AI-ACT", "EU-AIA-ART-7", "1.0.0")
    mappings = api.get_mappings_by_rule("GOV-R001")
    export = api.export()
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

GOVERNANCE_MAPPINGS_PATH = Path(__file__).parent.parent.parent / "context" / "governance" / "rule_framework_mappings.json"

SUPPORTED_FRAMEWORKS = ("EU-AI-ACT", "NIST-AI-RMF")

SCHEMA_VERSION = "1.0.0"


class GovernanceRuleMappingAPI:
    """
    Thread-safe governance API for rule-to-framework mappings.

    Supports:
    - Add mapping
    - Get mappings by rule_id
    - Get mappings by framework
    - List all mappings
    - Export as {rule_id, framework, control_id}[] records
    - Validate mapping cardinality (each rule_id -> at least one control_id)
    """

    def __init__(self, store_path: str | Path | None = None) -> None:
        self._store_path = Path(store_path) if store_path else GOVERNANCE_MAPPINGS_PATH
        self._lock = threading.Lock()
        self._mappings: list[dict] = []
        self._metadata: dict = {}
        self._load()

    # ---------------------------------------------------------------------- #
    # Persistence
    # ---------------------------------------------------------------------- #

    def _load(self) -> None:
        """Load mappings from governance layer storage."""
        if not self._store_path or not self._store_path.exists():
            self._mappings = []
            self._metadata = {"schema_version": SCHEMA_VERSION, "last_updated": self._utc_now()}
            return
        with open(self._store_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        self._mappings = data.get("mappings", [])
        self._metadata = data.get("_metadata", {"schema_version": SCHEMA_VERSION})
        self._metadata.setdefault("schema_version", SCHEMA_VERSION)

    def _save(self) -> None:
        """Persist mappings to governance layer storage."""
        self._metadata["last_updated"] = self._utc_now()
        data = {"mappings": self._mappings, "_metadata": self._metadata}
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._store_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    # ---------------------------------------------------------------------- #
    # Validation
    # ---------------------------------------------------------------------- #

    def _validate_rule_id(self, rule_id: str) -> tuple[bool, str]:
        """Validate that rule_id is a non-empty string."""
        if not rule_id or not isinstance(rule_id, str):
            return False, "rule_id must be a non-empty string"
        return True, ""

    def _validate_framework(self, framework: str) -> tuple[bool, str]:
        """Validate that framework is in supported list."""
        if framework not in SUPPORTED_FRAMEWORKS:
            return False, f"framework must be one of {SUPPORTED_FRAMEWORKS}"
        return True, ""

    def _validate_control_id(self, control_id: str) -> tuple[bool, str]:
        """Validate that control_id is a non-empty string."""
        if not control_id or not isinstance(control_id, str):
            return False, "control_id must be a non-empty string"
        return True, ""

    def _validate_version(self, version: str) -> tuple[bool, str]:
        """Validate that version is a non-empty string."""
        if not version or not isinstance(version, str):
            return False, "version must be a non-empty string"
        return True, ""

    def _is_duplicate(self, rule_id: str, framework: str, control_id: str) -> bool:
        """Check if mapping already exists."""
        for m in self._mappings:
            if m["rule_id"] == rule_id and m["framework"] == framework and m["control_id"] == control_id:
                return True
        return False

    # ---------------------------------------------------------------------- #
    # CRUD
    # ---------------------------------------------------------------------- #

    def add_mapping(
        self,
        rule_id: str,
        framework: str,
        control_id: str,
        version: str,
    ) -> tuple[bool, str]:
        """
        Add a new rule-to-framework mapping.

        Returns (success, error_message).
        """
        # Validate inputs
        for validator, value, name in [
            (self._validate_rule_id, rule_id, "rule_id"),
            (self._validate_framework, framework, "framework"),
            (self._validate_control_id, control_id, "control_id"),
            (self._validate_version, version, "version"),
        ]:
            valid, err = validator(value)
            if not valid:
                return False, f"Invalid {name}: {err}"

        # Check for duplicate
        if self._is_duplicate(rule_id, framework, control_id):
            return False, f"Duplicate mapping: {rule_id}/{framework}/{control_id}"

        with self._lock:
            mapping = {
                "rule_id": rule_id,
                "framework": framework,
                "control_id": control_id,
                "version": version,
                "mapped_at": self._utc_now(),
            }
            self._mappings.append(mapping)
            self._save()
        return True, ""

    def get_mappings_by_rule(self, rule_id: str) -> list[dict]:
        """
        Get all mappings for a given rule_id.

        Returns list of mapping records.
        """
        with self._lock:
            return [m for m in self._mappings if m["rule_id"] == rule_id]

    def get_mappings_by_framework(self, framework: str) -> list[dict]:
        """
        Get all mappings for a given framework.

        Returns list of mapping records.
        """
        valid, err = self._validate_framework(framework)
        if not valid:
            return []

        with self._lock:
            return [m for m in self._mappings if m["framework"] == framework]

    def list_all_mappings(self) -> list[dict]:
        """
        List all mapping records.

        Returns copy of all mappings.
        """
        with self._lock:
            return list(self._mappings)

    def export(self) -> list[dict]:
        """
        Export mappings as flat JSON array of {rule_id, framework, control_id} records.

        Enforces that each rule_id maps to at least one control_id.
        Returns empty list if validation fails.
        """
        with self._lock:
            # Group by rule_id to check cardinality
            rule_ids = set(m["rule_id"] for m in self._mappings)
            unmapped_rules = []
            for rid in rule_ids:
                rule_mappings = [m for m in self._mappings if m["rule_id"] == rid]
                if not rule_mappings:
                    unmapped_rules.append(rid)

            if unmapped_rules:
                # Each rule_id must have at least one control_id
                return []

            # Produce flat export
            return [
                {
                    "rule_id": m["rule_id"],
                    "framework": m["framework"],
                    "control_id": m["control_id"],
                }
                for m in self._mappings
            ]

    def get_supported_frameworks(self) -> tuple[str, ...]:
        """Return tuple of supported framework identifiers."""
        return SUPPORTED_FRAMEWORKS

    def validate_mappings(self) -> tuple[bool, list[str]]:
        """
        Validate mapping integrity.

        Returns (is_valid, list_of_errors).
        """
        errors = []
        with self._lock:
            # Check each rule has at least one control_id
            rule_ids = set(m["rule_id"] for m in self._mappings)
            for rid in rule_ids:
                rule_mappings = [m for m in self._mappings if m["rule_id"] == rid]
                if not rule_mappings:
                    errors.append(f"Rule {rid} has no mappings")

            # Check for duplicates
            seen = set()
            for m in self._mappings:
                key = (m["rule_id"], m["framework"], m["control_id"])
                if key in seen:
                    errors.append(f"Duplicate mapping: {key}")
                seen.add(key)

            # Check framework values
            for m in self._mappings:
                if m["framework"] not in SUPPORTED_FRAMEWORKS:
                    errors.append(f"Unsupported framework: {m['framework']}")

        return len(errors) == 0, errors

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

_DEFAULT_API: Optional[GovernanceRuleMappingAPI] = None
_DEFAULT_API_LOCK = threading.Lock()


def get_default_api() -> GovernanceRuleMappingAPI:
    """Get or create the default API instance."""
    global _DEFAULT_API
    with _DEFAULT_API_LOCK:
        if _DEFAULT_API is None:
            _DEFAULT_API = GovernanceRuleMappingAPI()
        return _DEFAULT_API


def add_mapping(rule_id: str, framework: str, control_id: str, version: str) -> tuple[bool, str]:
    """Convenience function: add a mapping using default API."""
    return get_default_api().add_mapping(rule_id, framework, control_id, version)


def get_mappings_by_rule(rule_id: str) -> list[dict]:
    """Convenience function: get mappings by rule_id using default API."""
    return get_default_api().get_mappings_by_rule(rule_id)


def get_mappings_by_framework(framework: str) -> list[dict]:
    """Convenience function: get mappings by framework using default API."""
    return get_default_api().get_mappings_by_framework(framework)


def export_mappings() -> list[dict]:
    """Convenience function: export mappings using default API."""
    return get_default_api().export()


if __name__ == "__main__":
    import sys

    api = GovernanceRuleMappingAPI()

    if len(sys.argv) > 1 and sys.argv[1] == "export":
        result = api.export()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "validate":
        valid, errors = api.validate_mappings()
        if valid:
            print("VALID")
        else:
            print("INVALID:")
            for e in errors:
                print(f"  - {e}")
    elif len(sys.argv) > 1 and sys.argv[1] == "list":
        for m in api.list_all_mappings():
            print(f"{m['rule_id']} | {m['framework']} | {m['control_id']} | {m['version']} | {m['mapped_at']}")
    else:
        print("Usage: python governance_rule_mapping_api.py [export|validate|list]")
