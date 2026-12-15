"""
Predictive Governance Alerts — WQ-260.

Detects early warning signals of governance drift before violation thresholds
are breached, using simple statistical heuristics on the JSONL event log.

Three heuristics:
  1. Rolling average trend      — sustained upward slope over N days
  2. Spike detection            — single-day count exceeds rolling-average × spike_factor
  3. Threshold proximity        — current rolling average is within proximity_pct of a
                                   configured hard ceiling

Each alert carries:
  {
      "workflow_id":  str | None,   # trace_id if workflow-scoped; None for system-wide
      "signal":       str,          # machine-readable signal name
      "severity":     "low" | "medium" | "high",
      "event_type":   str,          # violation event type that triggered the alert
      "message":      str,          # human-readable description
      "detected_at":  str,          # ISO-8601 timestamp (latest event in window)
      "context":      dict,         # supporting metrics
  }

All functions accept explicit path parameters; no hardcoded absolute paths.
All return serializable dict/list structures.
Deterministic: identical inputs produce identical outputs.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Violation event constants (shared with governance_trends / cross_workflow_risk)
# ---------------------------------------------------------------------------

_BLOCKED_EVENT_TYPES: set[str] = {
    "router.dispatch_attestation_blocked",
    "router.authority_violation",
    "router.pipeline_bypass",
    "router.admissibility_blocked",
    "router.state_transition_blocked",
}

_OVERRIDE_EVENT_TYPES: set[str] = {
    "force_dispatch",
    "override_authority",
}

_ALL_VIOLATION_TYPES: set[str] = _BLOCKED_EVENT_TYPES | _OVERRIDE_EVENT_TYPES

# Severity weights reused from governance_trends
_SEVERITY_WEIGHT: dict[str, int] = {
    "router.dispatch_attestation_blocked": 3,
    "router.authority_violation": 3,
    "router.pipeline_bypass": 3,
    "router.admissibility_blocked": 2,
    "router.state_transition_blocked": 2,
    "force_dispatch": 3,
    "override_authority": 3,
}

# Default hard ceiling (max tolerated violations per rolling window day)
# Used for threshold-proximity heuristic.
_DEFAULT_HARD_CEILING: float = 10.0

# Default parameters
_DEFAULT_WINDOW_DAYS: int = 7
_DEFAULT_SPIKE_FACTOR: float = 2.0
_DEFAULT_PROXIMITY_PCT: float = 80.0  # alert when avg >= 80 % of ceiling
_DEFAULT_MIN_TREND_SLOPE: float = 0.5  # avg violations/day increase per day to flag trend


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load_events(event_log_path: str) -> list[dict[str, Any]]:
    """Load and parse all events from a JSONL file."""
    path = Path(event_log_path)
    if not path.exists():
        raise FileNotFoundError(f"Event log not found: {event_log_path}")

    events: list[dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def _parse_timestamps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return only events that have a parseable timestamp; adds _parsed_dt key."""
    result: list[dict[str, Any]] = []
    for ev in events:
        ts_str = ev.get("timestamp", "")
        if not ts_str:
            continue
        try:
            dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            ev["_parsed_dt"] = dt
            result.append(ev)
        except ValueError:
            continue
    return result


def _bucket_by_day(
    events: list[dict[str, Any]],
    reference_dt: datetime,
    window_days: int,
    event_type: str | None = None,
) -> dict[int, int]:
    """
    Count violations per day-offset (0 = most recent day, window_days-1 = oldest).

    Returns a dict keyed by offset (0..window_days-1) with violation counts.
    """
    window_start = reference_dt - timedelta(days=window_days)
    counts: dict[int, int] = {i: 0 for i in range(window_days)}

    for ev in events:
        ev_type = ev.get("event", "")
        if event_type is not None and ev_type != event_type:
            continue
        if ev_type not in _ALL_VIOLATION_TYPES:
            continue
        dt: datetime = ev.get("_parsed_dt")
        if dt is None or dt < window_start or dt > reference_dt:
            continue
        day_offset = (reference_dt - dt).days
        if 0 <= day_offset < window_days:
            counts[day_offset] += 1

    return counts


def _rolling_average(counts: dict[int, int]) -> float:
    """Return the mean count across all days in the bucket dict."""
    if not counts:
        return 0.0
    return sum(counts.values()) / len(counts)


def _linear_slope(counts: dict[int, int]) -> float:
    """
    Estimate the slope (violations/day per day) using a simple least-squares
    linear regression over the ordered day-offsets.

    Day-offset 0 is the most recent day; higher offsets are older.
    We reverse so that x increases toward the present.
    """
    n = len(counts)
    if n < 2:
        return 0.0

    # x=0 is the oldest day, x=n-1 is the most recent
    xs = list(range(n))
    ys = [counts[n - 1 - i] for i in range(n)]  # reverse: index 0 = oldest

    x_mean = sum(xs) / n
    y_mean = sum(ys) / n

    numerator = sum((xs[i] - x_mean) * (ys[i] - y_mean) for i in range(n))
    denominator = sum((xs[i] - x_mean) ** 2 for i in range(n))

    if denominator == 0.0:
        return 0.0
    return numerator / denominator


