"""WQ-UNI-3037 — production R2 client startup wiring + 503 error code.

These tests exercise the startup hook in tools.mcp.server.main: when R2_*
env vars are present the hook unwraps the R2Client onto app.state; when
they are missing, startup logs a warning (no crash) and the request-time
endpoint surfaces a 503 ERR_R2_NOT_CONFIGURED instead of an opaque 500.

Also covers the dev-runner coexistence guard: if the dev runner has
already injected a mock client at module-import time, the startup hook
must not overwrite it.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
from unittest.mock import MagicMock

import pytest

import tools.mcp.server.main as main_mod


_R2_ENV = {
    "R2_ACCOUNT_ID": "acct123",
    "R2_ACCESS_KEY_ID": "akid",
    "R2_SECRET_ACCESS_KEY": "secret",
    "R2_BUCKET": "evf-uploads-prod",
    "R2_REGION": "wnam",
}


@pytest.fixture(autouse=True)
def _reset_app_state():
    """Each test starts with no R2 client wired on app.state."""
    for attr in ("evf_r2_client", "evf_r2_bucket"):
        if hasattr(main_mod.app.state, attr):
            delattr(main_mod.app.state, attr)
    yield
    for attr in ("evf_r2_client", "evf_r2_bucket"):
        if hasattr(main_mod.app.state, attr):
            delattr(main_mod.app.state, attr)


def _run_startup() -> None:
    """Invoke the startup hook directly (bypasses TestClient lifespan)."""
    asyncio.run(main_mod._on_startup())


def test_startup_with_env_vars_wires_client(monkeypatch, caplog):
    """When all R2_* env vars are set, startup unwraps the wrapper onto app.state."""
    for k, v in _R2_ENV.items():
        monkeypatch.setenv(k, v)

    fake_s3 = object()

    def _fake_factory():
        from src.protocols.runtime.storage.uploads.client import R2Client

        return R2Client(bucket="evf-uploads-prod", region="wnam", s3=fake_s3)

    monkeypatch.setattr(
        "runtime.storage.uploads.client.r2_client", _fake_factory
    )

    with caplog.at_level(logging.INFO, logger=main_mod.logger.name):
        _run_startup()

    assert main_mod.app.state.evf_r2_client is fake_s3
    assert main_mod.app.state.evf_r2_bucket == "evf-uploads-prod"
    assert any("evf_r2_client_wired" in r.getMessage() for r in caplog.records)


def test_startup_without_env_vars_logs_warning(monkeypatch, caplog):
    """Missing env vars: startup logs a WARN naming the gap, does not crash."""
    for k in _R2_ENV:
        monkeypatch.delenv(k, raising=False)

    with caplog.at_level(logging.WARNING, logger=main_mod.logger.name):
        _run_startup()  # must not raise

    assert getattr(main_mod.app.state, "evf_r2_client", None) is None
    warn_msgs = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("evf_r2_client_unconfigured" in m for m in warn_msgs)
    assert any("R2_" in m for m in warn_msgs)


def test_request_time_503_when_unconfigured(tmp_path, monkeypatch):
    """End-to-end: handler returns 503 ERR_R2_NOT_CONFIGURED when no client wired."""
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "1")
    monkeypatch.setenv("ORIN_CSRF_SECRET", "test-secret")
    monkeypatch.delenv("INNERLIGHT_API_TOKEN", raising=False)

    import monitor.org as monitor_org

    monkeypatch.setattr(monitor_org, "_ORGS_PATH", str(tmp_path / "orgs.json"))

    from fastapi.testclient import TestClient
    from monitor.org import create_org, mint_api_key

    main_mod._INNERLIGHT_API_TOKEN = ""
    main_mod._LEGACY_ENV_TOKEN_DEPRECATION_WARNED = False

    org, _legacy = create_org("test_org_3037")
    _rec, raw_key = mint_api_key(org.org_id, label="t", scopes=["submit"])

    # No R2 client wired — exactly the production-misconfigured state.
    # Also prevent the handler's auto-wire fallback from succeeding.
    import runtime.storage.uploads.client as _r2_mod

    def _raise_r2_config(*a, **kw):
        raise _r2_mod.R2ConfigError("no r2 configured in test")
    monkeypatch.setattr(_r2_mod, "r2_client", _raise_r2_config)
    main_mod.app.state.evf_r2_client = None
    main_mod.app.state.evf_r2_bucket = None
    main_mod._EVF_UPLOAD_RATE_LIMITER.reset()

    pdf = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\nxref\n0 3\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \ntrailer<</Size 3/Root 1 0 R>>\nstartxref\n131\n%%EOF"
    with TestClient(main_mod.app) as tc:
        resp = tc.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", pdf, "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )

    assert resp.status_code == 503, resp.text
    assert resp.json() == {
        "error": "ERR_R2_NOT_CONFIGURED",
        "detail": "upload subsystem not configured",
    }
    main_mod._EVF_UPLOAD_RATE_LIMITER.reset()


def test_dev_runner_preinjection_preserved(monkeypatch):
    """Dev runner injects at import time; startup hook must not overwrite."""
    sentinel_client = MagicMock(name="dev_runner_mock_r2")
    main_mod.app.state.evf_r2_client = sentinel_client
    main_mod.app.state.evf_r2_bucket = "evf-uploads-dev"

    # Even with full env, the guard should keep the dev runner's mock.
    for k, v in _R2_ENV.items():
        monkeypatch.setenv(k, v)

    def _should_not_be_called():
        raise AssertionError("factory must not run when client pre-injected")

    monkeypatch.setattr(
        "runtime.storage.uploads.client.r2_client", _should_not_be_called
    )

    _run_startup()

    assert main_mod.app.state.evf_r2_client is sentinel_client
    assert main_mod.app.state.evf_r2_bucket == "evf-uploads-dev"
