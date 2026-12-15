"""
memory_core.projections.summary — Session summary projection with eager rebuild.

Projection contract:
  - Summary is derived ONLY from raw events. It is never authoritative.
  - Projection is created on session_close via on_session_close() (eager policy).
  - Projection records derived_from as a list of raw event_ids.
  - Projection records content_hash (SHA-256 of deterministic JSON content).
  - rebuild_policy is stored explicitly as "eager" on every projection record.
  - Deleting the projection and rebuilding from the same raw events produces
    an identical content_hash.
  - No summary content is written back into raw event files.

Trigger:
  Call on_session_close(session_id, user_id, ...) at session close time.
  The trigger reads raw events, generates the deterministic summary, and
  writes the projection via memory_core.derived_store.write_projection().

Rebuild:
  rebuild_summary(session_id, user_id, ...) deletes the existing session_summary
  projection and re-triggers on_session_close() from raw events.
  Given identical raw events, content_hash must match the original.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from knowledge.memory import derived_store
from knowledge.memory.event_filter import filter_events, FILTER_VERSION
from knowledge.memory.reader import read_session


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECTION_TYPE = "session_summary"
REBUILD_POLICY = "eager"
# Version includes filter version so projection versioning reflects filter changes.
PROJECTION_VERSION = 2  # bumped: semantic filter applied at v1.0.0


# ---------------------------------------------------------------------------
# Internal: summary content generator
# ---------------------------------------------------------------------------

def _generate_summary_content(events: list[dict[str, Any]]) -> str:
    """
    Generate a deterministic JSON summary from a list of raw event records.

    Identical inputs MUST produce identical output (required for rebuild
    integrity — deleting and rebuilding must yield the same content_hash).

    Args:
        events: List of raw event records in ascending sequence order.

    Returns:
        A deterministic JSON string (sort_keys=True, ensure_ascii=False).
    """
    if not events:
        return json.dumps(
            {"event_count": 0, "entries": []},
            ensure_ascii=False,
            sort_keys=True,
        )

    entries = []
    for record in events:
        payload = record.get("payload") or {}
        entries.append(
            {
                "event_id": record.get("event_id", ""),
                "sequence": record.get("sequence"),
                "what": payload.get("what", ""),
                "when": payload.get("when", ""),
                "why": payload.get("why", ""),
                "who": payload.get("who", []),
                "where": payload.get("where", ""),
                "how": payload.get("how", ""),
            }
        )

    summary = {
        "event_count": len(entries),
        "entries": entries,
    }
    # sort_keys=True enforces determinism — same events must produce same JSON.
    return json.dumps(summary, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def on_session_close(
    session_id: str,
    user_id: str,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Trigger eager summary projection creation on session close.

    Reads raw events for the session via the index, generates a deterministic
    summary, and writes the projection to the derived store with:
        projection_type = "session_summary"
        rebuild_policy  = "eager"
        derived_from    = [event_id, ...]  (all event_ids in the session)
        content_hash    = SHA-256 of the JSON summary content

    If the session has no events, a zero-event summary is written.
    If a projection for this session already exists, it is replaced
    (INSERT OR REPLACE semantics from derived_store).

    Args:
        session_id:      Session to summarize.
        user_id:         User this session belongs to.
        index_db_path:   Override for the raw event index DB path.
        derived_db_path: Override for the derived projections DB path.

    Returns:
        Dict with:
            projection_id:      UUID4 of the written projection.
            session_id:         Session summarized.
            user_id:            User.
            event_count:        Number of raw events included.
            derived_from:       List of event_ids included.
            content_hash:       SHA-256 of the summary content.
            rebuild_policy:     "eager".
            corrupt:            True if session reconstruction reported corruption.
            corruption_details: List of corruption messages (empty if clean).
    """
    # Read raw events for the session (index as locator only).
    reconstruction = read_session(
        session_id=session_id,
        index_db_path=index_db_path,
    )

    events = reconstruction.events

    # Apply semantic filter — only semantic events enter the projection.
    # All events remain in raw; filtering is projection-layer only.
    filter_result = filter_events(events)
    semantic_events = filter_result.semantic
    event_ids = [e["event_id"] for e in semantic_events if "event_id" in e]

    # Generate deterministic summary content from semantic events only.
    content = _generate_summary_content(semantic_events)

    # Write projection to derived store.
    projection_id = str(uuid.uuid4())
    write_result = derived_store.write_projection(
        projection_id=projection_id,
        session_id=session_id,
        user_id=user_id,
        projection_type=PROJECTION_TYPE,
        content=content,
        derived_from=event_ids,
        rebuild_policy=REBUILD_POLICY,
        version=PROJECTION_VERSION,
        derived_db_path=derived_db_path,
    )

    return {
        "projection_id": projection_id,
        "session_id": session_id,
        "user_id": user_id,
        "event_count": reconstruction.event_count,
        "semantic_event_count": filter_result.semantic_count,
        "operational_event_count": filter_result.operational_count,
        "filter_version": filter_result.filter_version,
        "derived_from": event_ids,
        "content_hash": write_result["content_hash"],
        "rebuild_policy": REBUILD_POLICY,
        "corrupt": reconstruction.corrupt,
        "corruption_details": reconstruction.corruption_details,
    }


def rebuild_summary(
    session_id: str,
    user_id: str,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Rebuild the session summary projection from raw events.

    Deletes the existing session_summary projection for this session (if any)
    and regenerates it by calling on_session_close(). Given identical raw
    inputs, the resulting content_hash must match the original.

    Args:
        session_id:      Session to rebuild.
        user_id:         User this session belongs to.
        index_db_path:   Override for the raw event index DB path.
        derived_db_path: Override for the derived projections DB path.

    Returns:
        Same dict as on_session_close(), plus "rebuilt": True.
    """
    # Delete existing projection for this session and type.
    derived_store.delete_session_projections(
        session_id=session_id,
        projection_type=PROJECTION_TYPE,
        derived_db_path=derived_db_path,
    )

    # Rebuild from raw.
    result = on_session_close(
        session_id=session_id,
        user_id=user_id,
        index_db_path=index_db_path,
        derived_db_path=derived_db_path,
    )
    result["rebuilt"] = True
    return result
