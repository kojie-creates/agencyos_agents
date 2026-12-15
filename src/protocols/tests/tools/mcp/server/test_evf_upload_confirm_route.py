"""FastAPI route tests for /api/evf/upload/confirm and /discard — WQ-UNI-3028.

Cross-org confirm/discard returns 403 + isolation_violation per coordinator
disposition. Design §8 generic-500 applies to parse-worker key mismatch
(oracle suppression at the storage boundary), not to route-level
confirm/discard where the upload_id is not secret-leak material.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.storage.uploads import audit as audit_mod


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
def app_client(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "1")
    monkeypatch.setenv("ORIN_CSRF_SECRET", "test-secret")
    monkeypatch.delenv("INNERLIGHT_API_TOKEN", raising=False)

    import monitor.org as monitor_org
    monkeypatch.setattr(monitor_org, "_ORGS_PATH", str(tmp_path / "orgs.json"))

    from fastapi.testclient import TestClient
    from tools.mcp.server import main as srv

    srv._INNERLIGHT_API_TOKEN = ""
    srv._LEGACY_ENV_TOKEN_DEPRECATION_WARNED = False

    # Two orgs.
    from monitor.org import create_org, mint_api_key
    org_a, _ = create_org("org_a")
    _, key_a = mint_api_key(org_a.org_id, label="a", scopes=["submit"])
    org_b, _ = create_org("org_b")
    _, key_b = mint_api_key(org_b.org_id, label="b", scopes=["submit"])

    # Inject mocked R2 client.
    mock_r2 = MagicMock()
    srv.app.state.evf_r2_client = mock_r2
    srv.app.state.evf_r2_bucket = "test-bucket"

    # Inject scratch EVFSubmissionStore.
    from src.protocols.runtime.evf.persistence import EVFSubmissionStore
    srv.app.state.evf_intake_store = EVFSubmissionStore(tmp_path / "evf_store")

    # Wire the immutable event log to a tmp file so we can assert on it.
    log = ImmutableEventLog(str(tmp_path / "ev.jsonl"), enable_crypto=False)
    audit_mod._reset_for_tests(log)

    # Reset rate limiter + sink for cleanliness.
    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv._EVF_UPLOAD_EVENT_SINK.clear()

    client = TestClient(srv.app)
    yield client, mock_r2, srv, key_a, key_b, org_a, org_b, log

    audit_mod._reset_for_tests(None)
    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv.app.state.evf_r2_client = None
    srv.app.state.evf_intake_store = None


def _read_events(log: ImmutableEventLog) -> list:
    raw = Path(log._log_path)
    if not raw.exists():
        return []
    return [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()]


class TestConfirmRoute:
    def test_confirm_happy_path_returns_200(self, app_client):
        client, _r2, _srv, key_a, _key_b, org_a, _org_b, log = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json={
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "intake_form": _intake_form(),
                "fields_edited_count": 2,
                "fields_accepted_as_extracted_count": 5,
                "confirmed_by_practitioner": True,
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["submission_id"]
        assert body["intake_session_id"] == "wqs-1"
        events = _read_events(log)
        confirmed = [e for e in events if e.get("event_type") == "evf_upload.confirmed"]
        assert len(confirmed) == 1
        assert confirmed[0]["payload"]["org_id"] == org_a.org_id

    def test_confirm_rejects_unauthenticated(self, app_client):
        client, *_ = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json={"upload_id": "x", "wq_session_id": "y",
                  "intake_form": _intake_form(), "fields_edited_count": 0,
                  "fields_accepted_as_extracted_count": 0,
                  "confirmed_by_practitioner": True},
        )
        assert resp.status_code == 401

    def test_confirm_rejects_body_supplied_org_id_with_403(self, app_client):
        client, _r2, _srv, key_a, _key_b, org_a, org_b, log = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json={
                "org_id": org_b.org_id,  # cross-org claim
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "intake_form": _intake_form(),
                "fields_edited_count": 0,
                "fields_accepted_as_extracted_count": 0,
                "confirmed_by_practitioner": True,
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 403
        events = _read_events(log)
        iv = [e for e in events if e.get("event_type") == "evf_upload.isolation_violation"]
        assert len(iv) == 1

    def test_confirm_without_practitioner_flag_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json={
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "intake_form": _intake_form(),
                "fields_edited_count": 0,
                "fields_accepted_as_extracted_count": 0,
                "confirmed_by_practitioner": False,
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400

    def test_confirm_invalid_json_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            content=b"not json",
            headers={
                "Authorization": f"Bearer {key_a}",
                "Content-Type": "application/json",
            },
        )
        assert resp.status_code == 400

    def test_confirm_non_object_body_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json=["a", "b"],
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400

    def test_confirm_missing_ids_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json={"upload_id": "", "wq_session_id": "",
                  "intake_form": _intake_form(),
                  "fields_edited_count": 0,
                  "fields_accepted_as_extracted_count": 0,
                  "confirmed_by_practitioner": True},
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400

    def test_confirm_bad_intake_form_shape_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/confirm",
            json={
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "intake_form": {"session": {}},  # missing required fields
                "fields_edited_count": 0,
                "fields_accepted_as_extracted_count": 0,
                "confirmed_by_practitioner": True,
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400


class TestDiscardRoute:
    def test_discard_happy_path_returns_200(self, app_client):
        client, _r2, _srv, key_a, _key_b, org_a, _org_b, log = app_client
        object_key = f"evf-uploads/{org_a.org_id}/wqs-1/abc.pdf"
        resp = client.post(
            "/api/evf/upload/discard",
            json={
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "object_key": object_key,
                "reason": "practitioner_discarded",
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 200, resp.text
        events = _read_events(log)
        d = [e for e in events if e.get("event_type") == "evf_upload.discarded"]
        assert len(d) == 1
        assert d[0]["payload"]["reason"] == "practitioner_discarded"

    def test_discard_cross_org_object_key_returns_403(self, app_client):
        client, _r2, _srv, key_a, _key_b, _org_a, org_b, log = app_client
        # Caller is org_a; object_key segments to org_b.
        cross_key = f"evf-uploads/{org_b.org_id}/wqs-1/abc.pdf"
        resp = client.post(
            "/api/evf/upload/discard",
            json={
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "object_key": cross_key,
                "reason": "practitioner_discarded",
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 403
        events = _read_events(log)
        iv = [e for e in events if e.get("event_type") == "evf_upload.isolation_violation"]
        assert len(iv) >= 1
        assert not any(e.get("event_type") == "evf_upload.discarded" for e in events)

    def test_discard_rejects_body_org_id_mismatch_with_403(self, app_client):
        client, _r2, _srv, key_a, _key_b, _org_a, org_b, log = app_client
        resp = client.post(
            "/api/evf/upload/discard",
            json={
                "org_id": org_b.org_id,  # mismatch
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "object_key": "evf-uploads/x/y/z.pdf",
                "reason": "practitioner_discarded",
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 403

    def test_discard_invalid_reason_returns_400(self, app_client):
        client, _r2, _srv, key_a, _key_b, org_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/discard",
            json={
                "upload_id": "upl-1",
                "wq_session_id": "wqs-1",
                "object_key": f"evf-uploads/{org_a.org_id}/wqs-1/x.pdf",
                "reason": "bogus",
            },
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400

    def test_discard_missing_fields_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/discard",
            json={"upload_id": "", "wq_session_id": "", "object_key": "",
                  "reason": "practitioner_discarded"},
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400

    def test_discard_invalid_json_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/discard",
            content=b"not json",
            headers={"Authorization": f"Bearer {key_a}", "Content-Type": "application/json"},
        )
        assert resp.status_code == 400

    def test_discard_non_object_body_returns_400(self, app_client):
        client, _r2, _srv, key_a, *_ = app_client
        resp = client.post(
            "/api/evf/upload/discard",
            json=["a"],
            headers={"Authorization": f"Bearer {key_a}"},
        )
        assert resp.status_code == 400

    def test_discard_unauthenticated_returns_401(self, app_client):
        client, *_ = app_client
        resp = client.post(
            "/api/evf/upload/discard",
            json={"upload_id": "x", "wq_session_id": "y",
                  "object_key": "evf-uploads/x/y/z.pdf",
                  "reason": "practitioner_discarded"},
        )
        assert resp.status_code == 401

    def test_discard_no_r2_client_returns_500(self, app_client):
        client, _r2, srv, key_a, _key_b, org_a, *_ = app_client
        srv.app.state.evf_r2_client = None
        try:
            resp = client.post(
                "/api/evf/upload/discard",
                json={
                    "upload_id": "upl-1",
                    "wq_session_id": "wqs-1",
                    "object_key": f"evf-uploads/{org_a.org_id}/wqs-1/x.pdf",
                    "reason": "practitioner_discarded",
                },
                headers={"Authorization": f"Bearer {key_a}"},
            )
            assert resp.status_code == 500
        finally:
            srv.app.state.evf_r2_client = MagicMock()
