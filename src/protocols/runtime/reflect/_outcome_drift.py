"""Outcome drift detector — compares success/failure rate against expectation.

Flags drift when the observed outcome-success rate deviates significantly
from the baseline rate.  Uses a proportional deviation metric; binomial
significance test deferred to Phase 2.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.models import DriftSignal

logger = logging.getLogger(__name__)

# Keys to check for outcome / status information in Witness events.
_STATUS_KEYS = ["runtime_status", "dashboard_status", "status"]

# Status string values that are considered "success".
_SUCCESS_VALUES: set[str] = {"ok", "200", "202", "success", "completed"}

# Status code ranges.
_SUCCESS_CODES: set[int] = {200, 201, 202, 204}

# Default window split ratio.
_BASELINE_RATIO = 0.5


def _is_success(event: dict) -> bool | None:
    """Return True/False for known outcome, ``None`` when unknown.

    Checks in priority order: known status strings, then integer codes.
    """
    for key in _STATUS_KEYS:
        val = event.get(key)
        if val is None:
            continue
        if isinstance(val, str) and val.lower() in _SUCCESS_VALUES:
            return True
        if isinstance(val, str) and val.lower() in {"error", "failed", "not_found", "invalid", "timeout", "refused", "malformed", "transport_error", "conflict"}:
            return False
        if isinstance(val, int):
            if val in _SUCCESS_CODES:
                return True
            if 400 <= val < 600:
                return False
    return None


def _success_rate(events: list[dict]) -> float | None:
    """Compute the proportion of events with known-success outcomes.

    Returns ``None`` if no events have a known outcome.
    """
    outcomes: list[bool] = []
    for ev in events:
        result = _is_success(ev)
        if result is not None:
            outcomes.append(result)

    if not outcomes:
        return None
    return sum(outcomes) / len(outcomes)


def detect(
    events: list[dict],
    baseline: dict | None = None,
) -> DriftSignal | None:
    """Detect outcome drift by comparing success rates.

    Returns ``None`` when there are too few events or no known outcomes.
    """
    if len(events) < 2:
        return None

    # Determine baseline and observed success rates.
    if baseline is not None:
        base_rate: float = baseline.get("success_rate", 1.0)
    else:
        split = max(1, int(len(events) * _BASELINE_RATIO))
        base_events = events[:split]
        observed_events = events[split:]

        base_rate_val = _success_rate(base_events)
        if base_rate_val is None:
            return None
        base_rate = base_rate_val
        events = observed_events

    obs_rate_val = _success_rate(events)
    if obs_rate_val is None:
        return None

    # Proportional deviation.
    if base_rate > 0:
        deviation = abs(obs_rate_val - base_rate) / base_rate
    else:
        # Baseline rate is zero — any success is a large deviation.
        deviation = obs_rate_val

    severity = min(deviation, 1.0)

    if severity < 1e-6:
        return None

    now = datetime.now(timezone.utc)
    return DriftSignal(
        agent_id=events[0].get("session_id", "unknown"),
        dimension="outcome",
        severity=severity,
        baseline={"success_rate": base_rate},
        observed={
            "success_rate": obs_rate_val,
            "event_count": len(events),
        },
        divergence=deviation,
        evidence_refs=[ev.get("event_id", "") for ev in events if ev.get("event_id")],
        detected_at=now,
    )
