"""WQ-SEC-013 -- Unified admissibility router integration tests."""
from __future__ import annotations

import importlib
import os
import shutil
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric import ed25519


@pytest.fixture()
def client_and_ledger():
    """Isolated app mounting unified router with dev auth."""
    # Set up isolated key dir + ledger
    key_dir = Path(tempfile.mkdtemp())
    ledger_path = key_dir / "immutable_events.jsonl"
    ledger_path.touch()

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("OBEXGATE_AUTH_MODE", "dev")
    monkeypatch.setenv("OBEXGATE_AUTH_DEV_SYSTEM_ID", "dev-test-system")
    monkeypatch.setenv("WITNESS_KEY_DIR", str(key_dir))
    monkeypatch.setenv("DYNAMIC_ACTION_EVENT_LOG_PATH", str(ledger_path))
    monkeypatch.setenv("R2_REGION", "EU")
    monkeypatch.setenv("UPLOAD_JURISDICTION", "EU")

    # Reload modules with env set
    import runtime.compliance.admissibility.witness_keys as wk
    import runtime.compliance.admissibility.event_emission as ee

    importlib.reload(wk)
    importlib.reload(ee)
    import runtime.compliance.admissibility.dynamic_path as dp
    importlib.reload(dp)
    import runtime.compliance.admissibility.auth as auth_mod
    importlib.reload(auth_mod)
    import runtime.compliance.admissibility.router as admissibility_router
    importlib.reload(admissibility_router)

    # Add throwaway test route for deprecation middleware coverage
    @admissibility_router.router.get("/legacy/path")
    def _legacy_endpoint():
        return {"status": "ok"}

    app = FastAPI()
    app.include_router(admissibility_router.router)
    app.add_middleware(admissibility_router.DeprecationMiddleware)
    client = TestClient(app)

    yield client, ledger_path

    monkeypatch.undo()
    shutil.rmtree(key_dir, ignore_errors=True)


def _valid_body(idempotency_key: str | None = None) -> dict:
    return {
        "action_type": "tool_call",
        "agent_identity": "agent-1",
        "calling_system_id": "dev-test-system",
        "context_window_hash": "a" * 64,
        "decision_claim": {"tool": "search", "args": {"q": "x"}},
        "requested_at": "2026-05-20T12:00:00Z",
        "idempotency_key": idempotency_key or str(uuid.uuid4()),
    }


def test_unified_router_action_200(client_and_ledger):
    """REQ-SEC-013-001: POST /v1/admissibility/action through unified router returns 200."""
    client, _ledger = client_and_ledger
    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 200, response.text
    verdict = response.json()
    assert verdict["verdict"] == "deny"
    assert verdict["signature_ed25519"]
    assert verdict["signature_mldsa"]
    assert verdict["payload_hash"]
    assert verdict["witness_key_id"] == "wkey-dev-001"


def test_unified_router_jwks_200(client_and_ledger):
    """REQ-SEC-013-002: GET /v1/admissibility/jwks through unified router returns 200."""
    client, _ledger = client_and_ledger
    response = client.get("/v1/admissibility/jwks")
    assert response.status_code == 200
    jwks = response.json()
    assert len(jwks["keys"]) == 2
    assert jwks["keys"][0]["crv"] == "Ed25519"
    assert jwks["keys"][1]["crv"] == "ML-DSA-65"


def test_unified_router_401_mismatched_caller(client_and_ledger):
    """REQ-SEC-013-003: mismatched caller returns 401 through unified router."""
    client, _ledger = client_and_ledger
    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "not-allowed",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 401


def test_unified_router_422_missing_field(client_and_ledger):
    """REQ-SEC-013-005: missing required field returns 422 through unified router."""
    client, _ledger = client_and_ledger
    body = _valid_body()
    del body["agent_identity"]
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 422


def test_unified_router_idempotency_replay(client_and_ledger):
    """REQ-SEC-013-005: same idempotency key + same body returns cached 200."""
    client, _ledger = client_and_ledger
    body = _valid_body()
    r1 = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    r2 = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["signature_ed25519"] == r2.json()["signature_ed25519"]


def test_canonical_path_no_deprecation(client_and_ledger):
    """REQ-SEC-013-004: canonical /v1/admissibility/* paths carry NO Deprecation header."""
    client, _ledger = client_and_ledger
    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 200
    assert "Deprecation" not in response.headers
    assert "Sunset" not in response.headers


def test_non_canonical_path_deprecation(client_and_ledger):
    """REQ-SEC-013-004: non-canonical path gets Deprecation + Sunset headers."""
    client, _ledger = client_and_ledger
    response = client.get("/legacy/path")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "Deprecation" in response.headers
    assert response.headers["Deprecation"] == "true"
    assert "Sunset" in response.headers
