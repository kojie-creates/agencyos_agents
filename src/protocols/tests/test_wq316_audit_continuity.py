"""
WQ-316: Failure-Mode Audit Continuity Guarantees — test suite.

Covers:
  1. Write-ahead logging (WAL): WAL file created before primary write; removed on success.
  2. Fallback log path: events routed to fallback when primary write fails.
  3. Dropped-event detection: sequence gaps are identified per trace.
  4. Audit completeness check: pass when clean; fail with evidence when not.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from src.protocols.runtime.state.immutable_event_log import (
    AuditCompletenessReport,
    ImmutableEventLog,
    ImmutableLogError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_log(tmp_path: Path, *, fallback: bool = False, wal_path: Path | None = None):
    primary = tmp_path / "primary.jsonl"
    fb = tmp_path / "fallback.jsonl" if fallback else None
    wal = wal_path or (tmp_path / "wal")
    return ImmutableEventLog(primary, fallback_path=fb, wal_path=wal), primary, fb, wal


def _append(log: ImmutableEventLog, trace_id: str = "t1", seq: int = 1, turn: int = 1) -> str:
    return log.append_event(
        trace_id=trace_id,
        turn_number=turn,
        sequence=seq,
        event_type="test_event",
        payload={"x": seq},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )


# ---------------------------------------------------------------------------
# 1. Write-ahead logging
# ---------------------------------------------------------------------------

class TestWAL:
    def test_wal_file_removed_after_successful_write(self, tmp_path):
        log, primary, _, wal_dir = _make_log(tmp_path)
        _append(log)
        # After a successful write, no .wal files should remain.
        residue = list(wal_dir.glob("*.wal"))
        assert residue == [], f"Stale WAL files: {residue}"

    def test_wal_file_created_before_primary_commit(self, tmp_path):
        """
        Intercept the primary open() call and assert the WAL file already exists
        at that moment (i.e., WAL is written before the primary log is touched).
        """
        log, primary, _, wal_dir = _make_log(tmp_path)
        wal_existed_before_primary = []

        original_open = open

        def spy_open(path, mode="r", **kwargs):
            path_obj = Path(path)
            if path_obj == primary and "a" in mode:
                # At this point the WAL write has already happened
                existing = list(wal_dir.glob("*.wal"))
                wal_existed_before_primary.append(len(existing) > 0)
            return original_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=spy_open):
            _append(log)

        assert any(wal_existed_before_primary), "WAL file was not present before primary write"

    def test_wal_file_left_on_primary_failure(self, tmp_path):
        """When primary write fails, the WAL file must remain as evidence."""
        log, primary, fb, wal_dir = _make_log(tmp_path, fallback=True)

        original_open = open

        def fail_primary(path, mode="r", **kwargs):
            if Path(path) == primary and "a" in mode:
                raise OSError("simulated primary failure")
            return original_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=fail_primary):
            _append(log)

        # WAL should remain because primary failed (fallback succeeded)
        residue = list(wal_dir.glob("*.wal"))
        assert len(residue) >= 1, "WAL file was removed despite primary failure"


# ---------------------------------------------------------------------------
# 2. Fallback log path
# ---------------------------------------------------------------------------

class TestFallbackLog:
    def test_event_written_to_fallback_on_primary_failure(self, tmp_path):
        log, primary, fb, wal_dir = _make_log(tmp_path, fallback=True)

        original_open = open

        def fail_primary(path, mode="r", **kwargs):
            if Path(path) == primary and "a" in mode:
                raise OSError("simulated primary failure")
            return original_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=fail_primary):
            _append(log, trace_id="t_fallback", seq=1)

        assert fb.exists(), "Fallback log file was not created"
        lines = [l for l in fb.read_text().splitlines() if l.strip()]
        assert len(lines) == 1
        rec = json.loads(lines[0])
        assert rec["trace_id"] == "t_fallback"

    def test_no_fallback_raises_on_primary_failure(self, tmp_path):
        """Without a fallback configured, primary failure must raise ImmutableLogError."""
        log, primary, _, wal_dir = _make_log(tmp_path, fallback=False)

        original_open = open

        def fail_primary(path, mode="r", **kwargs):
            if Path(path) == primary and "a" in mode:
                raise OSError("simulated primary failure")
            return original_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=fail_primary):
            with pytest.raises(ImmutableLogError):
                _append(log)

    def test_both_paths_fail_raises(self, tmp_path):
        log, primary, fb, wal_dir = _make_log(tmp_path, fallback=True)

        original_open = open

        def fail_both(path, mode="r", **kwargs):
            p = Path(path)
            if p in (primary, fb) and "a" in mode:
                raise OSError("simulated failure")
            return original_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=fail_both):
            with pytest.raises(ImmutableLogError):
                _append(log)


# ---------------------------------------------------------------------------
# 3. Dropped-event detection
# ---------------------------------------------------------------------------

class TestDroppedEventDetection:
    def test_no_gaps_returns_empty(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        for seq in range(1, 6):
            _append(log, seq=seq)
        gaps = log.detect_dropped_events()
        assert gaps == {}

    def test_detects_single_gap(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        # Write sequences 1, 2, 4 — gap at 3
        for seq in [1, 2, 4]:
            _append(log, seq=seq)
        gaps = log.detect_dropped_events()
        assert "t1" in gaps
        assert (3, 4) in gaps["t1"]

    def test_detects_multiple_gaps(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        # 1, 3, 6 → gaps at (2,3) and (4,6)
        for seq in [1, 3, 6]:
            _append(log, seq=seq)
        gaps = log.detect_dropped_events()
        assert "t1" in gaps
        assert (2, 3) in gaps["t1"]
        assert (4, 6) in gaps["t1"]

    def test_multiple_traces_independent(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        # trace t1: contiguous
        for seq in [1, 2, 3]:
            _append(log, trace_id="t1", seq=seq)
        # trace t2: gap
        for seq in [1, 3]:
            _append(log, trace_id="t2", seq=seq)
        gaps = log.detect_dropped_events()
        assert "t1" not in gaps
        assert "t2" in gaps
        assert (2, 3) in gaps["t2"]

    def test_governance_decision_events_excluded(self, tmp_path):
        """governance_decision (sequence=0) placeholders must not pollute gap detection."""
        log, *_ = _make_log(tmp_path)
        for seq in [1, 2, 3]:
            _append(log, seq=seq)
        # Manually inject a governance_decision record to the known_ids via append_event
        # (we use sequence=0 and type governance_decision as the engine does internally)
        log.append_event(
            trace_id="t1",
            turn_number=1,
            sequence=0,
            event_type="governance_decision",
            payload={"decision_id": "gdec_1_1"},
            region="test-region",
            jurisdiction="test",
            ai_system_id="test-system",
        )
        gaps = log.detect_dropped_events()
        # Only sequences 1,2,3 considered; no gaps
        assert "t1" not in gaps


# ---------------------------------------------------------------------------
# 4. Audit completeness
# ---------------------------------------------------------------------------

class TestAuditCompleteness:
    def test_clean_log_passes(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        for seq in range(1, 4):
            _append(log, seq=seq)
        report = log.audit_completeness()
        assert isinstance(report, AuditCompletenessReport)
        assert report.passed is True
        assert report.wal_residue == []
        assert report.fallback_spill == []
        assert report.sequence_gaps == {}

    def test_wal_residue_fails(self, tmp_path):
        log, primary, _, wal_dir = _make_log(tmp_path)
        _append(log)
        # Manually plant a stale WAL file
        (wal_dir / "fake-event-id.wal").write_text("{}\n", encoding="utf-8")
        report = log.audit_completeness()
        assert report.passed is False
        assert "fake-event-id" in report.wal_residue

    def test_fallback_spill_fails(self, tmp_path):
        log, primary, fb, wal_dir = _make_log(tmp_path, fallback=True)

        original_open = open

        def fail_primary(path, mode="r", **kwargs):
            if Path(path) == primary and "a" in mode:
                raise OSError("simulated primary failure")
            return original_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=fail_primary):
            _append(log, trace_id="t_spill", seq=1)

        report = log.audit_completeness()
        assert report.passed is False
        assert len(report.fallback_spill) >= 1

    def test_sequence_gap_fails(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        for seq in [1, 3]:  # gap at 2
            _append(log, seq=seq)
        report = log.audit_completeness()
        assert report.passed is False
        assert "t1" in report.sequence_gaps

    def test_report_fields_present(self, tmp_path):
        log, *_ = _make_log(tmp_path)
        report = log.audit_completeness()
        assert hasattr(report, "passed")
        assert hasattr(report, "wal_residue")
        assert hasattr(report, "fallback_spill")
        assert hasattr(report, "sequence_gaps")
