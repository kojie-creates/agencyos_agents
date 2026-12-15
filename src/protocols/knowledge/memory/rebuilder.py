"""
memory_core.rebuilder — Rebuild coordination for derived projections.

Rebuild policies (must match derived_store._VALID_REBUILD_POLICIES):
  eager       — rebuild immediately when a stale condition is detected
  lazy        — mark stale and defer rebuild until next read
  warn_stale  — surface stale status to caller; do not rebuild

Rebuild dispatch:
  Rebuilder routes to the correct projection-type handler.
  Currently registered: "session_summary" → memory_core.projections.summary.rebuild_summary

Invariants:
  - Rebuild NEVER modifies raw events.
  - Rebuild is deterministic: same raw inputs → same content_hash.
  - Stale projections are NEVER silently treated as fresh.
  - Staleness state is tracked via memory_core.staleness.
  - Rebuild failures are logged and surfaced; callers receive an explicit failure dict.

Public API:
  handle_staleness(
      projection_id, session_id, projection_type, user_id,
      rebuild_policy, current_event_ids, current_content_hash,
      stored_derived_from, stored_content_hash, ...
  ) -> dict

  rebuild_now(session_id, projection_type, user_id,
              stale_projection_id=None, ...) -> dict
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from knowledge.memory import staleness


# ---------------------------------------------------------------------------
# Projection type → rebuild handler registry
# ---------------------------------------------------------------------------

def _get_rebuild_handler(projection_type: str):
    """
    Return the rebuild function for the given projection_type.

    Raises:
        KeyError: If projection_type has no registered handler.
    """
    if projection_type == "session_summary":
        from knowledge.memory.projections.summary import rebuild_summary
        return rebuild_summary

    if projection_type == "thread":
        from knowledge.memory.projections.thread import rebuild_thread
        return rebuild_thread

    if projection_type == "pattern_signal":
        from knowledge.memory.projections.pattern import rebuild_patterns
        return rebuild_patterns

    raise KeyError(
        f"rebuilder: no rebuild handler registered for projection_type {projection_type!r}"
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def handle_staleness(
    projection_id: str,
    session_id: str,
    projection_type: str,
    user_id: str,
    rebuild_policy: str,
    current_event_ids: list[str],
    current_content_hash: str,
    stored_derived_from: list[str],
    stored_content_hash: str,
    current_version: int | None = None,
    stored_version: int | None = None,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Check staleness and apply the rebuild policy.

    Steps:
      1. Evaluate whether projection is stale via staleness.check_staleness().
      2. If fresh: return immediately with status='fresh'.
      3. If stale, apply rebuild_policy:
           eager      → rebuild immediately via rebuild_now(); return rebuild result.
           lazy       → return status='stale'; rebuild deferred until next read.
           warn_stale → return status='stale' with warning; no rebuild triggered.

    Stale projections are NEVER silently returned as fresh regardless of policy.

    Args:
        projection_id:        Projection to evaluate.
        session_id:           Session the projection belongs to.
        projection_type:      Type of projection.
        user_id:              User the projection belongs to.
        rebuild_policy:       "eager" | "lazy" | "warn_stale".
        current_event_ids:    Current raw event IDs for the session.
        current_content_hash: Hash recomputed from current raw inputs.
        stored_derived_from:  Event IDs from the stored projection record.
        stored_content_hash:  Hash from the stored projection record.
        current_version:      Current expected version integer (optional).
                              Passed through to check_staleness for version_bump
                              detection when provided alongside stored_version.
        stored_version:       Version integer stored in the projection record
                              (optional).
        index_db_path:        Override for raw event index DB path.
        derived_db_path:      Override for derived projections DB path.

    Returns:
        Dict with at minimum:
            projection_id:  str
            status:         'fresh' | 'stale' | 'rebuilt' | 'failed'
            rebuild_policy: str
        Additional fields vary by outcome.

    Raises:
        ValueError: If rebuild_policy is not a valid value.
    """
    _VALID_POLICIES = {"eager", "lazy", "warn_stale"}
    if rebuild_policy not in _VALID_POLICIES:
        raise ValueError(
            f"rebuilder: invalid rebuild_policy {rebuild_policy!r}; "
            f"must be one of {sorted(_VALID_POLICIES)}"
        )

    staleness_result = staleness.check_staleness(
        projection_id=projection_id,
        session_id=session_id,
        projection_type=projection_type,
        current_event_ids=current_event_ids,
        current_content_hash=current_content_hash,
        stored_derived_from=stored_derived_from,
        stored_content_hash=stored_content_hash,
        current_version=current_version,
        stored_version=stored_version,
        derived_db_path=derived_db_path,
    )

    if staleness_result["status"] == "fresh":
        return {
            "projection_id": projection_id,
            "status": "fresh",
            "rebuild_policy": rebuild_policy,
        }

    reason = staleness_result["reason"]

    if rebuild_policy == "eager":
        return rebuild_now(
            session_id=session_id,
            projection_type=projection_type,
            user_id=user_id,
            stale_projection_id=projection_id,
            index_db_path=index_db_path,
            derived_db_path=derived_db_path,
        )

    if rebuild_policy == "lazy":
        return {
            "projection_id": projection_id,
            "status": "stale",
            "reason": reason,
            "rebuild_policy": "lazy",
            "message": (
                f"Projection {projection_id!r} is stale (reason: {reason}). "
                "Rebuild deferred — trigger rebuild_now() on next read."
            ),
        }

    # warn_stale
    return {
        "projection_id": projection_id,
        "status": "stale",
        "reason": reason,
        "rebuild_policy": "warn_stale",
        "warning": (
            f"Projection {projection_id!r} is stale (reason: {reason}). "
            "Rebuild policy is warn_stale — projection will not be rebuilt automatically."
        ),
    }


