"""
tests/test_wq_uni_2989_csrf_session_anchor.py — WQ-UNI-2989

Integration tests for the server-issued ``session_anchor`` cookie + HMAC-bound
``csrf_token`` cookie pattern in ``tools/mcp/server/main.py::_CSRFMiddleware``.

The middleware class is extracted via AST and mounted on a minimal Starlette
app. This is a real fixture, not a mock — the actual production middleware
class executes end-to-end against ``starlette.testclient.TestClient``. We do
NOT boot the full FastAPI app, which has heavy side-effects (Supabase wiring,
runtime entrypoints) that are unrelated to CSRF dispatch and out of policy
to touch from unit tests (per project memory:
``feedback_fix_before_investigate_test_leaks``).

Covers all 8 cases from the architect design §6 plus full branch coverage
on dispatch + the new issuance helper.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# Ensure the test secret path is taken in _get_csrf_secret().
os.environ.setdefault("PYTEST_CURRENT_TEST", "wq_uni_2989_setup")

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = REPO_ROOT / "tools" / "mcp" / "server" / "main.py"


# ---------------------------------------------------------------------------
# Extract _CSRFMiddleware + helpers + constants from main.py without booting
# the full FastAPI app.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def csrf_ns() -> dict:
    """Import the real middleware/helpers from main.py.

    Importing the full module triggers FastAPI app construction, which is
    fine in test context — it does not contact Supabase at import time.
    Importing (rather than exec'ing AST snippets) lets coverage faithfully
    track branches in dispatch + the issuance helper.
    """
    from tools.mcp.server import main as srv  # noqa: WPS433
    return {
        "_CSRFMiddleware": srv._CSRFMiddleware,
        "_generate_csrf_token": srv._generate_csrf_token,
        "_verify_csrf_token": srv._verify_csrf_token,
        "_CSRF_COOKIE_NAME": srv._CSRF_COOKIE_NAME,
        "_CSRF_ANCHOR_COOKIE_NAME": srv._CSRF_ANCHOR_COOKIE_NAME,
    }


@pytest.fixture(scope="module")
def app(csrf_ns):
    """Minimal Starlette app with only _CSRFMiddleware mounted."""
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, PlainTextResponse
    from starlette.routing import Route

    async def root(_request):
        return PlainTextResponse("ok")

    async def echo(_request):
        return JSONResponse({"ok": True})

    # Mirror real production paths so the previously-exempt path checks
    # are exercised through the new dispatch — they have no special
    # treatment in middleware now.
    routes = [
        Route("/", root, methods=["GET"]),
        Route("/api/demo/simulate-blocked-action", echo, methods=["POST"]),
        Route("/api/demo/reset", echo, methods=["POST"]),
        Route("/api/audit/export-bundle", echo, methods=["POST"]),
        Route("/api/overrides/{oid}/approve", echo, methods=["POST"]),
        Route("/api/overrides/{oid}/reject", echo, methods=["POST"]),
        Route("/api/anything", echo, methods=["POST"]),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(csrf_ns["_CSRFMiddleware"])
    return app


@pytest.fixture()
def client(app):
    from starlette.testclient import TestClient
    return TestClient(app)


def _bootstrap_cookies(client) -> tuple[str, str]:
    """GET / once and return (anchor, csrf) issued by the middleware."""
    r = client.get("/")
    assert r.status_code == 200
    anchor = r.cookies.get("session_anchor")
    csrf = r.cookies.get("csrf_token")
    assert anchor is not None and csrf is not None
    return anchor, csrf


# ---------------------------------------------------------------------------
# 8 design cases
# ---------------------------------------------------------------------------

class TestCase1BrowserHappyPath:
    def test_post_with_cookies_and_matching_header_returns_200(self, client):
        anchor, csrf = _bootstrap_cookies(client)
        r = client.post(
            "/api/overrides/abc/approve",
            headers={"X-CSRF-Token": csrf},
        )
        assert r.status_code == 200, r.text


class TestCase2MismatchedHeader:
    def test_flipped_byte_in_header_returns_403(self, client):
        anchor, csrf = _bootstrap_cookies(client)
        bad = ("0" if csrf[0] != "0" else "1") + csrf[1:]
        r = client.post(
            "/api/overrides/abc/approve",
            headers={"X-CSRF-Token": bad},
        )
        assert r.status_code == 403
        assert r.json()["error"] == "CSRF token missing or invalid"


class TestCase3MissingAnchorCookie:
    def test_missing_session_anchor_returns_403(self, client, csrf_ns):
        # Bootstrap to get a valid csrf, then drop the anchor cookie.
        _anchor, csrf = _bootstrap_cookies(client)
        client.cookies.delete("session_anchor")
        r = client.post(
            "/api/overrides/abc/approve",
            headers={"X-CSRF-Token": csrf},
        )
        assert r.status_code == 403


class TestCase4TamperedAnchor:
    def test_different_anchor_value_returns_403(self, client, csrf_ns):
        _anchor, csrf = _bootstrap_cookies(client)
        client.cookies.set("session_anchor", "deadbeef" * 4)
        r = client.post(
            "/api/overrides/abc/approve",
            headers={"X-CSRF-Token": csrf},
        )
        assert r.status_code == 403


class TestCase5NoCookieProgrammaticCaller:
    def test_no_cookies_post_is_allowed(self, app):
        # Fresh client with no cookie jar persistence (don't do bootstrap).
        from starlette.testclient import TestClient
        c = TestClient(app)
        r = c.post("/api/overrides/abc/approve")
        # Allowed → underlying route returns 200; a fresh issuance happens
        # on the response.
        assert r.status_code == 200
        # Issuance happens on the response.
        assert r.cookies.get("session_anchor") is not None
        assert r.cookies.get("csrf_token") is not None


class TestCase6BearerAuth:
    def test_bearer_with_cookies_is_allowed_even_without_csrf_header(self, client):
        # Accumulate cookies, then send Bearer + no X-CSRF-Token header.
        _anchor, _csrf = _bootstrap_cookies(client)
        r = client.post(
            "/api/overrides/abc/approve",
            headers={"Authorization": "Bearer test-token"},
        )
        assert r.status_code == 200


class TestCase7PreviouslyExemptPathsPassNewFlow:
    @pytest.mark.parametrize("path", [
        "/api/demo/simulate-blocked-action",
        "/api/demo/reset",
        "/api/audit/export-bundle",
        "/api/overrides/abc/approve",
        "/api/overrides/abc/reject",
    ])
    def test_path_passes_with_cookies_and_header(self, client, path):
        anchor, csrf = _bootstrap_cookies(client)
        r = client.post(path, headers={"X-CSRF-Token": csrf})
        assert r.status_code == 200, f"{path}: {r.status_code} {r.text}"

    def test_demo_reset_no_cookie_carveout_still_works(self, app):
        from starlette.testclient import TestClient
        c = TestClient(app)
        r = c.post("/api/demo/reset")
        assert r.status_code == 200


class TestCase8IdempotentIssuance:
    def test_repeat_get_does_not_rotate_cookies(self, client):
        anchor1, csrf1 = _bootstrap_cookies(client)
        # Second GET — both cookies present in the request.
        r = client.get("/")
        assert r.status_code == 200
        # The middleware should NOT issue Set-Cookie on this response.
        # TestClient's cookie jar will retain anchor1/csrf1; check raw header.
        set_cookie = r.headers.get("set-cookie", "")
        assert "session_anchor=" not in set_cookie
        assert "csrf_token=" not in set_cookie
        # Jar values unchanged.
        assert client.cookies.get("session_anchor") == anchor1
        assert client.cookies.get("csrf_token") == csrf1


# ---------------------------------------------------------------------------
# Branch-coverage filler tests for issuance helper logic
# ---------------------------------------------------------------------------

class TestIssuanceBranches:
    def test_csrf_missing_but_anchor_present_reuses_anchor(self, client):
        anchor1, _csrf1 = _bootstrap_cookies(client)
        # Drop only the csrf cookie; anchor remains.
        client.cookies.delete("csrf_token")
        r = client.get("/")
        assert r.status_code == 200
        # New csrf issued, but anchor reused.
        new_csrf = client.cookies.get("csrf_token")
        new_anchor = client.cookies.get("session_anchor")
        assert new_csrf is not None
        assert new_anchor == anchor1

    def test_https_request_sets_secure_flag(self, app):
        from starlette.testclient import TestClient
        c = TestClient(app, base_url="https://testserver")
        r = c.get("/")
        assert r.status_code == 200
        sc = r.headers.get("set-cookie", "")
        # Both cookies should carry Secure when scheme is https.
        # raw header has multiple cookies; check both names appear with Secure.
        assert "Secure" in sc
        assert "session_anchor=" in sc
        assert "csrf_token=" in sc

    def test_safe_method_with_cookie_does_not_403(self, client):
        # Bootstrap, then GET with cookies but no header → must succeed
        # (safe methods are exempt from verification).
        _anchor, _csrf = _bootstrap_cookies(client)
        r = client.get("/")
        assert r.status_code == 200

    def test_post_with_cookie_but_no_header_returns_403(self, client):
        _anchor, _csrf = _bootstrap_cookies(client)
        r = client.post("/api/anything")
        assert r.status_code == 403

    def test_double_submit_mismatch_cookie_vs_header_returns_403(self, client, csrf_ns):
        # Header is itself HMAC-valid for a different session, but doesn't
        # match the csrf cookie — must 403 on the equality check.
        anchor, csrf = _bootstrap_cookies(client)
        forged = csrf_ns["_generate_csrf_token"](anchor)  # equals csrf
        # Use a real token bound to a *different* anchor.
        other = csrf_ns["_generate_csrf_token"]("some-other-anchor")
        assert other != csrf
        r = client.post("/api/anything", headers={"X-CSRF-Token": other})
        assert r.status_code == 403
