"""Cluster 5c shared append-only JSONL store.

See docs/architecture/cluster_5c_memory_archival.md section 2.1.

Writer/reader pairs:
- pattern memory entries     (WQ-UNI-3290)
- alert receipts             (WQ-UNI-3290)
- archive index entries      (WQ-UNI-3297)
- restore receipts           (WQ-UNI-3297)

Also exposes a gzip archive helper for 3297 receipt archival. Mirrors the
``runtime/governance/resilience/store.py`` precedent (cluster 5b); this
module does NOT import from cluster 5b. Paths are dependency-injectable;
defaults live under ``runtime_state/governance_infrastructure/``.
"""
from __future__ import annotations

import gzip
import json
import threading
from pathlib import Path
from typing import Any, Iterable, Iterator


_DEFAULT_BASE = Path("runtime_state/governance_infrastructure")
_MEMORY_FILE = "memory.jsonl"
_MEMORY_ALERTS_FILE = "memory_alerts.jsonl"
_ARCHIVE_INDEX_FILE = "archive_index.jsonl"
_RESTORES_FILE = "restores.jsonl"
_ARCHIVES_DIR = "archives"

_LOCK = threading.Lock()


class InfrastructureStore:
    """Append-only JSONL + gzip archive substrate for cluster 5c modules."""

    def __init__(self, base_path: Path | str | None = None) -> None:
        self.base_path = Path(base_path) if base_path is not None else _DEFAULT_BASE

    # ------------------------------------------------------------------ paths
    @property
    def memory_path(self) -> Path:
        return self.base_path / _MEMORY_FILE

    @property
    def memory_alerts_path(self) -> Path:
        return self.base_path / _MEMORY_ALERTS_FILE

    @property
    def archive_index_path(self) -> Path:
        return self.base_path / _ARCHIVE_INDEX_FILE

    @property
    def restores_path(self) -> Path:
        return self.base_path / _RESTORES_FILE

    @property
    def archives_dir(self) -> Path:
        return self.base_path / _ARCHIVES_DIR

    # ------------------------------------------------------------------ internal
    def _ensure_parent(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, path: Path, payload: dict[str, Any]) -> None:
        self._ensure_parent(path)
        line = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with _LOCK:
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def _iter(self, path: Path) -> Iterator[dict[str, Any]]:
        if not path.exists():
            return
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                yield json.loads(line)

    # ------------------------------------------------------------------ writers
    def append_memory_entry(self, payload: dict[str, Any]) -> None:
        """Append a pattern memory entry record (WQ-UNI-3290)."""
        self._append(self.memory_path, payload)

    def append_memory_alert(self, payload: dict[str, Any]) -> None:
        """Append an alert receipt record (WQ-UNI-3290)."""
        self._append(self.memory_alerts_path, payload)

    def append_archive_index(self, payload: dict[str, Any]) -> None:
        """Append an archive index entry record (WQ-UNI-3297)."""
        self._append(self.archive_index_path, payload)

    def append_restore_receipt(self, payload: dict[str, Any]) -> None:
        """Append a restore receipt record (WQ-UNI-3297)."""
        self._append(self.restores_path, payload)

    # ------------------------------------------------------------------ readers
    def iter_memory_entries(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.memory_path)

    def iter_memory_alerts(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.memory_alerts_path)

    def iter_archive_index(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.archive_index_path)

    def iter_restore_receipts(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.restores_path)

    # ------------------------------------------------------------------ archive helpers (3297)
    def archive_path_for(self, window_key: str) -> Path:
        return self.archives_dir / f"{window_key}.jsonl.gz"

    def manifest_path_for(self, window_key: str) -> Path:
        return self.archives_dir / f"{window_key}.manifest.json"

    def write_gzip_jsonl(self, window_key: str, lines: Iterable[str]) -> Path:
        """Write JSONL lines gzip-compressed to the per-window archive path."""
        path = self.archive_path_for(window_key)
        self._ensure_parent(path)
        with _LOCK:
            with gzip.open(path, "wb") as f:
                for line in lines:
                    f.write((line + "\n").encode("utf-8"))
        return path

    def read_gzip_bytes(self, archive_path: Path | str) -> bytes:
        with open(archive_path, "rb") as f:
            return f.read()


def get_default_store() -> InfrastructureStore:
    return InfrastructureStore()
