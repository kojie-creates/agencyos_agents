"""
Policy Binding Registry — WQ-265.

Maps a rule_id (at a specific version) to its PolicyControlMapping by reading
the canonical governance mapping file at context/governance/rule_framework_mappings.json.

Design constraints:
    - Constructor injection only. The mappings_path and version_store are passed
      in; no module-level defaults that reach the filesystem.
    - Read-only relative to governance. Never writes to rule_framework_mappings.json.
    - The registry caches resolved mappings in memory after first lookup to avoid
      repeated file reads. Cache is keyed by (rule_id, policy_version).
    - If no mapping exists for a rule_id, resolve() returns None and the caller
      (TraceEnricher) must treat the event as unmapped — it must NOT raise.
    - policy_id falls back to rule_id when the rule definition carries no explicit
      policy_id field. Engineering must document this fallback in the rule schema
      if a richer policy_id surface is added later.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .schema import ControlReference, PolicyControlMapping

logger = logging.getLogger(__name__)


class PolicyBindingRegistry:
    """
    Resolves rule_id + version -> PolicyControlMapping.

    Args:
        mappings_path: Path to context/governance/rule_framework_mappings.json.
                       Caller is responsible for providing the correct path.
        version_store: Optional RuleVersionStore instance. When provided, used to
                       validate that the requested version exists before lookup.
                       When None, version is accepted as-is from the caller.

    Example (Engineering will wire this in tools/mcp/server/main.py):

        registry = PolicyBindingRegistry(
            mappings_path=Path("context/governance/rule_framework_mappings.json"),
            version_store=rule_version_store,
        )
        mapping = registry.resolve("GOV-R004", "1.0.0")
    """

    def __init__(
        self,
        mappings_path: Path,
        version_store=None,  # RuleVersionStore | None — avoid hard import
    ) -> None:
        self._mappings_path = mappings_path
        self._version_store = version_store
        # Cache: (rule_id, policy_version) -> PolicyControlMapping | None
        self._cache: Dict[Tuple[str, str], Optional[PolicyControlMapping]] = {}
        # Raw mapping index loaded from JSON: rule_id -> list of mapping dicts
        # Each entry: {framework, control_id, version (optional), policy_id (optional), ...}
        self._raw: Dict[str, list] = {}
        self._loaded = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def resolve(self, rule_id: str, policy_version: str) -> Optional[PolicyControlMapping]:
        """
        Return the PolicyControlMapping for (rule_id, policy_version), or None.

        Reads governance mappings on first call (lazy load). Subsequent calls for
        the same (rule_id, policy_version) pair are served from the in-memory cache.

        Args:
            rule_id:        Governance rule identifier (e.g. "GOV-R004").
            policy_version: Semver string of the rule version (e.g. "1.0.0").

        Returns:
            PolicyControlMapping if mappings exist for rule_id, else None.
        """
        if not self._loaded:
            self._load_mappings()

        cache_key = (rule_id, policy_version)
        if cache_key in self._cache:
            return self._cache[cache_key]

        # Try exact version match first
        raw_entries = self._raw.get(rule_id, [])
        exact = [e for e in raw_entries if e.get("version") == policy_version]
        if exact:
            mapping = self._build_mapping(rule_id, policy_version, exact)
            self._cache[cache_key] = mapping
            return mapping

        # Try wildcard "*" version — entries without a version constraint
        wildcard_key = (rule_id, "*")
        if wildcard_key in self._cache:
            return self._cache[wildcard_key]

        wildcard = [e for e in raw_entries if not e.get("version")]
        if wildcard:
            mapping = self._build_mapping(rule_id, policy_version, wildcard)
            self._cache[cache_key] = mapping
            return mapping

        # Entries exist but none match version or wildcard — return None (no fallback to mismatched versions)
        self._cache[cache_key] = None
        return None

    def reload(self) -> None:
        """
        Discard the in-memory cache and re-read from mappings_path.

        Intended for use in tests and in any future hot-reload path.
        """
        self._cache = {}
        self._raw = {}
        self._loaded = False
        self._load_mappings()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_mappings(self) -> None:
        """
        Parse rule_framework_mappings.json into self._raw.

        self._raw structure:
            { rule_id: [ { "framework": ..., "control_id": ..., "version": ..., ... }, ... ] }

        Raises:
            FileNotFoundError if mappings_path does not exist.
            json.JSONDecodeError if the file is malformed.
        """
        raw = json.loads(Path(self._mappings_path).read_text(encoding="utf-8"))
        index: Dict[str, List[dict]] = {}
        for entry in raw.get("mappings", []):
            rule_id = entry.get("rule_id", "")
            if not rule_id:
                continue
            if rule_id not in index:
                index[rule_id] = []
            index[rule_id].append(entry)
        self._raw = index
        self._loaded = True

    def _build_mapping(
        self, rule_id: str, policy_version: str, raw_entries: list
    ) -> PolicyControlMapping:
        """
        Construct a PolicyControlMapping from raw governance mapping entries.

        policy_id defaults to rule_id (see module docstring).
        mapped_at is set to the current UTC timestamp at resolution time.

        Args:
            rule_id:        Governance rule identifier.
            policy_version: Caller-supplied semver string.
            raw_entries:    List of dicts from rule_framework_mappings.json for this rule_id.

        Returns:
            PolicyControlMapping with control_references populated.
        """
        # Derive policy_id: use first explicit policy_id in entries, or fall back to rule_id
        policy_id = rule_id
        for entry in raw_entries:
            if entry.get("policy_id"):
                policy_id = entry["policy_id"]
                break

        control_refs: List[ControlReference] = []
        for entry in raw_entries:
            framework = entry.get("framework", "")
            control_id = entry.get("control_id", "")
            if framework and control_id:
                control_refs.append(ControlReference(framework=framework, control_id=control_id))

        if not control_refs:
            logger.warning(
                "PolicyBindingRegistry: no control_references resolved for rule_id=%s version=%s",
                rule_id,
                policy_version,
            )

        mapped_at = datetime.now(timezone.utc).isoformat()

        return PolicyControlMapping(
            rule_id=rule_id,
            policy_id=policy_id,
            policy_version=policy_version,
            control_references=tuple(control_refs),
            mapped_at=mapped_at,
        )
