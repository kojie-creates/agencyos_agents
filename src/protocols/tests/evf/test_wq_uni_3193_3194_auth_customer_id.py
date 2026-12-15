"""
WQ-UNI-3193 + WQ-UNI-3194 dedicated tests.

Covers:
- 3193: X-API-Key enforcement on submit, validate-partial, form-context
        (LIST handler retains its prior auth path; not retested here).
- 3194: ERR_EVF_MISSING_CUSTOMER_ID 422 on submit + draft when
        customer_id is absent or empty in the NESTED ``session`` block
        OR in a FLAT payload that otherwise carries flat-namespace keys.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.evf.intake_instrument import EVFIntakeInstrument
from src.protocols.runtime.evf.rest_api import (
    ERR_EVF_INVALID_API_KEY,
    ERR_EVF_MISSING_API_KEY,
    ERR_EVF_MISSING_CUSTOMER_ID,
    create_app,
    _require_api_key,
    _require_customer_id,
)


@pytest.fixture()
def instrument() -> EVFIntakeInstrument:
    return EVFIntakeInstrument()


@pytest.fixture()
def client(instrument: EVFIntakeInstrument) -> TestClient:
    return TestClient(create_app(instrument))


def _minimal_session_block(*, customer_id: str | None = None) -> dict:
    block = {
        "session_organisation": "Auth Smoke",
        "session_primary_contact": "Alice",
        "session_role_title": "Practitioner",
        "session_date_of_intake": "2026-05-07",
        "session_completed_by": "Alice",
        "practitioner_name": "Alice",
        "practitioner_email": "a@example.com",
        "session_reference": "TAM-EVF-3193-A",
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": "initial",
        "prequal_gate_passed": True,
        "prequal_id": "PREQUAL-3193",
    }
    if customer_id is not None:
        block["customer_id"] = customer_id
    return block


def _open_session(client: TestClient) -> str:
    resp = client.post("/api/evf/sessions", json={})
    return resp.json()["session"]["session_id"]


# ---------------------------------------------------------------------------
# WQ-UNI-3193: missing X-API-Key on each protected endpoint
# ---------------------------------------------------------------------------


class TestMissingApiKey:
    def test_submit_without_api_key_returns_401(self, client: TestClient) -> None:
        resp = client.post(
            "/api/evf/sessions/TAM-EVF-3193-NO-KEY/submit",
            json={"field_values": {"session": _minimal_session_block(customer_id="cid-1")}},
        )
        assert resp.status_code == 401
        body = resp.json()
        assert body["detail"]["code"] == ERR_EVF_MISSING_API_KEY

    def test_validate_partial_without_api_key_returns_401(
        self, client: TestClient,
    ) -> None:
        sid = _open_session(client)
        resp = client.post(
            f"/api/evf/sessions/{sid}/validate-partial",
            json={"field_values": {}},
        )
        assert resp.status_code == 401
        assert resp.json()["detail"]["code"] == ERR_EVF_MISSING_API_KEY

    def test_form_context_without_api_key_returns_401(
        self, client: TestClient,
    ) -> None:
        sid = _open_session(client)
        resp = client.get(f"/api/evf/sessions/{sid}/form-context")
        assert resp.status_code == 401
        assert resp.json()["detail"]["code"] == ERR_EVF_MISSING_API_KEY


# ---------------------------------------------------------------------------
# WQ-UNI-3193: invalid (unrecognised) X-API-Key
# ---------------------------------------------------------------------------


class TestInvalidApiKey:
    def test_submit_with_unknown_api_key_returns_401(
        self, client: TestClient,
    ) -> None:
        resp = client.post(
            "/api/evf/sessions/TAM-EVF-3193-BAD-KEY/submit",
            json={"field_values": {"session": _minimal_session_block(customer_id="cid-1")}},
            headers={"X-API-Key": "ilk_does_not_exist"},
        )
        assert resp.status_code == 401
        assert resp.json()["detail"]["code"] == ERR_EVF_INVALID_API_KEY

    def test_validate_partial_with_unknown_api_key_returns_401(
        self, client: TestClient,
    ) -> None:
        sid = _open_session(client)
        resp = client.post(
            f"/api/evf/sessions/{sid}/validate-partial",
            json={"field_values": {}},
            headers={"X-API-Key": "ilk_does_not_exist"},
        )
        assert resp.status_code == 401
        assert resp.json()["detail"]["code"] == ERR_EVF_INVALID_API_KEY

    def test_form_context_with_unknown_api_key_returns_401(
        self, client: TestClient,
    ) -> None:
        sid = _open_session(client)
        resp = client.get(
            f"/api/evf/sessions/{sid}/form-context",
            headers={"X-API-Key": "ilk_does_not_exist"},
        )
        assert resp.status_code == 401
        assert resp.json()["detail"]["code"] == ERR_EVF_INVALID_API_KEY


# ---------------------------------------------------------------------------
# WQ-UNI-3194: missing customer_id surface
# ---------------------------------------------------------------------------


class TestMissingCustomerId:
    def test_submit_nested_without_customer_id_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        resp = client.post(
            "/api/evf/sessions/TAM-EVF-3194-NO-CID/submit",
            json={"field_values": {"session": _minimal_session_block()}},
            headers=auth_headers,
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == ERR_EVF_MISSING_CUSTOMER_ID

    def test_submit_nested_with_empty_customer_id_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        resp = client.post(
            "/api/evf/sessions/TAM-EVF-3194-EMPTY-CID/submit",
            json={
                "field_values": {
                    "session": _minimal_session_block(customer_id="   "),
                },
            },
            headers=auth_headers,
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == ERR_EVF_MISSING_CUSTOMER_ID

    def test_submit_flat_with_customer_id_namespace_but_empty_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        # FLAT payload that includes the customer_id namespace key but
        # the value is empty -> 422 (the NESTED-block-detection branch
        # is bypassed; FLAT detection branch fires).
        resp = client.post(
            "/api/evf/sessions/TAM-EVF-3194-FLAT-CID/submit",
            json={
                "field_values": {
                    "session_organisation": "Auth Smoke",
                    "session_reference": "TAM-EVF-3194-FLAT-CID",
                    "assessment_type": "initial",
                    "session_date_of_intake": "2026-05-07",
                    "customer_id": "",
                },
            },
            headers=auth_headers,
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == ERR_EVF_MISSING_CUSTOMER_ID

    def test_draft_without_customer_id_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        sid = _open_session(client)
        resp = client.post(
            f"/api/evf/sessions/{sid}/submit",
            json={
                "field_values": {"session": _minimal_session_block()},
                "draft": True,
            },
            headers=auth_headers,
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == ERR_EVF_MISSING_CUSTOMER_ID


# ---------------------------------------------------------------------------
# WQ-UNI-3194: helper unit tests (FLAT-shape direct keys, scope rules)
# ---------------------------------------------------------------------------


class TestRequireCustomerIdHelper:
    def test_returns_value_when_session_block_carries_customer_id(self) -> None:
        cid = _require_customer_id(
            {"session": {"customer_id": "cust-X"}}
        )
        assert cid == "cust-X"

    def test_returns_value_when_flat_customer_id_present(self) -> None:
        cid = _require_customer_id({"customer_id": "cust-FLAT"})
        assert cid == "cust-FLAT"

    def test_session_block_takes_precedence_over_flat(self) -> None:
        cid = _require_customer_id(
            {
                "session": {"customer_id": "cust-NESTED"},
                "customer_id": "cust-FLAT",
            }
        )
        assert cid == "cust-NESTED"

    def test_raises_when_absent(self) -> None:
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            _require_customer_id({"session": {"session_organisation": "X"}})
        assert exc_info.value.status_code == 422
        assert exc_info.value.detail["code"] == ERR_EVF_MISSING_CUSTOMER_ID

    def test_raises_when_value_is_whitespace_string(self) -> None:
        from fastapi import HTTPException

        with pytest.raises(HTTPException):
            _require_customer_id({"session": {"customer_id": "   "}})

    def test_raises_when_value_is_none(self) -> None:
        from fastapi import HTTPException

        with pytest.raises(HTTPException):
            _require_customer_id({"session": {"customer_id": None}})

    def test_raises_when_field_values_is_not_dict(self) -> None:
        from fastapi import HTTPException

        with pytest.raises(HTTPException):
            _require_customer_id("not-a-dict")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# WQ-UNI-3193: helper unit tests
# ---------------------------------------------------------------------------


class TestRequireApiKeyHelper:
    def test_helper_resolves_org_with_valid_key(
        self, evf_test_api_key: str,
    ) -> None:
        from starlette.requests import Request

        scope = {
            "type": "http",
            "headers": [(b"x-api-key", evf_test_api_key.encode())],
        }
        req = Request(scope)
        org = _require_api_key(req)
        assert org is not None
        assert org.name == "evf-test-tenant"

    def test_helper_raises_401_when_header_absent(self) -> None:
        from fastapi import HTTPException
        from starlette.requests import Request

        req = Request({"type": "http", "headers": []})
        with pytest.raises(HTTPException) as exc_info:
            _require_api_key(req)
        assert exc_info.value.status_code == 401
        assert exc_info.value.detail["code"] == ERR_EVF_MISSING_API_KEY

    def test_helper_raises_401_when_key_unrecognised(self) -> None:
        from fastapi import HTTPException
        from starlette.requests import Request

        scope = {
            "type": "http",
            "headers": [(b"x-api-key", b"ilk_does_not_exist")],
        }
        req = Request(scope)
        with pytest.raises(HTTPException) as exc_info:
            _require_api_key(req)
        assert exc_info.value.status_code == 401
        assert exc_info.value.detail["code"] == ERR_EVF_INVALID_API_KEY


# ---------------------------------------------------------------------------
# Happy-path with valid auth + customer_id reaches the existing 200 path
# ---------------------------------------------------------------------------


def test_submit_with_valid_key_and_customer_id_passes_auth_and_cid_gates(
    client: TestClient, auth_headers: dict,
) -> None:
    """Auth + cid gates pass; downstream validator rejects the minimal
    payload with the existing ``detail.submission_result`` 422 envelope
    (no domains supplied). Confirms the 3193 + 3194 gates do NOT
    short-circuit valid traffic."""
    resp = client.post(
        "/api/evf/sessions/TAM-EVF-3193-3194-PASS/submit",
        json={
            "field_values": {
                "session": _minimal_session_block(customer_id="cust-OK"),
            },
        },
        headers=auth_headers,
    )
    # Validator 422 (missing required domains) — NOT auth/cid 401/422.
    assert resp.status_code == 422
    body = resp.json()
    # Validator envelope wraps under "detail" with submission_result.
    assert "submission_result" in body.get("detail", {})
