"""WQ-UNI-3039 — FastAPI ``require_scope`` service-trust branch.

Targets the additive third credential branch in
``tools.mcp.server.main.require_scope`` and the surrounding integration
contract: distinguishable error codes, ambiguous-credential guard,
unknown-org rejection, scope mapping, real ``_Principal`` resolved via
``monitor.org.get_org``.
"""
from __future__ import annotations

import os

# Ensure imports of tools.mcp.server.main do not blow up before fixtures.
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-dev-skip")
os.environ.setdefault("OPENAI_API_KEY", "sk-dev-skip")

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

import tools.mcp.server.main as m
from src.protocols.runtime.auth.service_trust import mint_trust_token
from monitor.org import load_orgs


SECRET = "z" * 32


@pytest.fixture
def real_org_id():
    """Provision a fresh org via monitor.org.create_org for the duration of
    the test. The autouse conftest fixture redirects ``_ORGS_PATH`` into
    ``tmp_path`` so this does not pollute production orgs.json."""
    from monitor.org import create_org
    org, _raw_key = create_org("svc-trust-test-org")
    return org.org_id


@pytest.fixture(autouse=True)
def _trust_secret(monkeypatch):
    monkeypatch.setenv("EVF_UPLOAD_TRUST_SECRET", SECRET)
    # Reset the process-local nonce cache between tests to avoid leakage.
    from src.protocols.runtime.auth.service_trust import NonceCache
    monkeypatch.setattr(m, "_SERVICE_TRUST_NONCE_CACHE", NonceCache())


def _client_with(scope: str) -> TestClient:
    app = FastAPI()

    @app.get("/probe")
    def probe(p=Depends(m.require_scope(scope))):
        return {"org_id": p.org.org_id, "header_used": p.header_used}

    return TestClient(app)


def _hdr(token: str, org_id: str) -> dict:
    return {"X-Service-Trust": token, "X-Original-Org-Id": org_id}


def test_valid_trust_token_resolves_real_org(real_org_id):
    client = _client_with("submit")
    tok = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
    r = client.get("/probe", headers=_hdr(tok, real_org_id))
    assert r.status_code == 200
    assert r.json()["org_id"] == real_org_id
    assert r.json()["header_used"] == "service_trust"


def test_replayed_nonce_returns_401(real_org_id):
    client = _client_with("submit")
    tok = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
    r1 = client.get("/probe", headers=_hdr(tok, real_org_id))
    assert r1.status_code == 200
    r2 = client.get("/probe", headers=_hdr(tok, real_org_id))
    assert r2.status_code == 401
    assert r2.json()["detail"] == "replayed_nonce"


def test_org_id_mismatch_returns_401(real_org_id):
    client = _client_with("submit")
    tok = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
    r = client.get("/probe", headers=_hdr(tok, "spoofed-org"))
    assert r.status_code == 401
    assert r.json()["detail"] == "org_id_mismatch"


def test_scope_denied_returns_403(real_org_id):
    client = _client_with("admin")
    tok = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
    r = client.get("/probe", headers=_hdr(tok, real_org_id))
    assert r.status_code == 403
    body = r.json()
    assert body["detail"]["error"] == "scope_denied"
    assert body["detail"]["required"] == "admin"


def test_ambiguous_credential_with_x_api_key(real_org_id):
    client = _client_with("submit")
    tok = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
    r = client.get(
        "/probe",
        headers={**_hdr(tok, real_org_id), "X-API-Key": "anything"},
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "ambiguous_credential"


def test_ambiguous_credential_with_bearer(real_org_id):
    client = _client_with("submit")
    tok = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
    r = client.get(
        "/probe",
        headers={**_hdr(tok, real_org_id), "Authorization": "Bearer xyz"},
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "ambiguous_credential"


def test_unknown_org_returns_401():
    client = _client_with("submit")
    fake_id = "00000000-0000-0000-0000-000000000000"
    tok = mint_trust_token(secret=SECRET, org_id=fake_id, scope="submit")
    r = client.get("/probe", headers=_hdr(tok, fake_id))
    assert r.status_code == 401
    assert r.json()["detail"] == "unknown_org"


def test_invalid_token_returns_401(real_org_id):
    client = _client_with("submit")
    r = client.get("/probe", headers=_hdr("v1.AAAA.BBBB.CC.DD.EEEE", real_org_id))
    assert r.status_code == 401
    assert r.json()["detail"] == "invalid_trust_token"


def test_expired_token_returns_401(real_org_id):
    import time
    client = _client_with("submit")
    tok = mint_trust_token(
        secret=SECRET, org_id=real_org_id, scope="submit",
        timestamp_ms=int(time.time() * 1000) - 120_000,
    )
    r = client.get("/probe", headers=_hdr(tok, real_org_id))
    assert r.status_code == 401
    assert r.json()["detail"] == "expired_trust_token"


def test_no_trust_header_falls_through_to_legacy_x_api_key(real_org_id):
    """When X-Service-Trust is absent, the legacy X-API-Key path runs."""
    client = _client_with("admin")
    # Hit without any credential — legacy path raises missing_credential.
    r = client.get("/probe")
    assert r.status_code == 401
    assert r.json()["detail"] == "missing_credential"


def test_two_org_audit_attribution(real_org_id):
    """Canonical P1 regression: distinct trust tokens for distinct orgs
    each resolve to the SAME asserted org_id on the FastAPI side.

    With only one real org provisioned (obexgate), this test exercises
    the structural property: the asserted_org_id flowing into _Principal
    is whatever the dashboard signed — NOT a hardcoded loopback owner.
    Doing this for two synthetic orgs would require monkeypatching
    monitor.org; instead we monkeypatch get_org to register a second
    fake org and demonstrate the same code path serves both correctly.
    """
    client = _client_with("submit")

    class _FakeOrg:
        def __init__(self, oid):
            self.org_id = oid

    real_orgs = load_orgs()

    # Wrap monitor.org.get_org so we can inject a second fake org.
    import monitor.org as morg
    orig_get_org = morg.get_org

    def _fake_get_org(oid):
        if oid == "fake-org-B":
            return _FakeOrg("fake-org-B")
        return orig_get_org(oid)

    morg.get_org = _fake_get_org
    try:
        tok_a = mint_trust_token(secret=SECRET, org_id=real_org_id, scope="submit")
        r_a = client.get("/probe", headers=_hdr(tok_a, real_org_id))
        assert r_a.status_code == 200
        assert r_a.json()["org_id"] == real_org_id

        tok_b = mint_trust_token(secret=SECRET, org_id="fake-org-B", scope="submit")
        r_b = client.get("/probe", headers=_hdr(tok_b, "fake-org-B"))
        assert r_b.status_code == 200
        # CANONICAL ASSERTION: the principal carries the asserted org, not
        # a hardcoded loopback identity. This is the P1 bug-fix proof.
        assert r_b.json()["org_id"] == "fake-org-B"
        assert r_b.json()["org_id"] != real_org_id
    finally:
        morg.get_org = orig_get_org


def test_load_secrets_helper_reads_env(monkeypatch):
    monkeypatch.setenv("EVF_UPLOAD_TRUST_SECRET", "a,b")
    secs = m._load_service_trust_secrets()
    assert secs == [b"a", b"b"]


def test_load_secrets_helper_empty(monkeypatch):
    monkeypatch.delenv("EVF_UPLOAD_TRUST_SECRET", raising=False)
    secs = m._load_service_trust_secrets()
    assert secs == []
