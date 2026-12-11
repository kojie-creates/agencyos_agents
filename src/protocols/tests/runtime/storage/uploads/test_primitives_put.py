"""Tests for put_object."""

from __future__ import annotations

import hashlib

import pytest

from src.protocols.runtime.storage.uploads.primitives import put_object


def test_put_object_builds_key_and_returns_result(fake_client, clean_pdf):
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="sess-1",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    expected_sha = hashlib.sha256(clean_pdf).hexdigest()
    assert res.sha256 == expected_sha
    assert res.size == len(clean_pdf)
    assert res.object_key == f"evf-uploads/org-A/sess-1/{expected_sha}.pdf"


def test_put_object_sets_aes256_sse(fake_s3, fake_client, clean_pdf):
    put_object(
        subsystem="workflow",
        org_id="org-A",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
        client=fake_client,
    )
    bucket = fake_s3._store["bucket"]
    rec = next(iter(bucket.values()))
    assert rec.sse == "AES256"
    assert rec.content_type == "application/pdf"


def test_put_object_rejects_non_pdf_content_type(fake_client, clean_pdf):
    with pytest.raises(ValueError, match="content_type"):
        put_object(
            subsystem="evf",
            org_id="o",
            session_id="s",
            file_bytes=clean_pdf,
            content_type="text/plain",
            client=fake_client,
        )


def test_put_object_rejects_missing_magic(fake_client):
    with pytest.raises(ValueError, match="magic"):
        put_object(
            subsystem="evf",
            org_id="o",
            session_id="s",
            file_bytes=b"not a pdf",
            content_type="application/pdf",
            client=fake_client,
        )


def test_put_object_uses_default_client_when_none_provided(monkeypatch, fake_client, clean_pdf):
    monkeypatch.setattr(
        "runtime.storage.uploads.primitives.r2_client", lambda: fake_client
    )
    res = put_object(
        subsystem="evf",
        org_id="org-Z",
        session_id="s",
        file_bytes=clean_pdf,
        content_type="application/pdf",
    )
    assert res.object_key.startswith("evf-uploads/org-Z/")
