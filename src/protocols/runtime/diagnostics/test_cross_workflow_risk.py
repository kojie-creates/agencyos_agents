"""
Tests for cross_workflow_risk.py — WQ-249.

Run with: python -m pytest runtime/diagnostics/test_cross_workflow_risk.py -v
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.diagnostics.cross_workflow_risk import (
    aggregate_violations_by_control,
    highlight_repeated_failure_patterns,
    identify_systemic_weaknesses,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_event_log(tmp_path: Path) -> Path:
    """Temporary JSONL event log path."""
    return tmp_path / "events.jsonl"


@pytest.fixture
def tmp_mappings(tmp_path: Path) -> Path:
    """Temporary rule-framework-mappings JSON file path."""
    return tmp_path / "rule_framework_mappings.json"


# ---------------------------------------------------------------------------
# aggregate_violations_by_control
# ---------------------------------------------------------------------------

def test_aggregate_violations_by_control_basic(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    Verify violations are tallied by control and sorted descending by fail_count.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-A", "article": "Article 7", "name": "Ctrl A", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
            {"rule_id": "GOV-R002", "control_id": "EU-B", "article": "Article 10", "name": "Ctrl B", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_2", "rule_id": "GOV-R002"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = aggregate_violations_by_control(str(tmp_event_log), str(tmp_mappings))

    assert "controls" in result
    by_id = {c["control_id"]: c for c in result["controls"]}

    assert by_id["EU-A"]["fail_count"] == 2
    assert by_id["EU-A"]["affected_workflow_count"] == 1
    assert by_id["EU-A"]["article"] == "Article 7"
    assert by_id["EU-A"]["name"] == "Ctrl A"

    assert by_id["EU-B"]["fail_count"] == 1
    assert by_id["EU-B"]["affected_workflow_count"] == 1


def test_aggregate_violations_by_control_sorted_desc(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    Controls must be sorted by fail_count descending.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-LOW", "article": "Article 1", "name": "Low", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
            {"rule_id": "GOV-R002", "control_id": "EU-HIGH", "article": "Article 2", "name": "High", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        # EU-HIGH: 3 violations
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_A", "rule_id": "GOV-R002"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_B", "rule_id": "GOV-R002"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_C", "rule_id": "GOV-R002"}),
        # EU-LOW: 1 violation
        json.dumps({"timestamp": "2026-04-09T13:00:00+00:00", "event": "router.admissibility_blocked", "trace_id": "trace_D", "rule_id": "GOV-R001"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = aggregate_violations_by_control(str(tmp_event_log), str(tmp_mappings))

    fail_counts = [c["fail_count"] for c in result["controls"]]
    assert fail_counts == sorted(fail_counts, reverse=True)


def test_aggregate_violations_by_control_unknown_rule_id(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    When a violation event has a rule_id not in mappings, it falls back to rule_id as control_id.
    """
    mappings = {"mappings": []}
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_X", "rule_id": "UNKNOWN-RULE"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = aggregate_violations_by_control(str(tmp_event_log), str(tmp_mappings))

    by_id = {c["control_id"]: c for c in result["controls"]}
    assert "UNKNOWN-RULE" in by_id
    assert by_id["UNKNOWN-RULE"]["fail_count"] == 1


