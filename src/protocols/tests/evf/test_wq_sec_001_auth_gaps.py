"""
WQ-SEC-001 Phase 1 — Auth gap tests for EVF session endpoints.

Run with: pytest tests/evf/test_wq_sec_001_auth_gaps.py -v --no-cov

Tests P0 critical auth coverage:
  - POST /api/evf/sessions  — open_session (unprotected)
  - GET  /api/evf/sessions/{session_id} — get_session (unprotected)
  - DELETE /api/evf/sessions/{session_id} — delete_session (unprotected)

These tests MUST fail BEFORE the fix (endpoints have no _require_api_key)
and MUST pass AFTER the fix.

Reference: WQ-SEC-001 ticket.
"""

import pytest
from fastapi.testclient import TestClient

try:
    from src.protocols.runtime.evf.rest_api import create_app
    from src.protocols.runtime.evf.intake_instrument import EVFIntakeInstrument
except ImportError as exc:
    pytest.fail(f"Failed to import EVF REST modules: {exc}")


@pytest.fixture
def client() -> TestClient:
    """FastAPI TestClient with a fresh instrument per test."""
    instrument = EVFIntakeInstrument()
    app_instance = create_app(instrument=instrument)
    return TestClient(app_instance)


# ---------------------------------------------------------------------------
# POST /api/evf/sessions — open_session
# ---------------------------------------------------------------------------

def test_post_sessions_returns_401_without_auth(client: TestClient) -> None:
    """POST /api/evf/sessions must reject unauthenticated requests with 401."""
    response = client.post("/api/evf/sessions", json={})
    assert response.status_code == 401, (
        f"Expected 401 for unauthenticated POST /api/evf/sessions, "
        f"got {response.status_code}"
    )


def test_post_sessions_with_invalid_api_key_returns_401(client: TestClient) -> None:
    """POST /api/evf/sessions must reject a garbage API key with 401."""
    response = client.post(
        "/api/evf/sessions",
        json={},
        headers={"X-API-Key": "not-a-valid-key"},
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/evf/sessions/{session_id} — get_session
# ---------------------------------------------------------------------------

def test_get_session_returns_401_without_auth(client: TestClient) -> None:
    """GET /api/evf/sessions/{session_id} must reject unauthenticated requests."""
    # First create a session with auth to get a valid session_id
    from tests.evf.conftest import auth_headers  # fixture used inline
    # We can't use the fixture directly here (needs tmp org), so create
    # the session via the instrument directly
    instrument = EVFIntakeInstrument()
    session = instrument.open_session()
    session_id = session.session_id

    response = client.get(f"/api/evf/sessions/{session_id}")
    assert response.status_code == 401, (
        f"Expected 401 for unauthenticated GET /api/evf/sessions/{{id}}, "
        f"got {response.status_code}"
    )


def test_get_session_with_invalid_api_key_returns_401(client: TestClient) -> None:
    """GET /api/evf/sessions/{session_id} must reject a garbage API key."""
    instrument = EVFIntakeInstrument()
    session = instrument.open_session()
    session_id = session.session_id

    response = client.get(
        f"/api/evf/sessions/{session_id}",
        headers={"X-API-Key": "garbage-key"},
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# DELETE /api/evf/sessions/{session_id} — delete_session
# ---------------------------------------------------------------------------

def test_delete_session_returns_401_without_auth(client: TestClient) -> None:
    """DELETE /api/evf/sessions/{session_id} must reject unauthenticated requests."""
    instrument = EVFIntakeInstrument()
    session = instrument.open_session()
    session_id = session.session_id

    response = client.delete(f"/api/evf/sessions/{session_id}")
    assert response.status_code == 401, (
        f"Expected 401 for unauthenticated DELETE /api/evf/sessions/{{id}}, "
        f"got {response.status_code}"
    )


def test_delete_session_with_invalid_api_key_returns_401(client: TestClient) -> None:
    """DELETE /api/evf/sessions/{session_id} must reject a garbage API key."""
    instrument = EVFIntakeInstrument()
    session = instrument.open_session()
    session_id = session.session_id

    response = client.delete(
        f"/api/evf/sessions/{session_id}",
        headers={"X-API-Key": "garbage-key"},
    )
    assert response.status_code == 401