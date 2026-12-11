"""Tests for delete_object."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.primitives import (
    IsolationViolation,
    delete_object,
    put_object,
)


def test_delete_object_happy_path(fake_client, clean_pdf, event_log):
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    delete_object(res.object_key, expected_org_id="org-A", client=fake_client)
    assert res.object_key not in fake_client.s3._store["bucket"]


def test_delete_object_idempotent_on_missing(fake_client, event_log):
    # Should not raise.
    delete_object(
        "evf-uploads/org-A/s/missing.pdf",
        expected_org_id="org-A",
        client=fake_client,
    )


def test_delete_object_isolation_guard(fake_client, clean_pdf, event_log):
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    with pytest.raises(IsolationViolation):
        delete_object(res.object_key, expected_org_id="org-B", client=fake_client)
    # Object survives the rejected delete.
    assert res.object_key in fake_client.s3._store["bucket"]


def test_delete_object_default_client(monkeypatch, fake_client, event_log):
    monkeypatch.setattr(
        "runtime.storage.uploads.primitives.r2_client", lambda: fake_client
    )
    delete_object(
        "evf-uploads/org-A/s/x.pdf", expected_org_id="org-A"
    )