def test_aggregate_violations_by_control_last_fail_iso(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    last_fail_iso must be the latest timestamp across all failures for the control.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-T", "article": "Article 5", "name": "Test", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        json.dumps({"timestamp": "2026-04-01T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-10T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-05T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_3", "rule_id": "GOV-R001"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = aggregate_violations_by_control(str(tmp_event_log), str(tmp_mappings))

    assert result["controls"][0]["last_fail_iso"] == "2026-04-10T10:00:00+00:00"


def test_aggregate_violations_by_control_file_not_found() -> None:
    """FileNotFoundError raised when event log does not exist."""
    with pytest.raises(FileNotFoundError):
        aggregate_violations_by_control("/does/not/exist.jsonl", "/fake/mappings.json")


def test_aggregate_violations_by_control_non_violation_events_ignored(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    Non-violation events (e.g., ingress_event) must not be counted.
    """
    mappings = {"mappings": []}
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "ingress_event", "trace_id": "trace_1"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = aggregate_violations_by_control(str(tmp_event_log), str(tmp_mappings))

    # Only the authority_violation should be counted
    assert len(result["controls"]) == 1


# ---------------------------------------------------------------------------
# identify_systemic_weaknesses
# ---------------------------------------------------------------------------

def test_identify_systemic_weaknesses_threshold(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    Controls failing across 3+ workflows are flagged as systemic.
    Controls failing across <3 workflows are excluded.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-SYSTEMIC", "article": "Article 7", "name": "Systemic", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
            {"rule_id": "GOV-R002", "control_id": "EU-LOCAL", "article": "Article 10", "name": "Local", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        # EU-SYSTEMIC: fails across 3 workflows -> systemic
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_3", "rule_id": "GOV-R001"}),
        # EU-LOCAL: fails across 2 workflows -> not systemic
        json.dumps({"timestamp": "2026-04-09T13:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_A", "rule_id": "GOV-R002"}),
        json.dumps({"timestamp": "2026-04-09T14:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_B", "rule_id": "GOV-R002"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = identify_systemic_weaknesses(str(tmp_event_log), str(tmp_mappings))

    control_ids = {w["control_id"] for w in result["weaknesses"]}
    assert "EU-SYSTEMIC" in control_ids
    assert "EU-LOCAL" not in control_ids


def test_identify_systemic_weaknesses_severity_score(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    severity_score must equal fail_count × affected_workflow_count.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-SEV", "article": "Article 7", "name": "Severity Test", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        # 4 failures across 3 workflows -> severity = 4 * 3 = 12
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_A", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_A", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_B", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T13:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_C", "rule_id": "GOV-R001"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = identify_systemic_weaknesses(str(tmp_event_log), str(tmp_mappings))

    assert len(result["weaknesses"]) == 1
    w = result["weaknesses"][0]
    assert w["fail_count"] == 4
    assert len(w["affected_workflows"]) == 3
    assert w["severity_score"] == 12


def test_identify_systemic_weaknesses_sorted_by_severity_desc(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    Weaknesses must be sorted by severity_score descending.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-LOW", "article": "Article 1", "name": "Low", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
            {"rule_id": "GOV-R002", "control_id": "EU-HIGH", "article": "Article 2", "name": "High", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        # EU-LOW: 2 failures across 3 workflows = severity 6
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_3", "rule_id": "GOV-R001"}),
        # EU-HIGH: 3 failures across 3 workflows = severity 9
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_A", "rule_id": "GOV-R002"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_B", "rule_id": "GOV-R002"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_C", "rule_id": "GOV-R002"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = identify_systemic_weaknesses(str(tmp_event_log), str(tmp_mappings))

    severity_scores = [w["severity_score"] for w in result["weaknesses"]]
    assert severity_scores == sorted(severity_scores, reverse=True)


def test_identify_systemic_weaknesses_top_n_limit(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    When top_n=2, at most 2 weaknesses are returned.
    """
    mappings = {
        "mappings": [
            {"rule_id": f"GOV-R{i:03d}", "control_id": f"EU-{i}", "article": f"Article {i}", "name": f"Ctrl {i}", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"}
            for i in range(1, 6)
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = []
    for i, trace_id in enumerate(["trace_1", "trace_2", "trace_3"], 1):
        lines.append(json.dumps({
            "timestamp": f"2026-04-09T{10+i:02d}:00:00+00:00",
            "event": "router.authority_violation",
            "trace_id": trace_id,
            "rule_id": f"GOV-R{i:03d}",
        }))
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = identify_systemic_weaknesses(str(tmp_event_log), str(tmp_mappings), top_n=2)

    assert len(result["weaknesses"]) <= 2


def test_identify_systemic_weaknesses_file_not_found() -> None:
    """FileNotFoundError raised when event log does not exist."""
    with pytest.raises(FileNotFoundError):
        identify_systemic_weaknesses("/does/not/exist.jsonl", "/fake/mappings.json")


def test_identify_systemic_weaknesses_affected_workflows_listed(tmp_event_log: Path, tmp_mappings: Path) -> None:
    """
    Each weakness must list all affected_workflows as a sorted list.
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-W", "article": "Article 7", "name": "Weakness", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_C", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_A", "rule_id": "GOV-R001"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_B", "rule_id": "GOV-R001"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = identify_systemic_weaknesses(str(tmp_event_log), str(tmp_mappings))

    w = result["weaknesses"][0]
    assert w["affected_workflows"] == ["trace_A", "trace_B", "trace_C"]


# ---------------------------------------------------------------------------
# highlight_repeated_failure_patterns
# ---------------------------------------------------------------------------

def test_highlight_repeated_failure_patterns_min_occurrences(tmp_event_log: Path) -> None:
    """
    Patterns with 3+ violations within the time window are returned.
    Patterns with <3 violations are excluded.
    """
    lines = []
    # Violation type A: 3 occurrences -> should appear
    for i in range(3):
        lines.append(json.dumps({
            "timestamp": f"2026-04-09T{10+i:02d}:00:00+00:00",
            "event": "router.authority_violation",
            "trace_id": f"trace_{i}",
        }))
    # Violation type B: 2 occurrences -> should not appear
    lines.append(json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_x"}))
    lines.append(json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": "trace_y"}))
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log))

    event_types = {p["event_type"] for p in result["patterns"]}
    assert "router.authority_violation" in event_types
    assert "router.pipeline_bypass" not in event_types


def test_highlight_repeated_failure_patterns_count_and_traces(tmp_event_log: Path) -> None:
    """
    Each pattern must expose count (number of violations) and traces (list of trace_ids).
    """
    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1"}),  # repeat trace
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log))

    assert len(result["patterns"]) == 1
    p = result["patterns"][0]
    assert p["event_type"] == "router.authority_violation"
    assert p["count"] == 3
    assert set(p["traces"]) == {"trace_1", "trace_2"}


def test_highlight_repeated_failure_patterns_sorted_by_count_desc(tmp_event_log: Path) -> None:
    """
    Patterns must be sorted by count descending.
    """
    lines = []
    # type A: 3 occurrences
    for i in range(3):
        lines.append(json.dumps({"timestamp": f"2026-04-09T{10+i:02d}:00:00+00:00", "event": "router.authority_violation", "trace_id": f"trace_a{i}"}))
    # type B: 5 occurrences
    for i in range(5):
        lines.append(json.dumps({"timestamp": f"2026-04-09T{10+i:02d}:00:00+00:00", "event": "router.pipeline_bypass", "trace_id": f"trace_b{i}"}))
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log))

    counts = [p["count"] for p in result["patterns"]]
    assert counts == sorted(counts, reverse=True)


def test_highlight_repeated_failure_patterns_window_days(tmp_event_log: Path) -> None:
    """
    Only violations within the window_days are counted.
    """
    # Most recent event is 2026-04-10, window of 5 days should capture events from Apr 5 onwards
    lines = [
        # Within 5-day window (from Apr 5 to Apr 10)
        json.dumps({"timestamp": "2026-04-07T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1"}),
        json.dumps({"timestamp": "2026-04-08T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2"}),
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_3"}),
        # Outside 5-day window (Apr 1)
        json.dumps({"timestamp": "2026-04-01T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_old"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log), window_days=5)

    # Only 3 violations within window
    assert len(result["patterns"]) == 1
    assert result["patterns"][0]["count"] == 3
    assert "trace_old" not in result["patterns"][0]["traces"]


def test_highlight_repeated_failure_patterns_file_not_found() -> None:
    """FileNotFoundError raised when event log does not exist."""
    with pytest.raises(FileNotFoundError):
        highlight_repeated_failure_patterns("/does/not/exist.jsonl")


def test_highlight_repeated_failure_patterns_empty_log() -> None:
    """Empty event log raises ValueError."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
        f.write("")
        temp_path = f.name

    with pytest.raises(ValueError, match="empty"):
        highlight_repeated_failure_patterns(temp_path)


def test_highlight_repeated_failure_patterns_insufficient_events() -> None:
    """
    When fewer than 2 timestamped events exist, raise ValueError.
    """
    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1"}),
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
        f.write("\n".join(lines) + "\n")
        temp_path = f.name

    with pytest.raises(ValueError, match="Not enough timestamped events"):
        highlight_repeated_failure_patterns(temp_path)


def test_highlight_repeated_failure_patterns_pattern_id_format(tmp_event_log: Path) -> None:
    """
    pattern_id must be derived from event_type (e.g., router_authority_violation).
    """
    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_3"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log))

    assert result["patterns"][0]["pattern_id"] == "pattern_router_authority_violation"


def test_highlight_repeated_failure_patterns_description_present(tmp_event_log: Path) -> None:
    """
    Each pattern must have a non-empty description.
    """
    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_1"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_2"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "router.authority_violation", "trace_id": "trace_3"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log))

    for p in result["patterns"]:
        assert p["description"]
        assert len(p["description"]) > 0


def test_highlight_repeated_failure_patterns_override_types(tmp_event_log: Path) -> None:
    """
    force_dispatch and override_authority (override event types) are also counted.
    """
    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "force_dispatch", "trace_id": "trace_1"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "force_dispatch", "trace_id": "trace_2"}),
        json.dumps({"timestamp": "2026-04-09T12:00:00+00:00", "event": "force_dispatch", "trace_id": "trace_3"}),
        json.dumps({"timestamp": "2026-04-09T13:00:00+00:00", "event": "override_authority", "trace_id": "trace_4"}),
        json.dumps({"timestamp": "2026-04-09T14:00:00+00:00", "event": "override_authority", "trace_id": "trace_5"}),
        json.dumps({"timestamp": "2026-04-09T15:00:00+00:00", "event": "override_authority", "trace_id": "trace_6"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = highlight_repeated_failure_patterns(str(tmp_event_log))

    event_types = {p["event_type"] for p in result["patterns"]}
    assert "force_dispatch" in event_types
    assert "override_authority" in event_types