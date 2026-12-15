"""
Tests for runtime/audit/control_coverage.py — WQ-250.

Covers:
  - sync_with_framework_mappings() produces correct PolicyControl records
  - update_control_status() appends to history and never deletes/reorders
  - generate_coverage_snapshot() has correct coverage_pct
  - REST endpoints return valid JSON
  - load_coverage_snapshot() round-trips correctly
  - get_current_status() and get_control_history() work correctly
  - export_coverage_report() produces a valid file
"""

from __future__ import annotations

import json
import tempfile
import uuid
from dataclasses import asdict
from pathlib import Path

import pytest

from src.protocols.runtime.audit.control_coverage import (
    PolicyControl,
    ControlStatusEvent,
    CoverageSnapshot,
    sync_with_framework_mappings,
    get_current_status,
    get_control_history,
    update_control_status,
    generate_coverage_snapshot,
    load_coverage_snapshot,
    export_coverage_report,
    _ensure_dirs,
    _STATUS_COVERED,
    _STATUS_UNCOVERED,
    _STATUS_FAIL,
    _STATUS_UNDER_REVIEW,
    VALID_STATUSES,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_runtime_state(tmp_path):
    """Mock runtime_state/control_coverage/ in a temp directory."""
    cc = tmp_path / "control_coverage"
    cc.mkdir()
    snapshots = cc / "snapshots"
    status = cc / "status"
    history = cc / "history"
    snapshots.mkdir()
    status.mkdir()
    history.mkdir()
    return cc


@pytest.fixture
def sample_mappings(tmp_path):
    """Write a minimal rule_framework_mappings.json for tests."""
    mappings = {
        "mappings": [
            {
                "rule_id": "GOV-R001",
                "framework": "EU-AI-ACT",
                "control_id": "EU-AIA-LOG-1",
                "version": "1.0.0",
                "mapped_at": "2026-04-11T00:00:00Z",
            },
            {
                "rule_id": "GOV-R002",
                "framework": "EU-AI-ACT",
                "control_id": "EU-AIA-TRN-1",
                "version": "1.0.0",
                "mapped_at": "2026-04-11T00:00:00Z",
            },
            {
                "rule_id": "GOV-R003",
                "framework": "EU-AI-ACT",
                "control_id": "EU-AIA-FAIL-1",
                "version": "1.0.0",
                "mapped_at": "2026-04-11T00:00:00Z",
            },
            {
                "rule_id": "GOV-R004",
                "framework": "NIST-AI-RMF",
                "control_id": "NIST-AI-RMF-1.1",
                "version": "1.0.0",
                "mapped_at": "2026-04-11T00:00:00Z",
            },
        ],
        "_metadata": {"schema_version": "1.0.0"},
    }
    path = tmp_path / "rule_framework_mappings.json"
    path.write_text(json.dumps(mappings), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Data class tests
# ---------------------------------------------------------------------------

def test_policy_control_to_dict_round_trip():
    """PolicyControl.to_dict() and from_dict() preserve all fields."""
    event = ControlStatusEvent(
        event_id="ev1",
        control_id="EU-AIA-LOG-1",
        previous_status=None,
        new_status="COVERED",
        changed_at="2026-04-11T00:00:00Z",
        changed_by="test",
        reason="initial",
        trace_id=None,
    )
    ctrl = PolicyControl(
        control_id="EU-AIA-LOG-1",
        framework="EU-AI-ACT",
        article="Article 12",
        name="Logging & Traceability",
        description="Test control",
        version="1.0.0",
        status="COVERED",
        mapped_rule_ids=["GOV-R001"],
        evidence_refs=["ev-ref-1"],
        assessed_at="2026-04-11T00:00:00Z",
        assessed_by="test",
        pass_criteria="pass",
        fail_criteria="fail",
        gap_description=None,
        history=[event],
    )
    d = ctrl.to_dict()
    restored = PolicyControl.from_dict(d)
    assert restored.control_id == ctrl.control_id
    assert restored.framework == ctrl.framework
    assert restored.status == ctrl.status
    assert len(restored.history) == 1
    assert restored.history[0].event_id == "ev1"


def test_control_status_event_to_dict():
    """ControlStatusEvent.to_dict() produces a serializable dict."""
    event = ControlStatusEvent(
        event_id="ev1",
        control_id="EU-AIA-LOG-1",
        previous_status="COVERED",
        new_status="FAIL",
        changed_at="2026-04-11T00:00:00Z",
        changed_by="test",
        reason="test failure",
        trace_id="trace-123",
    )
    d = event.to_dict()
    assert d["event_id"] == "ev1"
    assert d["previous_status"] == "COVERED"
    assert d["new_status"] == "FAIL"
    assert d["trace_id"] == "trace-123"


def test_coverage_snapshot_to_dict_round_trip():
    """CoverageSnapshot.to_dict() and from_dict() preserve all fields."""
    ctrl = PolicyControl(
        control_id="EU-AIA-LOG-1",
        framework="EU-AI-ACT",
        article="Article 12",
        name="Logging",
        description="",
        version="1.0.0",
        status="COVERED",
        mapped_rule_ids=["GOV-R001"],
        evidence_refs=[],
        assessed_at="2026-04-11T00:00:00Z",
        assessed_by="test",
        pass_criteria="pass",
        fail_criteria="fail",
        gap_description=None,
        history=[],
    )
    snap = CoverageSnapshot(
        coverage_snapshot_id="snap1",
        snapshot_id="snap1",
        generated_at="2026-04-11T00:00:00Z",
        framework="EU-AI-ACT",
        total_controls=1,
        covered_controls=1,
        failed_controls=0,
        under_review_controls=0,
        uncovered_controls=0,
        coverage_pct=100.0,
        controls=[ctrl],
        framework_version="1.0.0",
    )
    d = snap.to_dict()
    restored = CoverageSnapshot.from_dict(d)
    assert restored.snapshot_id == "snap1"
    assert restored.coverage_pct == 100.0
    assert len(restored.controls) == 1
    assert restored.controls[0].control_id == "EU-AIA-LOG-1"


# ---------------------------------------------------------------------------
# sync_with_framework_mappings() tests
# ---------------------------------------------------------------------------

def test_sync_produces_covered_records_for_mapped_controls(sample_mappings, tmp_path, monkeypatch):
    """Controls with a mapping get status COVERED after sync."""
    _patch_runtime_state(monkeypatch, tmp_path)

    results = sync_with_framework_mappings(str(sample_mappings))
    eu_controls = [c for c in results if c.framework == "EU-AI-ACT"]
    assert len(eu_controls) >= 3
    for c in eu_controls:
        assert c.status == _STATUS_COVERED
        assert len(c.mapped_rule_ids) >= 1


def test_sync_new_uncovered_controls_get_uncovered_status(sample_mappings, tmp_path, monkeypatch):
    """Controls known to status/ but not in mappings get UNCOVERED after sync."""
    _patch_runtime_state(monkeypatch, tmp_path)

    # First sync: all mapped controls become COVERED
    results = sync_with_framework_mappings(str(sample_mappings))

    # Manually write a status record for a control NOT in mappings
    unknown_ctrl = PolicyControl(
        control_id="EU-AIA-UNKNOWN-1",
        framework="EU-AI-ACT",
        article="Article 99",
        name="Unknown Control",
        description="",
        version="1.0.0",
        status=_STATUS_COVERED,  # incorrectly marked covered
        mapped_rule_ids=[],
        evidence_refs=[],
        assessed_at="2026-04-11T00:00:00Z",
        assessed_by="test",
        pass_criteria="pass",
        fail_criteria="fail",
        gap_description=None,
        history=[],
    )
    from src.protocols.runtime.audit.control_coverage import _save_control, _STATUS_DIR
    _save_control(unknown_ctrl)

    # Second sync: should update to UNCOVERED
    results2 = sync_with_framework_mappings(str(sample_mappings))
    unknown = next((c for c in results2 if c.control_id == "EU-AIA-UNKNOWN-1"), None)
    assert unknown is not None
    assert unknown.status == _STATUS_UNCOVERED
    assert unknown.gap_description is not None


def test_sync_appends_event_on_status_change(sample_mappings, tmp_path, monkeypatch):
    """Status change during sync appends a ControlStatusEvent to history."""
    _patch_runtime_state(monkeypatch, tmp_path)

    results1 = sync_with_framework_mappings(str(sample_mappings))
    eu_log1 = next((c for c in results1 if c.control_id == "EU-AIA-LOG-1"), None)
    assert eu_log1 is not None
    assert len(eu_log1.history) == 1

    # Simulate a later FAIL update
    update_control_status(
        framework="EU-AI-ACT",
        control_id="EU-AIA-LOG-1",
        new_status="FAIL",
        changed_by="test",
        reason="Test failure",
        trace_id=None,
    )

    # Sync again — status changes back to COVERED (from WQ-239 mapping)
    results2 = sync_with_framework_mappings(str(sample_mappings))
    eu_log1_2 = next((c for c in results2 if c.control_id == "EU-AIA-LOG-1"), None)
    assert eu_log1_2 is not None
    # Status reverted to COVERED due to mapping; history should have 2+ events
    assert len(eu_log1_2.history) >= 2


# ---------------------------------------------------------------------------
# update_control_status() tests
# ---------------------------------------------------------------------------

def test_update_control_status_appends_to_history(sample_mappings, tmp_path, monkeypatch):
    """update_control_status() appends a new event and preserves history."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    event = update_control_status(
        framework="EU-AI-ACT",
        control_id="EU-AIA-LOG-1",
        new_status="FAIL",
        changed_by="test_user",
        reason="Evidence not found",
        trace_id="trace-abc",
    )

    assert event.new_status == "FAIL"
    assert event.previous_status == "COVERED"
    assert event.changed_by == "test_user"
    assert event.reason == "Evidence not found"
    assert event.trace_id == "trace-abc"

    history = get_control_history("EU-AI-ACT", "EU-AIA-LOG-1")
    assert len(history) >= 2  # initial + update
    assert history[-1].new_status == "FAIL"


def test_update_control_status_rejects_invalid_status(sample_mappings, tmp_path, monkeypatch):
    """update_control_status() raises ValueError for invalid status."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    with pytest.raises(ValueError, match="Invalid status"):
        update_control_status(
            framework="EU-AI-ACT",
            control_id="EU-AIA-LOG-1",
            new_status="INVALID_STATUS",
            changed_by="test",
            reason=None,
            trace_id=None,
        )


def test_update_control_status_raises_for_missing_control(sample_mappings, tmp_path, monkeypatch):
    """update_control_status() raises FileNotFoundError for unknown control."""
    _patch_runtime_state(monkeypatch, tmp_path)

    with pytest.raises(FileNotFoundError):
        update_control_status(
            framework="EU-AI-ACT",
            control_id="NONEXISTENT-CONTROL",
            new_status="FAIL",
            changed_by="test",
            reason=None,
            trace_id=None,
        )


def test_update_control_status_never_deletes_history(sample_mappings, tmp_path, monkeypatch):
    """Multiple updates never delete or reorder existing events."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    for new_status, reason in [
        ("FAIL", "first fail"),
        ("UNDER_REVIEW", "under review"),
        ("FAIL", "still failing"),
        ("COVERED", "remediated"),
    ]:
        update_control_status(
            framework="EU-AI-ACT",
            control_id="EU-AIA-LOG-1",
            new_status=new_status,
            changed_by="test",
            reason=reason,
            trace_id=None,
        )

    history = get_control_history("EU-AI-ACT", "EU-AIA-LOG-1")
    assert len(history) == 5  # 1 initial + 4 updates
    statuses = [e.new_status for e in history]
    assert statuses == [
        "COVERED",   # initial from sync
        "FAIL",      # first fail
        "UNDER_REVIEW",  # under review
        "FAIL",      # still failing
        "COVERED",   # remediated
    ]


# ---------------------------------------------------------------------------
# generate_coverage_snapshot() tests
# ---------------------------------------------------------------------------

def test_generate_snapshot_coverage_pct(sample_mappings, tmp_path, monkeypatch):
    """Snapshot coverage_pct = covered / total * 100 correctly."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    # Make one control FAIL to affect coverage calculation
    update_control_status(
        framework="EU-AI-ACT",
        control_id="EU-AIA-LOG-1",
        new_status="FAIL",
        changed_by="test",
        reason="test",
        trace_id=None,
    )

    snap = generate_coverage_snapshot("EU-AI-ACT")
    assert snap.total_controls == 3
    assert snap.covered_controls == 2  # TRN-1, FAIL-1 still COVERED (they have mappings)
    assert snap.failed_controls == 1
    assert snap.uncovered_controls == 0
    expected_pct = round(snap.covered_controls / snap.total_controls * 100, 4)
    assert snap.coverage_pct == expected_pct


def test_generate_snapshot_saves_to_snapshots_dir(sample_mappings, tmp_path, monkeypatch):
    """generate_coverage_snapshot() writes snapshot to snapshots/ directory."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    snap = generate_coverage_snapshot("EU-AI-ACT")

    # Verify snapshot file was created
    from src.protocols.runtime.audit.control_coverage import _SNAPSHOTS_DIR
    files = list(_SNAPSHOTS_DIR.glob(f"{snap.framework.replace('/', '_')}_*.json"))
    assert len(files) >= 1


def test_load_coverage_snapshot_round_trip(sample_mappings, tmp_path, monkeypatch):
    """load_coverage_snapshot() recovers the exact snapshot generated."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    generated = generate_coverage_snapshot("EU-AI-ACT")
    loaded = load_coverage_snapshot("EU-AI-ACT", generated.snapshot_id)

    assert loaded.snapshot_id == generated.snapshot_id
    assert loaded.framework == generated.framework
    assert loaded.total_controls == generated.total_controls
    assert loaded.coverage_pct == generated.coverage_pct
    assert len(loaded.controls) == len(generated.controls)


# ---------------------------------------------------------------------------
# get_current_status() / get_control_history() tests
# ---------------------------------------------------------------------------

def test_get_current_status_returns_latest(sample_mappings, tmp_path, monkeypatch):
    """get_current_status() returns the current (latest) status of a control."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    ctrl = get_current_status("EU-AI-ACT", "EU-AIA-LOG-1")
    assert ctrl is not None
    assert ctrl.framework == "EU-AI-ACT"
    assert ctrl.status == _STATUS_COVERED

    update_control_status(
        framework="EU-AI-ACT",
        control_id="EU-AIA-LOG-1",
        new_status="FAIL",
        changed_by="test",
        reason=None,
        trace_id=None,
    )

    ctrl2 = get_current_status("EU-AI-ACT", "EU-AIA-LOG-1")
    assert ctrl2 is not None
    assert ctrl2.status == "FAIL"


def test_get_current_status_returns_none_for_unknown(sample_mappings, tmp_path, monkeypatch):
    """get_current_status() returns None for unknown control."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    result = get_current_status("EU-AI-ACT", "NONEXISTENT-CONTROL-ID")
    assert result is None


def test_get_control_history_returns_chronological_events(sample_mappings, tmp_path, monkeypatch):
    """get_control_history() returns events oldest-first."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    for status in ["FAIL", "UNDER_REVIEW", "COVERED"]:
        update_control_status(
            framework="EU-AI-ACT",
            control_id="EU-AIA-LOG-1",
            new_status=status,
            changed_by="test",
            reason=None,
            trace_id=None,
        )

    history = get_control_history("EU-AI-ACT", "EU-AIA-LOG-1")
    assert len(history) == 4
    assert history[0].new_status == "COVERED"  # initial
    assert history[-1].new_status == "COVERED"   # latest


# ---------------------------------------------------------------------------
# export_coverage_report() tests
# ---------------------------------------------------------------------------

def test_export_coverage_report_produces_valid_json_file(sample_mappings, tmp_path, monkeypatch):
    """export_coverage_report() writes a valid JSON file."""
    _patch_runtime_state(monkeypatch, tmp_path)
    sync_with_framework_mappings(str(sample_mappings))

    output_path = tmp_path / "coverage_report.json"
    export_coverage_report("EU-AI-ACT", output_path)

    assert output_path.exists()
    with open(output_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    assert "snapshot_id" in data
    assert "generated_at" in data
    assert "coverage_pct" in data
    assert "controls" in data
    assert isinstance(data["controls"], list)


# ---------------------------------------------------------------------------
# REST endpoint JSON validity tests
# ---------------------------------------------------------------------------

def test_policy_control_serializable_to_json():
    """PolicyControl.to_dict() output is valid JSON-serializable."""
    ctrl = PolicyControl(
        control_id="EU-AIA-TEST-1",
        framework="EU-AI-ACT",
        article="Article 1",
        name="Test",
        description="",
        version="1.0.0",
        status="COVERED",
        mapped_rule_ids=["R001"],
        evidence_refs=["E001"],
        assessed_at="2026-04-11T00:00:00Z",
        assessed_by="test",
        pass_criteria="pass",
        fail_criteria="fail",
        gap_description=None,
        history=[],
    )
    # Must not raise
    json.dumps(ctrl.to_dict())


def test_coverage_snapshot_serializable_to_json():
    """CoverageSnapshot.to_dict() output is valid JSON-serializable."""
    snap = CoverageSnapshot(
        coverage_snapshot_id="snap-test",
        snapshot_id="snap-test",
        generated_at="2026-04-11T00:00:00Z",
        framework="EU-AI-ACT",
        total_controls=1,
        covered_controls=1,
        failed_controls=0,
        under_review_controls=0,
        uncovered_controls=0,
        coverage_pct=100.0,
        controls=[],
        framework_version="1.0.0",
    )
    # Must not raise
    json.dumps(snap.to_dict())


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _patch_runtime_state(monkeypatch, tmp_path: Path):
    """Redirect runtime_state/control_coverage/ to a temp directory."""
    cc = tmp_path / "control_coverage"
    cc.mkdir()
    (cc / "snapshots").mkdir()
    (cc / "status").mkdir()
    (cc / "history").mkdir()

    import runtime.audit.control_coverage as cc_mod

    monkeypatch.setattr(cc_mod, "_ROOT", cc)
    monkeypatch.setattr(cc_mod, "_SNAPSHOTS_DIR", cc / "snapshots")
    monkeypatch.setattr(cc_mod, "_STATUS_DIR", cc / "status")
    monkeypatch.setattr(cc_mod, "_HISTORY_DIR", cc / "history")
