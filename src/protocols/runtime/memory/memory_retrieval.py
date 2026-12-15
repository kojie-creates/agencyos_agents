"""
InnerLight — Memory Retrieval

Additive query layer over memory_store. Does not modify the write path.

Supports filtering by supported dimensions:
    who:       agent name — checks membership in the event's who list
    where:     substring match against the event's where field
    how:       substring match against the event's how field
    when:      ISO 8601 range (when_from, when_to — both inclusive)

This module is read-only. It does not write to the store.
The append-only contract of memory_store is preserved.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from . import memory_store


def query(
    *,
    who: str | None = None,
    where: str | None = None,
    how: str | None = None,
    when_from: str | None = None,
    when_to: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """
    Query memory events by supported dimensions.

    All filters are optional and combinable. An event must match every
    supplied filter to be included in results.

    Args:
        who:       Agent name to match. Checks membership in event's who list.
        where:     Substring to match against event's where field.
        how:       Substring to match against event's how field.
        when_from: ISO 8601 lower bound (inclusive). Events at or after this time.
        when_to:   ISO 8601 upper bound (inclusive). Events at or before this time.
        limit:     Maximum number of results. None returns all matching events.

    Returns:
        List of matching memory_event dicts in chronological order (oldest first).
        Returns an empty list if no events match or the store is empty.
    """
    events = memory_store.get_all_events()

    dt_from: datetime | None = _parse_dt(when_from)
    dt_to: datetime | None = _parse_dt(when_to)

    results: list[dict[str, Any]] = []

    for event in events:
        if who is not None:
            event_who = event.get("who", [])
            if not isinstance(event_who, list) or who not in event_who:
                continue

        if where is not None:
            if where not in event.get("where", ""):
                continue

        if how is not None:
            if how not in event.get("how", ""):
                continue

        if dt_from is not None or dt_to is not None:
            event_dt = _parse_dt(event.get("when", ""))
            if event_dt is None:
                continue
            if dt_from is not None and event_dt < dt_from:
                continue
            if dt_to is not None and event_dt > dt_to:
                continue

        results.append(event)

    if limit is not None:
        results = results[-limit:]

    return results


def _parse_dt(value: str | None) -> datetime | None:
    """
    Parse an ISO 8601 timestamp string into a timezone-aware datetime.

    Returns None if the value is absent, empty, or unparseable.
    Timestamps without timezone info are assumed UTC.
    """
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None
