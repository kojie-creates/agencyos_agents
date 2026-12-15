"""
InnerLight — Session Compression (WQ-203)

Pure function that scans a memory store for compressible windows and returns
summary events. No side effects, no I/O, no store mutation.

See: context/governance/session_compression_contract.md
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any


def compress_session(
    store: list[dict],
    *,
    now: datetime | None = None,
) -> list[dict]:
    """Scan the store for compressible windows. Return summary events to append.

    Does NOT mutate the input store. Does NOT append events.
    Caller is responsible for appending returned summaries via append().

    Returns empty list if no windows are eligible.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    # Ensure now is timezone-aware UTC
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # --- Collect uncompressed events ---
    uncompressed: list[dict[str, Any]] = [
        e for e in store if e.get("compression_marker") is None
    ]

    if not uncompressed:
        return []

    # --- Check triggers (S1) ---
    count = len(uncompressed)
    byte_size = sum(len(json.dumps(e)) for e in uncompressed)

    # Parse oldest event timestamp
    oldest_age_days = 0.0
    for e in uncompressed:
        when_str = e.get("when", "")
        try:
            when_dt = _parse_iso(when_str)
            age = (now - when_dt).total_seconds() / 86400
            if age > oldest_age_days:
                oldest_age_days = age
        except (ValueError, TypeError):
            continue

    trigger_met = count >= 200 or byte_size >= 500_000 or oldest_age_days >= 30

    if not trigger_met:
        return []

    # --- Group by calendar day UTC (S2.1) ---
    day_buckets: dict[str, list[dict[str, Any]]] = {}
    for e in uncompressed:
        when_str = e.get("when", "")
        try:
            when_dt = _parse_iso(when_str)
        except (ValueError, TypeError):
            continue
        day_key = when_dt.strftime("%Y-%m-%d")
        day_buckets.setdefault(day_key, []).append(e)

    cutoff = now - timedelta(hours=24)

    summaries: list[dict[str, Any]] = []
    for day_key, events in sorted(day_buckets.items()):
        # Window eligibility: >= 5 events
        if len(events) < 5:
            continue

        # Most recent event in window must be older than 24h
        latest_dt = max(_parse_iso(e["when"]) for e in events)
        if latest_dt >= cutoff:
            continue

        summaries.append(_build_summary(events, day_key))

    return summaries


def _build_summary(events: list[dict[str, Any]], day_key: str) -> dict[str, Any]:
    """Build a single summary event from a day-window of events (S2.2-2.4)."""
    n = len(events)

    # Timestamps
    timestamps = [_parse_iso(e["when"]) for e in events]
    earliest = min(timestamps)
    latest = max(timestamps)

    # who: union, deduplicated, sorted
    who_set: set[str] = set()
    for e in events:
        who_val = e.get("who", [])
        if isinstance(who_val, list):
            who_set.update(who_val)
    who_sorted = sorted(who_set)

    # where: deduplicated, joined with " ; "
    where_seen: list[str] = []
    where_set: set[str] = set()
    for e in events:
        w = e.get("where", "")
        if w and w not in where_set:
            where_seen.append(w)
            where_set.add(w)
    where_joined = " ; ".join(where_seen)

    # what: prefixed, semicolon-delimited unique values, truncated at 2000 chars
    prefix = f"[COMPRESSED {n} events, {day_key}] "
    what_seen: list[str] = []
    what_set: set[str] = set()
    for e in events:
        wh = e.get("what", "")
        if wh and wh not in what_set:
            what_seen.append(wh)
            what_set.add(wh)
    what_joined = _truncate_what(prefix, what_seen, 2000)

    # why: first non-empty why, truncated to 300 chars
    why_value = ""
    for e in events:
        wy = e.get("why", "")
        if isinstance(wy, str) and wy.strip():
            why_value = wy.strip()
            break
    if len(why_value) > 300:
        why_value = why_value[:300]

    # how: deduplicated, joined with " ; "
    how_seen: list[str] = []
    how_set: set[str] = set()
    for e in events:
        h = e.get("how", "")
        if h and h not in how_set:
            how_seen.append(h)
            how_set.add(h)
    how_joined = " ; ".join(how_seen)

    return {
        "what": what_joined,
        "when": earliest.isoformat(),
        "why": why_value,
        "who": who_sorted,
        "where": where_joined,
        "how": how_joined,
        "compression_marker": "summary",
        "compressed_range": {
            "start": earliest.isoformat(),
            "end": latest.isoformat(),
            "source_count": n,
        },
    }


def _truncate_what(prefix: str, values: list[str], limit: int) -> str:
    """Build the what field with truncation at limit chars."""
    if not values:
        return prefix.rstrip()

    result = prefix
    included: list[str] = []
    for i, v in enumerate(values):
        candidate = result + "; ".join(included + [v]) if included else result + v
        if len(candidate) <= limit:
            included.append(v)
        else:
            remaining = len(values) - len(included)
            suffix = f" [...{remaining} more]"
            # Build final with what we have so far
            base = result + "; ".join(included) if included else result.rstrip()
            # Check if base + suffix fits
            if len(base + suffix) <= limit:
                return base + suffix
            # Trim base to fit suffix
            return base[: limit - len(suffix)] + suffix

    return result + "; ".join(included)


def _parse_iso(s: str) -> datetime:
    """Parse an ISO 8601 timestamp string to a timezone-aware datetime."""
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt
