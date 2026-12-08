"""
InnerLight — Memory Access

Access control layer over memory_retrieval. Enforces tier boundaries and
access constraints defined in context/schemas/memory_tier_definitions.md.

This module is the governed entry point for retrieval in injection-context use.
Callers that need boundary-safe retrieval must use bounded_query(), not
memory_retrieval.query() directly.

Tier 2 Injection Boundary:
    Kernel injection is capped at 20 events (read_all(n=20) default).
    Retrieval results used in injection context must pass through
    bounded_query() to enforce this cap and prevent bypass.

Semantic filtering (WQ-072):
    After retrieval, results are filtered through event_filter.is_semantic()
    to exclude operational noise from injection context. Raw events from
    memory_store use a flat schema; _to_filter_envelope() wraps each flat
    event into the envelope format expected by event_filter before
    classification. The original flat event is returned if it passes.

Authority: context/schemas/memory_tier_definitions.md — Tier 2 constraints.
"""

from __future__ import annotations

from typing import Any

from knowledge.memory.event_filter import is_semantic

from . import memory_retrieval

# Tier 2 injection cap — declared in context/schemas/memory_tier_definitions.md.
# Do not change this value without an explicit governance decision.
# Matches the read_all(n=20) default enforced in host_router._handle_general_conversation().
TIER_2_INJECTION_CAP: int = 20


def _to_filter_envelope(event: dict[str, Any]) -> dict[str, Any]:
    """
    Wrap a flat memory_store event into the envelope format expected by
    event_filter.classify_event().

    memory_store events are flat: {what, when, why, who, where, how}.
    event_filter expects:        {payload: {what, why, ...}}.

    The original flat event is used as the payload so that classify_event()
    can access the what/why fields it uses for classification.
    """
    return {"payload": event}


def bounded_query(
    *,
    who: str | None = None,
    where: str | None = None,
    how: str | None = None,
    when_from: str | None = None,
    when_to: str | None = None,
) -> list[dict[str, Any]]:
    """
    Boundary-enforced retrieval for injection-context use.

    Wraps memory_retrieval.query(), hard-caps results at TIER_2_INJECTION_CAP,
    and filters out operational events via event_filter before returning.

    The cap is applied at retrieval time (not caller-configurable). Semantic
    filtering is applied after retrieval and before return — operational events
    are excluded from the injection context. Events that do not meet any
    semantic criterion are dropped; uncertain events default to operational
    (conservative exclusion).

    Use this function whenever retrieval results may be used in kernel injection
    context (Tier 2). Do not call memory_retrieval.query() directly from
    injection paths.

    Args:
        who:       Agent name to match (membership in event's who list).
        where:     Substring match against event's where field.
        how:       Substring match against event's how field.
        when_from: ISO 8601 lower bound (inclusive).
        when_to:   ISO 8601 upper bound (inclusive).

    Returns:
        List of semantic memory_event dicts, capped at TIER_2_INJECTION_CAP (20)
        before filtering, in chronological order (oldest first).
        Empty list if no events match or all retrieved events are operational.
    """
    raw = memory_retrieval.query(
        who=who,
        where=where,
        how=how,
        when_from=when_from,
        when_to=when_to,
        limit=TIER_2_INJECTION_CAP,
    )
    return [e for e in raw if is_semantic(_to_filter_envelope(e))]
