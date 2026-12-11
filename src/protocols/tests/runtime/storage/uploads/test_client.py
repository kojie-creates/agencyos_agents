"""Tests for runtime.storage.uploads.client."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.client import R2ConfigError, r2_client


def test_r2_client_reads_env_and_returns_bundle(fake_boto):
    cli = r2_client(_boto_module=fake_boto)
    assert cli.bucket == "bucket"
    assert cli.region == "auto"
    assert cli.s3 is fake_boto._s3


def test_r2_client_jurisdiction_uses_env(fake_boto, monkeypatch):
    monkeypatch.setenv("UPLOAD_JURISDICTION", "UK")
    cli = r2_client(_boto_module=fake_boto)
    assert cli.jurisdiction() == "UK"


def test_r2_client_jurisdiction_falls_back_to_region(fake_boto, monkeypatch):
    monkeypatch.delenv("UPLOAD_JURISDICTION", raising=False)
    cli = r2_client(_boto_module=fake_boto)
    assert cli.jurisdiction() == "auto"


@pytest.mark.parametrize(
    "missing",
    [
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET",
        "R2_REGION",
    ],
)
def test_r2_client_raises_on_missing_env(missing, fake_boto, monkeypatch):
    monkeypatch.delenv(missing, raising=False)
    with pytest.raises(R2ConfigError) as exc:
        r2_client(_boto_module=fake_boto)
    assert missing in str(exc.value)


def test_r2_client_uses_real_boto3_when_no_module_passed(monkeypatch):
    # Verify the default branch: when _boto_module is None, the real boto3 is used.
    captured = {}

    class _RealStandIn:
        @staticmethod
        def client(service, **kwargs):
            captured["service"] = service
            captured["endpoint"] = kwargs.get("endpoint_url")
            return "real-client-stub"

    monkeypatch.setattr("runtime.storage.uploads.client.boto3", _RealStandIn)
    cli = r2_client()
    assert cli.s3 == "real-client-stub"
    assert captured["service"] == "s3"
    assert "acct.r2.cloudflarestorage.com" in captured["endpoint"]