def _iso_now(reference_dt: datetime) -> str:
    return reference_dt.isoformat()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_predictive_alerts(
    event_log_path: str,
    window_days: int = _DEFAULT_WINDOW_DAYS,
    spike_factor: float = _DEFAULT_SPIKE_FACTOR,
    proximity_pct: float = _DEFAULT_PROXIMITY_PCT,
    hard_ceiling: float = _DEFAULT_HARD_CEILING,
    min_trend_slope: float = _DEFAULT_MIN_TREND_SLOPE,
) -> dict[str, Any]:
    """
    Analyse the event log and produce actionable predictive governance alerts.

    Heuristics applied (per violation event type, system-wide):
      1. Upward trend   — linear slope of daily counts over ``window_days`` exceeds
                          ``min_trend_slope``. Severity scales with slope magnitude.
      2. Spike          — a single day's count exceeds rolling-average × ``spike_factor``.
                          Only fires when the rolling average is non-zero.
      3. Near threshold — rolling average is >= ``proximity_pct`` % of ``hard_ceiling``.

    Args:
        event_log_path:  Path to the WQ-236 JSONL event log.
        window_days:     Number of calendar days to include in the rolling window.
        spike_factor:    Multiplier over rolling average that qualifies as a spike.
        proximity_pct:   Percentage of hard_ceiling that triggers a near-threshold alert.
        hard_ceiling:    Maximum tolerated average daily violations (per event type).
        min_trend_slope: Minimum violations/day/day slope to trigger an upward-trend alert.

    Returns:
        {
            "generated_at": str,        # ISO-8601 timestamp of the latest event seen
            "window_days":  int,
            "alerts": [
                {
                    "workflow_id":  None,         # system-wide alerts have no workflow_id
                    "signal":       str,           # "upward_trend" | "spike" | "near_threshold"
                    "severity":     str,           # "low" | "medium" | "high"
                    "event_type":   str,
                    "message":      str,
                    "detected_at":  str,
                    "context":      dict,
                },
                ...
            ]
        }

    Raises:
        FileNotFoundError: If event_log_path does not exist.
    """
    raw_events = _load_events(event_log_path)
    timed_events = _parse_timestamps(raw_events)

    if not timed_events:
        return {"generated_at": datetime.now(tz=timezone.utc).isoformat(), "window_days": window_days, "alerts": []}

    reference_dt = max(ev["_parsed_dt"] for ev in timed_events)
    generated_at = _iso_now(reference_dt)

    alerts: list[dict[str, Any]] = []

    for ev_type in sorted(_ALL_VIOLATION_TYPES):
        counts = _bucket_by_day(timed_events, reference_dt, window_days, event_type=ev_type)
        avg = _rolling_average(counts)
        slope = _linear_slope(counts)
        today_count = counts.get(0, 0)  # offset 0 = most recent day

        # ── Heuristic 1: Upward trend ────────────────────────────────────────
        if slope >= min_trend_slope:
            if slope >= min_trend_slope * 3:
                sev = "high"
            elif slope >= min_trend_slope * 1.5:
                sev = "medium"
            else:
                sev = "low"

            alerts.append({
                "workflow_id": None,
                "signal": "upward_trend",
                "severity": sev,
                "event_type": ev_type,
                "message": (
                    f"Sustained upward trend detected for '{ev_type}': "
                    f"+{slope:.2f} violations/day over the past {window_days} days."
                ),
                "detected_at": generated_at,
                "context": {
                    "slope_per_day": round(slope, 4),
                    "rolling_avg": round(avg, 4),
                    "window_days": window_days,
                },
            })

        # ── Heuristic 2: Spike detection ─────────────────────────────────────
        # Baseline is the average over prior days only (offset 1..window_days-1),
        # so a first-ever event today does not trigger a spurious spike alert.
        prior_counts = {k: v for k, v in counts.items() if k >= 1}
        prior_avg = _rolling_average(prior_counts) if prior_counts else 0.0
        if prior_avg > 0 and today_count >= prior_avg * spike_factor:
            ratio = today_count / prior_avg
            if ratio >= spike_factor * 2:
                sev = "high"
            elif ratio >= spike_factor * 1.25:
                sev = "medium"
            else:
                sev = "low"

            alerts.append({
                "workflow_id": None,
                "signal": "spike",
                "severity": sev,
                "event_type": ev_type,
                "message": (
                    f"Spike detected for '{ev_type}': {today_count} violations today "
                    f"vs prior-day average of {prior_avg:.1f} ({ratio:.1f}× normal)."
                ),
                "detected_at": generated_at,
                "context": {
                    "today_count": today_count,
                    "rolling_avg": round(prior_avg, 4),
                    "ratio": round(ratio, 4),
                    "spike_factor_threshold": spike_factor,
                },
            })

        # ── Heuristic 3: Near threshold ──────────────────────────────────────
        threshold = hard_ceiling * (proximity_pct / 100.0)
        if avg >= threshold:
            proximity = round(avg / hard_ceiling * 100, 2)
            if proximity >= 100:
                sev = "high"
            elif proximity >= 90:
                sev = "medium"
            else:
                sev = "low"

            alerts.append({
                "workflow_id": None,
                "signal": "near_threshold",
                "severity": sev,
                "event_type": ev_type,
                "message": (
                    f"Near violation ceiling for '{ev_type}': rolling average of "
                    f"{avg:.1f}/day is {proximity}% of the hard ceiling ({hard_ceiling}/day)."
                ),
                "detected_at": generated_at,
                "context": {
                    "rolling_avg": round(avg, 4),
                    "hard_ceiling": hard_ceiling,
                    "proximity_pct": proximity,
                    "alert_threshold_pct": proximity_pct,
                },
            })

    # Sort: high → medium → low, then by event_type for determinism
    _sev_order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: (_sev_order.get(a["severity"], 9), a["event_type"], a["signal"]))

    return {
        "generated_at": generated_at,
        "window_days": window_days,
        "alerts": alerts,
    }
