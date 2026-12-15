"""
Regulation Version Binding — WQ-UNI-200.

Declares the authoritative binding between a compliance engine and a specific
source regulation version. This is the anchor that makes drift detection possible:
without an explicit version binding, there is no way to distinguish "engine is
up-to-date with regulation v1.2" from "engine has not been checked since v1.1."

Key constraints:
  - Binding is explicit. An engine is bound to ONE specific version.
    "Current" is NEVER inferred from "latest available regulation."
  - When a new version is bound, the prior binding's is_current=False.
    Prior binding records are preserved for audit.
  - A compliance decision carries the binding in effect at decision time.
    Re-evaluation under a new version produces a NEW decision.

Persistence: runtime/data/regulation_version_bindings.json
Thread-safety: not guaranteed — single-process use only.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Data path
# ---------------------------------------------------------------------------

_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "regulation_version_bindings.json"


# ---------------------------------------------------------------------------
# RegulationVersionBinding — core binding record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegulationVersionBinding:
    """
    Authoritative binding between a compliance engine and a source regulation version.

    This is NOT the same as RegulatoryFramework.expires_at (internal staleness).
    This record declares what OUTSIDE regulation text the engine encodes.

    Parameters
    ----------
    engine_id:
        Unique identifier for the compliance engine, e.g. "eu_ai_act_compliance_v1".
        Must be unique across all engines in the binding store.
    framework_id:
        Regulatory framework this engine targets, e.g. "EU_AI_ACT", "HIPAA", "NIS2".
        Matches RegulatoryFramework.framework_id.
    bound_version:
        The specific version string of the source regulation text this engine encodes.
        E.g. "1.2", "2024-06", "Article-by-article v2".
    bound_effective_date:
        ISO8601 date string (YYYY-MM-DD) of the regulation text the engine encodes.
        This is the effective date of the bound version, not the binding timestamp.
    ingested_at:
        ISO8601 datetime string when this binding was recorded.
    ingested_by:
        Role that performed the binding. Must be a valid role from role_descriptions.
    source_ref:
        Official source URL or citation for the bound regulation version.
        Used for audit traceability to the authoritative regulatory text.
    is_current:
        True for the active binding; False when superseded by a newer binding.
        A binding with is_current=False is preserved for historical audit.
    """

    engine_id: str
    framework_id: str
    bound_version: str
    bound_effective_date: str          # ISO8601 date
    ingested_at: str                   # ISO8601 datetime
    ingested_by: str                   # role: "Architect"
    source_ref: str
    is_current: bool = True

    def version_key(self) -> tuple[str, str]:
        """Unique (framework_id, bound_version) tuple for store lookups."""
        return (self.framework_id, self.bound_version)


# ---------------------------------------------------------------------------
# RegulationVersionBindingStore
# ---------------------------------------------------------------------------

class RegulationVersionBindingStore:
    """
    Stores and retrieves regulation version bindings.

    Enforces that only one binding per engine is current — ingesting a new
    binding for the same engine sets the prior binding's is_current=False.
    All binding versions are preserved in _all_versions for audit traceability.

    Persistence: runtime/data/regulation_version_bindings.json
    Thread-safety: not guaranteed — single-process use only.
    """

    def __init__(self, data_path: Path = _DATA_PATH) -> None:
        self._path = data_path
        # Current binding per engine: engine_id -> raw dict
        self._current_by_engine: dict[str, dict[str, Any]] = {}
        # All binding versions: (framework_id, version) -> raw dict
        self._all_versions: dict[tuple[str, str], dict[str, Any]] = {}
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest(self, binding: RegulationVersionBinding) -> None:
        """
        Add or update a version binding.

        If engine_id already has a current binding, that binding's is_current
        is set to False before the new binding is stored. Both records are
        preserved for audit traceability (current + _all_versions history).

        Args:
            binding: The RegulationVersionBinding to record.
        """
        existing = self._current_by_engine.get(binding.engine_id)

        if existing is not None and existing.get("is_current", False):
            # Mark the prior binding as superseded in both current and history
            existing["is_current"] = False
            prev_key = (binding.framework_id, existing["bound_version"])
            if prev_key in self._all_versions:
                self._all_versions[prev_key]["is_current"] = False

        # Store current
        self._current_by_engine[binding.engine_id] = asdict(binding)
        # Store in version history
        self._all_versions[(binding.framework_id, binding.bound_version)] = asdict(binding)
        self._save()

    def get_current(self, framework_id: str) -> RegulationVersionBinding | None:
        """
        Return the current binding for a framework, if any.

        If multiple engines are bound to the same framework, returns the one
        with is_current=True. If no binding exists for the framework, returns None.

        Args:
            framework_id: The framework identifier.

        Returns:
            The current RegulationVersionBinding, or None.
        """
        for raw in self._current_by_engine.values():
            if raw.get("framework_id") == framework_id and raw.get("is_current", False):
                return RegulationVersionBinding(**raw)
        return None

    def get_engine_binding(self, engine_id: str) -> RegulationVersionBinding | None:
        """
        Return the binding for a specific engine, if any.

        Args:
            engine_id: The engine identifier.

        Returns:
            The RegulationVersionBinding for the engine, or None.
        """
        raw = self._current_by_engine.get(engine_id)
        if raw is None:
            return None
        return RegulationVersionBinding(**raw)

    def get_all_versions(
        self, framework_id: str
    ) -> list[RegulationVersionBinding]:
        """
        Return all recorded binding versions for a framework, oldest first.

        Returns bindings sorted by ingested_at ascending.

        Args:
            framework_id: The framework identifier.

        Returns:
            List of RegulationVersionBinding, oldest first.
        """
        bindings = [
            RegulationVersionBinding(**raw)
            for raw in self._all_versions.values()
            if raw.get("framework_id") == framework_id
        ]
        bindings.sort(key=lambda b: b.ingested_at)
        return bindings

    def bind_engine(
        self,
        engine_id: str,
        framework_id: str,
        bound_version: str,
        bound_effective_date: str,
        ingested_by: str,
        source_ref: str,
    ) -> RegulationVersionBinding:
        """
        Convenience constructor: create and ingest a new binding.

        This is the canonical way to establish a new version binding.

        Args:
            engine_id: Unique engine identifier.
            framework_id: Regulatory framework identifier.
            bound_version: Version string of the regulation text.
            bound_effective_date: ISO8601 date of the regulation text.
            ingested_by: Role performing the binding.
            source_ref: Official source URL or citation.

        Returns:
            The newly created RegulationVersionBinding.
        """
        binding = RegulationVersionBinding(
            engine_id=engine_id,
            framework_id=framework_id,
            bound_version=bound_version,
            bound_effective_date=bound_effective_date,
            ingested_at=datetime.now(timezone.utc).isoformat(),
            ingested_by=ingested_by,
            source_ref=source_ref,
            is_current=True,
        )
        self.ingest(binding)
        return binding

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._current_by_engine = raw.get("current_by_engine", {})
            all_versions_json = raw.get("all_versions", {})
            # Deserialize _all_versions with string keys back to tuple keys
            self._all_versions = {}
            for composite, d in all_versions_json.items():
                parts = composite.split("::", 1)
                if len(parts) == 2:
                    self._all_versions[(parts[0], parts[1])] = d
        except (json.JSONDecodeError, KeyError):
            self._current_by_engine = {}
            self._all_versions = {}

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Serialize _all_versions with string keys for JSON compatibility
        all_versions_json = {
            f"{k[0]}::{k[1]}": v for k, v in self._all_versions.items()
        }
        payload = {
            "current_by_engine": self._current_by_engine,
            "all_versions": all_versions_json,
        }
        self._path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
