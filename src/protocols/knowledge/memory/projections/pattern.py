"""
memory_core.projections.pattern — Behavior pattern signal projection with lazy rebuild.

Projection contract:
  - Pattern signals are derived from recurring event patterns within a user's raw events.
  - Patterns are identified by the `what` field frequency across sessions.
  - Projection is derived ONLY from raw events. It is never authoritative.
  - rebuild_policy is "lazy" — rebuild deferred until next read.
  - Projection records derived_from as a list of raw event_ids.
  - Projection records content_hash (SHA-256 of deterministic JSON content).
  - Deleting the projection and rebuilding from the same raw events produces
    an identical content_hash.
  - No pattern data is written back into raw event files.
  - No cross-user data leakage: patterns are always scoped to a single user_id.

Pattern detection:
  Events are grouped by their payload `what` field. A pattern_signal is emitted
  when a `what` value appears across multiple sessions or with significant frequency.
  The projection captures frequency, session spread, and temporal range.

Rebuild:
  rebuild_patterns(user_id, ...) deletes existing pattern projections and
  regenerates from raw events. Lazy rebuild is triggered on read when
  staleness is detected.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from knowledge.memory import derived_store
from knowledge.memory.event_filter import filter_events, FILTER_VERSION
from knowledge.memory.indexer import _default_index_db_path, _get_connection


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECTION_TYPE = "pattern_signal"
REBUILD_POLICY = "lazy"
PROJECTION_VERSION = 2  # bumped: semantic filter applied at v1.0.0

# Minimum occurrences or session spread to qualify as a pattern
_MIN_OCCURRENCES = 2
_MIN_SESSION_SPREAD = 1  # at least 1 session (all events qualify for frequency)


# ---------------------------------------------------------------------------
# Internal: pattern detection
# ---------------------------------------------------------------------------

def _query_user_events(
    user_id: str,
    index_db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """
    Read all raw events for a user via index + raw read path.

    Returns events in timestamp order. Scoped to single user_id
    to prevent cross-user data leakage.
    """
    from knowledge.memory.reader import read_event

    db_path = Path(index_db_path) if index_db_path is not None else _default_index_db_path()

    if not db_path.exists():
        return []

    conn = _get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT event_id FROM raw_event_index
            WHERE user_id = ?
            ORDER BY timestamp ASC, sequence ASC
            """,
            (user_id,),
        ).fetchall()
    finally:
        conn.close()

    events = []
    for row in rows:
        try:
            record = read_event(row["event_id"], index_db_path=index_db_path)
            if record is not None:
                events.append(record)
        except Exception:
            continue

    return events


