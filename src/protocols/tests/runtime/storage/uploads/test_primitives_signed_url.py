"""Tests for signed_url."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.primitives import (
    IsolationViolation,
    signed_url,
)


def _key(org="org-A"):
    return f"evf-uploads/{org}/sess/abc.pdf"


def test_signed_url_happy_path(fake_client, event_log):
    url = signed_url(_key(), expected_org_id="org-A", client=fake_client)
    assert "ttl=300" in url
    assert "fake-r2" in url


def test_signed_url_clamps_ttl_above_300(fake_client, event_log):
    url = signed_url(_key(), expected_org_id="org-A", ttl_seconds=99999, client=fake_client)
    assert "ttl=300" in url


def test_signed_url_below_ceiling_kept(fake_client, event_log):
    url = signed_url(_key(), expected_org_id="org-A", ttl_seconds=60, client=fake_client)
    assert "ttl=60" in url


def test_signed_url_rejects_non_positive_ttl(fake_client):
    with pytest.raises(ValueError):
        signed_url(_key(), expected_org_id="org-A", ttl_seconds=0, client=fake_client)


def test_signed_url_isolation_guard(fake_client, event_log):
    with pytest.raises(IsolationViolation):
        signed_url(_key(), expected_org_id="org-B", client=fake_client)
    iso = [e for e in event_log.get_events() if e.event_type.endswith("isolation_violation")]
    assert len(iso) == 1


def test_signed_url_default_client(monkeypatch, fake_client, event_log):
    monkeypatch.setattr(
        "runtime.storage.uploads.primitives.r2_client", lambda: fake_client
    )
    url = signed_url(_key(), expected_org_id="org-A")
    assert "fake-r2" in url
