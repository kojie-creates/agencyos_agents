"""Tailing sync relay reader (WQ-UNI-3405).

Wraps :class:`JsonlSyncBridge` with cursor persistence so that each
``run_once`` cycle picks up where the last successful upstream transmission
left off.  Handles backoff/retry via the bridge's retry ladder and detects
permanent failures.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import (
    RETRY_LADDER,
    JsonlSyncBridge,
)


class SyncRelayReader:
    """Tailing reader that transmits unacked receipts upstream.

    Cursor persistence ensures restarts resume from the last acked
    receipt rather than re-scanning the full bridge.
    """

    def __init__(
        self,
        bridge: JsonlSyncBridge,
        cursor_path: Path | str,
    ) -> None:
        self._bridge = bridge
        self._cursor_path = Path(cursor_path)
        self._cursor: str | None = None
        self._load_cursor()

    # ------------------------------------------------------------ cursor

    def _load_cursor(self) -> None:
        if self._cursor_path.exists():
            try:
                data = json.loads(self._cursor_path.read_text(encoding="utf-8"))
                self._cursor = data.get("last_receipt_id")
            except (json.JSONDecodeError, OSError):
                self._cursor = None

    def _save_cursor(self, receipt_id: str) -> None:
        self._cursor = receipt_id
        self._cursor_path.parent.mkdir(parents=True, exist_ok=True)
        self._cursor_path.write_text(
            json.dumps({"last_receipt_id": receipt_id}),
            encoding="utf-8",
        )

    @property
    def cursor(self) -> str | None:
        return self._cursor

    # ------------------------------------------------------------ transmit

    def run_once(self, transmit_fn: Callable[[dict], bool]) -> dict:
        """Transmit all ready unacked receipts.

        ``transmit_fn`` receives a receipt dict and must return ``True`` on
        successful upstream acknowledgement.  Any exception raised by
        ``transmit_fn`` is caught and treated as a failed transmission.

        Returns a summary dict::

            {"transmitted": N, "failed": N, "permanent_failures": N}
        """
        transmitted = 0
        failed = 0
        permanent = 0

        for receipt in self._bridge.iter_unacked(after=self._cursor):
            rid = receipt.get("receipt_id")
            if rid is None:
                continue

            self._bridge.mark_in_flight(rid)

            success = False
            error_msg = ""
            try:
                success = transmit_fn(receipt)
            except Exception as exc:
                error_msg = str(exc)
            else:
                if not success:
                    error_msg = "transmit_fn returned False"

            if success:
                self._bridge.append_ack(rid, ack_source="sync_relay")
                self._save_cursor(rid)
                transmitted += 1
            else:
                rc = self._bridge.mark_failed(rid, error_msg)
                failed += 1
                if rc >= len(RETRY_LADDER):
                    permanent += 1

        return {
            "transmitted": transmitted,
            "failed": failed,
            "permanent_failures": permanent,
        }

    def reset_cursor(self) -> None:
        """Clear cursor so next ``run_once`` scans from the beginning."""
        self._cursor = None
        if self._cursor_path.exists():
            self._cursor_path.unlink()
