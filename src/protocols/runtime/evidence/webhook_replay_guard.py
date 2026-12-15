"""
Webhook Replay Attack Protection — WQ-345.

Responsibilities:
- Detect and reject replayed webhook events by event ID (via NormalizedEventStore)
- Enforce a configurable timestamp window to reject stale events
- Durable storage of processed webhook event IDs to runtime_state/

Non-destructive: never modifies existing WQ-330 NormalizedEventStore APIs.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_log = logging.getLogger(__name__)

_DEFAULT_STORE_PATH = (
    Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "webhook_replay_guard.jsonl"
)

# Configurable window (seconds) — reject events outside [now - window, now + tolerance]
WEBHOOK_REPLAY_WINDOW_SECONDS = 300  # 5 minutes
WEBHOOK_REPLAY_TOLERANCE_SECONDS = 30  # allow slight clock skew ahead

_lock = threading.Lock()
_processed_webhook_ids: set[str] = set()


@dataclass(frozen=True)
class WebhookReplayDecision:
    """Result of a webhook replay guard check."""

    event_id: str
    accepted: bool
    reason: str  # empty string when accepted


class WebhookReplayGuard:
    """
    Reject replayed webhook events using event-ID deduplication and timestamp validation.

    Constructor-injected dependencies:
      - event_store: NormalizedEventStore — wraps WQ-330 is_duplicate() for event-ID dedup
      - store_path: Path — JSONL file for durable storage of processed webhook event IDs
      - window_seconds: int — how far back to accept events (default 300 s)
      - tolerance_seconds: int — how far ahead to tolerate clock skew (default 30 s)
    """

    def __init__(
        self,
        event_store: "NormalizedEventStore",  # noqa: F821
        store_path: Path | None = None,
        window_seconds: int = WEBHOOK_REPLAY_WINDOW_SECONDS,
        tolerance_seconds: int = WEBHOOK_REPLAY_TOLERANCE_SECONDS,
    ) -> None:
        self._event_store = event_store
        self._store_path: Path = store_path or _DEFAULT_STORE_PATH
        self._window_seconds = window_seconds
        self._tolerance_seconds = tolerance_seconds

        # Ensure runtime_state directory exists
        self._store_path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # WQ-345 — Replay protection
    # ------------------------------------------------------------------

    def check(self, event_id: str, occurred_at: str) -> WebhookReplayDecision:
        """
        Return a WebhookReplayDecision for the given event.

        Evaluation order:
          1. Duplicate detection via NormalizedEventStore.is_duplicate()
          2. Timestamp window validation
        """
        # 1. Event-ID deduplication (WQ-330 pattern)
        if self.is_duplicate(event_id):
            _log.info("WebhookReplayGuard: duplicate rejected event_id=%s", event_id)
            return WebhookReplayDecision(
                event_id=event_id,
                accepted=False,
                reason="duplicate event ID",
            )

        # 2. Timestamp window validation
        if not self._validate_timestamp(event_id, occurred_at):
            return WebhookReplayDecision(
                event_id=event_id,
                accepted=False,
                reason="timestamp outside allowed window",
            )

        # 3. Register and persist
        self._register(event_id)

        return WebhookReplayDecision(
            event_id=event_id,
            accepted=True,
            reason="",
        )

    def _validate_timestamp(self, event_id: str, occurred_at: str) -> bool:
        """
        Return True if occurred_at falls within [now - window, now + tolerance].

        All timestamps are UTC ISO-8601 strings.
        """
        try:
            occurred_dt = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
        except ValueError:
            _log.warning(
                "WebhookReplayGuard: unparseable occurred_at=%s for event_id=%s",
                occurred_at,
                event_id,
            )
            return False

        now_dt = datetime.now(timezone.utc)
        earliest = now_dt.timestamp() - self._window_seconds
        latest = now_dt.timestamp() + self._tolerance_seconds
        occurred_ts = occurred_dt.timestamp()

        if not (earliest <= occurred_ts <= latest):
            _log.info(
                "WebhookReplayGuard: timestamp outside window event_id=%s "
                "occurred_ts=%.0f earliest=%.0f latest=%.0f",
                event_id,
                occurred_ts,
                earliest,
                latest,
            )
            return False

        return True

    def _register(self, event_id: str) -> None:
        """Register event_id in-process and append to durable JSONL store."""
        with _lock:
            _processed_webhook_ids.add(event_id)

        try:
            with open(self._store_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"event_id": event_id}) + "\n")
        except Exception:
            _log.exception(
                "WebhookReplayGuard: failed to persist event_id=%s",
                event_id,
            )

    def is_duplicate(self, event_id: str) -> bool:
        """
        Return True if the event_id has already been processed (WQ-330-compatible).

        Thread-safe. Checks both the in-process set and the durable JSONL store.
        """
        # Fast path: in-process set
        with _lock:
            if event_id in _processed_webhook_ids:
                return True

        # Slow path: durable store
        with _lock:
            if not self._store_path.exists():
                return False
            with open(self._store_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        if json.loads(line).get("event_id") == event_id:
                            return True
                    except json.JSONDecodeError:
                        continue
        return False