def rebuild_now(
    session_id: str,
    projection_type: str,
    user_id: str,
    stale_projection_id: str | None = None,
    index_db_path: Path | str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Rebuild a projection immediately from raw events.

    Does NOT modify raw events.
    Deterministic: same raw inputs → same content_hash.

    State transitions:
      stale → rebuilding (before handler runs)
      rebuilding → fresh  (on success, new projection_id registered fresh)
      rebuilding → failed (on failure, staleness_log updated)

    Args:
        session_id:           Session to rebuild.
        projection_type:      Type of projection to rebuild.
        user_id:              User the projection belongs to.
        stale_projection_id:  Existing stale projection_id if known.
                              Used to drive staleness_log state transitions.
                              May be None if projection_id is not yet known.
        index_db_path:        Override for raw event index DB path.
        derived_db_path:      Override for derived projections DB path.

    Returns:
        Dict with:
            status:          'rebuilt' | 'failed'
            session_id:      str
            projection_type: str
            projection_id:   str | None  (new projection_id on success)
            content_hash:    str | None  (on success)
            failure_detail:  str | None  (on failure)
    """
    # Resolve handler — fail fast before touching staleness state.
    try:
        handler = _get_rebuild_handler(projection_type)
    except KeyError as exc:
        failure_detail = str(exc)
        if stale_projection_id:
            staleness.mark_failed(
                projection_id=stale_projection_id,
                failure_detail=failure_detail,
                derived_db_path=derived_db_path,
            )
        return {
            "status": "failed",
            "session_id": session_id,
            "projection_type": projection_type,
            "projection_id": stale_projection_id,
            "content_hash": None,
            "failure_detail": failure_detail,
        }

    # Transition stale → rebuilding.
    if stale_projection_id:
        staleness.mark_rebuilding(
            projection_id=stale_projection_id,
            session_id=session_id,
            projection_type=projection_type,
            derived_db_path=derived_db_path,
        )

    # Execute rebuild handler.
    try:
        result = handler(
            session_id=session_id,
            user_id=user_id,
            index_db_path=index_db_path,
            derived_db_path=derived_db_path,
        )
    except Exception as exc:  # noqa: BLE001
        failure_detail = f"rebuild_now: handler raised {type(exc).__name__}: {exc}"
        if stale_projection_id:
            staleness.mark_failed(
                projection_id=stale_projection_id,
                failure_detail=failure_detail,
                derived_db_path=derived_db_path,
            )
        return {
            "status": "failed",
            "session_id": session_id,
            "projection_type": projection_type,
            "projection_id": stale_projection_id,
            "content_hash": None,
            "failure_detail": failure_detail,
        }

    new_projection_id: str | None = result.get("projection_id")

    # Resolve the old stale record if the projection_id changed (normal rebuild case).
    if stale_projection_id and stale_projection_id != new_projection_id:
        staleness.mark_fresh(
            projection_id=stale_projection_id,
            derived_db_path=derived_db_path,
        )
    elif stale_projection_id and stale_projection_id == new_projection_id:
        # Same projection_id reused (INSERT OR REPLACE semantics in handler).
        staleness.mark_fresh(
            projection_id=stale_projection_id,
            derived_db_path=derived_db_path,
        )

    # Register the new projection_id as fresh.
    if new_projection_id and new_projection_id != stale_projection_id:
        staleness.register_fresh(
            projection_id=new_projection_id,
            session_id=session_id,
            projection_type=projection_type,
            derived_db_path=derived_db_path,
        )

    return {
        "status": "rebuilt",
        "session_id": session_id,
        "projection_type": projection_type,
        "projection_id": new_projection_id,
        "content_hash": result.get("content_hash"),
        "failure_detail": None,
    }
