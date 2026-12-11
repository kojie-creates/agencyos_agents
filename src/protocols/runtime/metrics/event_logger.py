"""
runtime.metrics.event_logger — Critical system event logger — WQ-336.

Provides structured, append-only logging for critical operational events
(service startup, shutdown, unhandled errors, dependency failures, etc.).

Each event is written as a single JSON line to the configured log path.
The log is append-only; no update or delete operations are exposed.

Usage:
    from src.protocols.runtime.metrics.event_logger import CriticalEventLogger, CriticalEventKind

    logger = CriticalEventLogger("/path/to/system_events.jsonl")
    logger.emit(CriticalEventKind.STARTUP, detail="service started")
    logger.emit(CriticalEventKind.ERROR, detail="unhandled exception in router", extra={"exc": "..."})
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class CriticalEventKind(str, Enum):
    """Canonical event kinds for critical system events."""

    STARTUP = "startup"
    SHUTDOWN = "shutdown"
    ERROR = "error"
    DEPENDENCY_FAILURE = "dependency_failure"
    HEALTH_DEGRADED = "health_degraded"
    HEALTH_RECOVERED = "health_recovered"
    RATE_LIMIT_BREACH = "rate_limit_breach"
    CONFIG_RELOAD = "config_reload"
    GENERIC = "generic"


class CriticalEventLogger:
    """
    Append-only structured logger for critical system events.

    Events are written as JSONL (one JSON object per line) to the
    configured log path.  Thread-safe for concurrent emitters.

    Args:
        log_path:   Path to the JSONL log file.  Parent directories are
                    created automatically on first write.
        service_id: Optional service identifier embedded in every record.
    """

    def __init__(
        self,
        log_path: str | Path,
        service_id: str = "innerlight",
    ) -> None:
        self._log_path = Path(log_path)
        self._service_id = service_id
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def emit(
        self,
        kind: CriticalEventKind | str,
        *,
        detail: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Write a critical event record and return its event_id.

        Args:
            kind:    CriticalEventKind or raw string event type.
            detail:  Human-readable description of the event.
            extra:   Arbitrary additional data merged into the record.

        Returns:
            The generated event_id (uuid4).
        """
        event_id = str(uuid.uuid4())
        record: Dict[str, Any] = {
            "event_id": event_id,
            "service_id": self._service_id,
            "kind": kind.value if isinstance(kind, CriticalEventKind) else str(kind),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detail": detail,
        }
        if extra:
            record.update(extra)

        line = json.dumps(record, ensure_ascii=False) + "\n"
        with self._lock:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._log_path, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())

        return event_id

    def read_recent(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Return the most recent `limit` events in reverse-chronological order.

        Returns an empty list when the log does not yet exist.
        """
        if not self._log_path.exists():
            return []

        records: List[Dict[str, Any]] = []
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass  # skip corrupt lines

        return list(reversed(records[-limit:]))
