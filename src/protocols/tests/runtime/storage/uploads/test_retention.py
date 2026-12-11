"""Tests for retention.register_retention_policy and sweep_expired."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.storage.uploads.primitives import put_object
from src.protocols.runtime.storage.uploads.retention import (
    RetentionPolicy,
    register_retention_policy,
    sweep_expired,
)


PDF = b"%PDF-1.4\n%%EOF"


def _put(fake_client, subsystem, org, age_seconds):
    res = put_object(
        subsystem=subsystem,
        org_id=org,
        session_id="s",
        file_bytes=PDF + bytes([age_seconds % 256]),
        content_type="application/pdf",
        client=fake_client,
    )
    fake_client.s3._set_last_modified(
        "bucket",
        res.object_key,
        datetime.now(timezone.utc) - timedelta(seconds=age_seconds),
    )
    return res.object_key


def test_register_rejects_blank_subsystem():
    with pytest.raises(ValueError):
        register_retention_policy(
            RetentionPolicy(subsystem="", pre_confirm_seconds=10, post_confirm_seconds=20)
        )


def test_sweep_purges_objects_past_ttl(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=3600, post_confirm_seconds=86400)
    )
    old = _put(fake_client, "evf", "org-A", age_seconds=7200)
    fresh = _put(fake_client, "evf", "org-A", age_seconds=10)

    purged = sweep_expired(client=fake_client)
    assert old in purged
    assert fresh not in purged
    # Audit emission.
    kinds = [e.event_type for e in event_log.get_events()]
    assert "evf_upload.purged" in kinds


def test_sweep_does_not_cross_subsystems(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=10, post_confirm_seconds=20)
    )
    # workflow has no policy => its objects must NOT be touched.
    wf_key = _put(fake_client, "workflow", "org-A", age_seconds=99999)
    purged = sweep_expired(client=fake_client)
    assert wf_key not in purged
    assert wf_key in fake_client.s3._store["bucket"]


def test_sweep_handles_missing_last_modified(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=1, post_confirm_seconds=2)
    )
    res = put_object(
        subsystem="evf",
        org_id="org-A",
        session_id="s",
        file_bytes=PDF,
        content_type="application/pdf",
        client=fake_client,
    )
    fake_client.s3._store["bucket"][res.object_key].last_modified = None
    purged = sweep_expired(client=fake_client)
    assert res.object_key not in purged


def test_sweep_uses_default_client(monkeypatch, fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=1, post_confirm_seconds=2)
    )
    monkeypatch.setattr(
        "runtime.storage.uploads.retention.r2_client", lambda: fake_client
    )
    out = sweep_expired()
    assert out == []


def test_sweep_without_paginator_attribute(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=1, post_confirm_seconds=2)
    )
    _put(fake_client, "evf", "org-A", age_seconds=9999)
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
    out = sweep_expired(client=stripped)
    assert len(out) == 1


def test_sweep_explicit_now(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=1, post_confirm_seconds=2)
    )
    _put(fake_client, "evf", "org-A", age_seconds=10)
    # Sweep with `now` far in the future — guarantees expiry.
    out = sweep_expired(
        now=datetime.now(timezone.utc) + timedelta(days=365),
        client=fake_client,
    )
    assert len(out) == 1


def test_sweep_short_key_safe(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=1, post_confirm_seconds=2)
    )
    # Inject a key that splits to fewer than 2 parts under the prefix.
    fake_client.s3._store.setdefault("bucket", {})
    from datetime import datetime, timezone, timedelta
    from tests.runtime.storage.uploads._fakes import _ObjectRecord
    fake_client.s3._store["bucket"]["evf-uploads/"] = _ObjectRecord(
        body=b"x",
        content_type="application/pdf",
        sse="AES256",
        last_modified=datetime.now(timezone.utc) - timedelta(days=1),
    )
    out = sweep_expired(client=fake_client)
    assert "evf-uploads/" in out
