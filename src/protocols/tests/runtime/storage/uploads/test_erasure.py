"""Tests for erase_org."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.erasure import erase_org
from src.protocols.runtime.storage.uploads.primitives import put_object


PDF = b"%PDF-1.4\n%%EOF"


def _put(fake_client, subsystem, org, sid="s"):
    return put_object(
        subsystem=subsystem,
        org_id=org,
        session_id=sid,
        file_bytes=PDF + sid.encode(),
        content_type="application/pdf",
        client=fake_client,
    ).object_key


def test_erase_org_blank_id_raises(fake_client):
    with pytest.raises(ValueError):
        erase_org("", client=fake_client)


def test_erase_org_deletes_only_target_org(fake_client, event_log):
    a1 = _put(fake_client, "evf", "org-A", sid="s1")
    a2 = _put(fake_client, "workflow", "org-A", sid="s2")
    b1 = _put(fake_client, "evf", "org-B", sid="s3")

    n = erase_org("org-A", client=fake_client)
    assert n == 2
    assert a1 not in fake_client.s3._store["bucket"]
    assert a2 not in fake_client.s3._store["bucket"]
    assert b1 in fake_client.s3._store["bucket"]


def test_erase_org_emits_purged_with_art17_policy(fake_client, event_log):
    _put(fake_client, "evf", "org-A")
    erase_org("org-A", client=fake_client)
    purged = [e for e in event_log.get_events() if e.event_type == "evf_upload.purged"]
    assert len(purged) == 1
    assert purged[0].payload["retention_policy"] == "art17"
    assert purged[0].payload["org_id"] == "org-A"


def test_erase_org_idempotent(fake_client, event_log):
    n1 = erase_org("org-A", client=fake_client)
    n2 = erase_org("org-A", client=fake_client)
    assert n1 == 0
    assert n2 == 0


def test_erase_org_skips_unrelated_keys(fake_client, event_log):
    fake_client.s3._store["bucket"] = {}
    # Non-upload-shaped key
    from datetime import datetime, timezone
    from tests.runtime.storage.uploads._fakes import _ObjectRecord
    fake_client.s3._store["bucket"]["other/key.pdf"] = _ObjectRecord(
        body=b"x", content_type="application/pdf", sse="AES256",
        last_modified=datetime.now(timezone.utc),
    )
    # Short key.
    fake_client.s3._store["bucket"]["evf-uploads/"] = _ObjectRecord(
        body=b"x", content_type="application/pdf", sse="AES256",
        last_modified=datetime.now(timezone.utc),
    )
    n = erase_org("org-A", client=fake_client)
    assert n == 0


def test_erase_org_default_client(monkeypatch, fake_client, event_log):
    monkeypatch.setattr(
        "runtime.storage.uploads.erasure.r2_client", lambda: fake_client
    )
    assert erase_org("org-A") == 0


def test_erase_org_without_paginator(fake_client, event_log):
    _put(fake_client, "evf", "org-A")
    # Wrap the s3 client so hasattr(get_paginator) is False.
    real_s3 = fake_client.s3
    class _NoPaginator:
        def __init__(self, inner):
            self._inner = inner
        def __getattr__(self, name):
            if name == "get_paginator":
                raise AttributeError(name)
            return getattr(self._inner, name)
    from src.protocols.runtime.storage.uploads.client import R2Client
    stripped = R2Client(bucket=fake_client.bucket, region=fake_client.region, s3=_NoPaginator(real_s3))
    n = erase_org("org-A", client=stripped)
    assert n == 1
