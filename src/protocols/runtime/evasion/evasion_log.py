"""
Append-only evasion event log -- WQ-313.

Stores EvasionEvent records as JSONL at runtime_state/evasion_log.jsonl.
Thread-safe. No update or delete operations exposed.
"""
from __future__ import annotations
import json, threading, uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional
from src.protocols.runtime.evasion.detector import EvasionEvent


class EvasionLog:
    """Append-only JSONL log of evasion events."""

    def __init__(self, log_path: str = "runtime_state/evasion_log.jsonl") -> None:
        self._log_path = Path(log_path)
        self._lock = threading.Lock()

    def append(self, event: EvasionEvent) -> str:
        """Write event to log. Returns a generated log_id."""
        log_id = str(uuid.uuid4())
        record = asdict(event)
        record["log_id"] = log_id
        with self._lock:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + chr(10))
        return log_id

    def get_entries(self, actor_id=None, pattern=None, min_score: float = 0.0, limit: int = 0) -> list:
        """Return matching EvasionEvent records (plus log_id) as dicts."""
        if not self._log_path.exists():
            return []
        results = []
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if actor_id and record.get("actor_id") != actor_id:
                    continue
                if pattern and record.get("pattern") != pattern:
                    continue
                if record.get("anomaly_score", 0.0) < min_score:
                    continue
                results.append(record)
        if limit and limit > 0:
            results = results[:limit]
        return results

    def stream_entries(self):
        """Yield all log records one at a time."""
        if not self._log_path.exists():
            return
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue
