"""Cluster 5c shared append-only JSONL store.

See docs/architecture/cluster_5c_review_honesty.md section 2.1.

Three writer/reader pairs:
- explanation receipts        (WQ-UNI-3292)
- hygiene applications        (WQ-UNI-3303)
- send-gate decisions         (WQ-UNI-3303)

Mirrors cluster 5b precedent (runtime/governance/resilience/store.py) as
guidance only; this module does NOT import from cluster 5b. Paths are
dependency-injectable; defaults live under
``runtime_state/governance_explanation/``.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Iterator


_DEFAULT_BASE = Path("runtime_state/governance_explanation")
_EXPLANATION_FILE = "explanations.jsonl"
_HYGIENE_FILE = "hygiene_applications.jsonl"
_SEND_GATE_FILE = "send_gate.jsonl"

_LOCK = threading.Lock()


class ExplanationStore:
    """Append-only JSONL substrate for cluster 5c modules."""

    def __init__(self, base_path: Path | str | None = None) -> None:
        self.base_path = Path(base_path) if base_path is not None else _DEFAULT_BASE

    # ------------------------------------------------------------------ paths
    @property
    def explanation_path(self) -> Path:
        return self.base_path / _EXPLANATION_FILE

    @property
    def hygiene_path(self) -> Path:
        return self.base_path / _HYGIENE_FILE

    @property
    def send_gate_path(self) -> Path:
        return self.base_path / _SEND_GATE_FILE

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
    def append_explanation(self, payload: dict[str, Any]) -> None:
        """Append an ExplanationReceipt record (WQ-UNI-3292)."""
        self._append(self.explanation_path, payload)

    def append_hygiene_application(self, payload: dict[str, Any]) -> None:
        """Append a HygieneApplicationResult record (WQ-UNI-3303)."""
        self._append(self.hygiene_path, payload)

    def append_send_gate_decision(self, payload: dict[str, Any]) -> None:
        """Append a SendGateDecision record (WQ-UNI-3303)."""
        self._append(self.send_gate_path, payload)

    # ------------------------------------------------------------------ readers
    def iter_explanations(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.explanation_path)

    def iter_hygiene_applications(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.hygiene_path)

    def iter_send_gate_decisions(self) -> Iterator[dict[str, Any]]:
        yield from self._iter(self.send_gate_path)


def get_default_store() -> ExplanationStore:
    return ExplanationStore()
