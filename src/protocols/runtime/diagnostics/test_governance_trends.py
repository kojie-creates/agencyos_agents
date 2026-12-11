"""
Tests for governance_trends.py — WQ-248.

Run with: python -m pytest runtime/diagnostics/test_governance_trends.py -v
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.diagnostics.governance_trends import (
    compute_violation_trends,
    rank_top_failing_controls,
    rank_risky_workflows,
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
# compute_violation_trends
# ---------------------------------------------------------------------------

def test_violation_trends_week_over_week_delta(tmp_event_log: Path) -> None:
    """
    Verify compute_violation_trends computes correct week-over-week deltas.

    Events:
      - Previous week (Mon–Sun before latest): 3 x router.authority_violation
        (Mar 30 Mon, Mar 31 Tue, Apr 1 Wed — all within Mar 30–Apr 5 window)
      - Current week (latest partial week):    5 x router.authority_violation
        (Apr 6 Mon, Apr 7 Tue, Apr 7 Wed, Apr 8 Thu, Apr 9 Thu)
    Expected delta_pct: (5 - 3) / 3 * 100 ≈ 66.67
    """
    lines = []

    # Previous week — 3 violations on distinct days (all within Mar 30–Apr 5)
    for day, hour in [(30, 10), (31, 14), (1, 9)]:  # Mar 30, Mar 31, Apr 1
        lines.append(json.dumps({
            "timestamp": f"2026-0{'3' if day > 5 else '4'}-{day:02d}T{hour:02d}:00:00+00:00",
            "event": "router.authority_violation",
            "trace_id": f"trace_prev_{day}",
        }))

    # Current week — 5 violations
    for day, hour in [(6, 8), (7, 11), (7, 15), (8, 9), (9, 16)]:
        lines.append(json.dumps({
            "timestamp": f"2026-04-{day:02d}T{hour:02d}:00:00+00:00",
            "event": "router.authority_violation",
            "trace_id": f"trace_curr_{day}_{hour}",
        }))

    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = compute_violation_trends(str(tmp_event_log))

    assert "week_start_iso" in result
    assert "violations" in result
    assert len(result["violations"]) == 1

    vio = result["violations"][0]
    assert vio["event_type"] == "router.authority_violation"
    assert vio["count_current"] == 5
    assert vio["count_previous"] == 3
    assert vio["delta_pct"] == pytest.approx(66.67, rel=0.01)


def test_violation_trends_multiple_event_types(tmp_event_log: Path) -> None:
    """
    Verify trends are computed for all violation types across both weeks.
    """
    lines = []

    # Previous week: one of each type
    prev_week = [
        ("2026-03-30T10:00:00+00:00", "router.dispatch_attestation_blocked"),
        ("2026-03-31T10:00:00+00:00", "router.pipeline_bypass"),
        ("2026-04-01T10:00:00+00:00", "force_dispatch"),
    ]
    for ts, ev_type in prev_week:
        lines.append(json.dumps({"timestamp": ts, "event": ev_type, "trace_id": f"trace_{ev_type}"}))

    # Current week: two of each type
    curr_week = [
        ("2026-04-06T10:00:00+00:00", "router.dispatch_attestation_blocked"),
        ("2026-04-06T11:00:00+00:00", "router.dispatch_attestation_blocked"),
        ("2026-04-07T10:00:00+00:00", "router.pipeline_bypass"),
        ("2026-04-07T11:00:00+00:00", "router.pipeline_bypass"),
        ("2026-04-08T10:00:00+00:00", "force_dispatch"),
        ("2026-04-08T11:00:00+00:00", "force_dispatch"),
    ]
    for ts, ev_type in curr_week:
        lines.append(json.dumps({"timestamp": ts, "event": ev_type, "trace_id": f"trace_{ev_type}_{ts}"}))

    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = compute_violation_trends(str(tmp_event_log))

    types_found = {v["event_type"] for v in result["violations"]}
    assert types_found == {"router.dispatch_attestation_blocked", "router.pipeline_bypass", "force_dispatch"}

    by_type = {v["event_type"]: v for v in result["violations"]}
    assert by_type["router.dispatch_attestation_blocked"]["count_current"] == 2
    assert by_type["router.dispatch_attestation_blocked"]["count_previous"] == 1
    assert by_type["router.dispatch_attestation_blocked"]["delta_pct"] == pytest.approx(100.0, rel=0.01)


def test_violation_trends_previous_week_zero_yields_none_delta(tmp_event_log: Path) -> None:
    """
    When count_previous is 0, delta_pct must be None (not a division-by-zero).
    """
    # Current week only — no previous week events
    lines = [
        json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "t1"}),
        json.dumps({"timestamp": "2026-04-09T11:00:00+00:00", "event": "router.authority_violation", "trace_id": "t2"}),
    ]
    # Also include older non-violation events so there are >= 2 timestamped events
    lines.append(json.dumps({"timestamp": "2026-04-01T10:00:00+00:00", "event": "ingress_event", "trace_id": "t3"}))
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = compute_violation_trends(str(tmp_event_log))

    vio = next(v for v in result["violations"] if v["event_type"] == "router.authority_violation")
    assert vio["count_current"] == 2
    assert vio["count_previous"] == 0
    assert vio["delta_pct"] is None


def test_violation_trends_file_not_found() -> None:
    """FileNotFoundError is raised when the event log does not exist."""
    with pytest.raises(FileNotFoundError):
        compute_violation_trends("/does/not/exist.jsonl")


def test_violation_trends_empty_log_raises(tmp_event_log: Path) -> None:
    """ValueError raised when the event log has no events."""
    tmp_event_log.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        compute_violation_trends(str(tmp_event_log))


def test_violation_trends_sorted_by_current_count_desc(tmp_event_log: Path) -> None:
    """
    Violations list must be sorted by count_current descending.
    """
    lines = []
    # 1 violation of type A in current week
    lines.append(json.dumps({"timestamp": "2026-04-09T10:00:00+00:00", "event": "router.authority_violation", "trace_id": "t1"}))
    # 5 violations of type B in current week
    for i in range(5):
        lines.append(json.dumps({"timestamp": f"2026-04-09T{11+i:02d}:00:00+00:00", "event": "router.dispatch_attestation_blocked", "trace_id": f"tB{i}"}))
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = compute_violation_trends(str(tmp_event_log))

    counts = [v["count_current"] for v in result["violations"]]
    assert counts == sorted(counts, reverse=True)


# ---------------------------------------------------------------------------
# rank_top_failing_controls
# ---------------------------------------------------------------------------

def test_rank_top_failing_controls_excludes_pass() -> None:
    """
    Controls with status PASS must not appear in the ranked output.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-A", "article": "Article 1", "name": "Control A", "status": "PASS"},
            {"control_id": "EU-B", "article": "Article 2", "name": "Control B", "status": "FAIL"},
        ]
    }
    result = rank_top_failing_controls(alignment, "/fake/mappings.json")
    control_ids = {c["control_id"] for c in result["controls"]}
    assert "EU-A" not in control_ids
    assert "EU-B" in control_ids


