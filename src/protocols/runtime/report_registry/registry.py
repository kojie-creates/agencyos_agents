"""
ReportRegistry — WQ-272.

Stores and retrieves ReportRecord entries by report_id.
Persistence: JSON file at runtime_state/report_registry.json.

Design:
  - Thread-unsafe (single-worker FastAPI server, same as causal_trace_log.py).
  - Append-only semantics: existing records are never mutated.
  - Duplicate report_id registration raises ValueError.
  - Missing registry file is treated as an empty registry (auto-created on
    first write).
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.protocols.runtime.report_registry.schema import ReportRecord

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default path resolution (mirrors causal_trace_log.py pattern)
# ---------------------------------------------------------------------------

_REGISTRY_FILENAME = "report_registry.json"


def _default_registry_path() -> Path:
    root = os.environ.get("INNERLIGHT_ROOT", "")
    if root:
        return Path(root) / "runtime_state" / _REGISTRY_FILENAME
    return Path(__file__).resolve().parents[3] / "runtime_state" / _REGISTRY_FILENAME


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------

def _record_to_dict(record: ReportRecord) -> dict[str, Any]:
    """Serialise a ReportRecord to a JSON-compatible dict."""
    d = asdict(record)
    # datetime → ISO8601 string
    d["generated_at"] = record.generated_at.isoformat()
    return d


def _record_from_dict(d: dict[str, Any]) -> ReportRecord:
    """Deserialise a dict (as stored in JSON) back to a ReportRecord."""
    generated_at = d["generated_at"]
    if isinstance(generated_at, str):
        generated_at = datetime.fromisoformat(generated_at)
    return ReportRecord(
        report_id=d["report_id"],
        generated_at=generated_at,
        query_params=d.get("query_params", {}),
        event_log_snapshot_ref=d.get("event_log_snapshot_ref", ""),
        rule_version_set=d.get("rule_version_set", []),
        report_hash=d["report_hash"],
    )


# ---------------------------------------------------------------------------
# ReportRegistry
# ---------------------------------------------------------------------------

class ReportRegistry:
    """
    Persistent store for ReportRecord entries.

    Usage::

        registry = ReportRegistry()           # default path
        registry = ReportRegistry(path)       # injected path (tests / DI)

        registry.register(record)
        record = registry.get("some-report-id")
        all_records = registry.all()

    Constructor injection is used for the storage path so callers (and tests)
    can supply an alternative without touching global state.
    """

    def __init__(self, path: Path | str | None = None) -> None:
        self._path: Path = Path(path) if path is not None else _default_registry_path()
        self._records: dict[str, ReportRecord] = {}
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def register(self, record: ReportRecord) -> None:
        """
        Persist a new ReportRecord.

        Raises:
            ValueError: If a record with the same report_id already exists.
        """
        if record.report_id in self._records:
            raise ValueError(f"ReportRecord already registered: {record.report_id}")
        self._records[record.report_id] = record
        self._save()

    def get(self, report_id: str) -> ReportRecord | None:
        """Return the ReportRecord for report_id, or None if not found."""
        return self._records.get(report_id)

    def all(self) -> list[ReportRecord]:
        """Return all stored records in insertion order."""
        return list(self._records.values())

    def __len__(self) -> int:
        return len(self._records)

    # ------------------------------------------------------------------
    # Internal persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        """Load records from disk into memory.  Missing file → empty registry."""
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            for entry in raw.get("records", []):
                try:
                    rec = _record_from_dict(entry)
                    self._records[rec.report_id] = rec
                except (KeyError, TypeError, ValueError) as exc:
                    logger.warning("Skipping malformed registry entry: %s — %s", entry, exc)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not load report registry from %s: %s", self._path, exc)

    def _save(self) -> None:
        """Write current in-memory records to disk (full rewrite)."""
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            payload: dict[str, Any] = {
                "schema_version": "1.0",
                "records": [_record_to_dict(r) for r in self._records.values()],
            }
            self._path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=True),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.error("Failed to persist report registry to %s: %s", self._path, exc)
