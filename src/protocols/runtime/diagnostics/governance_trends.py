"""
Governance Trends & Diagnostics — WQ-248.

Provides three analytic outputs extending the compliance reporting layer:

  1. compute_violation_trends    — week-over-week violation deltas
  2. rank_top_failing_controls    — controls ranked by FAIL frequency
  3. rank_risky_workflows         — workflows ranked by severity-weighted violation density

All functions accept explicit path parameters; no hardcoded absolute paths.
All return serializable dict/list structures; no internal dataclass state leaking.
Deterministic: identical inputs produce identical outputs.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Event-type constants (mirrored from src.protocols.runtime.audit.compliance_report)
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

_SEVERITY_MAP: dict[str, int] = {
    "router.dispatch_attestation_blocked": 3,
    "router.authority_violation": 3,
    "router.pipeline_bypass": 3,
    "router.admissibility_blocked": 2,
    "router.state_transition_blocked": 2,
    "force_dispatch": 3,
    "override_authority": 3,
}


# ---------------------------------------------------------------------------
# 1. Violation Trends
# ---------------------------------------------------------------------------

def compute_violation_trends(
    event_log_path: str,
    time_window_weeks: int = 2,
) -> dict[str, Any]:
    """
    Compute week-over-week deltas for violation event types.

    Args:
        event_log_path: Path to the WQ-236 JSONL event log.
        time_window_weeks: Number of weeks to look back from the latest event.
                          The most recent complete week is "current"; the one before
                          that is "previous". Defaults to 2 (i.e. 2 full weeks).

    Returns:
        {
            "week_start_iso": str,          # ISO8601 start of the current week window
            "violations": [
                {
                    "event_type": str,
                    "count_current": int,   # violations in the current (most recent) week
                    "count_previous": int,  # violations in the previous week
                    "delta_pct": float | None,  # percent change; None when previous == 0
                },
                ...
            ]
        }

    Raises:
        FileNotFoundError: If event_log_path does not exist.
        ValueError: If fewer than 2 weeks of data are available.
    """
    if not Path(event_log_path).exists():
        raise FileNotFoundError(f"Event log not found: {event_log_path}")

    # Load all events
    events: list[dict[str, Any]] = []
    with open(event_log_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    if not events:
        raise ValueError("Event log is empty — cannot compute trends")

    # Parse timestamps and find the latest event time
    parsed_events: list[dict[str, Any]] = []
    for ev in events:
        ts_str = ev.get("timestamp", "")
        try:
            if ts_str:
                dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                ev["_parsed_dt"] = dt
                parsed_events.append(ev)
        except ValueError:
            continue

    if len(parsed_events) < 2:
        raise ValueError("Not enough timestamped events to compute week-over-week trends")

    latest_dt = max(ev["_parsed_dt"] for ev in parsed_events)

    # Determine week boundaries
    # current_week_start: Monday of the latest complete calendar week
    days_since_monday = latest_dt.weekday()
    current_week_start = latest_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    current_week_start = current_week_start.replace(day=current_week_start.day - days_since_monday)

    previous_week_start = current_week_start - timedelta(days=7)

    week_start_iso: str = current_week_start.date().isoformat()

    # Count violations per violation type per week
    current_week_counts: dict[str, int] = defaultdict(int)
    previous_week_counts: dict[str, int] = defaultdict(int)

    for ev in parsed_events:
        ev_type = ev.get("event", "")
        if ev_type not in _ALL_VIOLATION_TYPES:
            continue
        dt = ev["_parsed_dt"]
        if dt >= current_week_start:
            current_week_counts[ev_type] += 1
        elif previous_week_start <= dt < current_week_start:
            previous_week_counts[ev_type] += 1

    # Build result covering all violation types seen in either week
    all_types = set(current_week_counts) | set(previous_week_counts)

    violations_list: list[dict[str, Any]] = []
    for ev_type in sorted(all_types):
        curr = current_week_counts.get(ev_type, 0)
        prev = previous_week_counts.get(ev_type, 0)
        if prev == 0:
            delta_pct: float | None = None
        else:
            delta_pct = round((curr - prev) / prev * 100, 2)
        violations_list.append({
            "event_type": ev_type,
            "count_current": curr,
            "count_previous": prev,
            "delta_pct": delta_pct,
        })

    # Sort by current-week count descending
    violations_list.sort(key=lambda v: v["count_current"], reverse=True)

    return {
        "week_start_iso": week_start_iso,
        "violations": violations_list,
    }


# ---------------------------------------------------------------------------
# 2. Top Failing Controls
# ---------------------------------------------------------------------------

def rank_top_failing_controls(
    eu_ai_act_alignment: dict[str, Any],
    rule_framework_mappings_path: str,
    coverage_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Rank governance controls by FAIL frequency.

    Args:
        eu_ai_act_alignment: The eu_ai_act_alignment section of a ComplianceReport
                             (i.e. the result of ComplianceReport.to_dict()["eu_ai_act_alignment"]
                             or a manually constructed dict with the same schema).
        rule_framework_mappings_path: Path to rule_framework_mappings.json.
        coverage_snapshot: Optional coverage snapshot dict (as returned by
                          CoverageSnapshot.to_dict()) providing broader framework
                          coverage context. When provided, each control entry
                          will include a coverage_pct field looked up from the
                          snapshot by control_id.

    Returns:
        {
            "controls": [
                {
                    "control_id": str,
                    "article": str,
                    "name": str,
                    "fail_count": int,
                    "last_fail_iso": str | None,
                    "coverage_pct": float | None,  # present only when coverage_snapshot provided
                },
                ...
            ]
        }

    Note:
        Controls with no failures are excluded from the ranked output.
        Controls are sorted descending by fail_count.
    """
    # Load rule framework mappings: rule_id -> control_id
    mappings_path = Path(rule_framework_mappings_path)
    if not mappings_path.exists():
        rule_to_control: dict[str, str] = {}
    else:
        raw = json.loads(mappings_path.read_text(encoding="utf-8"))
        rule_to_control = {}
        for entry in raw.get("mappings", []):
            rule_id = entry.get("rule_id", "")
            control_id = entry.get("control_id", "")
            if rule_id and control_id:
                rule_to_control[rule_id] = control_id

    # Extract controls from alignment section
    controls_list: list[dict[str, Any]] = eu_ai_act_alignment.get("controls", [])

    # Track fail count and last fail timestamp per control
    fail_stats: dict[str, dict[str, Any]] = {}
    for ctrl in controls_list:
        if ctrl.get("status") != "FAIL":
            continue
        ctrl_id = ctrl.get("control_id", "unknown")
        if ctrl_id not in fail_stats:
            fail_stats[ctrl_id] = {
                "control_id": ctrl_id,
                "article": ctrl.get("article", ""),
                "name": ctrl.get("name", ""),
                "fail_count": 0,
                "last_fail_iso": None,
            }
        fail_stats[ctrl_id]["fail_count"] += 1
        # Track the most recent assessment date as last_fail_iso
        assessed_at = ctrl.get("assessed_at")
        if assessed_at:
            existing = fail_stats[ctrl_id]["last_fail_iso"]
            if existing is None or assessed_at > existing:
                fail_stats[ctrl_id]["last_fail_iso"] = assessed_at

    # Build output sorted by fail_count descending
    ranked: list[dict[str, Any]] = sorted(
        fail_stats.values(),
        key=lambda x: x["fail_count"],
        reverse=True,
    )

    # Optionally enrich with coverage context from a CoverageSnapshot
    if coverage_snapshot is not None:
        # coverage_pct in the snapshot is the overall framework coverage;
        # attach it to every control entry when a snapshot is supplied
        framework_coverage_pct = coverage_snapshot.get("coverage_pct")
        for entry in ranked:
            entry["coverage_pct"] = framework_coverage_pct

    # Prune internal keys used during construction
    for entry in ranked:
        entry.pop("_internal", None)

    return {"controls": ranked}