def test_rank_top_failing_controls_fail_count_accumulates() -> None:
    """
    Multiple FAIL entries for the same control_id accumulate into one entry
    with fail_count reflecting the total.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-X", "article": "Article 5", "name": "Control X", "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
            {"control_id": "EU-X", "article": "Article 5", "name": "Control X", "status": "FAIL", "assessed_at": "2026-04-08T00:00:00+00:00"},
            {"control_id": "EU-X", "article": "Article 5", "name": "Control X", "status": "FAIL", "assessed_at": "2026-04-10T00:00:00+00:00"},
            {"control_id": "EU-Y", "article": "Article 6", "name": "Control Y", "status": "FAIL", "assessed_at": "2026-04-05T00:00:00+00:00"},
        ]
    }
    result = rank_top_failing_controls(alignment, "/fake/mappings.json")
    by_id = {c["control_id"]: c for c in result["controls"]}
    assert by_id["EU-X"]["fail_count"] == 3
    assert by_id["EU-Y"]["fail_count"] == 1


def test_rank_top_failing_controls_sorted_by_fail_count_desc(tmp_mappings: Path) -> None:
    """
    Controls must be sorted by fail_count descending.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-LOW",  "article": "Article 1", "name": "Low",  "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
            {"control_id": "EU-MED",  "article": "Article 2", "name": "Med",  "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
            {"control_id": "EU-MED",  "article": "Article 2", "name": "Med",  "status": "FAIL", "assessed_at": "2026-04-02T00:00:00+00:00"},
            {"control_id": "EU-HIGH", "article": "Article 3", "name": "High", "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
            {"control_id": "EU-HIGH", "article": "Article 3", "name": "High", "status": "FAIL", "assessed_at": "2026-04-02T00:00:00+00:00"},
            {"control_id": "EU-HIGH", "article": "Article 3", "name": "High", "status": "FAIL", "assessed_at": "2026-04-03T00:00:00+00:00"},
        ]
    }
    result = rank_top_failing_controls(alignment, str(tmp_mappings))
    fail_counts = [c["fail_count"] for c in result["controls"]]
    assert fail_counts == sorted(fail_counts, reverse=True)


