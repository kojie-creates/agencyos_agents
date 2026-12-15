"""Temporal drift detector — compares inter-arrival time distributions.

Uses mean and standard deviation of inter-event intervals.  A simple
z-score-like shift metric flags when the observed mean interval deviates
significantly from the baseline.  Full distributional tests (KS test, etc.)
are deferred to Phase 2.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.models import DriftSignal

logger = logging.getLogger(__name__)

# Default window split ratio.
_BASELINE_RATIO = 0.5


def _parse_emitted_at(event: dict) -> datetime | None:
    """Parse ``emitted_at`` from *event* into a datetime."""
    raw = event.get("emitted_at")
    if raw is None:
        return None
    try:
        return datetime.fromisoformat(str(raw))
    except (ValueError, TypeError):
        return None


def _interarrival_seconds(events: list[dict]) -> list[float]:
    """Compute inter-arrival times (seconds) between consecutive events."""
    timestamps: list[datetime] = []
    for ev in events:
        ts = _parse_emitted_at(ev)
        if ts is not None:
            timestamps.append(ts)

    if len(timestamps) < 2:
        return []

    intervals: list[float] = []
    for i in range(1, len(timestamps)):
        delta = (timestamps[i] - timestamps[i - 1]).total_seconds()
        intervals.append(max(delta, 0.0))
    return intervals


def _mean_std(values: list[float]) -> tuple[float, float]:
    """Return (mean, std) of *values*."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    mean = sum(values) / n
    if n < 2:
        return mean, 0.0
    variance = sum((v - mean) ** 2 for v in values) / (n - 1)
    return mean, math.sqrt(variance)


def detect(
    events: list[dict],
    baseline: dict | None = None,
) -> DriftSignal | None:
    """Detect temporal drift via inter-arrival time distribution shift.

    Returns ``None`` when there are too few events to compute a baseline.
    """
    if len(events) < 3:
        return None

    # Split or use explicit baseline.
    if baseline is not None:
        base_mean: float = baseline.get("mean", 0.0)
        base_std: float = baseline.get("std", 1.0)
        observed_intervals = _interarrival_seconds(events)
    else:
        split = max(1, int(len(events) * _BASELINE_RATIO))
        base_events = events[:split]
        observed_events = events[split:]
        if len(observed_events) < 2:
            return None

        base_intervals = _interarrival_seconds(base_events)
        observed_intervals = _interarrival_seconds(observed_events)

        if len(observed_intervals) < 2:
            return None

        base_mean, base_std = _mean_std(base_intervals)
        if base_std < 1e-9 or len(base_intervals) < 2:
            # No variation or too few baseline intervals — use a small epsilon.
            base_std = 1e-6

    if not observed_intervals:
        return None

    obs_mean, obs_std = _mean_std(observed_intervals)
    if base_std < 1e-9:
        base_std = 1e-6

    # Simple z-score-like shift: how many baseline stds has the mean moved?
    shift = abs(obs_mean - base_mean) / base_std
    # Clamp to [0, 1].
    severity = min(shift / 5.0, 1.0)  # 5-sigma = max severity

    if severity < 1e-6:
        return None

    now = datetime.now(timezone.utc)
    return DriftSignal(
        agent_id=events[0].get("session_id", "unknown"),
        dimension="temporal",
        severity=severity,
        baseline={"mean_seconds": base_mean, "std_seconds": base_std},
        observed={
            "mean_seconds": obs_mean,
            "std_seconds": obs_std,
            "interval_count": len(observed_intervals),
        },
        divergence=shift,
        evidence_refs=[ev.get("event_id", "") for ev in events if ev.get("event_id")],
        detected_at=now,
    )
