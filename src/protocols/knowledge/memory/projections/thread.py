"""
memory_core.projections.thread — Cross-session thread projection with lazy rebuild.

Projection contract:
  - Threads group related events across multiple sessions for the same user.
  - Thread membership is determined by shared `thread_id` in event payloads.
  - Projection is derived ONLY from raw events. It is never authoritative.
  - rebuild_policy is "lazy" — rebuild deferred until next read.
  - Projection records derived_from as a list of raw event_ids.
  - Projection records content_hash (SHA-256 of deterministic JSON content).
  - Deleting the projection and rebuilding from the same raw events produces
    an identical content_hash.
  - No thread data is written back into raw event files.
  - No cross-user data leakage: threads are always scoped to a single user_id.

Thread identification:
  Events participate in a thread when their payload contains a `thread_id` field
  (in payload or payload.causality or payload metadata). Events without thread_id
  are excluded from thread projections.

Rebuild:
  rebuild_thread(user_id, thread_id, ...) deletes the existing thread projection
  and regenerates it from raw events. Lazy rebuild is triggered on read when
  staleness is detected.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from knowledge.memory import derived_store
from knowledge.memory.indexer import _default_index_db_path, _get_connection


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECTION_TYPE = "thread"
REBUILD_POLICY = "lazy"


# ---------------------------------------------------------------------------
# Internal: thread event discovery
# ---------------------------------------------------------------------------

def _extract_thread_id(record: dict[str, Any]) -> str | None:
    """
    Extract thread_id from a raw event record.

    Checks (in order):
      1. payload.thread_id
      2. payload.causality.thread_id
      3. payload.metadata.thread_id

    Returns None if no thread_id is found.
    """
    payload = record.get("payload") or {}

    # Direct thread_id in payload
    tid = payload.get("thread_id")
    if isinstance(tid, str) and tid.strip():
        return tid.strip()

    # In causality sub-dict
    causality = payload.get("causality") or {}
    tid = causality.get("thread_id")
    if isinstance(tid, str) and tid.strip():
        return tid.strip()

    # In metadata sub-dict
    metadata = payload.get("metadata") or {}
    tid = metadata.get("thread_id")
    if isinstance(tid, str) and tid.strip():
        return tid.strip()

    return None


def _query_user_events_with_thread(
    user_id: str,
    thread_id: str,
    index_db_path: Path | str | None = None,
    raw_root: Path | str | None = None,
) -> list[dict[str, Any]]:
    """
    Query raw events for a user that belong to a specific thread.

    Uses the index to find all events for user_id, then reads raw records
    and filters by thread_id. Returns events in timestamp order.

    This ensures no cross-user data leakage — only events for the given
    user_id are ever queried.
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

    thread_events = []
    for row in rows:
        try:
            record = read_event(row["event_id"], index_db_path=index_db_path)
            if record is not None and _extract_thread_id(record) == thread_id:
                thread_events.append(record)
        except Exception:
            # Skip unreadable events — surface via corruption if needed
            continue

    return thread_events


def _generate_thread_content(
    thread_id: str,
    events: list[dict[str, Any]],
) -> str:
    """
    Generate deterministic JSON content for a thread projection.

    Identical inputs MUST produce identical output.
    """
    sessions_seen: list[str] = []
    entries = []

    for record in events:
        sid = record.get("session_id", "")
        if sid and sid not in sessions_seen:
            sessions_seen.append(sid)

        payload = record.get("payload") or {}
        entries.append({
            "event_id": record.get("event_id", ""),
            "session_id": sid,
            "sequence": record.get("sequence"),
            "what": payload.get("what", ""),
            "when": payload.get("when", ""),
        })

    thread_content = {
        "thread_id": thread_id,
        "event_count": len(entries),
        "session_count": len(sessions_seen),
        "sessions": sorted(sessions_seen),
        "entries": entries,
    }
    return json.dumps(thread_content, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_thread(
    user_id: str,
    thread_id: str,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Build or rebuild a thread projection from raw events.

    Scans all events for user_id, filters by thread_id, and writes a
    derived projection with lazy rebuild policy.

    Args:
        user_id:         User to scope the thread to (no cross-user leakage).
        thread_id:       Thread identifier to group by.
        index_db_path:   Override for raw event index DB path.
        derived_db_path: Override for derived projections DB path.

    Returns:
        Dict with projection_id, thread_id, user_id, event_count,
        session_count, derived_from, content_hash, rebuild_policy.
    """
    events = _query_user_events_with_thread(
        user_id=user_id,
        thread_id=thread_id,
        index_db_path=index_db_path,
    )

    event_ids = [e["event_id"] for e in events if "event_id" in e]
    content = _generate_thread_content(thread_id, events)

    projection_id = str(uuid.uuid4())
    write_result = derived_store.write_projection(
        projection_id=projection_id,
        session_id=f"thread:{thread_id}",  # synthetic session_id for thread scope
        user_id=user_id,
        projection_type=PROJECTION_TYPE,
        content=content,
        derived_from=event_ids,
        rebuild_policy=REBUILD_POLICY,
        version=1,
        derived_db_path=derived_db_path,
    )

    parsed = json.loads(content)
    return {
        "projection_id": projection_id,
        "thread_id": thread_id,
        "user_id": user_id,
        "event_count": parsed["event_count"],
        "session_count": parsed["session_count"],
        "sessions": parsed["sessions"],
        "derived_from": event_ids,
        "content_hash": write_result["content_hash"],
        "rebuild_policy": REBUILD_POLICY,
    }


def rebuild_thread(
    user_id: str,
    thread_id: str,
    session_id: str | None = None,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Rebuild a thread projection from raw events.

    Deletes existing thread projection and regenerates from raw.
    Given identical raw inputs, content_hash must match the original.

    The session_id and user_id params match the rebuilder dispatch signature.
    session_id is ignored — threads are scoped by user_id + thread_id.

    Args:
        user_id:         User the thread belongs to.
        thread_id:       Thread to rebuild (extracted from session_id if prefixed).
        session_id:      Ignored (present for rebuilder interface compatibility).
        index_db_path:   Override for raw event index DB path.
        derived_db_path: Override for derived projections DB path.

    Returns:
        Same dict as build_thread(), plus "rebuilt": True.
    """
    synthetic_session = f"thread:{thread_id}"

    derived_store.delete_session_projections(
        session_id=synthetic_session,
        projection_type=PROJECTION_TYPE,
        derived_db_path=derived_db_path,
    )

    result = build_thread(
        user_id=user_id,
        thread_id=thread_id,
        index_db_path=index_db_path,
        derived_db_path=derived_db_path,
    )
    result["rebuilt"] = True
    return result
