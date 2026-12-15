"""
InnerLight — Memory Store

Append-only store for memory_event records.

A memory_event is created only when an event produces a meaningful state
shift in the system. This is not a logging system.

Schema (all fields required):
    what:  str   — observable, verifiable event (no interpretation)
    when:  str   — ISO 8601 timestamp (machine precision)
    why:   str   — significance only (no duplication of what/how)
    who:   list  — agents present + active_owner at time of event
    where: str   — system area or failure domain
    how:   str   — execution path / mechanism

Constraints:
    - No retrieval system at this stage; append-only.
    - No emotion in field values.
    - No data duplication across fields.
    - Do not treat this as a logging system.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from src.protocols.runtime.admissibility.construction_gates import MemoryEventConstructionGate

_gate = MemoryEventConstructionGate()

# Required fields per the locked memory_event schema.
_REQUIRED_FIELDS: tuple[str, ...] = ("what", "when", "why", "who", "where", "how")

# In-memory append-only store.
_store: list[dict[str, Any]] = []

# Persistent store path — derived from INNERLIGHT_ROOT env var or resolved
# relative to this file's location: runtime/memory/ → runtime/ → project root → runtime_state/memory/
_STORE_FILE: Path = (
    Path(os.environ["INNERLIGHT_ROOT"]) / "runtime_state" / "memory" / "memory_events.jsonl"
    if "INNERLIGHT_ROOT" in os.environ
    else Path(__file__).resolve().parents[2] / "runtime_state" / "memory" / "memory_events.jsonl"
)


def _load_store() -> None:
    """Load existing memory events from disk into _store at module init."""
    if not _STORE_FILE.exists():
        return
    try:
        with _STORE_FILE.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                    if isinstance(event, dict):
                        _store.append(event)
                except (json.JSONDecodeError, ValueError):
                    # Skip malformed lines — never crash on bad data.
                    continue
    except Exception as exc:
        # If file is unreadable for any reason, continue with empty store.
        logger.warning("memory_store load failed: %s — starting with empty store", exc)


# Load on import so count() and the store reflect prior session state.
_load_store()

# Events before this index were loaded from disk (prior sessions).
# Events at or after this index were appended during the current process run.
_session_start_index: int = len(_store)


def session_events() -> list[dict[str, Any]]:
    """
    Return only events appended during the current process run.

    Excludes events loaded from disk at module init (i.e. from prior sessions).
    Used for session-scoped duplicate checks that must not cross session boundaries.
    """
    return list(_store[_session_start_index:])


def append(event: dict[str, Any]) -> None:
    """
    Append a validated memory_event to the store.

    Args:
        event: A dict conforming to the memory_event schema.

    Raises:
        ValueError: If any required field is missing or 'who' is not a list.
    """
    missing = [f for f in _REQUIRED_FIELDS if f not in event]
    if missing:
        raise ValueError(
            f"memory_event is missing required fields: {missing}"
        )

    if not isinstance(event["who"], list):
        raise ValueError("memory_event field 'who' must be a list")

    result = _gate.validate(event)
    if not result.ok:
        raise ValueError(
            f"memory_event rejected by MemoryEventConstructionGate: {result.detail}"
        )

    record = dict(event)
    _store.append(record)

    # Write-through to persistent store so count() survives subprocess boundaries.
    try:
        _STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with _STORE_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as exc:
        # Persistence failure is non-fatal — in-memory store remains authoritative.
        logger.warning("memory_store append write failed: %s — event in memory only, not persisted", exc)


def count() -> int:
    """Return the number of memory_events recorded in this session."""
    return len(_store)


def _filter_compressed(store: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """WQ-203 — Exclude source events covered by a compressed summary.

    For each summary event (compression_marker == "summary"), any non-summary
    event whose 'when' falls within the summary's compressed_range is excluded.
    Summaries themselves are always included.
    """
    # Collect compressed ranges from summaries
    ranges: list[tuple[str, str]] = []
    for e in store:
        if e.get("compression_marker") == "summary":
            cr = e.get("compressed_range")
            if isinstance(cr, dict):
                start = cr.get("start", "")
                end = cr.get("end", "")
                if start and end:
                    ranges.append((start, end))

    if not ranges:
        return list(store)

    result: list[dict[str, Any]] = []
    for e in store:
        if e.get("compression_marker") == "summary":
            result.append(e)
            continue
        when = e.get("when", "")
        excluded = False
        for r_start, r_end in ranges:
            if r_start <= when <= r_end:
                excluded = True
                break
        if not excluded:
            result.append(e)
    return result


def read_all(n: int = 20) -> list[dict[str, Any]]:
    """
    Return the N most recent memory events, most recent first.

    WQ-203 — Compressed-range filtering (S3.4): when summary events exist,
    source events that fall within a compressed range are excluded from the
    return set. This is a read-path filter; _store is unchanged.

    Args:
        n: Maximum number of events to return. Defaults to 20.

    Returns:
        A list of memory_event dicts, most recent first. Empty list if none recorded.
    """
    filtered = _filter_compressed(_store)
    return list(reversed(filtered[-n:]))


def get_all_events() -> list[dict[str, Any]]:
    """
    Return all memory events in chronological order (oldest first).

    Intended for use by the retrieval layer only. Does not apply any limit.
    Do not use this as a replacement for read_all() in injection contexts.

    Returns:
        A shallow copy of the full _store list in insertion (chronological) order.
    """
    return list(_store)


def create_event(
    *,
    what: str,
    why: str,
    who: list[str],
    where: str,
    how: str,
    when: str | None = None,
) -> dict[str, Any]:
    """
    Build a memory_event dict from runtime context.

    Args:
        what:  Observable, verifiable description of the event.
        why:   Significance of the event (no mechanics or duplication of what/how).
        who:   List of active agents and/or the active_owner at time of event.
        where: System area or failure domain.
        how:   Execution path or mechanism that produced the event.
        when:  ISO 8601 timestamp. Defaults to current UTC time if not provided.

    Returns:
        A dict conforming to the memory_event schema, ready for append().
    """
    return {
        "what": what,
        "when": when or datetime.now(timezone.utc).isoformat(),
        "why": why,
        "who": who,
        "where": where,
        "how": how,
    }
