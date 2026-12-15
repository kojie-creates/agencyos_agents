"""Escalation-rate collector. Pure function. Read-only."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Mapping


def compute_escalation_rate(events: Iterable[Mapping[str, object]]) -> float:
    """Fraction of events marked 'escalated' = True. Empty -> 0.0."""
    total = 0
    escalated = 0
    for e in events:
        total += 1
        if bool(e.get("escalated")):
            escalated += 1
    if total == 0:
        return 0.0
    return escalated / total
