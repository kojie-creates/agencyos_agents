"""End-to-end ledger tests — WQ-UNI-3028.

Drives the full chain (upload → confirm) against the production FastAPI app
with a real ImmutableEventLog and asserts every Witness event kind appears
with the matching org_id. Discard and purge paths covered separately.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.storage.uploads import (
    R2Client,
    RetentionPolicy,
    audit as audit_mod,
    register_retention_policy,
    sweep_expired,
)
from src.protocols.runtime.storage.uploads import retention as retention_mod
from tests.evf._synthetic_niti_fixture import (
    build_full_niti_field_values,
    build_synthetic_niti_pdf,
)
from tests.runtime.storage.uploads._fakes import FakeS3Client


def _intake_form() -> dict:
    return {
        "session": {
            "session_organisation": "Acme",
            "session_primary_contact": "Jane",
            "session_role_title": "PM",
            "session_date_of_intake": "2026-04-25",
            "session_completed_by": "Jane",
            "session_reference": "",
            "instrument_id": "evf",
            "instrument_version": "1.0.0",
            "assessment_type": "initial",
            "prequal_gate_passed": True,
            "prequal_id": "PQ-1",
        },
        "domains": [],
        "diagnostic": {
            "practitioner_notes": "",
            "recommended_next_steps": "",
            "domain_responses": [],
        },
    }


@pytest.fixture()
def e2e_client(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "1")
    monkeypatch.setenv("ORIN_CSRF_SECRET", "test-secret")
    monkeypatch.delenv("INNERLIGHT_API_TOKEN", raising=False)

    import monitor.org as monitor_org
    monkeypatch.setattr(monitor_org, "_ORGS_PATH", str(tmp_path / "orgs.json"))

    from fastapi.testclient import TestClient
    from tools.mcp.server import main as srv

    srv._INNERLIGHT_API_TOKEN = ""
    srv._LEGACY_ENV_TOKEN_DEPRECATION_WARNED = False

    from monitor.org import create_org, mint_api_key
    org, _ = create_org("e2e_org")
    _, raw_key = mint_api_key(org.org_id, label="e2e", scopes=["submit"])

    fake_s3 = FakeS3Client()
    srv.app.state.evf_r2_client = fake_s3
    srv.app.state.evf_r2_bucket = "bucket"

    from src.protocols.runtime.evf.persistence import EVFSubmissionStore
    srv.app.state.evf_intake_store = EVFSubmissionStore(tmp_path / "store")

    log = ImmutableEventLog(str(tmp_path / "ev.jsonl"), enable_crypto=False)
    audit_mod._reset_for_tests(log)
    retention_mod._clear_for_tests()

    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv._EVF_UPLOAD_EVENT_SINK.clear()

    client = TestClient(srv.app)
    yield client, raw_key, org, srv, fake_s3, log

    audit_mod._reset_for_tests(None)
    retention_mod._clear_for_tests()
    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv.app.state.evf_r2_client = None
    srv.app.state.evf_intake_store = None


def _read_events(log: ImmutableEventLog) -> list:
    raw = Path(log._log_path)
    if not raw.exists():
        return []
    return [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_e2e_upload_then_confirm_emits_received_parsed_confirmed(e2e_client):
    client, key, org, _srv, _s3, log = e2e_client

    pdf = build_synthetic_niti_pdf(field_values=build_full_niti_field_values())
    up = client.post(
        "/api/evf/upload",
        files={"file": ("evf.pdf", pdf, "application/pdf")},
        headers={"Authorization": f"Bearer {key}"},
    )
    assert up.status_code == 200, up.text
    upload_body = up.json()
    upload_id = upload_body["upload_id"]
    wq_session_id = upload_body["wq_session_id"]

    cf = client.post(
        "/api/evf/upload/confirm",
        json={
            "upload_id": upload_id,
            "wq_session_id": wq_session_id,
            "intake_form": _intake_form(),
            "fields_edited_count": 0,
            "fields_accepted_as_extracted_count": 1,
            "confirmed_by_practitioner": True,
        },
        headers={"Authorization": f"Bearer {key}"},
    )
    assert cf.status_code == 200, cf.text

    events = _read_events(log)
    types_seen = {e.get("event_type") for e in events}
    assert "evf_upload.received" in types_seen
    assert "evf_upload.parsed" in types_seen
    assert "evf_upload.confirmed" in types_seen
    # All carry our org_id.
    for e in events:
        if e.get("event_type", "").startswith("evf_upload."):
            assert e["payload"]["org_id"] == org.org_id


def test_e2e_upload_then_discard_emits_discarded(e2e_client):
    client, key, org, _srv, _s3, log = e2e_client
    pdf = build_synthetic_niti_pdf(field_values=build_full_niti_field_values())
    up = client.post(
        "/api/evf/upload",
        files={"file": ("evf.pdf", pdf, "application/pdf")},
        headers={"Authorization": f"Bearer {key}"},
    )
    assert up.status_code == 200
    body = up.json()
    resp = client.post(
        "/api/evf/upload/discard",
        json={
            "upload_id": body["upload_id"],
            "wq_session_id": body["wq_session_id"],
            "object_key": body["object_key"],
            "reason": "practitioner_discarded",
        },
        headers={"Authorization": f"Bearer {key}"},
    )
    assert resp.status_code == 200, resp.text
    events = _read_events(log)
    assert any(e.get("event_type") == "evf_upload.discarded" for e in events)


def test_e2e_purge_emits_purged_via_3030_sweep_expired(e2e_client):
    client, key, org, _srv, fake_s3, log = e2e_client
    pdf = build_synthetic_niti_pdf(field_values=build_full_niti_field_values())
    up = client.post(
        "/api/evf/upload",
        files={"file": ("evf.pdf", pdf, "application/pdf")},
        headers={"Authorization": f"Bearer {key}"},
    )
    assert up.status_code == 200

    # Register an EVF retention policy with a 0-second TTL so the next sweep
    # purges every uploaded object. Drive the sweep against the real fake_s3
    # by wrapping it in an R2Client. This validates that 3030's existing
    # internal evf_upload.purged emission is correctly triggered for EVF
    # uploads (coordinator disposition #2: verification-only, no code touch).
    register_retention_policy(RetentionPolicy(
        subsystem="evf", pre_confirm_seconds=0, post_confirm_seconds=0,
    ))
    from datetime import datetime, timezone, timedelta
    cli = R2Client(bucket="bucket", region="auto", s3=fake_s3)
    purged = sweep_expired(now=datetime.now(timezone.utc) + timedelta(hours=1), client=cli)
    assert len(purged) >= 1

    events = _read_events(log)
    purged_events = [e for e in events if e.get("event_type") == "evf_upload.purged"]
    assert len(purged_events) >= 1
    for e in purged_events:
        assert e["payload"]["org_id"] == org.org_id
