"""
Append-only access and API audit log — WQ-253.

Logs every API call and access event with actor, timestamp, endpoint,
method, status_code, and outcome. No update or delete operations are
exposed. Schema is a frozen dataclass so WQ-255 (retention) and
WQ-256 (export bundle) can import and reference AccessLogEntry directly.

Storage: one JSON record per line (JSONL) at runtime_state/access_log.jsonl.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


# ---------------------------------------------------------------------------
# Schema — frozen dataclass (immutable once written)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AccessLogEntry:
    """
    Canonical access log record — WQ-253.

    Fields
    ------
    log_id       : uuid4, generated at write time.
    actor_id     : identity of the caller (X-User-Id header or "anonymous").
    timestamp    : ISO8601 UTC string, captured at write time.
    method       : HTTP method (GET, POST, PATCH, DELETE, …).
    endpoint     : Request path including path parameters (e.g. /agents/abc123).
    status_code  : HTTP response status code (int).
    outcome      : "success" | "error" | "unauthorized" | "not_found".
    duration_ms  : Request duration in milliseconds (int). -1 if unavailable.
    """

    log_id: str        # uuid4
    actor_id: str      # X-User-Id or "anonymous"
    timestamp: str     # ISO8601 UTC
    method: str        # GET | POST | PATCH | DELETE | …
    endpoint: str      # /chat, /agents/{id}, /api/overrides, …
    status_code: int   # 200, 201, 400, 401, 404, 500, …
    outcome: str       # success | error | unauthorized | not_found
    duration_ms: int   # milliseconds; -1 if not measured
    # WQ-UNI-2993: first-class org attribution. None only for unauthenticated
    # bootstrap paths (/healthz, /docs, /openapi.json, /api/setup, login).
    org_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AccessLogError(Exception):
    """Raised when an access log immutability constraint is violated."""


# ---------------------------------------------------------------------------
# AccessLog — append-only JSONL storage
# ---------------------------------------------------------------------------


class AccessLog:
    """
    Append-only access log with no-update/no-delete constraint enforcement.

    One JSON record per line. Thread-safe for single-writer multi-reader.
    No update or delete operations are exposed — immutability is enforced
    at the API level by the absence of those methods.
    """

    def __init__(self, log_path: str | Path) -> None:
        self._log_path = Path(log_path)
        self._lock = threading.Lock()
        self._known_ids: set[str] = set()
        self._load_known_ids()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_known_ids(self) -> None:
        """Scan existing log to populate known log_ids (idempotent on read)."""
        if not self._log_path.exists():
            return
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    self._known_ids.add(record["log_id"])
                except (json.JSONDecodeError, KeyError):
                    continue

    def _write_line(self, entry: AccessLogEntry) -> None:
        """Append a single JSON line to the log file (creates parent dirs)."""
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")

    # ------------------------------------------------------------------
    # Public API — append (no update, no delete)
    # ------------------------------------------------------------------

    def append(
        self,
        actor_id: str,
        method: str,
        endpoint: str,
        status_code: int,
        outcome: str,
        duration_ms: int = -1,
        org_id: Optional[str] = None,
    ) -> str:
        """
        Append a single access log entry and return its log_id.

        Timestamp is captured at write time (UTC).
        A new uuid4 log_id is generated for every entry.

        Args:
            actor_id    : Caller identity (X-User-Id or "anonymous").
            method      : HTTP method string.
            endpoint    : Request path (e.g. "/chat", "/agents/{agent_id}").
            status_code : HTTP response status code.
            outcome     : One of "success", "error", "unauthorized", "not_found".
            duration_ms : Elapsed time in milliseconds (-1 if unknown).

        Returns:
            The log_id (uuid4 string) of the written entry.

        Raises:
            AccessLogError if the generated log_id collides (should never occur).
        """
        with self._lock:
            log_id = str(uuid.uuid4())
            # Extremely unlikely collision guard
            while log_id in self._known_ids:
                log_id = str(uuid.uuid4())

            entry = AccessLogEntry(
                log_id=log_id,
                actor_id=actor_id,
                timestamp=datetime.now(timezone.utc).isoformat(),
                method=method.upper(),
                endpoint=endpoint,
                status_code=status_code,
                outcome=outcome,
                duration_ms=duration_ms,
                org_id=org_id,
            )
            self._write_line(entry)
            self._known_ids.add(log_id)
            return log_id

    # ------------------------------------------------------------------
    # Public API — query (read-only)
    # ------------------------------------------------------------------

    def get_entries(
        self,
        actor_id: Optional[str] = None,
        endpoint: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        outcome: Optional[str] = None,
        limit: int = 0,
        offset: int = 0,
        org_id: Optional[str] = None,
    ) -> list[AccessLogEntry]:
        """
        Retrieve access log entries ordered by timestamp ascending.

        All filters are optional and combinable.

        Args:
            actor_id   : Exact match on actor_id.
            endpoint   : Exact match on endpoint path.
            start_date : ISO8601 UTC inclusive lower bound on timestamp.
            end_date   : ISO8601 UTC inclusive upper bound on timestamp.
            outcome    : Exact match on outcome string.
            limit      : Max records to return (0 = all).
            offset     : Skip first N records after filtering.

        Returns:
            A fresh list of AccessLogEntry on every call.
        """
        if not self._log_path.exists():
            return []

        records: list[AccessLogEntry] = []
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    record = AccessLogEntry(**data)
                except (json.JSONDecodeError, TypeError):
                    continue

                # Apply filters
                if actor_id is not None and record.actor_id != actor_id:
                    continue
                if endpoint is not None and record.endpoint != endpoint:
                    continue
                if outcome is not None and record.outcome != outcome:
                    continue
                if start_date is not None and record.timestamp < start_date:
                    continue
                if end_date is not None and record.timestamp > end_date:
                    continue
                if org_id is not None and record.org_id != org_id:
                    continue

                records.append(record)

        records.sort(key=lambda r: r.timestamp)

        if offset:
            records = records[offset:]
        if limit and limit > 0:
            records = records[:limit]

        return records

    def stream_entries(
        self,
        actor_id: Optional[str] = None,
        endpoint: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        outcome: Optional[str] = None,
        org_id: Optional[str] = None,
    ) -> Iterator[AccessLogEntry]:
        """
        Memory-efficient streaming equivalent of get_entries().

        Yields AccessLogEntry objects one at a time. Note: records are
        yielded in file order (not sorted) when streaming.
        """
        if not self._log_path.exists():
            return

        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    record = AccessLogEntry(**data)
                except (json.JSONDecodeError, TypeError):
                    continue

                if actor_id is not None and record.actor_id != actor_id:
                    continue
                if endpoint is not None and record.endpoint != endpoint:
                    continue
                if outcome is not None and record.outcome != outcome:
                    continue
                if start_date is not None and record.timestamp < start_date:
                    continue
                if end_date is not None and record.timestamp > end_date:
                    continue
                if org_id is not None and record.org_id != org_id:
                    continue

                yield record

    # ------------------------------------------------------------------
    # Intentional absence: no update_entry(), no delete_entry()
    # Immutability is enforced by the absence of mutation methods.
    # ------------------------------------------------------------------
