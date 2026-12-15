"""Cross-org isolation test — get/signed_url/delete + retention sweep + erase_org."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.erasure import erase_org
from src.protocols.runtime.storage.uploads.primitives import (
    IsolationViolation,
    delete_object,
    get_object,
    put_object,
    signed_url,
)
from src.protocols.runtime.storage.uploads.retention import (
    RetentionPolicy,
    register_retention_policy,
    sweep_expired,
)


PDF = b"%PDF-1.4\n%%EOF"


def _put(fake_client, org, sid="s"):
    return put_object(
        subsystem="evf",
        org_id=org,
        session_id=sid,
        file_bytes=PDF + org.encode() + sid.encode(),
        content_type="application/pdf",
        client=fake_client,
    ).object_key


def test_org_b_cannot_get_org_a(fake_client, event_log):
    a_key = _put(fake_client, "org-A")
    with pytest.raises(IsolationViolation):
        get_object(a_key, expected_org_id="org-B", client=fake_client)


def test_org_b_cannot_sign_org_a(fake_client, event_log):
    a_key = _put(fake_client, "org-A")
    with pytest.raises(IsolationViolation):
        signed_url(a_key, expected_org_id="org-B", client=fake_client)


def test_org_b_cannot_delete_org_a(fake_client, event_log):
    a_key = _put(fake_client, "org-A")
    with pytest.raises(IsolationViolation):
        delete_object(a_key, expected_org_id="org-B", client=fake_client)


def test_one_violation_per_attempt(fake_client, event_log):
    a_key = _put(fake_client, "org-A")
    with pytest.raises(IsolationViolation):
        get_object(a_key, expected_org_id="org-B", client=fake_client)
    iso = [e for e in event_log.get_events() if e.event_type.endswith("isolation_violation")]
    assert len(iso) == 1
    p = iso[0].payload
    assert p["org_id"] == "org-A"
    assert p["attempted_org_id"] == "org-B"


def test_erase_org_a_leaves_org_b_intact(fake_client, event_log):
    a_key = _put(fake_client, "org-A")
    b_key = _put(fake_client, "org-B")
    erase_org("org-A", client=fake_client)
    assert a_key not in fake_client.s3._store["bucket"]
    assert b_key in fake_client.s3._store["bucket"]


def test_isolation_violation_with_non_uploads_prefix_emits_unknown(fake_client, event_log):
    # Key has 4+ segments (so passes _key_org_id) but does not match {sub}-uploads pattern.
    bogus = "weird/org-A/sess/file.pdf"
    with pytest.raises(IsolationViolation):
        get_object(bogus, expected_org_id="org-B", client=fake_client)
    iso = [e for e in event_log.get_events() if e.event_type == "unknown_upload.isolation_violation"]
    assert len(iso) == 1


def test_retention_sweep_does_not_visit_other_subsystems(fake_client, event_log):
    register_retention_policy(
        RetentionPolicy(subsystem="evf", pre_confirm_seconds=1, post_confirm_seconds=2)
    )
    # workflow upload — different subsystem, no policy registered.
    wf_key = put_object(
        subsystem="workflow",
        org_id="org-A",
        session_id="s",
        file_bytes=PDF,
        content_type="application/pdf",
        client=fake_client,
    ).object_key
    purged = sweep_expired(client=fake_client)
    assert wf_key not in purged
