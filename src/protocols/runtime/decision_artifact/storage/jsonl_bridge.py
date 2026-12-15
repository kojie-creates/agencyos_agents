"""Append-only JSONL sync bridge.

WQ-UNI-3296 / 3272 §1. Receipt rows mirrored from SQLite into a JSONL log
that the upstream sync relay tails. Ack records mark entries that have
been confirmed by the upstream layer; ack lines are appended (never
mutated) so the log stays append-only.

WQ-UNI-3433: relay-side API — mark_in_flight, mark_failed (with retry
ladder), iter_unacked (cursor-resume + retry-window-aware).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


_BRIDGE_FILE = "receipt_bridge.jsonl"
_LOCK = threading.Lock()

# Retry ladder in seconds (WQ-UNI-3272 §8). After the last rung,
# the failure is permanent.
RETRY_LADDER = [30, 120, 300, 900, 1800]
_IN_FLIGHT_STALE_SECONDS = 300


class JsonlSyncBridge:
    """Append-only JSONL writer + reader + acker for receipt sync."""

    def __init__(self, base_path: Path | str) -> None:
        self._base = Path(base_path)
        self._path = self._base / _BRIDGE_FILE

    @property
    def path(self) -> Path:
        return self._path

    def _ensure_parent(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def append_receipt(self, receipt_payload: dict) -> None:
        """Append a receipt entry. Caller-supplied payload must be JSON-serialisable."""
        entry = {"kind": "receipt", **receipt_payload}
        self._append_line(entry)

    def append_ack(self, receipt_id: str, *, ack_source: str) -> None:
        """Append an ack record marking ``receipt_id`` as confirmed upstream."""
        entry = {"kind": "ack", "receipt_id": receipt_id, "ack_source": ack_source}
        self._append_line(entry)

    def _append_line(self, entry: dict) -> None:
        self._ensure_parent()
        line = json.dumps(entry, sort_keys=True, separators=(",", ":"))
        with _LOCK:
            with self._path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def iter_entries(self) -> Iterator[dict]:
        """Yield every entry in append order. Empty if file does not exist."""
        if not self._path.exists():
            return
        with self._path.open("r", encoding="utf-8") as f:
            for raw in f:
                raw = raw.strip()
                if not raw:
                    continue
                yield json.loads(raw)

    def pending_receipt_ids(self) -> list[str]:
        """Receipt ids written to bridge but not yet acked."""
        receipts: list[str] = []
        acked: set[str] = set()
        for entry in self.iter_entries():
            if entry.get("kind") == "receipt":
                rid = entry.get("receipt_id")
                if rid is not None:
                    receipts.append(rid)
            elif entry.get("kind") == "ack":
                rid = entry.get("receipt_id")
                if rid is not None:
                    acked.add(rid)
        # Preserve append order; drop acked while keeping duplicates if any.
        return [rid for rid in receipts if rid not in acked]

    # ------------------------------------------------------------ relay API

    def mark_in_flight(self, receipt_id: str) -> None:
        """Mark ``receipt_id`` as in-flight (being transmitted upstream).

        Appends a ``kind: in_flight`` entry so that :meth:`iter_unacked`
        skips this receipt until the in-flight marker is resolved by an ack
        or a failed entry, or until the in-flight stale timeout expires.
        """
        entry = {
            "kind": "in_flight",
            "receipt_id": receipt_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._append_line(entry)

    def mark_failed(self, receipt_id: str, error: str) -> int:
        """Record a failed transmission attempt. Returns the new retry count.

        Retry count is computed by counting prior ``kind: failed`` entries
        for the same receipt plus one.  When the returned count is >=
        ``len(RETRY_LADDER)``, the failure is permanent and the receipt
        will not appear in :meth:`iter_unacked`.
        """
        retry_count = 1
        for entry in self.iter_entries():
            if entry.get("kind") == "failed" and entry.get("receipt_id") == receipt_id:
                retry_count += 1
        entry = {
            "kind": "failed",
            "receipt_id": receipt_id,
            "error": error,
            "retry_count": retry_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._append_line(entry)
        return retry_count

    def iter_unacked(self, after: str | None = None) -> Iterator[dict]:
        """Yield receipt entries that are ready for transmission.

        Skips receipts that are:
        - Already acked (latest state is ``kind: ack``)
        - Currently in-flight (latest state is ``kind: in_flight`` and
          the marker is younger than ``_IN_FLIGHT_STALE_SECONDS``)
        - Permanently failed (``retry_count >= len(RETRY_LADDER)``)
        - Failed but retry-window has not yet elapsed

        When ``after`` is given, only yields receipts whose original entry
        appears after ``receipt_id == after`` in the append-order log.
        """
        # Single pass: collect latest state + original receipt payloads.
        latest_state: dict[str, dict] = {}
        receipt_entries: dict[str, dict] = {}

        for entry in self.iter_entries():
            kind = entry.get("kind")
            rid = entry.get("receipt_id")
            if rid is None:
                continue
            if kind == "receipt":
                receipt_entries[rid] = entry
            elif kind in ("ack", "in_flight", "failed"):
                latest_state[rid] = entry

        now = datetime.now(timezone.utc)
        found_cursor = after is None

        for rid, receipt in receipt_entries.items():
            if not found_cursor:
                if rid == after:
                    found_cursor = True
                continue

            state = latest_state.get(rid)
            if state is None:
                yield receipt
                continue

            kind = state.get("kind")
            if kind == "ack":
                continue

            if kind == "in_flight":
                if not _in_flight_timed_out(state, now):
                    continue
                yield receipt
                continue

            if kind == "failed":
                if _failed_is_permanent(state):
                    continue
                if _failed_in_retry_window(state, now):
                    continue
                yield receipt

    def failed_entry_count(self, receipt_id: str) -> int:
        """Number of ``kind: failed`` entries logged for a receipt."""
        count = 0
        for entry in self.iter_entries():
            if entry.get("kind") == "failed" and entry.get("receipt_id") == receipt_id:
                count += 1
        return count


# ------------------------------------------------------------------- helpers


def _in_flight_timed_out(state: dict, now: datetime) -> bool:
    ts = state.get("timestamp", "")
    if not ts:
        return True
    try:
        dt = datetime.fromisoformat(ts)
        return (now - dt).total_seconds() > _IN_FLIGHT_STALE_SECONDS
    except ValueError:
        return True


def _failed_is_permanent(state: dict) -> bool:
    return state.get("retry_count", 0) >= len(RETRY_LADDER)


def _failed_in_retry_window(state: dict, now: datetime) -> bool:
    """True when the retry window has NOT yet elapsed."""
    rc = state.get("retry_count", 0)
    if rc <= 0:
        return False
    idx = min(rc - 1, len(RETRY_LADDER) - 1)
    wait = RETRY_LADDER[idx]
    ts = state.get("timestamp", "")
    if not ts:
        return False
    try:
        dt = datetime.fromisoformat(ts)
        return (now - dt).total_seconds() < wait
    except ValueError:
        return False
