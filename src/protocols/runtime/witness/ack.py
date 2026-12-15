"""WAL coordination layer — synchronous witness ack with timeout and escalation.

WQ-UNI-513: Before the enforcement gate finalizes a decision, it must obtain
a synchronous acknowledgment from the witness that the observation was durably
recorded.  This module provides the ack primitive and timeout machinery.

    witness_ack_write(event_data, timeout=5.0)
        → True  (write confirmed)
        → False (write failed — caller should fall back)
        → raises WitnessAckTimeoutError (write exceeded timeout)

No new persistence store — coordinates with the existing witness JSONL file.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from threading import Event

logger = logging.getLogger(__name__)

WITNESS_LOG_RELPATH = Path("runtime_state") / "witness_events.jsonl"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class WitnessAckTimeoutError(TimeoutError):
    """Raised when the witness ack round-trip exceeds the configured timeout."""


# ---------------------------------------------------------------------------
# Ack write
# ---------------------------------------------------------------------------


def witness_ack_write(
    *,
    event_data: dict,
    timeout: float = 5.0,
    project_root: Path | None = None,
) -> bool:
    """Write *event_data* to the witness JSONL log and confirm durability.

    Parameters
    ----------
    event_data:
        Dictionary to serialise as a single JSON line.
    timeout:
        Maximum seconds to wait for the write+fsync to complete.
    project_root:
        Project root directory.  Defaults to ``Path.cwd()``.

    Returns
    -------
    bool
        ``True`` when the write completed and was fsynced within *timeout*.
        ``False`` when the write failed (I/O error, unwritable path, etc.).

    Raises
    ------
    WitnessAckTimeoutError
        When the write+fsync does not complete within *timeout* seconds.
        The caller should treat this as a degraded-witness condition and
        apply the escalation path (fallback emit + proceed).

    Notes
    -----
    The timeout is implemented via ``threading.Event.wait(timeout)`` run on
    a daemon thread so that a stuck filesystem cannot block the enforcement
    gate indefinitely.
    """
    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    _done = Event()
    _result: list[bool | Exception] = []
    _lock = threading.Lock()

    def _do_write() -> None:
        """Perform the actual write+fsync."""
        try:
            witness_path.parent.mkdir(parents=True, exist_ok=True)
            line = json.dumps(event_data, ensure_ascii=False) + "\n"
            with open(witness_path, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                import os  # noqa: PLC0415
                os.fsync(fh.fileno())
            with _lock:
                _result.append(True)
        except Exception as exc:
            with _lock:
                _result.append(exc)
        finally:
            _done.set()

    t = threading.Thread(target=_do_write, daemon=True)
    t.start()

    ok = _done.wait(timeout=timeout)
    if not ok:
        # Timeout — the thread is still running but we cannot wait longer
        raise WitnessAckTimeoutError(
            f"Witness ack write did not complete within {timeout}s timeout "
            f"for event_data keys={list(event_data.keys())}"
        )

    with _lock:
        if not _result:
            return False
        val = _result[0]
        if isinstance(val, Exception):
            logger.warning("Witness ack write failed: %s", val)
            return False
        return True
