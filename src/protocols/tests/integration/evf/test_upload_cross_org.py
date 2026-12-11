"""Cross-org isolation e2e — WQ-UNI-3028.

Org-A uploads, Org-B attempts confirm/discard with Org-A's upload_id /
object_key → 403 + evf_upload.isolation_violation in the ledger.

403 (not 500) per coordinator disposition: design §8 generic-500 oracle
suppression applies to parse-worker key mismatch at the storage boundary,
not to route-level confirm/discard where upload_id is not secret-leak
material.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.storage.uploads import audit as audit_mod
from tests.evf._synthetic_niti_fixture import (
    build_full_niti_field_values,
    build_synthetic_niti_pdf,
)
from tests.runtime.storage.uploads._fakes import FakeS3Client


def _read_events(log: ImmutableEventLog) -> list:
    raw = Path(log._log_path)
    if not raw.exists():
        return []
    return [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture()
def two_org_client(monkeypatch, tmp_path: Path):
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
    a, _ = create_org("a")
    _, key_a = mint_api_key(a.org_id, label="a", scopes=["submit"])
    b, _ = create_org("b")
    _, key_b = mint_api_key(b.org_id, label="b", scopes=["submit"])

    fake_s3 = FakeS3Client()
    srv.app.state.evf_r2_client = fake_s3
    srv.app.state.evf_r2_bucket = "bucket"

    from src.protocols.runtime.evf.persistence import EVFSubmissionStore
    srv.app.state.evf_intake_store = EVFSubmissionStore(tmp_path / "store")

    log = ImmutableEventLog(str(tmp_path / "ev.jsonl"), enable_crypto=False)
    audit_mod._reset_for_tests(log)

    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv._EVF_UPLOAD_EVENT_SINK.clear()

    client = TestClient(srv.app)
    yield client, key_a, key_b, a, b, log

    audit_mod._reset_for_tests(None)
    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv.app.state.evf_r2_client = None
    srv.app.state.evf_intake_store = None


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


def test_org_b_discard_of_org_a_object_returns_403_and_emits_isolation_violation(two_org_client):
    client, key_a, key_b, org_a, _org_b, log = two_org_client

    pdf = build_synthetic_niti_pdf(field_values=build_full_niti_field_values())
    up = client.post(
        "/api/evf/upload",
        files={"file": ("evf.pdf", pdf, "application/pdf")},
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert up.status_code == 200, up.text
    body_a = up.json()

    # org_b tries to discard org_a's upload using org_a's actual object_key.
    resp = client.post(
        "/api/evf/upload/discard",
        json={
            "upload_id": body_a["upload_id"],
            "wq_session_id": body_a["wq_session_id"],
            "object_key": body_a["object_key"],
            "reason": "practitioner_discarded",
        },
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert resp.status_code == 403
    events = _read_events(log)
    assert any(e.get("event_type") == "evf_upload.isolation_violation" for e in events)
    assert not any(e.get("event_type") == "evf_upload.discarded" for e in events)


def test_org_b_confirm_with_body_org_id_claim_returns_403(two_org_client):
    client, _key_a, key_b, org_a, _org_b, log = two_org_client
    resp = client.post(
        "/api/evf/upload/confirm",
        json={
            "org_id": org_a.org_id,  # cross-org claim in body
            "upload_id": "upl-x",
            "wq_session_id": "wqs-x",
            "intake_form": _intake_form(),
            "fields_edited_count": 0,
            "fields_accepted_as_extracted_count": 0,
            "confirmed_by_practitioner": True,
        },
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert resp.status_code == 403
    events = _read_events(log)
    assert any(e.get("event_type") == "evf_upload.isolation_violation" for e in events)