def _detect_patterns(
    events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Detect behavior patterns from raw events.

    Groups events by payload.what and computes:
      - frequency (total count)
      - session_spread (number of distinct sessions)
      - first_seen / last_seen timestamps
      - source event_ids

    Returns patterns sorted deterministically by (what, first_seen).
    """
    # Group by what field
    groups: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "what": "",
        "count": 0,
        "sessions": set(),
        "event_ids": [],
        "first_seen": None,
        "last_seen": None,
    })

    for record in events:
        payload = record.get("payload") or {}
        what = payload.get("what", "")
        if not what:
            continue

        g = groups[what]
        g["what"] = what
        g["count"] += 1
        g["sessions"].add(record.get("session_id", ""))
        g["event_ids"].append(record.get("event_id", ""))

        when = payload.get("when", "")
        if when:
            if g["first_seen"] is None or when < g["first_seen"]:
                g["first_seen"] = when
            if g["last_seen"] is None or when > g["last_seen"]:
                g["last_seen"] = when

    # Filter to qualifying patterns
    patterns = []
    for what_val, g in groups.items():
        if g["count"] >= _MIN_OCCURRENCES:
            patterns.append({
                "what": g["what"],
                "frequency": g["count"],
                "session_spread": len(g["sessions"]),
                "sessions": sorted(g["sessions"]),
                "first_seen": g["first_seen"] or "",
                "last_seen": g["last_seen"] or "",
                "event_ids": g["event_ids"],
            })

    # Deterministic sort
    patterns.sort(key=lambda p: (p["what"], p["first_seen"]))
    return patterns


def _generate_pattern_content(
    user_id: str,
    patterns: list[dict[str, Any]],
    total_events: int,
) -> str:
    """
    Generate deterministic JSON content for a pattern signal projection.

    Identical inputs MUST produce identical output.
    """
    # Strip event_ids from pattern entries (they go in derived_from)
    entries = []
    for p in patterns:
        entries.append({
            "what": p["what"],
            "frequency": p["frequency"],
            "session_spread": p["session_spread"],
            "sessions": p["sessions"],
            "first_seen": p["first_seen"],
            "last_seen": p["last_seen"],
        })

    content = {
        "user_id": user_id,
        "total_events_analyzed": total_events,
        "pattern_count": len(entries),
        "patterns": entries,
    }
    return json.dumps(content, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_patterns(
    user_id: str,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Build a pattern signal projection from raw events for a user.

    Scans all events for user_id, detects behavior patterns, and writes
    a derived projection with lazy rebuild policy.

    Args:
        user_id:         User to analyze (no cross-user leakage).
        index_db_path:   Override for raw event index DB path.
        derived_db_path: Override for derived projections DB path.

    Returns:
        Dict with projection_id, user_id, pattern_count, total_events,
        derived_from, content_hash, rebuild_policy.
    """
    all_events = _query_user_events(
        user_id=user_id,
        index_db_path=index_db_path,
    )

    # Apply semantic filter — patterns are detected only from semantic events.
    # Operational events (verifications, status checks) remain in raw but are
    # excluded from pattern detection to prevent noise from dominating signals.
    filter_result = filter_events(all_events)
    semantic_events = filter_result.semantic

    patterns = _detect_patterns(semantic_events)

    # Collect all event_ids that contributed to any pattern
    all_event_ids: list[str] = []
    seen: set[str] = set()
    for p in patterns:
        for eid in p["event_ids"]:
            if eid not in seen:
                all_event_ids.append(eid)
                seen.add(eid)

    content = _generate_pattern_content(user_id, patterns, len(semantic_events))

    projection_id = str(uuid.uuid4())
    write_result = derived_store.write_projection(
        projection_id=projection_id,
        session_id=f"patterns:{user_id}",  # synthetic session_id for user-scope
        user_id=user_id,
        projection_type=PROJECTION_TYPE,
        content=content,
        derived_from=all_event_ids,
        rebuild_policy=REBUILD_POLICY,
        version=PROJECTION_VERSION,
        derived_db_path=derived_db_path,
    )

    return {
        "projection_id": projection_id,
        "user_id": user_id,
        "pattern_count": len(patterns),
        "total_events_analyzed": filter_result.semantic_count,
        "operational_events_excluded": filter_result.operational_count,
        "filter_version": filter_result.filter_version,
        "derived_from": all_event_ids,
        "content_hash": write_result["content_hash"],
        "rebuild_policy": REBUILD_POLICY,
    }


def rebuild_patterns(
    user_id: str,
    session_id: str | None = None,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Rebuild pattern signal projections from raw events.

    Deletes existing pattern projections for this user and regenerates
    from raw. Given identical raw inputs, content_hash must match.

    The session_id param is present for rebuilder interface compatibility
    and is ignored.

    Args:
        user_id:         User to rebuild patterns for.
        session_id:      Ignored (present for rebuilder interface compatibility).
        index_db_path:   Override for raw event index DB path.
        derived_db_path: Override for derived projections DB path.

    Returns:
        Same dict as build_patterns(), plus "rebuilt": True.
    """
    synthetic_session = f"patterns:{user_id}"

    derived_store.delete_session_projections(
        session_id=synthetic_session,
        projection_type=PROJECTION_TYPE,
        derived_db_path=derived_db_path,
    )

    result = build_patterns(
        user_id=user_id,
        index_db_path=index_db_path,
        derived_db_path=derived_db_path,
    )
    result["rebuilt"] = True
    return result
