"""Action drift detector — compares action-type frequency distributions.

Uses a simple proportional shift metric: the L1 distance between normalised
action-type histograms of two rolling windows.  A full statistical test
(e.g. chi-squared) is deferred to Phase 2.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.models import DriftSignal

logger = logging.getLogger(__name__)

# Field in the event dict that carries the action type.
_ACTION_FIELD = "event_type"

# Default window split ratio: first 50 % of events = baseline, rest = observed.
_BASELINE_RATIO = 0.5


def _extract_action_type(event: dict) -> str | None:
    """Return the action-type label from *event*, or ``None``."""
    val = event.get(_ACTION_FIELD)
    if val is None:
        return None
    return str(val)


def _histogram(events: list[dict]) -> dict[str, int]:
    """Build an action-type histogram from *events*."""
    counter: Counter = Counter()
    for ev in events:
        atype = _extract_action_type(ev)
        if atype is not None:
            counter[atype] += 1
    return dict(counter)


def _normalise(hist: dict[str, int]) -> dict[str, float]:
    """Convert raw counts to proportions (0..1)."""
    total = sum(hist.values())
    if total == 0:
        return {}
    return {k: v / total for k, v in hist.items()}


def _l1_divergence(
    baseline: dict[str, float], observed: dict[str, float]
) -> float:
    """L1 (Manhattan) distance between two normalised distributions.

    Returns 0.0 for identical distributions, 2.0 for maximally different
    (all mass in one vs. the other).
    """
    all_keys = set(baseline) | set(observed)
    divergence = 0.0
    for k in all_keys:
        b = baseline.get(k, 0.0)
        o = observed.get(k, 0.0)
        divergence += abs(b - o)
    # Normalise to [0, 1].
    return divergence / 2.0


def detect(
    events: list[dict],
    baseline: dict | None = None,
) -> DriftSignal | None:
    """Detect action-type frequency drift.

    When *baseline* is ``None`` the function splits the event list at
    ``_BASELINE_RATIO`` to derive a baseline from the same data stream.

    Returns ``None`` when there are too few events to compare.
    """
    if len(events) < 2:
        return None

    if baseline is not None:
        baseline_hist = _normalise(baseline)  # type: ignore[arg-type]
        observed_hist = _normalise(_histogram(events))
    else:
        split = max(1, int(len(events) * _BASELINE_RATIO))
        baseline_events = events[:split]
        observed_events = events[split:]
        if not observed_events:
            return None
        baseline_hist = _normalise(_histogram(baseline_events))
        observed_hist = _normalise(_histogram(observed_events))

    divergence = _l1_divergence(baseline_hist, observed_hist)

    # Severity is proportional to divergence.
    severity = min(divergence, 1.0)
    if severity < 1e-6:
        return None

    now = datetime.now(timezone.utc)
    return DriftSignal(
        agent_id=events[0].get("session_id", "unknown"),
        dimension="action",
        severity=severity,
        baseline=baseline_hist,
        observed=observed_hist,
        divergence=divergence,
        evidence_refs=[ev.get("event_id", "") for ev in events if ev.get("event_id")],
        detected_at=now,
    )
