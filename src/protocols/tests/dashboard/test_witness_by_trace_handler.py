"""WQ-UNI-3548-CHILD-09b — dashboard /api/witness/by-trace handler tests.

Covers REQ-3548-CHILD-09b-010 (proxy forwarding), -011 (400 no-path-param),
-012 (placeholder removal).

Mocks urllib.request to avoid spinning up a real runtime.
"""
from __future__ import annotations

import io
import json
import socket
import threading
import time
from http.client import HTTPConnection
from unittest.mock import patch, MagicMock

import pytest

try:
    from dashboard.server import Handler
except ImportError as exc:
    pytest.fail(f"Failed to import dashboard.server: {exc}")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _ServerCtx:
    def __init__(self):
        self.port = _find_free_port()
        self.server = None
        self.thread = None

    def start(self):
        from http.server import HTTPServer
        self.server = HTTPServer(("127.0.0.1", self.port), Handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        time.sleep(0.1)

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


@pytest.fixture
def server():
    ctx = _ServerCtx()
    ctx.start()
    try:
        yield ctx
    finally:
        ctx.stop()


def _fake_org():
    return {"org_id": "org-test", "name": "Test"}


def test_placeholder_function_removed():
    """REQ-3548-CHILD-09b-012 — _handle_witness_by_trace_placeholder must
    not exist on the Handler class."""
    assert not hasattr(Handler, "_handle_witness_by_trace_placeholder")


def test_handler_method_present():
    """Real handler must replace the placeholder."""
    assert hasattr(Handler, "_handle_witness_by_trace")


class TestByTraceHandler:
    """REQ-3548-CHILD-09b-010 — dashboard proxies to runtime."""

    def test_no_path_param_returns_400_err_trace_id_required(self, server):
        # REQ-3548-CHILD-09b-011
        with patch("dashboard.server.get_org_by_api_key", return_value=_fake_org()):
            conn = HTTPConnection("127.0.0.1", server.port, timeout=5)
            conn.request("GET", "/api/witness/by-trace", headers={"X-API-Key": "k"})
            resp = conn.getresponse()
            body = resp.read()
            conn.close()
        assert resp.status == 400
        payload = json.loads(body)
        assert payload["code"] == "ERR_TRACE_ID_REQUIRED"

    def test_no_auth_returns_401(self, server):
        with patch("dashboard.server.get_org_by_api_key", return_value=None):
            conn = HTTPConnection("127.0.0.1", server.port, timeout=5)
            conn.request("GET", "/api/witness/by-trace/some_trace")
            resp = conn.getresponse()
            conn.close()
        # 401 (no session, no key)
        assert resp.status == 401

    def test_with_auth_forwards_to_runtime_and_returns_200(self, server):
        """Proxy forwards to runtime; X-API-Key header forwarded; 200 body returned verbatim."""
        runtime_payload = {
            "chain_id": "governed_action:tenant_x",
            "verified_count": 1,
            "first_break_index": None,
            "break_reason": None,
            "records": [{"sequence_no": 1, "trace_id": "trace_seed"}],
        }
        fake_resp = MagicMock()
        fake_resp.status = 200
        fake_resp.headers = {"Content-Type": "application/json"}
        fake_resp.read.return_value = json.dumps(runtime_payload).encode("utf-8")
        fake_resp.__enter__ = lambda s: s
        fake_resp.__exit__ = lambda *a: None

        captured = {"req": None}

        def fake_urlopen(req, *args, **kwargs):
            captured["req"] = req
            return fake_resp

        with patch("dashboard.server.get_org_by_api_key", return_value=_fake_org()), \
             patch("urllib.request.urlopen", side_effect=fake_urlopen):
            conn = HTTPConnection("127.0.0.1", server.port, timeout=5)
            conn.request(
                "GET",
                "/api/witness/by-trace/trace_seed",
                headers={"X-API-Key": "test-key"},
            )
            resp = conn.getresponse()
            body = resp.read()
            conn.close()

        assert resp.status == 200
        assert json.loads(body) == runtime_payload
        # X-API-Key forwarded to runtime
        assert captured["req"].headers.get("X-api-key") == "test-key"
        # URL targets the by-trace runtime endpoint
        assert "/v1/witness/chain/by-trace/trace_seed" in captured["req"].full_url

    def test_runtime_404_forwarded_verbatim(self, server):
        import urllib.error
        err_body = json.dumps({"error": "ERR_WITNESS_CHAIN_NOT_FOUND"}).encode("utf-8")
        http_err = urllib.error.HTTPError(
            url="http://runtime/v1/witness/chain/by-trace/missing",
            code=404,
            msg="Not Found",
            hdrs=None,
            fp=io.BytesIO(err_body),
        )

        with patch("dashboard.server.get_org_by_api_key", return_value=_fake_org()), \
             patch("urllib.request.urlopen", side_effect=http_err):
            conn = HTTPConnection("127.0.0.1", server.port, timeout=5)
            conn.request(
                "GET",
                "/api/witness/by-trace/missing",
                headers={"X-API-Key": "k"},
            )
            resp = conn.getresponse()
            body = resp.read()
            conn.close()

        assert resp.status == 404
        assert json.loads(body)["error"] == "ERR_WITNESS_CHAIN_NOT_FOUND"

    def test_runtime_502_on_unexpected_exception(self, server):
        with patch("dashboard.server.get_org_by_api_key", return_value=_fake_org()), \
             patch("urllib.request.urlopen", side_effect=RuntimeError("simulated")):
            conn = HTTPConnection("127.0.0.1", server.port, timeout=5)
            conn.request(
                "GET",
                "/api/witness/by-trace/trace_x",
                headers={"X-API-Key": "k"},
            )
            resp = conn.getresponse()
            body = resp.read()
            conn.close()
        assert resp.status == 502
        assert json.loads(body)["code"] == "ERR_WITNESS_BY_TRACE_PROXY_FAILED"
