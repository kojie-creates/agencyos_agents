"""Cluster 5b shared append-only JSONL store.

See docs/architecture/cluster_5b_governance_resilience.md section 2.1.

Three writer/reader pairs:
- mode transitions       (WQ-UNI-3293)
- diagnostic reports     (WQ-UNI-3294)
- learning receipts      (WQ-UNI-3295)

Mirrors cluster 5a precedent only as design guidance; this module does NOT
import from cluster 5a. Paths are dependency-injectable; defaults live under
``runtime_state/governance_resilience/``.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Iterator


_DEFAULT_BASE = Path("runtime_state/governance_resilience")
_MODE_FILE = "mode.jsonl"
_DIAGNOSTIC_FILE = "diagnostics.jsonl"
_LEARNING_FILE = "learning_receipts.jsonl"
_REFLECTION_FILE = "reflection_results.jsonl"

_LOCK = threading.Lock()


class ResilienceStore:
    """Append-only JSONL substrate for cluster 5b modules."""

    def __init__(self, base_path: Path | str | None = None) -> None:
        self.base_path = Path(base_path) if base_path is not None else _DEFAULT_BASE

    # ------------------------------------------------------------------ paths
    @property
    def mode_path(self) -> Path:
        return self.base_path / _MODE_FILE

    @property
    def diagnostic_path(self) -> Path:
        return self.base_path / _DIAGNOSTIC_FILE

    @property
    def learning_path(self) -> Path:
        return self.base_path / _LEARNING_FILE

    @property
    def reflection_path(self) -> Path:
        return self.base_path / _REFLECTION_FILE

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
    def append_transition(self, payload: dict[str, Any]) -> None:
        """Append a mode transition record (WQ-UNI-3293)."""
        self._append(self.mode_path, payload)

    def append_diagnostic_report(self, payload: dict[str, Any]) -> None:
        """Append a diagnostic report record (WQ-UNI-3294)."""
        self._append(self.diagnostic_path, payload)

    def append_learning_receipt(self, payload: dict[str, Any]) -> None:
        """Append a learning lifecycle receipt record (WQ-UNI-3295)."""
        self._append(self.learning_path, payload)

    # ------------------------------------------------------------------ readers
    def iter_transitions(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.mode_path)

    def iter_diagnostic_reports(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.diagnostic_path)

    def iter_learning_receipts(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.learning_path)


    # ------------------------------------------------------------------ reflection results (WQ-UNI-3384)
    def append_reflection_result(self, payload: dict[str, Any]) -> None:
        """Append a reflection gate result record (WQ-UNI-3384)."""
        self._append(self.reflection_path, payload)

    def iter_reflection_results(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.reflection_path)


def get_default_store() -> ResilienceStore:
    return ResilienceStore()
