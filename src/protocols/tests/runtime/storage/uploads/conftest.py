"""Shared fixtures for runtime/storage/uploads tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.storage.uploads import audit as audit_mod
from src.protocols.runtime.storage.uploads import rate_limit as rl_mod
from src.protocols.runtime.storage.uploads import retention as retention_mod
from src.protocols.runtime.storage.uploads.client import R2Client
from tests.runtime.storage.uploads._fakes import FakeBoto3Module, FakeS3Client


_R2_ENV = {
    "R2_ACCOUNT_ID": "acct",
    "R2_ACCESS_KEY_ID": "akid",
    "R2_SECRET_ACCESS_KEY": "secret",
    "R2_BUCKET": "bucket",
    "R2_REGION": "auto",
    "UPLOAD_JURISDICTION": "EU",
}


@pytest.fixture(autouse=True)
def _r2_env(monkeypatch):
    for k, v in _R2_ENV.items():
        monkeypatch.setenv(k, v)
    yield


@pytest.fixture
def fake_s3() -> FakeS3Client:
    return FakeS3Client()


@pytest.fixture
def fake_boto(fake_s3):
    return FakeBoto3Module(fake_s3)


@pytest.fixture
def fake_client(fake_s3) -> R2Client:
    return R2Client(bucket="bucket", region="auto", s3=fake_s3)


@pytest.fixture
def event_log(tmp_path: Path):
    log_path = tmp_path / "events.jsonl"
    log = ImmutableEventLog(str(log_path), enable_crypto=False)
    audit_mod._reset_for_tests(log)
    yield log
    audit_mod._reset_for_tests(None)


@pytest.fixture(autouse=True)
def _clean_state():
    retention_mod._clear_for_tests()
    rl_mod._clear_for_tests()
    yield
    retention_mod._clear_for_tests()
    rl_mod._clear_for_tests()


@pytest.fixture
def clean_pdf() -> bytes:
    # Minimal-ish PDF with no dangerous entries.
    return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 1\ntrailer\n<<>>\n%%EOF"
