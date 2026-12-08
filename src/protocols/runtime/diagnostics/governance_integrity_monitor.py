"""
Governance System Self-Integrity Monitor - WQ-318.

Provides three capabilities:
  1. check_rule_engine_health  - verifies rules are registered and active
  2. detect_silent_failures    - checks for missing/corrupt artifacts
  3. emit_health_attestation   - produces an auditable health record

All functions accept explicit path parameters; no hardcoded absolute paths.
All return serializable dict structures.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def check_rule_engine_health(
    rule_version_history_path: str,
    expected_rule_ids: list[str] | None = None,
) -> dict[str, Any]:
    """
    Verify rule engine health by inspecting the rule version history store.

    Checks:
      - The history file exists and is parseable JSON.
      - Each expected rule_id has at least one ACTIVE entry.
      - No rule_id has only DEPRECATED entries (silent deactivation).

    Args:
        rule_version_history_path: Path to rule_version_history.json.
        expected_rule_ids: Optional list of rule IDs that must be ACTIVE.
                           When None, uses all rule IDs found in the history.

    Returns:
        {
            "status": "healthy" | "degraded" | "critical",
            "active_rule_ids": [...],
            "missing_active": [...],
            "deprecated_only": [...],
            "parse_error": str | None,
        }
    """
    result: dict[str, Any] = {
        "status": "healthy",
        "active_rule_ids": [],
        "missing_active": [],
        "deprecated_only": [],
        "parse_error": None,
    }

    path = Path(rule_version_history_path)
    if not path.exists():
        result["status"] = "critical"
        result["parse_error"] = f"History file not found: {rule_version_history_path}"
        return result

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result["status"] = "critical"
        result["parse_error"] = f"JSON parse error: {exc}"
        return result

    if not isinstance(raw, list):
        result["status"] = "critical"
        result["parse_error"] = "History file root is not a list"
        return result

    states_by_rule: dict[str, set[str]] = {}
    for entry in raw:
        rule_id = entry.get("rule_id", "")
        state = entry.get("lifecycle_state", "")
        if rule_id:
            states_by_rule.setdefault(rule_id, set()).add(state)

    all_rule_ids = set(states_by_rule.keys())
    check_ids = set(expected_rule_ids) if expected_rule_ids is not None else all_rule_ids

    active_rule_ids: list[str] = []
    missing_active: list[str] = []
    deprecated_only: list[str] = []

    for rule_id in sorted(check_ids):
        states = states_by_rule.get(rule_id, set())
        if "ACTIVE" in states:
            active_rule_ids.append(rule_id)
        else:
            if states and all(s == "DEPRECATED" for s in states):
                deprecated_only.append(rule_id)
            else:
                missing_active.append(rule_id)

    result["active_rule_ids"] = active_rule_ids
    result["missing_active"] = missing_active
    result["deprecated_only"] = deprecated_only

    if deprecated_only or missing_active:
        result["status"] = "degraded"
    if missing_active and not active_rule_ids:
        result["status"] = "critical"

    return result


def detect_silent_failures(
    artifact_paths: dict[str, str],
) -> dict[str, Any]:
    """
    Check governance artifact files for missing, empty, or corrupt state.

    Args:
        artifact_paths: Mapping of artifact_name -> file_path.
                        JSON files are parsed as JSON; files with "log" or
                        "event" in name are parsed as JSONL.

    Returns:
        {
            "all_healthy": bool,
            "artifacts": [
                {
                    "name": str,
                    "path": str,
                    "status": "ok" | "missing" | "empty" | "corrupt",
                    "detail": str | None,
                },
                ...
            ]
        }
    """
    artifacts: list[dict[str, Any]] = []

    for name, file_path in sorted(artifact_paths.items()):
        entry: dict[str, Any] = {
            "name": name,
            "path": file_path,
            "status": "ok",
            "detail": None,
        }
        p = Path(file_path)

        if not p.exists():
            entry["status"] = "missing"
            entry["detail"] = "File does not exist"
            artifacts.append(entry)
            continue

        content = p.read_text(encoding="utf-8").strip()
        if not content:
            entry["status"] = "empty"
            entry["detail"] = "File is empty"
            artifacts.append(entry)
            continue

        is_jsonl = "log" in name.lower() or "event" in name.lower()
        if is_jsonl:
            lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
            bad_lines = 0
            for line in lines:
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    bad_lines += 1
            if bad_lines > 0:
                entry["status"] = "corrupt"
                entry["detail"] = f"{bad_lines} unparseable JSONL line(s)"
        else:
            try:
                json.loads(content)
            except json.JSONDecodeError as exc:
                entry["status"] = "corrupt"
                entry["detail"] = f"JSON parse error: {exc}"

        artifacts.append(entry)

    all_healthy = all(a["status"] == "ok" for a in artifacts)
    return {"all_healthy": all_healthy, "artifacts": artifacts}


def emit_health_attestation(
    rule_engine_health: dict[str, Any],
    silent_failure_report: dict[str, Any],
    attestation_output_path: str,
) -> dict[str, Any]:
    """
    Produce and persist an auditable governance system health attestation.

    Args:
        rule_engine_health: Output of check_rule_engine_health().
        silent_failure_report: Output of detect_silent_failures().
        attestation_output_path: Path to the JSONL attestation log (appended).

    Returns:
        The attestation record as a dict.
    """
    timestamp = datetime.now(timezone.utc).isoformat()

    engine_status = rule_engine_health.get("status", "unknown")
    artifacts_healthy = silent_failure_report.get("all_healthy", False)

    if engine_status == "critical" or not artifacts_healthy:
        overall = "FAIL"
    elif engine_status == "degraded":
        overall = "DEGRADED"
    else:
        overall = "PASS"

    attestation: dict[str, Any] = {
        "attestation_type": "governance_self_integrity",
        "timestamp": timestamp,
        "overall_status": overall,
        "rule_engine": {
            "status": engine_status,
            "active_rule_count": len(rule_engine_health.get("active_rule_ids", [])),
            "missing_active": rule_engine_health.get("missing_active", []),
            "deprecated_only": rule_engine_health.get("deprecated_only", []),
            "parse_error": rule_engine_health.get("parse_error"),
        },
        "artifact_integrity": {
            "all_healthy": artifacts_healthy,
            "artifact_statuses": {
                a["name"]: a["status"]
                for a in silent_failure_report.get("artifacts", [])
            },
        },
    }

    out_path = Path(attestation_output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(attestation) + chr(10))

    return attestation