def test_rank_top_failing_controls_last_fail_iso_is_most_recent(tmp_mappings: Path) -> None:
    """
    last_fail_iso must be the latest assessed_at timestamp across all FAIL entries.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-T", "article": "Article 7", "name": "Test", "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
            {"control_id": "EU-T", "article": "Article 7", "name": "Test", "status": "FAIL", "assessed_at": "2026-04-10T00:00:00+00:00"},
            {"control_id": "EU-T", "article": "Article 7", "name": "Test", "status": "FAIL", "assessed_at": "2026-04-05T00:00:00+00:00"},
        ]
    }
    result = rank_top_failing_controls(alignment, str(tmp_mappings))
    assert result["controls"][0]["last_fail_iso"] == "2026-04-10T00:00:00+00:00"


def test_rank_top_failing_controls_no_failures_returns_empty_controls(tmp_mappings: Path) -> None:
    """
    When all controls PASS, the controls list must be empty.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-A", "article": "Article 1", "name": "All Pass", "status": "PASS"},
            {"control_id": "EU-B", "article": "Article 2", "name": "All Pass 2", "status": "PASS"},
        ]
    }
    result = rank_top_failing_controls(alignment, str(tmp_mappings))
    assert result["controls"] == []


def test_rank_top_failing_controls_with_rule_mappings(tmp_mappings: Path) -> None:
    """
    When a rule_framework_mappings.json is provided and contains matching entries,
    the control_id is resolved from rule_id lookups.
    (rank_top_failing_controls uses mappings in reverse: rule_id -> control_id;
     when a FAIL control has a rule_id in the event log it would be enriched via mappings.
     Here we verify the function accepts a mappings path without error.)
    """
    mappings = {
        "mappings": [
            {"rule_id": "GOV-R001", "control_id": "EU-A", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
            {"rule_id": "GOV-R002", "control_id": "EU-B", "framework": "EU-AI-ACT", "version": "1.0", "mapped_at": "2026-04-11T00:00:00Z"},
        ]
    }
    tmp_mappings.write_text(json.dumps(mappings), encoding="utf-8")

    alignment = {
        "controls": [
            {"control_id": "EU-A", "article": "Article 1", "name": "Ctrl A", "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
        ]
    }
    result = rank_top_failing_controls(alignment, str(tmp_mappings))
    assert len(result["controls"]) == 1
    assert result["controls"][0]["control_id"] == "EU-A"


def test_rank_top_failing_controls_with_coverage_snapshot(tmp_mappings: Path) -> None:
    """
    When a coverage_snapshot dict is provided, each control entry
    includes a coverage_pct field from the snapshot.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-A", "article": "Article 1", "name": "Ctrl A", "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
            {"control_id": "EU-B", "article": "Article 2", "name": "Ctrl B", "status": "FAIL", "assessed_at": "2026-04-02T00:00:00+00:00"},
            {"control_id": "EU-B", "article": "Article 2", "name": "Ctrl B", "status": "FAIL", "assessed_at": "2026-04-03T00:00:00+00:00"},
        ]
    }

    coverage_snapshot = {
        "snapshot_id": "snap-abc123",
        "coverage_snapshot_id": "snap-abc123",
        "framework": "EU-AI-ACT",
        "coverage_pct": 75.5,
        "total_controls": 10,
        "covered_controls": 7,
        "failed_controls": 2,
        "under_review_controls": 1,
        "uncovered_controls": 0,
    }

    result = rank_top_failing_controls(alignment, str(tmp_mappings), coverage_snapshot=coverage_snapshot)

    # Both controls should have coverage_pct set from the snapshot
    by_id = {c["control_id"]: c for c in result["controls"]}
    assert by_id["EU-A"]["coverage_pct"] == 75.5
    assert by_id["EU-B"]["coverage_pct"] == 75.5
    # EU-B fail_count should be 2
    assert by_id["EU-B"]["fail_count"] == 2


def test_rank_top_failing_controls_without_coverage_snapshot(tmp_mappings: Path) -> None:
    """
    When coverage_snapshot is None (the default), no coverage_pct field
    is present in control entries.
    """
    alignment = {
        "controls": [
            {"control_id": "EU-X", "article": "Article 5", "name": "Ctrl X", "status": "FAIL", "assessed_at": "2026-04-01T00:00:00+00:00"},
        ]
    }
    result = rank_top_failing_controls(alignment, str(tmp_mappings))
    assert "coverage_pct" not in result["controls"][0]


# ---------------------------------------------------------------------------
# rank_risky_workflows
# ---------------------------------------------------------------------------

def test_rank_risky_workflows_risk_score_formula(tmp_event_log: Path) -> None:
    """
    risk_score must equal severity_sum / event_count.
    - trace_A: 1 violation (router.authority_violation=3), 1 event total -> 3/1 = 3.0
    - trace_B: 2 violations (2 x router.authority_violation=3), 3 events total -> 6/3 = 2.0
    - trace_C: 0 violations, 2 events total -> 0.0
    Expected descending order: A (3.0), B (2.0), C (0.0)
    """
    lines = [
        # trace_A: 1 event, 1 violation (severity 3)
        json.dumps({"trace_id": "trace_A", "event": "router.authority_violation", "timestamp": "2026-04-09T10:00:00+00:00"}),
        # trace_B: 3 events, 2 violations (severity 3 each)
        json.dumps({"trace_id": "trace_B", "event": "router.pipeline_bypass", "timestamp": "2026-04-09T11:00:00+00:00"}),
        json.dumps({"trace_id": "trace_B", "event": "router.authority_violation", "timestamp": "2026-04-09T12:00:00+00:00"}),
        json.dumps({"trace_id": "trace_B", "event": "ingress_event", "timestamp": "2026-04-09T13:00:00+00:00"}),
        # trace_C: 2 events, 0 violations
        json.dumps({"trace_id": "trace_C", "event": "ingress_event", "timestamp": "2026-04-09T14:00:00+00:00"}),
        json.dumps({"trace_id": "trace_C", "event": "routing_decision", "timestamp": "2026-04-09T15:00:00+00:00"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = rank_risky_workflows(str(tmp_event_log))

    by_trace = {w["trace_id"]: w for w in result["workflows"]}
    assert by_trace["trace_A"]["risk_score"] == pytest.approx(3.0)
    assert by_trace["trace_B"]["risk_score"] == pytest.approx(2.0)
    assert by_trace["trace_C"]["risk_score"] == 0.0


def test_rank_risky_workflows_top_n_limit(tmp_event_log: Path) -> None:
    """
    When top_n=2, at most 2 workflows are returned.
    """
    lines = []
    for i in range(5):
        lines.append(json.dumps({
            "trace_id": f"trace_{i}",
            "event": "router.authority_violation",
            "timestamp": f"2026-04-09T{10+i:02d}:00:00+00:00",
        }))
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = rank_risky_workflows(str(tmp_event_log), top_n=2)
    assert len(result["workflows"]) <= 2


def test_rank_risky_workflows_sorted_by_risk_score_desc(tmp_event_log: Path) -> None:
    """
    Workflows must be sorted by risk_score descending.
    """
    lines = [
        # trace_low: low risk score
        json.dumps({"trace_id": "trace_low",  "event": "router.admissibility_blocked", "timestamp": "2026-04-09T10:00:00+00:00"}),
        json.dumps({"trace_id": "trace_low",  "event": "ingress_event", "timestamp": "2026-04-09T11:00:00+00:00"}),
        # trace_high: higher risk score
        json.dumps({"trace_id": "trace_high", "event": "router.authority_violation", "timestamp": "2026-04-09T12:00:00+00:00"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = rank_risky_workflows(str(tmp_event_log))
    scores = [w["risk_score"] for w in result["workflows"]]
    assert scores == sorted(scores, reverse=True)


def test_rank_risky_workflows_severity_sum_and_violation_count(tmp_event_log: Path) -> None:
    """
    Each workflow entry must expose severity_sum, violation_count, and event_count
    as separate fields alongside risk_score.
    """
    lines = [
        json.dumps({"trace_id": "trace_multi", "event": "router.authority_violation", "timestamp": "2026-04-09T10:00:00+00:00"}),
        json.dumps({"trace_id": "trace_multi", "event": "router.pipeline_bypass", "timestamp": "2026-04-09T11:00:00+00:00"}),
        json.dumps({"trace_id": "trace_multi", "event": "router.dispatch_attestation_blocked", "timestamp": "2026-04-09T12:00:00+00:00"}),
        json.dumps({"trace_id": "trace_multi", "event": "ingress_event", "timestamp": "2026-04-09T13:00:00+00:00"}),
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = rank_risky_workflows(str(tmp_event_log))
    wf = next(w for w in result["workflows"] if w["trace_id"] == "trace_multi")

    # severity: authority_violation=3, pipeline_bypass=3, dispatch_attestation_blocked=3
    assert wf["severity_sum"] == 9
    assert wf["violation_count"] == 3
    assert wf["event_count"] == 4
    assert wf["risk_score"] == pytest.approx(2.25)


def test_rank_risky_workflows_file_not_found() -> None:
    """FileNotFoundError is raised when the event log does not exist."""
    with pytest.raises(FileNotFoundError):
        rank_risky_workflows("/does/not/exist.jsonl")


def test_rank_risky_workflows_empty_log(tmp_event_log: Path) -> None:
    """Empty event log returns an empty workflows list."""
    tmp_event_log.write_text("", encoding="utf-8")
    result = rank_risky_workflows(str(tmp_event_log))
    assert result["workflows"] == []


def test_rank_risky_workflows_no_trace_id_skipped(tmp_event_log: Path) -> None:
    """
    Events without a trace_id must be ignored (not cause errors or appear in output).
    """
    lines = [
        json.dumps({"trace_id": "trace_with_id", "event": "router.authority_violation", "timestamp": "2026-04-09T10:00:00+00:00"}),
        json.dumps({"event": "router.pipeline_bypass", "timestamp": "2026-04-09T11:00:00+00:00"}),  # no trace_id
    ]
    tmp_event_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = rank_risky_workflows(str(tmp_event_log))
    trace_ids = {w["trace_id"] for w in result["workflows"]}
    assert "trace_with_id" in trace_ids
    # The no-trace-id event is simply dropped; no error raised
