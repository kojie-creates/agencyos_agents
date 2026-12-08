"""
Cross-Workflow Risk Analysis — WQ-249.

Provides system-wide governance risk visibility by aggregating violations
across workflows, identifying systemic weaknesses, and highlighting repeated
failure patterns.

Three analytic outputs:

  1. aggregate_violations_by_control   — control-level violation tally across all workflows
  2. identify_systemic_weaknesses      — controls failing across 3+ workflows
  3. highlight_repeated_failure_patterns — violation types occurring 3+ times in a time window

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
# Event-type constants (mirrored from governance_trends.py and compliance_report)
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

# Systemic threshold: controls failing across this many workflows are "systemic"
_SYSTEMIC_WORKFLOW_THRESHOLD: int = 3


# ---------------------------------------------------------------------------
# 1. Aggregate Violations by Control
# ---------------------------------------------------------------------------

def aggregate_violations_by_control(
    event_log_path: str,
    rule_mappings_path: str,
) -> dict[str, Any]:
    """
    Scan all events in the event log and tally FAIL/block events per governance control.

    Args:
        event_log_path: Path to the WQ-236 JSONL event log.
        rule_mappings_path: Path to rule_framework_mappings.json.

    Returns:
        {
            "controls": [
                {
                    "control_id": str,
                    "article": str,
                    "name": str,
                    "fail_count": int,
                    "affected_workflow_count": int,
                    "last_fail_iso": str | None,
                },
                ...
            ]
        }
        Sorted by fail_count descending.

    Raises:
        FileNotFoundError: If event_log_path does not exist.
    """
    if not Path(event_log_path).exists():
        raise FileNotFoundError(f"Event log not found: {event_log_path}")

    # Load rule framework mappings: rule_id -> {control_id, article, name}
    mappings_path = Path(rule_mappings_path)
    rule_to_control: dict[str, dict[str, str]] = {}
    if mappings_path.exists():
        raw = json.loads(mappings_path.read_text(encoding="utf-8"))
        for entry in raw.get("mappings", []):
            rule_id = entry.get("rule_id", "")
            control_id = entry.get("control_id", "")
            if rule_id and control_id:
                rule_to_control[rule_id] = {
                    "control_id": control_id,
                    "article": entry.get("article", ""),
                    "name": entry.get("name", ""),
                }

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

    # Track stats per control_id
    control_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "fail_count": 0,
        "affected_workflows": set(),
        "last_fail_iso": None,
    })

    for ev in events:
        ev_type = ev.get("event", "")
        if ev_type not in _ALL_VIOLATION_TYPES:
            continue

        trace_id = ev.get("trace_id", "")
        rule_id = ev.get("rule_id", "")
        timestamp = ev.get("timestamp", "")

        # Resolve control_id from rule_id via mappings
        if rule_id in rule_to_control:
            ctrl_info = rule_to_control[rule_id]
            control_id = ctrl_info["control_id"]
        else:
            # Fall back to rule_id as the control identifier if no mapping
            control_id = rule_id if rule_id else "unknown"

        stats = control_stats[control_id]
        stats["fail_count"] += 1
        if trace_id:
            stats["affected_workflows"].add(trace_id)
        if timestamp:
            existing = stats["last_fail_iso"]
            if existing is None or timestamp > existing:
                stats["last_fail_iso"] = timestamp

    # Build control metadata keyed by control_id for article/name lookups
    control_meta: dict[str, dict[str, str]] = {}
    for rule_id, info in rule_to_control.items():
        control_id = info.get("control_id", rule_id)
        if control_id not in control_meta:
            control_meta[control_id] = {
                "article": info.get("article", ""),
                "name": info.get("name", ""),
            }

    # Build output sorted by fail_count descending
    controls_list: list[dict[str, Any]] = []
    for control_id, stats in control_stats.items():
        controls_list.append({
            "control_id": control_id,
            "article": control_meta.get(control_id, {}).get("article", ""),
            "name": control_meta.get(control_id, {}).get("name", ""),
            "fail_count": stats["fail_count"],
            "affected_workflow_count": len(stats["affected_workflows"]),
            "last_fail_iso": stats["last_fail_iso"],
        })

    controls_list.sort(key=lambda x: x["fail_count"], reverse=True)

    return {"controls": controls_list}


# ---------------------------------------------------------------------------
# 2. Identify Systemic Weaknesses
# ---------------------------------------------------------------------------

def identify_systemic_weaknesses(
    event_log_path: str,
    rule_mappings_path: str,
    top_n: int = 10,
) -> dict[str, Any]:
    """
    Identify controls that fail across 3+ workflows ("systemic weaknesses").

    A control is "systemic" when it fails in at least _SYSTEMIC_WORKFLOW_THRESHOLD
    distinct workflows (trace_ids).

    Severity score = fail_count × affected_workflow_count.

    Args:
        event_log_path: Path to the WQ-236 JSONL event log.
        rule_mappings_path: Path to rule_framework_mappings.json.
        top_n: Maximum number of systemic weaknesses to return. Defaults to 10.

    Returns:
        {
            "weaknesses": [
                {
                    "control_id": str,
                    "article": str,
                    "name": str,
                    "fail_count": int,
                    "affected_workflows": [workflow_names],
                    "severity_score": int,
                },
                ...
            ]
        }

    Raises:
        FileNotFoundError: If event_log_path does not exist.
    """
    if not Path(event_log_path).exists():
        raise FileNotFoundError(f"Event log not found: {event_log_path}")

    # Load rule framework mappings: rule_id -> {control_id, article, name}
    mappings_path = Path(rule_mappings_path)
    rule_to_control: dict[str, dict[str, str]] = {}
    if mappings_path.exists():
        raw = json.loads(mappings_path.read_text(encoding="utf-8"))
        for entry in raw.get("mappings", []):
            rule_id = entry.get("rule_id", "")
            control_id = entry.get("control_id", "")
            if rule_id and control_id:
                rule_to_control[rule_id] = {
                    "control_id": control_id,
                    "article": entry.get("article", ""),
                    "name": entry.get("name", ""),
                }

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

    # Track fail count and affected workflows per control
    control_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "fail_count": 0,
        "affected_workflows": set(),
    })

    for ev in events:
        ev_type = ev.get("event", "")
        if ev_type not in _ALL_VIOLATION_TYPES:
            continue

        trace_id = ev.get("trace_id", "")
        rule_id = ev.get("rule_id", "")

        # Resolve control_id from rule_id via mappings
        if rule_id in rule_to_control:
            ctrl_info = rule_to_control[rule_id]
            control_id = ctrl_info["control_id"]
        else:
            control_id = rule_id if rule_id else "unknown"

        stats = control_stats[control_id]
        stats["fail_count"] += 1
        if trace_id:
            stats["affected_workflows"].add(trace_id)

    # Build control metadata keyed by control_id for article/name lookups
    control_meta: dict[str, dict[str, str]] = {}
    for rule_id, info in rule_to_control.items():
        control_id = info.get("control_id", rule_id)
        if control_id not in control_meta:
            control_meta[control_id] = {
                "article": info.get("article", ""),
                "name": info.get("name", ""),
            }

    # Filter to systemic controls and build output
    weaknesses: list[dict[str, Any]] = []
    for control_id, stats in control_stats.items():
        workflow_count = len(stats["affected_workflows"])
        if workflow_count >= _SYSTEMIC_WORKFLOW_THRESHOLD:
            severity_score = stats["fail_count"] * workflow_count
            weaknesses.append({
                "control_id": control_id,
                "article": control_meta.get(control_id, {}).get("article", ""),
                "name": control_meta.get(control_id, {}).get("name", ""),
                "fail_count": stats["fail_count"],
                "affected_workflows": sorted(list(stats["affected_workflows"])),
                "severity_score": severity_score,
            })

    # Sort by severity_score descending
    weaknesses.sort(key=lambda x: x["severity_score"], reverse=True)

    return {"weaknesses": weaknesses[:top_n]}


# ---------------------------------------------------------------------------
# 3. Highlight Repeated Failure Patterns
# ---------------------------------------------------------------------------

def highlight_repeated_failure_patterns(
    event_log_path: str,
    window_days: int = 30,
) -> dict[str, Any]:
    """
    Find violation event types that occur 3+ times within the time window,
    grouped by trace_id pattern (same workflow, repeated failure).

    Args:
        event_log_path: Path to the WQ-236 JSONL event log.
        window_days: Number of days to look back from the latest event. Defaults to 30.

    Returns:
        {
            "patterns": [
                {
                    "pattern_id": str,
                    "event_type": str,
                    "count": int,
                    "traces": [trace_ids],
                    "description": str,
                },
                ...
            ]
        }

    Raises:
        FileNotFoundError: If event_log_path does not exist.
        ValueError: If fewer than 2 events with timestamps are available.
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
        raise ValueError("Event log is empty — cannot compute patterns")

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
        raise ValueError("Not enough timestamped events to compute patterns")

    latest_dt = max(ev["_parsed_dt"] for ev in parsed_events)
    window_start = latest_dt - timedelta(days=window_days)

    # Filter to events within the time window and that are violations
    window_violations: list[dict[str, Any]] = []
    for ev in parsed_events:
        ev_type = ev.get("event", "")
        if ev_type not in _ALL_VIOLATION_TYPES:
            continue
        dt = ev["_parsed_dt"]
        if dt >= window_start:
            window_violations.append(ev)

    # Group violations by event_type, then collect trace_ids for each type
    violations_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in window_violations:
        ev_type = ev.get("event", "")
        violations_by_type[ev_type].append(ev)

    # Build pattern descriptions for violation types
    _PATTERN_DESCRIPTIONS: dict[str, str] = {
        "router.dispatch_attestation_blocked": "Dispatch attestation validation failed — repeated absent or invalid token",
        "router.authority_violation": "Authority violation — re-entrant route() during active command",
        "router.pipeline_bypass": "Signal pipeline bypass — no dominant signal produced",
        "router.admissibility_blocked": "Admissibility gate blocked — candidate state rejected",
        "router.state_transition_blocked": "State transition blocked — mutation in inadmissible context",
        "force_dispatch": "Forced dispatch override — repeated use of emergency override",
        "override_authority": "Authority override — repeated execution despite authority violation",
    }

    # Build patterns for event types with 3+ violations
    patterns: list[dict[str, Any]] = []
    for ev_type, evs in violations_by_type.items():
        if len(evs) >= 3:
            traces = sorted(set(ev.get("trace_id", "") for ev in evs if ev.get("trace_id")))
            pattern_id = f"pattern_{ev_type.replace('.', '_')}"
            patterns.append({
                "pattern_id": pattern_id,
                "event_type": ev_type,
                "count": len(evs),
                "traces": traces,
                "description": _PATTERN_DESCRIPTIONS.get(ev_type, f"Repeated {ev_type} violations"),
            })

    # Sort by count descending
    patterns.sort(key=lambda x: x["count"], reverse=True)

    return {"patterns": patterns}