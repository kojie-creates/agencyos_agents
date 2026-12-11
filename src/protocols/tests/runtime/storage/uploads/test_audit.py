"""Tests for audit emit_upload_event and emit_confirmed_event."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.audit import (
    UploadEventKind,
    emit_confirmed_event,
    emit_upload_event,
)
from src.protocols.runtime.storage.uploads import audit as audit_mod


def test_emit_upload_event_writes_with_subsystem_prefix(event_log):
    emit_upload_event(
        subsystem="evf",
        kind=UploadEventKind.received,
        org_id="org-A",
        payload={"x": 1},
    )
    events = event_log.get_events()
    assert len(events) == 1
    assert events[0].event_type == "evf_upload.received"
    assert events[0].payload["org_id"] == "org-A"
    assert events[0].payload["x"] == 1


def test_emit_upload_event_workflow_uses_freeform_path(event_log):
    emit_upload_event(
        subsystem="workflow",
        kind=UploadEventKind.parsed,
        org_id="org-A",
        payload={},
    )
    events = event_log.get_events()
    assert events[0].event_type == "workflow_upload.parsed"


def test_emit_upload_event_refuses_confirmed(event_log):
    with pytest.raises(ValueError, match="confirmed"):
        emit_upload_event(
            subsystem="evf",
            kind=UploadEventKind.confirmed,
            org_id="org-A",
            payload={},
        )


def test_emit_upload_event_validates_subsystem(event_log):
    with pytest.raises(ValueError):
        emit_upload_event(
            subsystem="",
            kind=UploadEventKind.received,
            org_id="org-A",
            payload={},
        )


def test_emit_upload_event_validates_org(event_log):
    with pytest.raises(ValueError):
        emit_upload_event(
            subsystem="evf",
            kind=UploadEventKind.received,
            org_id="",
            payload={},
        )


def test_emit_confirmed_requires_from_commit_path(event_log):
    with pytest.raises(ValueError, match="from_commit_path"):
        emit_confirmed_event(
            subsystem="evf",
            org_id="org-A",
            payload={},
            from_commit_path=False,
        )


def test_emit_confirmed_writes_when_from_commit_path(event_log):
    emit_confirmed_event(
        subsystem="evf",
        org_id="org-A",
        payload={"upload_id": "u1"},
        from_commit_path=True,
    )
    events = event_log.get_events()
    assert events[0].event_type == "evf_upload.confirmed"
    assert events[0].payload["upload_id"] == "u1"


def test_emit_confirmed_validates_subsystem_and_org(event_log):
    with pytest.raises(ValueError):
        emit_confirmed_event(
            subsystem="",
            org_id="org-A",
            payload={},
            from_commit_path=True,
        )
    with pytest.raises(ValueError):
        emit_confirmed_event(
            subsystem="evf",
            org_id="",
            payload={},
            from_commit_path=True,
        )


def test_emit_uses_trace_id_from_payload(event_log):
    emit_upload_event(
        subsystem="evf",
        kind=UploadEventKind.received,
        org_id="org-A",
        payload={"trace_id": "trace-123"},
    )
    events = event_log.get_events()
    assert events[0].trace_id == "trace-123"


def test_audit_singleton_init(monkeypatch, tmp_path):
    audit_mod._reset_for_tests(None)
    monkeypatch.setenv("UPLOAD_EVENT_LOG_PATH", str(tmp_path / "ev.jsonl"))
    emit_upload_event(
        subsystem="evf",
        kind=UploadEventKind.received,
        org_id="org-A",
        payload={},
    )
    log = audit_mod._get_event_log()
    assert log is not None
    audit_mod._reset_for_tests(None)


def test_jurisdiction_falls_back_to_region(monkeypatch):
    monkeypatch.delenv("UPLOAD_JURISDICTION", raising=False)
    assert audit_mod._jurisdiction() == "auto"


def test_region_default_when_unset(monkeypatch):
    monkeypatch.delenv("R2_REGION", raising=False)
    monkeypatch.delenv("UPLOAD_JURISDICTION", raising=False)
    assert audit_mod._region() == "unset"
    assert audit_mod._jurisdiction() == "unset"
