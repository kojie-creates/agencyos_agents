"""
Regulatory Framework Store — WQ-258.

Tracks ingested regulatory frameworks and their version history.
Manual ingestion only — no automated pipeline.
# Automated processing: see regulatory_intelligence.py (WQ-UNI-023)
Persists to runtime/data/regulatory_frameworks.json.

WQ-UNI-200: When ingest() receives a version newer than the current version,
it emits a version-change signal that the RegulationAmendmentStore uses to
automatically create a RegulationAmendment record.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "regulatory_frameworks.json"


# WQ-UNI-200: optional callback for version-change emission
# Set via RegulatoryFrameworkStore.set_version_change_callback()
_version_change_callback: Optional[
    Callable[["RegulatoryFramework", "RegulatoryFramework | None"], None]
] = None


@dataclass(frozen=True)
class RegulatoryFramework:
    """A regulatory framework at a specific version."""
    framework_id: str
    name: str
    version: str
    effective_date: str          # ISO8601 date string
    ingested_at: str             # ISO8601 datetime string
    source_url: str | None = None
    expires_at: str | None = None        # ISO8601 date; None means no expiry set (stale by default)
    last_validated_at: str | None = None # ISO8601 datetime of most recent revalidation
    # WQ-328: dispute linkage
    dispute_id: str | None = None         # InterpretationDispute dispute_id that triggered revalidation
    revalidation_triggered_at: str | None = None # ISO8601 datetime when dispute triggered revalidation


@dataclass(frozen=True)
class FrameworkVersion:
    """A version history entry for a regulatory framework."""
    framework_id: str
    version: str
    changelog: str
    ingested_at: str             # ISO8601 datetime string


class RegulatoryFrameworkStore:
    """
    Stores and retrieves regulatory frameworks and their version history.

    Persists to runtime/data/regulatory_frameworks.json.
    Thread-safety: not guaranteed — single-process use only.
    """

    def __init__(self, data_path: Path = _DATA_PATH) -> None:
        self._path = data_path
        self._current: dict[str, dict[str, Any]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest(self, framework: RegulatoryFramework) -> None:
        """
        Add or update a framework entry and append a version history record.

        If the framework_id already exists and the version has changed,
        a new FrameworkVersion entry is appended to the history.
        If the version is the same as current, the current record is
        updated (re-ingest of same version is idempotent except ingested_at).

        WQ-UNI-200: If the version has changed, emit a version-change signal
        via the registered callback (if any) so that RegulationAmendmentStore
        can automatically create a RegulationAmendment record.
        """
        fid = framework.framework_id
        existing_raw = self._current.get(fid)
        existing: RegulatoryFramework | None = (
            RegulatoryFramework(**existing_raw) if existing_raw else None
        )

        version_changed = existing is not None and existing.version != framework.version

        if existing is None or existing.version != framework.version:
            changelog = (
                f"Version changed from {existing.version} to {framework.version}"
                if existing
                else f"Initial ingestion of version {framework.version}"
            )
            version_entry = FrameworkVersion(
                framework_id=fid,
                version=framework.version,
                changelog=changelog,
                ingested_at=framework.ingested_at,
            )
            if fid not in self._history:
                self._history[fid] = []
            self._history[fid].append(asdict(version_entry))

        self._current[fid] = asdict(framework)
        self._save()

        # WQ-UNI-200: signal version change to amendment router
        if version_changed and _version_change_callback is not None:
            _version_change_callback(framework, existing)

    def get_current(self, framework_id: str) -> RegulatoryFramework | None:
        """Return the current framework record, or None if not found."""
        raw = self._current.get(framework_id)
        if raw is None:
            return None
        return RegulatoryFramework(**raw)

    def get_history(self, framework_id: str) -> list[FrameworkVersion]:
        """Return version history for a framework, oldest first."""
        entries = self._history.get(framework_id, [])
        return [FrameworkVersion(**e) for e in entries]

    # ------------------------------------------------------------------
    # WQ-UNI-200: version-change callback (for RegulationAmendmentStore wiring)
    # ------------------------------------------------------------------

    @staticmethod
    def set_version_change_callback(
        callback: Callable[[RegulatoryFramework, RegulatoryFramework | None], None]
    ) -> None:
        """
        Register a callback to be invoked when a framework version changes.

        This is the wiring seam for WQ-UNI-200: connecting RegulatoryFrameworkStore
        to RegulationAmendmentStore so that ingesting a new framework version
        automatically creates a RegulationAmendment record.

        The callback receives (new_framework, old_framework | None).

        Args:
            callback: A callable matching the signature above.
        """
        global _version_change_callback
        _version_change_callback = callback

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._current = raw.get("current", {})
            self._history = raw.get("history", {})
        except (json.JSONDecodeError, KeyError):
            pass

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"current": self._current, "history": self._history}
        self._path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
