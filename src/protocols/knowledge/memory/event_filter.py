"""
memory_core.event_filter — Semantic event classifier for projection filtering.

Purpose:
  Determine which raw events carry semantic signal worth including in derived
  projections (summary, pattern, vector). Operational events — command execution
  confirmations, status checks, runtime verifications — are truthful but low-signal
  for context reuse, pattern detection, and semantic retrieval.

Design:
  This is a classifier, not a blacklist.

  Rather than enumerating what to exclude, it defines positive criteria for
  what qualifies as a semantic event. Events that do not meet any semantic
  criterion are classified as operational and excluded from derived layers.

  Raw storage is never affected. All events remain fully recorded and
  reconstructable. Filtering happens only at projection/derived layer.

Event classes:
  semantic    — carries signal useful for context reuse, pattern detection,
                or semantic retrieval (summaries, embeddings, threads)
  operational — command execution confirmation, status check, runtime
                verification; useful for audit/trace but not for memory

Classification criteria (an event is semantic if ANY of these match):
  1. what_is_state_change  — `what` describes a state, decision, or progress
                             (does NOT match command execution patterns)
  2. has_thread_id         — event is part of a named thread (explicit grouping)
  3. has_semantic_why      — `why` field carries non-generic intent
                             (not "First successful..." / "First verified..." markers)
  4. has_metadata_markers  — payload contains `thread_id`, `topic`, or `intent`

Conservative default: if classification is uncertain, return OPERATIONAL.
It is better to miss semantic signal than to flood projections with noise.

Public API:
  EventClass                           — enum: SEMANTIC | OPERATIONAL
  classify_event(event) -> EventClass  — classify a single raw event record
  is_semantic(event) -> bool           — True if event carries semantic signal
  filter_events(events) -> FilterResult — filter a list, return both classes + counts

Constants:
  FILTER_VERSION   — version string for audit trail in projection records
  OPERATIONAL_WHAT_PATTERNS  — compiled regex patterns for command-execution whats
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Version — bump when filter criteria change
# ---------------------------------------------------------------------------

FILTER_VERSION: str = "1.0.0"


# ---------------------------------------------------------------------------
# Event class
# ---------------------------------------------------------------------------

class EventClass(str, Enum):
    SEMANTIC    = "semantic"
    OPERATIONAL = "operational"


# ---------------------------------------------------------------------------
# Operational `what` patterns
# (events whose `what` matches these are classified operational)
# ---------------------------------------------------------------------------

_OPERATIONAL_WHAT_PATTERNS: list[re.Pattern[str]] = [
    # Command execution confirmations: "/verify executed", "/runtime executed", etc.
    re.compile(r"^/[\w_]+ executed", re.IGNORECASE),
    # "First X executed/returned/verified this session"
    re.compile(r"^first\s+\w+\s+(executed|returned|verified|command)", re.IGNORECASE),
    # System verification markers
    re.compile(r"system verified", re.IGNORECASE),
    # Status check patterns
    re.compile(r"^(status|health|ping|heartbeat|check)\s*(ok|pass|verified|complete)?$", re.IGNORECASE),
    # Causality bookkeeping events (not memory-worthy themselves)
    re.compile(r"^(retrieval_use|derived_injection)$", re.IGNORECASE),
]

# Operational `why` markers — even if `what` seems neutral, these `why` values
# indicate the event is a runtime operational marker, not a semantic decision.
_OPERATIONAL_WHY_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^first (successful|verified|executed|completed)", re.IGNORECASE),
    re.compile(r"^causality tracking:", re.IGNORECASE),
    re.compile(r"marks session as (live|active|started)", re.IGNORECASE),
]


# ---------------------------------------------------------------------------
# Semantic signal indicators
# ---------------------------------------------------------------------------

# `what` values that are strongly semantic regardless of other fields
_SEMANTIC_WHAT_PATTERNS: list[re.Pattern[str]] = [
    # Design / architecture decisions
    re.compile(r"(decision|decided|resolved|locked|defined|established)", re.IGNORECASE),
    # Work progress
    re.compile(r"(completed|implemented|shipped|closed|merged|deployed)", re.IGNORECASE),
    # User context
    re.compile(r"(preference|intent|goal|request|feedback|constraint)", re.IGNORECASE),
    # State changes with meaning
    re.compile(r"(changed|updated|modified|added|removed|migrated)", re.IGNORECASE),
    # Observations and findings
    re.compile(r"(observed|found|detected|identified|confirmed)", re.IGNORECASE),
]

# Payload fields that indicate semantic grouping or intent
_SEMANTIC_PAYLOAD_KEYS: frozenset[str] = frozenset({
    "thread_id", "topic", "intent", "decision", "outcome", "milestone",
})


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

def classify_event(event: dict[str, Any]) -> EventClass:
    """
    Classify a raw event record as SEMANTIC or OPERATIONAL.

    Args:
        event: A raw event record dict with at minimum a `payload` key.

    Returns:
        EventClass.SEMANTIC or EventClass.OPERATIONAL.

    Conservative default: OPERATIONAL if classification is uncertain.
    """
    if not isinstance(event, dict):
        return EventClass.OPERATIONAL

    payload = event.get("payload") or {}
    if not isinstance(payload, dict):
        return EventClass.OPERATIONAL

    what: str = str(payload.get("what") or "").strip()
    why: str  = str(payload.get("why")  or "").strip()

    # --- Hard OPERATIONAL checks first ---

    # 1. `what` matches an operational pattern → operational
    for pattern in _OPERATIONAL_WHAT_PATTERNS:
        if pattern.search(what):
            return EventClass.OPERATIONAL

    # 2. `why` matches an operational marker → operational
    for pattern in _OPERATIONAL_WHY_PATTERNS:
        if pattern.search(why):
            return EventClass.OPERATIONAL

    # --- Semantic signal checks ---

    # 3. `what` matches a semantic pattern → semantic
    for pattern in _SEMANTIC_WHAT_PATTERNS:
        if pattern.search(what):
            return EventClass.SEMANTIC

    # 4. Payload contains semantic grouping keys → semantic
    # Check top-level payload and one level of nesting
    for key in _SEMANTIC_PAYLOAD_KEYS:
        if key in payload:
            return EventClass.SEMANTIC
    for nested_key in ("causality", "metadata"):
        nested = payload.get(nested_key)
        if isinstance(nested, dict):
            for key in _SEMANTIC_PAYLOAD_KEYS:
                if key in nested:
                    return EventClass.SEMANTIC

    # 5. `what` is non-empty and doesn't look like a command → semantic if
    #    it contains a meaningful verb or noun that isn't a slash command
    if what and not what.startswith("/"):
        # A non-empty what that passed operational checks and has a real why
        # (longer than a short generic phrase) gets the benefit of the doubt
        if len(why) > 40 and not any(p.search(why) for p in _OPERATIONAL_WHY_PATTERNS):
            return EventClass.SEMANTIC

    # Default: conservative — exclude if uncertain
    return EventClass.OPERATIONAL


def is_semantic(event: dict[str, Any]) -> bool:
    """
    Return True if the event carries semantic signal for derived projections.

    Args:
        event: A raw event record dict.

    Returns:
        True if SEMANTIC, False if OPERATIONAL.
    """
    return classify_event(event) == EventClass.SEMANTIC


# ---------------------------------------------------------------------------
# Batch filter
# ---------------------------------------------------------------------------

@dataclass
class FilterResult:
    """
    Result of filtering a list of events.

    Attributes:
        semantic:          Events classified as semantic (included in projections).
        operational:       Events classified as operational (excluded from projections).
        semantic_count:    Number of semantic events.
        operational_count: Number of operational events excluded.
        total_count:       Total events evaluated.
        filter_version:    Version of the filter rules applied.
    """
    semantic: list[dict[str, Any]]
    operational: list[dict[str, Any]]
    semantic_count: int
    operational_count: int
    total_count: int
    filter_version: str = field(default_factory=lambda: FILTER_VERSION)


def filter_events(events: list[dict[str, Any]]) -> FilterResult:
    """
    Classify and partition a list of raw event records.

    Args:
        events: List of raw event records.

    Returns:
        FilterResult with semantic and operational partitions plus counts.
        filtered_count in projection outputs should use operational_count.
    """
    semantic: list[dict[str, Any]] = []
    operational: list[dict[str, Any]] = []

    for event in events:
        if is_semantic(event):
            semantic.append(event)
        else:
            operational.append(event)

    return FilterResult(
        semantic=semantic,
        operational=operational,
        semantic_count=len(semantic),
        operational_count=len(operational),
        total_count=len(events),
        filter_version=FILTER_VERSION,
    )
