"""Tests for runtime.witness.emitter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.witness.emitter import (
    WITNESS_LOG_RELPATH,
    _compute_witness_status,
    emit_witness_event,
)


# ── _compute_witness_status ──────────────────────────────────────────────


class TestComputeWitnessStatus:
    def test_transport_timeout(self):
        assert _compute_witness_status(True, "timeout", None) == "timeout"

    def test_transport_refused(self):
        assert _compute_witness_status(True, "refused", None) == "refused"

    def test_transport_malformed(self):
        assert _compute_witness_status(True, "malformed", None) == "malformed"

    def test_transport_unknown_detail(self):
        assert _compute_witness_status(True, "dns_error", None) == "transport_error"

    def test_transport_no_detail(self):
        assert _compute_witness_status(True, None, None) == "transport_error"

    def test_ok(self):
        assert _compute_witness_status(False, None, 200) == "ok"

    def test_not_found(self):
        assert _compute_witness_status(False, None, 404) == "not_found"

    def test_conflict(self):
        assert _compute_witness_status(False, None, 409) == "conflict"

    def test_invalid(self):
        assert _compute_witness_status(False, None, 422) == "invalid"

    def test_runtime_5xx(self):
        assert _compute_witness_status(False, None, 502) == "runtime_5xx"

    def test_unexpected_status(self):
        assert _compute_witness_status(False, None, 418) == "unexpected_418"

    def test_none_status_no_transport(self):
        assert _compute_witness_status(False, None, None) == "unexpected_None"


# ── emit_witness_event ───────────────────────────────────────────────────


class TestEmitWitnessEvent:
    """Filesystem-level tests using tmp_path as project_root."""

    def test_writes_event_log(self, tmp_path: Path):
        """Verify event is appended to witness_events.jsonl."""
        event_id = emit_witness_event(
            session_id="ses-001",
            runtime_status=200,
            runtime_submission_id="sub-abc",
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=202,
            dashboard_error_code=None,
            field_values_present=True,
            project_root=tmp_path,
        )
        log_path = tmp_path / WITNESS_LOG_RELPATH
        assert log_path.exists()
        lines = log_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["event_id"] == event_id
        assert entry["event_type"] == "evf_intake.submitted"
        assert entry["session_id"] == "ses-001"
        assert entry["runtime_status"] == "ok"
        assert entry["runtime_status_code"] == 200
        assert entry["runtime_submission_id"] == "sub-abc"
        assert entry["transport_error"] is False
        assert entry["dashboard_status"] == 202
        assert entry["field_values_present"] is True
        assert "error_code" not in entry

    def test_includes_error_code_when_provided(self, tmp_path: Path):
        event_id = emit_witness_event(
            session_id="ses-002",
            runtime_status=404,
            runtime_submission_id=None,
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=404,
            dashboard_error_code="ERR_EVF_SESSION_NOT_FOUND",
            field_values_present=False,
            project_root=tmp_path,
        )
        log_path = tmp_path / WITNESS_LOG_RELPATH
        entry = json.loads(log_path.read_text(encoding="utf-8"))
        assert entry["error_code"] == "ERR_EVF_SESSION_NOT_FOUND"

    def test_appends_multiple_events(self, tmp_path: Path):
        ids: list[str] = []
        for i in range(3):
            eid = emit_witness_event(
                session_id=f"ses-{i}",
                runtime_status=200,
                runtime_submission_id=None,
                transport_error=False,
                transport_error_detail=None,
                dashboard_status=202,
                dashboard_error_code=None,
                field_values_present=True,
                project_root=tmp_path,
            )
            ids.append(eid)
        log_path = tmp_path / WITNESS_LOG_RELPATH
        lines = log_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 3
        for i, line in enumerate(lines):
            entry = json.loads(line)
            assert entry["event_id"] == ids[i]
            assert entry["session_id"] == f"ses-{i}"

    def test_creates_parent_directory(self, tmp_path: Path):
        """Verify directory is created when it doesn't exist."""
        deep_path = tmp_path / "a" / "b" / "c"
        emit_witness_event(
            session_id="ses-deep",
            runtime_status=200,
            runtime_submission_id=None,
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=202,
            dashboard_error_code=None,
            field_values_present=False,
            project_root=deep_path,
        )
        log_path = deep_path / WITNESS_LOG_RELPATH
        assert log_path.exists()

    def test_default_project_root_is_cwd(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        """When project_root is None, use Path.cwd()."""
        monkeypatch.chdir(tmp_path)
        eid = emit_witness_event(
            session_id="ses-default",
            runtime_status=200,
            runtime_submission_id=None,
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=202,
            dashboard_error_code=None,
            field_values_present=False,
        )
        log_path = tmp_path / WITNESS_LOG_RELPATH
        assert log_path.exists()
        entry = json.loads(log_path.read_text(encoding="utf-8"))
        assert entry["event_id"] == eid

    def test_does_not_raise_on_write_failure(self, tmp_path: Path):
        """Must not raise when write fails — audit-log never blocks."""
        locked_dir = tmp_path / "locked"
        locked_dir.mkdir()
        # Make it read-only
        locked_dir.chmod(0o444)
        # Should log error but not raise
        emit_witness_event(
            session_id="ses-fail",
            runtime_status=200,
            runtime_submission_id=None,
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=202,
            dashboard_error_code=None,
            field_values_present=False,
            project_root=locked_dir,
        )
        # No crash = pass
