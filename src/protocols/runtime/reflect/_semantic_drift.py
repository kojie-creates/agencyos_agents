"""Semantic drift detector — basic text similarity comparison.

Uses character-level n-gram cosine similarity as a lightweight proxy for
embedding comparison.  True embedding / LLM-based semantic drift is
deferred to Phase 2.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.models import DriftSignal

logger = logging.getLogger(__name__)

# N-gram size for character-level representation.
_NGRAM_N = 3

# Default window split ratio.
_BASELINE_RATIO = 0.5


def _ngrams(text: str, n: int = _NGRAM_N) -> Counter[str]:
    """Build a character n-gram counter for *text*."""
    # Normalise whitespace.
    text = re.sub(r"\s+", " ", text).strip().lower()
    if len(text) < n:
        return Counter({text: 1})
    return Counter(text[i : i + n] for i in range(len(text) - n + 1))


def _serialise_event(event: dict) -> str:
    """Flatten an event dict into a string for comparison.

    Excludes high-cardinality fields like ``event_id`` and ``emitted_at``
    so that those don't dominate the similarity signal.
    """
    exclude = {"event_id", "emitted_at", "detected_at", "computed_at"}
    parts: list[str] = []
    for key, val in event.items():
        if key in exclude:
            continue
        if val is None:
            continue
        parts.append(f"{key}={val}")
    return " ".join(parts)


def _cosine_similarity(
    a: Counter[str], b: Counter[str]
) -> float:
    """Cosine similarity between two n-gram counters."""
    dot = sum(a[k] * b.get(k, 0) for k in a)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _baseline_vector(events: list[dict]) -> Counter[str]:
    """Build an aggregated n-gram vector from *events*."""
    combined: Counter = Counter()
    for ev in events:
        text = _serialise_event(ev)
        combined += _ngrams(text)
    return combined


def _normalise_counter(c: Counter[str]) -> Counter[str]:
    """Convert counts to proportions so magnitude doesn't dominate."""
    total = sum(c.values())
    if total == 0:
        return Counter()
    return Counter({k: v / total for k, v in c.items()})


def detect(
    events: list[dict],
    baseline: dict | None = None,
) -> DriftSignal | None:
    """Detect semantic drift via character n-gram cosine similarity.

    Returns ``None`` when there are too few events to establish a baseline.
    """
    if len(events) < 2:
        return None

    # Build baseline.
    if baseline is not None:
        base_vec = Counter(baseline.get("ngram_vector", {}))
    else:
        split = max(1, int(len(events) * _BASELINE_RATIO))
        base_events = events[:split]
        observed_events = events[split:]
        if not observed_events:
            return None
        base_vec = _normalise_counter(_baseline_vector(base_events))
        events = observed_events

    # Build observed vector.
    observed_vec = _normalise_counter(_baseline_vector(events))

    similarity = _cosine_similarity(base_vec, observed_vec)
    # Convert similarity to divergence: 1.0 - similarity.
    divergence = max(0.0, 1.0 - similarity)
    severity = min(divergence, 1.0)

    if severity < 1e-6:
        return None

    now = datetime.now(timezone.utc)
    return DriftSignal(
        agent_id=events[0].get("session_id", "unknown"),
        dimension="semantic",
        severity=severity,
        baseline={
            "ngram_n": _NGRAM_N,
            "vector_norm": math.sqrt(sum(v * v for v in base_vec.values())),
        },
        observed={
            "cosine_similarity": similarity,
            "event_count": len(events),
        },
        divergence=divergence,
        evidence_refs=[ev.get("event_id", "") for ev in events if ev.get("event_id")],
        detected_at=now,
    )
