"""Target drift detector — compares target-parameter similarity.

Uses Jaccard similarity on set-of-tokens extracted from the event payload
as a simple proxy for embedding comparison.  Full embedding-based semantic
comparison is deferred to Phase 2.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.models import DriftSignal

logger = logging.getLogger(__name__)

# Keys in the event dict that are considered "target parameters".
_TARGET_KEYS = ["session_id", "event_type", "ticket_ref"]

# Default window split ratio (same convention as _action_drift).
_BASELINE_RATIO = 0.5


def _extract_tokens(event: dict) -> set[str]:
    """Extract a token set from *event* that represents its 'target'.

    Tokens are flattened string representations of the selected fields.
    """
    tokens: set[str] = set()
    for key in _TARGET_KEYS:
        val = event.get(key)
        if val is not None:
            # Flatten list values.
            if isinstance(val, list):
                for item in val:
                    tokens.add(str(item))
            else:
                tokens.add(str(val))
    # Also include all top-level key names as structural tokens.
    tokens.update(f"__key_{k}__" for k in event)
    return tokens


def _jaccard_similarity(a: set[str], b: set[str]) -> float:
    """Jaccard similarity coefficient: |intersection| / |union|."""
    union = a | b
    if not union:
        return 1.0
    return len(a & b) / len(union)


def _jaccard_distance(a: set[str], b: set[str]) -> float:
    """1 - Jaccard similarity."""
    return 1.0 - _jaccard_similarity(a, b)


def _baseline_tokens(events: list[dict]) -> set[str]:
    """Produce a representative token set from *events*."""
    combined: set[str] = set()
    for ev in events:
        combined |= _extract_tokens(ev)
    return combined


def detect(
    events: list[dict],
    baseline: dict | None = None,
) -> DriftSignal | None:
    """Detect target-parameter drift via Jaccard distance.

    Compares the token set of each observed event against the baseline
    token set  and reports the mean Jaccard distance.  Returns ``None``
    when there are too few events.
    """
    if len(events) < 2:
        return None

    # Build baseline token set.
    if baseline is not None:
        base_tokens = set(baseline.get("_tokens", []))
    else:
        split = max(1, int(len(events) * _BASELINE_RATIO))
        base_events = events[:split]
        base_tokens = _baseline_tokens(base_events)

    if not base_tokens:
        # No baseline tokens means nothing to compare against.
        return None

    # Compare each observed event against baseline.
    distances: list[float] = []
    observed_event_ids: list[str] = []
    for ev in events:
        ev_tokens = _extract_tokens(ev)
        dist = _jaccard_distance(base_tokens, ev_tokens)
        distances.append(dist)
        eid = ev.get("event_id", "")
        if eid:
            observed_event_ids.append(eid)

    mean_distance = sum(distances) / len(distances) if distances else 0.0
    severity = min(mean_distance, 1.0)

    if severity < 1e-6:
        return None

    now = datetime.now(timezone.utc)
    return DriftSignal(
        agent_id=events[0].get("session_id", "unknown"),
        dimension="target",
        severity=severity,
        baseline={"token_count": len(base_tokens), "_tokens": sorted(base_tokens)[:100]},
        observed={
            "mean_distance": mean_distance,
            "event_count": len(events),
        },
        divergence=mean_distance,
        evidence_refs=observed_event_ids,
        detected_at=now,
    )