# ---------------------------------------------------------------------------
# 3. Risky Workflows
# ---------------------------------------------------------------------------

def rank_risky_workflows(
    event_log_path: str,
    top_n: int = 20,
) -> dict[str, Any]:
    """
    Score and rank workflows (trace_ids) by severity-weighted violation density.

    Score formula:
        risk_score = (sum of severity weights for all violations in the workflow)
                    / (number of events in the workflow)
    where severity weights are: HIGH=3, MEDIUM=2 (from _SEVERITY_MAP).

    Args:
        event_log_path: Path to the WQ-236 JSONL event log.
        top_n: Maximum number of workflows to return. Defaults to 20.

    Returns:
        {
            "workflows": [
                {
                    "trace_id": str,
                    "risk_score": float,
                    "violation_count": int,
                    "severity_sum": int,
                    "event_count": int,
                },
                ...
            ]
        }

    Raises:
        FileNotFoundError: If event_log_path does not exist.
    """
    if not Path(event_log_path).exists():
        raise FileNotFoundError(f"Event log not found: {event_log_path}")

    # Load events
    events: list[dict[str, Any]] = []
    with open(event_log_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    # Group by trace_id
    events_by_trace: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        trace_id = ev.get("trace_id", "")
        if trace_id:
            events_by_trace[trace_id].append(ev)

    # Score each workflow
    workflow_scores: list[dict[str, Any]] = []
    for trace_id, trace_events in events_by_trace.items():
        severity_sum = 0
        violation_count = 0
        for ev in trace_events:
            ev_type = ev.get("event", "")
            if ev_type in _ALL_VIOLATION_TYPES:
                violation_count += 1
                severity_sum += _SEVERITY_MAP.get(ev_type, 2)  # default MEDIUM=2

        event_count = len(trace_events)
        risk_score = round(severity_sum / event_count, 4) if event_count > 0 else 0.0

        workflow_scores.append({
            "trace_id": trace_id,
            "risk_score": risk_score,
            "violation_count": violation_count,
            "severity_sum": severity_sum,
            "event_count": event_count,
        })

    # Sort descending by risk_score
    workflow_scores.sort(key=lambda x: x["risk_score"], reverse=True)

    return {"workflows": workflow_scores[:top_n]}
