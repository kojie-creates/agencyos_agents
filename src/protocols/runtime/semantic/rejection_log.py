"""
Semantic rejection log — WQ-333.

Append-only JSONL log for inputs rejected by SemanticValidator.
Thread-safe.  No update or delete operations are exposed, ensuring
the rejection record is tamper-evident for misuse-detection purposes.

Log location: runtime_state/semantic_rejection_log.jsonl  (default)
"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Iterator


class SemanticRejectionLog:
    """Append-only JSONL log of semantic validation rejections.

    Parameters
    ----------
    log_path:
        Path to the JSONL file.  Parent directories are created on first write.
    """

    def __init__(
        self, log_path: str = "runtime_state/semantic_rejection_log.jsonl"
    ) -> None:
        self._log_path = Path(log_path)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def append(
        self,
        *,
        actor_id: str,
        rule: str,
        detail: str,
        timestamp: float,
    ) -> str:
        """Write a rejection record.  Returns a generated log_id."""
        log_id = str(uuid.uuid4())
        record = {
            "log_id": log_id,
            "actor_id": actor_id,
            "rule": rule,
            "detail": detail,
            "timestamp": timestamp,
        }
        with self._lock:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return log_id

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_entries(
        self,
        *,
        actor_id: str | None = None,
        rule: str | None = None,
        limit: int = 0,
    ) -> list:
        """Return matching rejection records as dicts.

        Parameters
        ----------
        actor_id: Filter to a specific actor.
        rule:     Filter to a specific rule name.
        limit:    If > 0, return at most this many records.
        """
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
                if actor_id is not None and record.get("actor_id") != actor_id:
                    continue
                if rule is not None and record.get("rule") != rule:
                    continue
                results.append(record)
        if limit and limit > 0:
            results = results[:limit]
        return results

    def stream_entries(self) -> Iterator[dict]:
        """Yield all records one at a time."""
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
