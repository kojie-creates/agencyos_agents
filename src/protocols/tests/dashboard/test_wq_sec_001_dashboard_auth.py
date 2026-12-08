"""
WQ-SEC-001 Phase 1 — Dashboard API route auth gap tests.

Run with: pytest tests/dashboard/test_wq_sec_001_dashboard_auth.py -v --no-cov -s

Tests P0 critical auth gaps:
  - Protected dashboard API routes return 401 without session/API key

Uses the dashboard server's Handler directly via HTTP.
Function-scoped server avoids cross-test state pollution.
"""

import pytest
import json
import socket
import threading
import time
from http.client import HTTPConnection, HTTPException as HTTPClientException
from urllib.parse import urlparse

try:
    from dashboard.server import Handler
except ImportError as exc:
    pytest.fail(f"Failed to import dashboard.server Handler: {exc}")


# ---------------------------------------------------------------------------
# Test server runner
# ---------------------------------------------------------------------------

def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _TestServer:
    """Tiny HTTP server that runs Handler in a thread."""

    def __init__(self):
        self.port = find_free_port()
        self.server = None
        self.thread = None

    def start(self):
        from http.server import HTTPServer
        self.server = HTTPServer(("127.0.0.1", self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        time.sleep(0.1)

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.server = None

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"


@pytest.fixture
def test_server():
    srv = _TestServer()
    srv.start()
    yield srv
    srv.stop()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def raw_get(path: str, server: _TestServer, headers: dict | None = None) -> tuple[int, str]:
    """Make a raw HTTP GET, return (status_code, body)."""
    conn = HTTPConnection("127.0.0.1", server.port, timeout=10)
    try:
        conn.request("GET", path, headers=headers or {})
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return 0, str(e)
    finally:
        conn.close()


def raw_post(path: str, server: _TestServer, body: bytes = b"", headers: dict | None = None) -> tuple[int, str]:
    """Make a raw HTTP POST, return (status_code, body)."""
    conn = HTTPConnection("127.0.0.1", server.port, timeout=10)
    h = dict(headers or {})
    h.setdefault("Content-Type", "application/json")
    try:
        conn.request("POST", path, body=body, headers=h)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return 0, str(e)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Routes confirmed to need auth — these should return 401
# ---------------------------------------------------------------------------

NEW_PROTECTED_GET_ROUTES = [
    "/api/rules/conflicts",
    "/api/kill-switch/status",
    "/api/engagement/list",
    "/api/compliance/frameworks",
    "/api/compliance/decisions",
    "/api/compliance/exceptions",
    "/api/compliance/enforcement/status",
]


@pytest.mark.parametrize("path", NEW_PROTECTED_GET_ROUTES)
def test_protected_get_route_returns_401_without_auth(test_server, path) -> None:
    """GET {path} must return 401 when no session cookie and no X-API-Key."""
    status, body = raw_get(path, test_server)
    assert status == 401, f"Expected 401 for GET {path}, got {status}: {body[:300]}"


# ---------------------------------------------------------------------------
# Routes confirmed as already protected — smoke test
# ---------------------------------------------------------------------------

ALREADY_PROTECTED_GET = ["/api/monitor", "/api/control-plane"]


@pytest.mark.parametrize("path", ALREADY_PROTECTED_GET)
def test_already_protected_get_route(test_server, path) -> None:
    """GET {path} already returns 401 — regression smoke."""
    status, body = raw_get(path, test_server)
    assert status == 401, f"Expected 401 for GET {path}, got {status}"


# ---------------------------------------------------------------------------
# Audit bundles dispatch (fixed in WQ-SEC-001 Unit 5)
# ---------------------------------------------------------------------------

def test_audit_bundles_get_no_longer_404(test_server) -> None:
    """GET /api/audit/bundles should not 404 after parsed.method fix."""
    status, body = raw_get("/api/audit/bundles", test_server)
    # After fix, should not 404; may be 200 (live data) or 500 (missing deps)
    # but NOT 404 which means dispatch error
    assert status != 404, f"GET /api/audit/bundles still 404 after fix: {body[:200]}"


# ---------------------------------------------------------------------------
# Stripe webhook dispatch
# ---------------------------------------------------------------------------

def test_stripe_webhook_dispatches(test_server) -> None:
    """POST /api/stripe-webhook must dispatch without 404."""
    status, body = raw_post(
        "/api/stripe-webhook",
        test_server,
        body=json.dumps({"type": "checkout.session.completed"}).encode(),
    )
    assert status != 404, f"POST /api/stripe-webhook returned 404: {body[:200]}"