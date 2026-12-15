"""
memory_core.causality — Causality enforcement for derived knowledge usage.

Every use of derived knowledge must produce a first-class raw event:
  retrieval_use      — emitted when a derived projection is read/retrieved
  derived_injection  — emitted when derived content is injected into a turn

Invariants:
  - No derived usage without a corresponding causality event in the raw layer.
  - Missing causality logging is a hard failure (CausalityViolation).
  - Causality events are first-class raw events — they flow through writer.append().
  - Full causal chain is reconstructable from raw events alone.
  - No silent bypass of the causality system.

Public API:
  emit_retrieval_use(session_id, user_id, projection_id, projection_type,
                     derived_from, retrieval_context, ...) -> WriteResult
  emit_derived_injection(session_id, user_id, projection_id, projection_type,
                         derived_from, injection_target, ...) -> WriteResult
  require_causality(event_type, projection_id) — guard that raises on bypass
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from knowledge.memory.types import WriteResult


class CausalityViolation(Exception):
    """
    Raised when derived knowledge is used without causality logging.

    This is a hard failure — no silent bypass is permitted.
    """


# ---------------------------------------------------------------------------
# Valid causality event types
# ---------------------------------------------------------------------------

CAUSALITY_EVENT_TYPES: frozenset[str] = frozenset({
    "retrieval_use",
    "derived_injection",
})


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_causality_envelope(
    event_type: str,
    session_id: str,
    user_id: str,
    projection_id: str,
    projection_type: str,
    derived_from: list[str],
    context_detail: str,
) -> dict[str, Any]:
    """
    Build a raw event envelope for a causality event.

    Args:
        event_type:      "retrieval_use" or "derived_injection".
        session_id:      Session where the usage occurs.
        user_id:         User performing the action.
        projection_id:   ID of the derived projection being used.
        projection_type: Type of the derived projection.
        derived_from:    List of raw event_ids the projection was built from.
        context_detail:  Human-readable description of the usage context.

    Returns:
        A valid raw event envelope dict.
    """
    if event_type not in CAUSALITY_EVENT_TYPES:
        raise ValueError(
            f"causality: invalid event_type {event_type!r}; "
            f"must be one of: {sorted(CAUSALITY_EVENT_TYPES)}"
        )

    if not projection_id or not isinstance(projection_id, str):
        raise CausalityViolation(
            "causality: projection_id is required and must be a non-empty string"
        )

    if not isinstance(derived_from, list) or len(derived_from) == 0:
        raise CausalityViolation(
            f"causality: derived_from must be a non-empty list of raw event_ids "
            f"for {event_type} on projection {projection_id!r}"
        )

    return {
        "event_id": str(uuid.uuid4()),
        "session_id": session_id,
        "user_id": user_id,
        "payload": {
            "what": event_type,
            "when": _now_iso(),
            "why": f"causality tracking: {event_type} for projection {projection_id}",
            "who": ["causality_system"],
            "where": "memory_core.causality",
            "how": context_detail,
            "causality": {
                "event_type": event_type,
                "projection_id": projection_id,
                "projection_type": projection_type,
                "derived_from": derived_from,
            },
        },
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def emit_retrieval_use(
    session_id: str,
    user_id: str,
    projection_id: str,
    projection_type: str,
    derived_from: list[str],
    retrieval_context: str = "projection retrieved for read",
    raw_root: Path | str | None = None,
) -> WriteResult:
    """
    Emit a retrieval_use event when a derived projection is read/retrieved.

    This MUST be called every time derived data is accessed. Failure to call
    this before using derived data is a CausalityViolation.

    Args:
        session_id:        Session where retrieval occurs.
        user_id:           User performing the retrieval.
        projection_id:     ID of the projection being retrieved.
        projection_type:   Type of projection (e.g. "session_summary").
        derived_from:      Raw event_ids the projection was built from.
        retrieval_context: Human-readable context for the retrieval.
        raw_root:          Override for raw storage root.

    Returns:
        WriteResult from the raw append.

    Raises:
        CausalityViolation: If required fields are missing or invalid.
        RawWriteError:      If the underlying write fails.
    """
    from knowledge.memory.writer import append

    envelope = _build_causality_envelope(
        event_type="retrieval_use",
        session_id=session_id,
        user_id=user_id,
        projection_id=projection_id,
        projection_type=projection_type,
        derived_from=derived_from,
        context_detail=retrieval_context,
    )
    return append(envelope, raw_root=raw_root)


def emit_derived_injection(
    session_id: str,
    user_id: str,
    projection_id: str,
    projection_type: str,
    derived_from: list[str],
    injection_target: str = "turn context",
    raw_root: Path | str | None = None,
) -> WriteResult:
    """
    Emit a derived_injection event when derived content is injected into a turn.

    This MUST be called every time derived data is injected into active context.
    Failure to call this before injection is a CausalityViolation.

    Args:
        session_id:       Session where injection occurs.
        user_id:          User whose turn receives the injection.
        projection_id:    ID of the projection being injected.
        projection_type:  Type of projection.
        derived_from:     Raw event_ids the projection was built from.
        injection_target: Description of where the data is injected.
        raw_root:         Override for raw storage root.

    Returns:
        WriteResult from the raw append.

    Raises:
        CausalityViolation: If required fields are missing or invalid.
        RawWriteError:      If the underlying write fails.
    """
    from knowledge.memory.writer import append

    envelope = _build_causality_envelope(
        event_type="derived_injection",
        session_id=session_id,
        user_id=user_id,
        projection_id=projection_id,
        projection_type=projection_type,
        derived_from=derived_from,
        context_detail=f"derived_injection into {injection_target}",
    )
    return append(envelope, raw_root=raw_root)


def require_causality(
    event_type: str,
    projection_id: str,
) -> None:
    """
    Guard function: raises CausalityViolation if called without prior logging.

    This is a sentinel — callers should invoke the appropriate emit_* function
    BEFORE using derived data, then call this only as a defensive check.
    In practice, integration points should call emit_* directly and let the
    hard failure propagate if the write fails.

    Use this at enforcement boundaries where you want to assert that
    a causality event was emitted but cannot verify it inline.

    Args:
        event_type:    Expected causality event type.
        projection_id: Projection that should have been logged.

    Raises:
        CausalityViolation: Always — this is a guard that indicates the
                            caller reached a derived-usage point without
                            having emitted the required causality event.
    """
    raise CausalityViolation(
        f"causality: derived usage of projection {projection_id!r} "
        f"reached enforcement boundary without {event_type} event. "
        f"No derived usage without causality logging."
    )
