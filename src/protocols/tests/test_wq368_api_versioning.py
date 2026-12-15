"""
WQ-368 — API Versioning & Backward Compatibility.

Verifies:
    1. _API_VERSION constant is "v1".
    2. All entries in _DEPRECATED_PATHS map to a /v1/ canonical path.
    3. _canonical_v1_path returns correct canonical path for known legacy paths.
    4. _canonical_v1_path returns None for /healthz (must not be versioned).
    5. _canonical_v1_path returns None for /v1/* paths (no double-redirect).
    6. v1_router has prefix "/v1".
    7. V1VersionMiddleware redirects a legacy path with correct headers.
    8. V1VersionMiddleware wraps a /v1/* JSON response in the envelope.
    9. V1VersionMiddleware passes /healthz through unwrapped.
   10. V1VersionMiddleware passes non-JSON /v1/* responses through unwrapped.
"""

from __future__ import annotations

import json
import pytest


# ---------------------------------------------------------------------------
# Import versioning module directly — no server startup required.
# ---------------------------------------------------------------------------
from tools.mcp.server.versioning import (
    _API_VERSION,
    _DEPRECATED_PATHS,
    _canonical_v1_path,
    v1_router,
    V1VersionMiddleware,
)


# ---------------------------------------------------------------------------
# 1. Version constant
# ---------------------------------------------------------------------------


def test_api_version_is_v1():
    assert _API_VERSION == "v1"


# ---------------------------------------------------------------------------
# 2. All deprecated paths map to /v1/ canonical
# ---------------------------------------------------------------------------


def test_all_deprecated_paths_map_to_v1():
    for legacy, canonical in _DEPRECATED_PATHS.items():
        assert canonical.startswith("/v1/"), (
            f"Deprecated path {legacy!r} maps to {canonical!r} — must start with /v1/"
        )


# ---------------------------------------------------------------------------
# 3. _canonical_v1_path — known legacy path
# ---------------------------------------------------------------------------


def test_canonical_v1_path_known_prefix():
    result = _canonical_v1_path("/api/metrics")
    assert result == "/v1/api/metrics"


def test_canonical_v1_path_known_prefix_with_suffix():
    result = _canonical_v1_path("/api/overrides/abc-123/approve")
    assert result == "/v1/api/overrides/abc-123/approve"


def test_canonical_v1_path_agents():
    result = _canonical_v1_path("/agents")
    assert result == "/v1/agents"


def test_canonical_v1_path_agents_sub():
    result = _canonical_v1_path("/agents/agent-007")
    assert result == "/v1/agents/agent-007"


# ---------------------------------------------------------------------------
# 4. /healthz must not be versioned
# ---------------------------------------------------------------------------


def test_healthz_not_in_deprecated_paths():
    assert "/healthz" not in _DEPRECATED_PATHS


def test_canonical_v1_path_healthz_returns_none():
    assert _canonical_v1_path("/healthz") is None


# ---------------------------------------------------------------------------
# 5. /v1/* paths must not be double-redirected
# ---------------------------------------------------------------------------


def test_canonical_v1_path_returns_none_for_v1_paths():
    assert _canonical_v1_path("/v1/api/metrics") is None
    assert _canonical_v1_path("/v1/agents") is None


# ---------------------------------------------------------------------------
# 6. v1_router prefix
# ---------------------------------------------------------------------------


def test_v1_router_prefix():
    assert v1_router.prefix == "/v1"


# ---------------------------------------------------------------------------
# 7–10: Middleware behaviour — use FastAPI TestClient.
# We build a minimal test app so we do not start the full server.
# ---------------------------------------------------------------------------


from fastapi import FastAPI
from fastapi.responses import JSONResponse as _JSONResponse
from fastapi.responses import PlainTextResponse as _PlainTextResponse
from fastapi.testclient import TestClient


def _build_test_app() -> FastAPI:
    """Minimal app that exercises V1VersionMiddleware."""
    mini = FastAPI()

    @mini.get("/healthz")
    def healthz():
        return {"ok": True}

    @mini.get("/api/metrics")
    def metrics():
        return {"ops": []}

    @mini.get("/v1/api/metrics")
    def metrics_v1():
        return {"ops": []}

    @mini.get("/v1/stream")
    def stream_v1():
        return _PlainTextResponse("raw csv content", media_type="text/csv")

    mini.add_middleware(V1VersionMiddleware)
    return mini


_test_app = _build_test_app()
_client = TestClient(_test_app, follow_redirects=False)


# 7. Redirect legacy path with Deprecation and Link headers
def test_middleware_redirects_legacy_path():
    resp = _client.get("/api/metrics")
    assert resp.status_code == 307
    assert resp.headers["location"] == "/v1/api/metrics"
    assert resp.headers.get("deprecation") == "true"
    assert "successor-version" in resp.headers.get("link", "")


# 8. Wrap /v1/* JSON response in envelope
def test_middleware_wraps_v1_json_response():
    resp = _client.get("/v1/api/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["api_version"] == "v1"
    assert "data" in body
    assert body["data"] == {"ops": []}


# 9. /healthz passes through unwrapped
def test_middleware_passes_healthz_unwrapped():
    resp = _client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    # Must NOT be wrapped — no "api_version" key at top level
    assert "api_version" not in body
    assert body["ok"] is True


# 10. Non-JSON /v1/* response passes through unwrapped
def test_middleware_passes_non_json_v1_response_unwrapped():
    resp = _client.get("/v1/stream")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert resp.text == "raw csv content"
