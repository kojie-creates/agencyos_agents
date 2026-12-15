"""
REST-layer integration tests for WQ-UNI-3040 wire-shape adapter.

Exercises the new submit / validate-partial branches in
runtime/evf/rest_api.py:
- NESTED happy path -> 200
- FLAT happy path -> 200 (first-class wire shape per OQ3 YES)
- AMBIGUOUS -> 422 ERR_EVF_AMBIGUOUS_PAYLOAD_SHAPE
- UNKNOWN_DOMAIN_KEY -> 422 ERR_EVF_UNKNOWN_DOMAIN_KEY
- UNKNOWN_QUESTION_KEY -> 422 ERR_EVF_UNKNOWN_QUESTION_KEY
- 3038 invariance: NESTED collision still 409
- 3038 invariance: FLAT composite-key derivation still works
- 3038 invariance: NESTED new-date still 200

Coverage target: 100% on the new branches in rest_api.py and the
classify-then-flatten branches in intake_instrument.py.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.evf._evf_domain_meta import DOMAIN_META, DOMAINS
from src.protocols.runtime.evf.intake_instrument import EVFIntakeInstrument
from src.protocols.runtime.evf.rest_api import create_app
from src.protocols.runtime.evf.test_wq_uni_251_evf_api import _ALL_REQUIRED_10_DOMAIN_FIELDS


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def instrument() -> EVFIntakeInstrument:
    return EVFIntakeInstrument()


@pytest.fixture()
def client(instrument: EVFIntakeInstrument) -> TestClient:
    return TestClient(create_app(instrument))


# ---------------------------------------------------------------------------
# Payload builders
# ---------------------------------------------------------------------------


def _session_block(
    *,
    session_reference: str = "TAM-EVF-3040-A",
    assessment_type: str = "initial",
    date_of_intake: str = "2026-04-26",
    customer_id: str = "00000000-0000-4000-8000-000000003040",
) -> dict:
    return {
        "session_organisation": "Test Org",
        "session_primary_contact": "Alice",
        "session_role_title": "Practitioner",
        "session_date_of_intake": date_of_intake,
        "session_completed_by": "Alice",
        "practitioner_name": "Alice Practitioner",
        "practitioner_email": "alice@example.com",
        "session_reference": session_reference,
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": assessment_type,
        "customer_id": customer_id,
        "prequal_gate_passed": True,
        "prequal_id": "PREQUAL-EVF-XYZ",
    }


def _nested_payload(**session_overrides) -> dict:
    """Build a NESTED-shape payload from the canonical 251 flat fixture."""
    flat = _ALL_REQUIRED_10_DOMAIN_FIELDS
    domain_responses = []
    for domain in DOMAINS:
        meta = DOMAIN_META[domain]
        prefix = meta["notesField"].split("_")[0]
        qa = {q: flat[q] for q in meta["questions"] if q in flat}
        entry = {
            "domain": domain,
            "question_answers": qa,
            "risk_signal": flat.get(f"{prefix}_risk_signal", "indicator_present"),
            "session_notes": flat.get(f"{prefix}_session_notes", "n"),
        }
        domain_responses.append(entry)
    return {
        "session": _session_block(**session_overrides),
        "domain_responses": domain_responses,
    }


def _flat_payload(**session_overrides) -> dict:
    """Build a FLAT-shape payload (first-class wire shape per OQ3 YES)."""
    fv = dict(_ALL_REQUIRED_10_DOMAIN_FIELDS)
    fv.update(_session_block(**session_overrides))
    return fv


# ---------------------------------------------------------------------------
# 1. NESTED happy path
# ---------------------------------------------------------------------------


def test_nested_submit_returns_200(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-NESTED/submit",
        json={"field_values": _nested_payload(
            session_reference="TAM-EVF-3040-NESTED",
        )},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["submission_result"]["ready_for_review"] is True


# ---------------------------------------------------------------------------
# 2. FLAT happy path -- first-class wire shape per OQ3 YES
# ---------------------------------------------------------------------------


def test_flat_submit_returns_200(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-FLAT/submit",
        json={"field_values": _flat_payload(
            session_reference="TAM-EVF-3040-FLAT",
        )},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["submission_result"]["ready_for_review"] is True


# ---------------------------------------------------------------------------
# 3. AMBIGUOUS -> 422 ERR_EVF_AMBIGUOUS_PAYLOAD_SHAPE
# ---------------------------------------------------------------------------


def test_ambiguous_payload_returns_422(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-AMB/submit",
        json={"field_values": {
            "session": _session_block(),
            "ebo_system_and_decision_type": "x",
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "ERR_EVF_AMBIGUOUS_PAYLOAD_SHAPE"
    assert body["retryable"] is False
    # Top-level envelope per 3038 contract.
    assert "detail" not in body


def test_empty_payload_is_ambiguous_on_submit(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-EMPTY/submit",
        json={"field_values": {"_version": "v2-flat"}},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "ERR_EVF_AMBIGUOUS_PAYLOAD_SHAPE"


# ---------------------------------------------------------------------------
# 4. UNKNOWN_DOMAIN_KEY
# ---------------------------------------------------------------------------


def test_unknown_domain_returns_422(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-UD/submit",
        json={"field_values": {
            "session": _session_block(session_reference="TAM-EVF-3040-UD"),
            "domain_responses": [
                {"domain": "fake_domain", "question_answers": {}},
            ],
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "ERR_EVF_UNKNOWN_DOMAIN_KEY"
    assert body["unknown_domain"] == "fake_domain"
    assert len(body["expected_domains"]) == 22


# ---------------------------------------------------------------------------
# 5. UNKNOWN_QUESTION_KEY
# ---------------------------------------------------------------------------


def test_unknown_question_key_returns_422(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-UQ/submit",
        json={"field_values": {
            "session": _session_block(session_reference="TAM-EVF-3040-UQ"),
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {"foobar_thing": "v"},
                },
            ],
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "ERR_EVF_UNKNOWN_QUESTION_KEY"
    assert body["unknown_question_key"] == "foobar_thing"
    assert body["domain"] == "execution_boundary_ownership"
    assert body["expected_prefix"] == "ebo_"


# ---------------------------------------------------------------------------
# 6. NESTED with empty domain_responses -> validator path (existing 422 shape)
# ---------------------------------------------------------------------------


def test_nested_empty_domain_responses_returns_validator_422(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3040-EDR/submit",
        json={"field_values": {
            "session": _session_block(session_reference="TAM-EVF-3040-EDR"),
            "domain_responses": [],
        }},
        headers=auth_headers,
    )
    # The validator returns 422 for missing required fields, surfaced as the
    # legacy `detail`-envelope shape, not the new wire-shape codes.
    assert response.status_code == 422
    body = response.json()
    assert "detail" in body


# ---------------------------------------------------------------------------
# 7. 3038 invariance: NESTED collision still 409
# ---------------------------------------------------------------------------


def test_nested_collision_still_returns_409(client: TestClient, auth_headers: dict) -> None:
    first = client.post(
        "/api/evf/sessions/TAM-EVF-3040-COL/submit",
        json={"field_values": _nested_payload(
            session_reference="TAM-EVF-3040-COL",
        )},
        headers=auth_headers,
    )
    assert first.status_code == 200, first.text
    second = client.post(
        "/api/evf/sessions/TAM-EVF-3040-COL/submit",
        json={"field_values": _nested_payload(
            session_reference="TAM-EVF-3040-COL",
        )},
        headers=auth_headers,
    )
    assert second.status_code == 409
    assert second.json()["code"] == "ERR_EVF_ASSESSMENT_ALREADY_SUBMITTED"


# ---------------------------------------------------------------------------
# 8. 3038 invariance: FLAT composite-key derivation
# ---------------------------------------------------------------------------


def test_flat_composite_key_creates_then_collides(
    client: TestClient,
    instrument: EVFIntakeInstrument,
    auth_headers: dict,
) -> None:
    first = client.post(
        "/api/evf/sessions/TAM-EVF-3040-FCK/submit",
        json={"field_values": _flat_payload(
            session_reference="TAM-EVF-3040-FCK",
        )},
        headers=auth_headers,
    )
    assert first.status_code == 200, first.text
    found = instrument.find_by_composite_key(
        ("TAM-EVF-3040-FCK", "initial", "2026-04-26"),
    )
    assert found is not None

    second = client.post(
        "/api/evf/sessions/TAM-EVF-3040-FCK/submit",
        json={"field_values": _flat_payload(
            session_reference="TAM-EVF-3040-FCK",
        )},
        headers=auth_headers,
    )
    assert second.status_code == 409
    assert second.json()["code"] == "ERR_EVF_ASSESSMENT_ALREADY_SUBMITTED"


# ---------------------------------------------------------------------------
# 9. 3038 invariance: NESTED new-date still 200
# ---------------------------------------------------------------------------


def test_nested_new_date_returns_200(client: TestClient, auth_headers: dict) -> None:
    r1 = client.post(
        "/api/evf/sessions/TAM-EVF-3040-DATE/submit",
        json={"field_values": _nested_payload(
            session_reference="TAM-EVF-3040-DATE",
            date_of_intake="2026-04-26",
        )},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    r2 = client.post(
        "/api/evf/sessions/TAM-EVF-3040-DATE/submit",
        json={"field_values": _nested_payload(
            session_reference="TAM-EVF-3040-DATE",
            date_of_intake="2026-04-27",
        )},
        headers=auth_headers,
    )
    assert r2.status_code == 200


# ---------------------------------------------------------------------------
# 10. validate-partial wire-shape branches
# ---------------------------------------------------------------------------


def test_validate_partial_ambiguous_returns_422(client: TestClient, auth_headers: dict) -> None:
    open_resp = client.post("/api/evf/sessions", json={})
    session_id = open_resp.json()["session"]["session_id"]
    response = client.post(
        f"/api/evf/sessions/{session_id}/validate-partial",
        json={"field_values": {
            "session": {},
            "ebo_system_and_decision_type": "x",
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "ERR_EVF_AMBIGUOUS_PAYLOAD_SHAPE"


def test_validate_partial_unknown_domain_returns_422(client: TestClient, auth_headers: dict) -> None:
    open_resp = client.post("/api/evf/sessions", json={})
    session_id = open_resp.json()["session"]["session_id"]
    response = client.post(
        f"/api/evf/sessions/{session_id}/validate-partial",
        json={"field_values": {
            "domain_responses": [
                {"domain": "fake_domain", "question_answers": {}},
            ],
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "ERR_EVF_UNKNOWN_DOMAIN_KEY"


def test_validate_partial_unknown_question_key_returns_422(client: TestClient, auth_headers: dict) -> None:
    open_resp = client.post("/api/evf/sessions", json={})
    session_id = open_resp.json()["session"]["session_id"]
    response = client.post(
        f"/api/evf/sessions/{session_id}/validate-partial",
        json={"field_values": {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {"foo_bad": "v"},
                },
            ],
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "ERR_EVF_UNKNOWN_QUESTION_KEY"


def test_validate_partial_nested_happy_path_returns_200(client: TestClient, auth_headers: dict) -> None:
    open_resp = client.post("/api/evf/sessions", json={})
    session_id = open_resp.json()["session"]["session_id"]
    response = client.post(
        f"/api/evf/sessions/{session_id}/validate-partial",
        json={"field_values": _nested_payload()},
        headers=auth_headers,
    )
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# 11. Defence-in-depth: instrument-internal AMBIGUOUS-with-mixed-shape raises.
# ---------------------------------------------------------------------------


def test_instrument_submit_raises_on_genuine_mixed_shape(
    instrument: EVFIntakeInstrument,
) -> None:
    """
    Direct (non-REST) caller passing a genuine mixed-shape payload trips
    the defence-in-depth EVFAmbiguousPayloadError. The REST layer would
    have caught this with a 422 first; this path is unreachable in
    normal flow.
    """
    from src.protocols.runtime.evf.intake_instrument import EVFIntakeSession, IntakeSessionStatus
    from src.protocols.runtime.evf.wire_shape import EVFAmbiguousPayloadError

    session = instrument.open_session()
    with pytest.raises(EVFAmbiguousPayloadError):
        instrument.submit(
            session,
            {
                "session": {},
                "ebo_system_and_decision_type": "x",
            },
        )


def test_instrument_validate_partial_passes_through_empty(
    instrument: EVFIntakeInstrument,
) -> None:
    """
    Empty/only-unknowns is allowed through the inner instrument so
    internal callers (e.g. build_form_context calling validate_partial
    on a freshly-opened session.field_values == {}) keep working.
    """
    session = instrument.open_session()
    vr = instrument.validate_partial(session, {})
    assert vr.valid is False
    assert len(vr.violations) > 0
