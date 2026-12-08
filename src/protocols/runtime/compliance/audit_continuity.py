"""
WQ-UNI-3538 — Failure-Mode Audit Continuity Guarantees.

Two-layer audit write pattern:
1. Write pending event to local WAL (JSONL file)
2. Attempt Supabase write
3. Mark event committed (success) or leave orphan (failure)

Dropped-event detection compares WAL committed count vs Supabase row count
for a time window. Orphan replay can re-attempt failed writes.

Design:
    - AuditEvent / DroppedEventReport: Frozen dataclasses.
    - AuditContinuity: WAL append + Supabase write + verify + replay.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable


WAL_DEFAULT_PATH = "runtime_state/audit_wal.jsonl"


@dataclass(frozen=True)
class AuditEvent:
    event_id: str
    timestamp: str
    event_type: str
    payload_hash: str
    status: str

    def __post_init__(self):
        allowed_types = {"decision", "artifact", "attestation"}
        if self.event_type not in allowed_types:
            raise ValueError(
                f"event_type must be one of {allowed_types}, got {self.event_type!r}"
            )
        allowed_statuses = {"pending", "committed", "orphan"}
        if self.status not in allowed_statuses:
            raise ValueError(
                f"status must be one of {allowed_statuses}, got {self.status!r}"
            )

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "payload_hash": self.payload_hash,
            "status": self.status,
        }


@dataclass(frozen=True)
class DroppedEventReport:
    report_id: str
    generated_at: str
    window_start: str
    window_end: str
    wal_events_total: int
    wal_events_committed: int
    wal_events_orphan: int
    supabase_events_count: int
    dropped_count: int
    orphan_event_ids: tuple[str, ...]
    is_consistent: bool

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "wal_events_total": self.wal_events_total,
            "wal_events_committed": self.wal_events_committed,
            "wal_events_orphan": self.wal_events_orphan,
            "supabase_events_count": self.supabase_events_count,
            "dropped_count": self.dropped_count,
            "orphan_event_ids": list(self.orphan_event_ids),
            "is_consistent": self.is_consistent,
        }


class AuditContinuity:
    """Two-layer audit write with dropped-event detection."""

    def __init__(
        self,
        wal_path: str | None = None,
        supabase_writer: Callable[[dict], bool] | None = None,
    ):
        self._wal_path = wal_path or WAL_DEFAULT_PATH
        self._supabase_writer = supabase_writer

    @staticmethod
    def compute_payload_hash(payload: dict) -> str:
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def write_audit_event(self, event_type: str, payload: dict) -> AuditEvent:
        event_id = str(uuid.uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()
        payload_hash = self.compute_payload_hash(payload)

        event = AuditEvent(
            event_id=event_id,
            timestamp=timestamp,
            event_type=event_type,
            payload_hash=payload_hash,
            status="pending",
        )

        self._append_wal(event)

        if self._supabase_writer is not None:
            try:
                success = self._supabase_writer(payload)
                if success:
                    event = AuditEvent(
                        event_id=event_id,
                        timestamp=timestamp,
                        event_type=event_type,
                        payload_hash=payload_hash,
                        status="committed",
                    )
                    self._append_wal(event)
                else:
                    event = AuditEvent(
                        event_id=event_id,
                        timestamp=timestamp,
                        event_type=event_type,
                        payload_hash=payload_hash,
                        status="orphan",
                    )
                    self._append_wal(event)
            except Exception:
                event = AuditEvent(
                    event_id=event_id,
                    timestamp=timestamp,
                    event_type=event_type,
                    payload_hash=payload_hash,
                    status="orphan",
                )
                self._append_wal(event)

        return event

    def verify_window(
        self,
        window_start: str,
        window_end: str,
        supabase_counter: Callable[[str, str], int] | None = None,
    ) -> DroppedEventReport:
        generated_at = datetime.now(timezone.utc).isoformat()
        report_id = str(uuid.uuid4())

        events = self._read_wal()
        window_events = [
            e for e in events
            if window_start <= e.timestamp <= window_end
        ]

        total = len(window_events)
        committed = sum(1 for e in window_events if e.status == "committed")
        orphan = sum(1 for e in window_events if e.status == "orphan")
        orphan_ids = tuple(e.event_id for e in window_events if e.status == "orphan")

        supabase_count = 0
        if supabase_counter is not None:
            try:
                supabase_count = supabase_counter(window_start, window_end)
            except Exception:
                supabase_count = -1

        if supabase_count >= 0:
            dropped_count = max(0, committed - supabase_count)
            is_consistent = committed == supabase_count
        else:
            dropped_count = 0
            is_consistent = False

        return DroppedEventReport(
            report_id=report_id,
            generated_at=generated_at,
            window_start=window_start,
            window_end=window_end,
            wal_events_total=total,
            wal_events_committed=committed,
            wal_events_orphan=orphan,
            supabase_events_count=supabase_count,
            dropped_count=dropped_count,
            orphan_event_ids=orphan_ids,
            is_consistent=is_consistent,
        )

    def replay_orphans(self) -> int:
        if self._supabase_writer is None:
            return 0

        events = self._read_wal()
        recovered = 0

        new_entries: list[AuditEvent] = []
        for event in events:
            if event.status != "orphan":
                new_entries.append(event)
                continue

            try:
                success = self._supabase_writer({"event_id": event.event_id, "replay": True})
                if success:
                    new_entries.append(AuditEvent(
                        event_id=event.event_id,
                        timestamp=event.timestamp,
                        event_type=event.event_type,
                        payload_hash=event.payload_hash,
                        status="committed",
                    ))
                    recovered += 1
                else:
                    new_entries.append(event)
            except Exception:
                new_entries.append(event)

        self._write_wal(new_entries)
        return recovered

    def _append_wal(self, event: AuditEvent) -> None:
        os.makedirs(os.path.dirname(self._wal_path) or ".", exist_ok=True)
        line = json.dumps(event.to_dict(), sort_keys=True, ensure_ascii=False)
        with open(self._wal_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _read_wal(self) -> list[AuditEvent]:
        if not os.path.exists(self._wal_path):
            return []
        events: list[AuditEvent] = []
        with open(self._wal_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                    events.append(AuditEvent(
                        event_id=d["event_id"],
                        timestamp=d["timestamp"],
                        event_type=d["event_type"],
                        payload_hash=d["payload_hash"],
                        status=d["status"],
                    ))
                except (json.JSONDecodeError, KeyError):
                    continue
        return events

    def _write_wal(self, events: list[AuditEvent]) -> None:
        os.makedirs(os.path.dirname(self._wal_path) or ".", exist_ok=True)
        with open(self._wal_path, "w", encoding="utf-8") as f:
            for event in events:
                line = json.dumps(event.to_dict(), sort_keys=True, ensure_ascii=False)
                f.write(line + "\n")
