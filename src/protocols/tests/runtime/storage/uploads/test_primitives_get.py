"""Tests for get_object."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.primitives import (
    IsolationViolation,
    get_object,
    put_object,
)


def test_get_object_round_trip(fake_client, clean_pdf, event_log):
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    out = get_object(res.object_key, expected_org_id="org-A", client=fake_client)
    assert out == clean_pdf


def test_get_object_isolation_guard_emits_and_raises(fake_client, clean_pdf, event_log):
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    with pytest.raises(IsolationViolation):
        get_object(res.object_key, expected_org_id="org-B", client=fake_client)
    events = event_log.get_events()
    iso = [e for e in events if e.event_type == "evf_upload.isolation_violation"]
    assert len(iso) == 1
    assert iso[0].payload["attempted_org_id"] == "org-B"
    assert iso[0].payload["org_id"] == "org-A"


def test_get_object_uses_default_client(monkeypatch, fake_client, clean_pdf, event_log):
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    monkeypatch.setattr(
        "runtime.storage.uploads.primitives.r2_client", lambda: fake_client
    )
    out = get_object(res.object_key, expected_org_id="org-A")
    assert out == clean_pdf


def test_get_object_malformed_key_raises(fake_client):
    with pytest.raises(IsolationViolation, match="Malformed"):
        get_object("too/short", expected_org_id="x", client=fake_client)


def test_get_object_handles_bytes_body(fake_client):
    # Coverage for the `bytes(body)` fallback when Body has no .read attr.
    fake_client.s3._store["bucket"] = {
        "evf-uploads/org-A/s/abc.pdf": _DirectBytesRecord(b"raw")
    }

    class _NoReadStream:
        def __iter__(self):
            return iter([b"raw"])

    fake_client.s3.get_object = lambda *, Bucket, Key: {"Body": b"raw"}
    out = get_object("evf-uploads/org-A/s/abc.pdf", expected_org_id="org-A", client=fake_client)
    assert out == b"raw"


class _DirectBytesRecord:
    def __init__(self, body):
        self.body = body
        self.content_type = "application/pdf"
        self.sse = "AES256"
        from datetime import datetime, timezone
        self.last_modified = datetime.now(timezone.utc)
