"""Tests for runtime/evf/intake_discard — WQ-UNI-3028."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.evf.intake_discard import discard_uploaded_evf
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.storage.uploads import IsolationViolation, R2Client
from src.protocols.runtime.storage.uploads import audit as audit_mod
from tests.runtime.storage.uploads._fakes import FakeS3Client


def _read_events(log: ImmutableEventLog) -> list:
    raw = Path(log._log_path)
    if not raw.exists():
        return []
    return [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture
def event_log(tmp_path: Path):
    log = ImmutableEventLog(str(tmp_path / "ev.jsonl"), enable_crypto=False)
    audit_mod._reset_for_tests(log)
    yield log
    audit_mod._reset_for_tests(None)


@pytest.fixture
def fake_r2() -> R2Client:
    return R2Client(bucket="bucket", region="auto", s3=FakeS3Client())


def _fixed_now():
    return datetime(2026, 4, 25, 12, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("reason", ["practitioner_discarded", "parse_failed", "retention_expired"])
def test_discard_emits_discarded_with_reason(event_log, fake_r2, reason):
    object_key = "evf-uploads/org_a/wqs-1/aaaa.pdf"
    # Pre-populate so delete is realistic.
    fake_r2.s3.put_object(
        Bucket=fake_r2.bucket, Key=object_key, Body=b"%PDF-1.4 ..", ContentType="application/pdf",
    )
    discard_uploaded_evf(
        org_id="org_a",
        actor_user_id="user_1",
        upload_id="upl-1",
        wq_session_id="wqs-1",
        object_key=object_key,
        reason=reason,
        r2_client=fake_r2,
        now=_fixed_now,
    )
    events = _read_events(event_log)
    discarded = [e for e in events if e.get("event_type") == "evf_upload.discarded"]
    assert len(discarded) == 1
    payload = discarded[0]["payload"]
    assert payload["reason"] == reason
    assert payload["org_id"] == "org_a"
    assert payload["upload_id"] == "upl-1"
    assert payload["object_key"] == object_key
    # Object is gone from R2.
    assert object_key not in fake_r2.s3._store.get(fake_r2.bucket, {})


def test_cross_org_object_key_raises_and_emits_isolation_violation(event_log, fake_r2):
    # Key claims org_a, but caller authenticated as org_b.
    object_key = "evf-uploads/org_a/wqs-1/aaaa.pdf"
    fake_r2.s3.put_object(
        Bucket=fake_r2.bucket, Key=object_key, Body=b"%PDF-1.4 ..", ContentType="application/pdf",
    )
    with pytest.raises(IsolationViolation):
        discard_uploaded_evf(
            org_id="org_b",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            object_key=object_key,
            reason="practitioner_discarded",
            r2_client=fake_r2,
        )
    events = _read_events(event_log)
    iv = [e for e in events if e.get("event_type") == "evf_upload.isolation_violation"]
    assert len(iv) == 1
    # No discarded event emitted.
    assert not any(e.get("event_type") == "evf_upload.discarded" for e in events)
    # Object NOT deleted because the isolation guard ran first.
    assert object_key in fake_r2.s3._store[fake_r2.bucket]


def test_invalid_reason_raises(event_log, fake_r2):
    with pytest.raises(ValueError):
        discard_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            object_key="evf-uploads/org_a/wqs-1/x.pdf",
            reason="bogus",  # type: ignore[arg-type]
            r2_client=fake_r2,
        )


@pytest.mark.parametrize(
    "blank_arg",
    ["org_id", "actor_user_id", "upload_id", "wq_session_id", "object_key"],
)
def test_blank_required_args_raise(event_log, fake_r2, blank_arg):
    kwargs = dict(
        org_id="org_a",
        actor_user_id="user_1",
        upload_id="upl-1",
        wq_session_id="wqs-1",
        object_key="evf-uploads/org_a/wqs-1/x.pdf",
        reason="practitioner_discarded",
        r2_client=fake_r2,
    )
    kwargs[blank_arg] = ""
    with pytest.raises(ValueError):
        discard_uploaded_evf(**kwargs)
