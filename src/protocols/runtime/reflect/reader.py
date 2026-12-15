"""WitnessStreamReader — reads witness_events.jsonl with optional filtering.

The reader supports both bulk (query) and streaming (__iter__ / iter_stream)
access patterns so callers can choose the mode that fits their memory budget.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

logger = logging.getLogger(__name__)

# Default log location (relative to project root).
DEFAULT_WITNESS_LOG = Path("runtime_state") / "witness_events.jsonl"

# Field-level type-coercion map for filter matching.  JSONL stores everything
# as strings; we cast filter values so comparisons are type-safe.
_COERCE_MAP: dict[str, type] = {
    "event_id": str,
    "event_type": str,
    "session_id": str,
    "emitted_at": str,
    "stub": bool,
}


def _coerce(val: Any, target_type: type) -> Any:
    """Best-effort coercion of *val* to *target_type*.

    Returns the original value if coercion fails so that filter matching
    degrades gracefully rather than raising.
    """
    if isinstance(val, target_type):
        return val
    try:
        if target_type is bool:
            if isinstance(val, str):
                return val.lower() in ("true", "1", "yes")
            return bool(val)
        return target_type(val)
    except (TypeError, ValueError):
        return val


def _match_event(
    event: dict, filter: dict | None, time_range: tuple[datetime, datetime] | None
) -> bool:
    """Return True if *event* satisfies optional *filter* and *time_range*."""
    if filter is None and time_range is None:
        return True

    # -- filter check --------------------------------------------------------
    if filter is not None:
        for key, expected in filter.items():
            actual = event.get(key)
            coerced_type = _COERCE_MAP.get(key, type(expected))
            if _coerce(actual, coerced_type) != _coerce(expected, coerced_type):
                return False

    # -- time-range check ----------------------------------------------------
    if time_range is not None:
        emitted_at = event.get("emitted_at")
        if emitted_at is not None:
            try:
                ts = datetime.fromisoformat(emitted_at)
                if time_range[0] and ts < time_range[0]:
                    return False
                if time_range[1] and ts > time_range[1]:
                    return False
            except (ValueError, TypeError):
                logger.debug(
                    "Cannot parse emitted_at=%r; skipping time-range check",
                    emitted_at,
                )
                return False
        else:
            # No timestamp on event; cannot satisfy range constraint.
            return False

    return True


# -- public API --------------------------------------------------------------


class WitnessStreamReader:
    """Reads the Witness JSONL event log, with optional filter / time-range.

    The reader is stateless — every call to ``query()`` or ``iter_stream()``
    re-reads the file from disk.  Callers that need incremental behaviour
    should cache the last-read position themselves.
    """

    def __init__(
        self,
        log_path: str | Path = DEFAULT_WITNESS_LOG,
    ):
        self.log_path = Path(log_path)

    # -- bulk read -----------------------------------------------------------

    def query(
        self,
        filter: dict | None = None,
        time_range: tuple[datetime, datetime] | None = None,
    ) -> list[dict]:
        """Return all matching events as a list.

        Parameters
        ----------
        filter:
            Key-value pairs that must match exactly.  ``None`` means no filter.
        time_range:
            Inclusive ``(start, end)`` bounds on ``emitted_at``.  Either may
            be ``None`` to leave that end unbounded.

        Returns
        -------
        list[dict]
            Matching event dicts in file order.
        """
        return list(self.iter_stream(filter=filter, time_range=time_range))

    # -- streaming read ------------------------------------------------------

    def iter_stream(
        self,
        filter: dict | None = None,
        time_range: tuple[datetime, datetime] | None = None,
    ) -> Generator[dict, None, None]:
        """Yield matching events one at a time (memory-efficient)."""
        try:
            with open(self.log_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed JSONL line: %r", line[:120])
                        continue
                    if _match_event(event, filter, time_range):
                        yield event
        except FileNotFoundError:
            logger.warning("Witness log not found at %s; returning empty", self.log_path)
            return
        except PermissionError:
            logger.error("Permission denied reading %s", self.log_path)
            return

    # -- convenience: iterator protocol --------------------------------------

    def __iter__(self) -> Generator[dict, None, None]:
        """Iterate over all events with no filter."""
        return self.iter_stream()
