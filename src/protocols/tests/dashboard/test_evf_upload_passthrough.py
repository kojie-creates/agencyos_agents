"""WQ-UNI-3026 (REOPENED) — dashboard EVF upload pass-through tests.

Covers:
  * `_pass_through_to_runtime` helper (7 cases)
  * `_handle_evf_upload`, `_handle_evf_upload_confirm`, `_handle_evf_upload_discard` shims (5 cases)

Strategy: spin a stub upstream HTTP server on an ephemeral port, point
``EVF_UPLOAD_RUNTIME_BASE_URL`` at it, drive the handler methods via a
``_FakeHandler`` that captures send_response/send_header/wfile.write calls.
"""
from __future__ import annotations

import io
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

import pytest

# Ensure project root on path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds  # noqa: E402


# ── Stub upstream FastAPI replacement ────────────────────────────────────────

class _CIDict(dict):
    """Case-insensitive dict for HTTP-header inspection in tests."""

    def __init__(self, items=()):
        super().__init__()
        for k, v in items:
            self[k] = v

    def get(self, key, default=None):
        for k, v in self.items():
            if k.lower() == key.lower():
                return v
        return default


class _StubState:
    def __init__(self) -> None:
        self.received_path: Optional[str] = None
        self.received_method: Optional[str] = None
        self.received_headers: dict = {}
        self.received_body: bytes = b""
        # Response config:
        self.response_status: int = 200
        self.response_body: bytes = b'{"ok": true}'
        self.response_ct: str = "application/json"
        self.delay_seconds: float = 0.0


def _make_stub_handler(state: _StubState):
    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # silence
            pass

        def do_POST(self):  # noqa: N802
            state.received_path = self.path
            state.received_method = "POST"
            state.received_headers = {k: v for k, v in self.headers.items()}
            length = int(self.headers.get("Content-Length", 0) or 0)
            state.received_body = self.rfile.read(length) if length else b""
            # Re-store headers via the case-insensitive accessor for tests.
            state.received_headers = _CIDict(self.headers.items())
            if state.delay_seconds:
                time.sleep(state.delay_seconds)
            self.send_response(state.response_status)
            self.send_header("Content-Type", state.response_ct)
            self.send_header("Content-Length", str(len(state.response_body)))
            self.end_headers()
            self.wfile.write(state.response_body)

    return _Handler


@pytest.fixture(autouse=True)
def _reset_fake_org():
    """Reset _FAKE_ORG before each test to prevent cross-test leakage."""
    global _FAKE_ORG
    _FAKE_ORG = None


@pytest.fixture()
def stub_upstream(monkeypatch):
    state = _StubState()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _make_stub_handler(state))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("EVF_UPLOAD_RUNTIME_BASE_URL", base)
    monkeypatch.setattr(ds, "EVF_UPLOAD_RUNTIME_BASE_URL", base)
    try:
        yield state, base
    finally:
        server.shutdown()
        server.server_close()


# ── Fake handler ─────────────────────────────────────────────────────────────

class _FakeHeaders(dict):
    def get(self, name, default=None):
        # case-insensitive
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeHandler:
    """Minimal stand-in exposing only what the helpers/shims call."""

    def __init__(self, headers: dict, body: bytes = b""):
        self.headers = _FakeHeaders(headers)
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._sent_headers: list = []
        self._error_payload: Optional[tuple] = None
        self._org: object = None  # set by tests to simulate session auth

    # methods used by the helpers / shims
    def send_response(self, status: int) -> None:
        self._sent_status = status

    def send_header(self, k: str, v: str) -> None:
        self._sent_headers.append((k, v))

    def end_headers(self) -> None:
        pass

    def _cors(self) -> None:
        pass

    def _write_access_log(self, status: int) -> None:
        pass

    def _serve_error(self, status: int, payload: dict) -> None:
        self._sent_status = status
        self._error_payload = (status, payload)
        body = json.dumps(payload).encode("utf-8")
        self.wfile.write(body)

    def _resolve_request_org(self):
        """Session-first auth gate used by the shims.

        When ``self._org`` is explicitly set (session auth), returns it.
        When X-API-Key is present (programmatic caller), falls back to
        ``get_org_by_api_key`` (which is monkeypatched by _patch_org).
        Returns None when unauthenticated.
        """
        if self._org is not None:
            return self._org
        raw_key = self.headers.get("X-API-Key", "")
        if raw_key:
            return ds.get_org_by_api_key(raw_key)
        return _FAKE_ORG


# Bind real bound methods on _FakeHandler.
_FakeHandler._pass_through_to_runtime = ds.Handler._pass_through_to_runtime  # type: ignore[attr-defined]
_FakeHandler._handle_evf_upload = ds.Handler._handle_evf_upload  # type: ignore[attr-defined]
_FakeHandler._handle_evf_upload_confirm = ds.Handler._handle_evf_upload_confirm  # type: ignore[attr-defined]
_FakeHandler._handle_evf_upload_discard = ds.Handler._handle_evf_upload_discard  # type: ignore[attr-defined]


# ── Helper-level tests ───────────────────────────────────────────────────────

def test_helper_forwards_body_bytes_verbatim(stub_upstream):
    state, base = stub_upstream
    state.response_status = 200
    state.response_body = b'{"echo": true}'
    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base=base,
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"\x89PNGRAW",
        forward_content_type="application/octet-stream",
        forward_api_key="key-X",
        read_timeout=5.0,
    )
    assert state.received_body == b"\x89PNGRAW"


def test_helper_forwards_content_type_and_api_key(stub_upstream):
    state, base = stub_upstream
    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base=base,
        upstream_path="/api/evf/upload/confirm",
        forward_body_bytes=b'{"a":1}',
        forward_content_type="application/json",
        forward_api_key="my-secret-key",
        read_timeout=5.0,
    )
    assert state.received_headers.get("Content-Type") == "application/json"
    assert state.received_headers.get("X-API-Key") == "my-secret-key"
    assert state.received_path == "/api/evf/upload/confirm"


def test_helper_surfaces_200_status_and_json_body(stub_upstream):
    state, base = stub_upstream
    state.response_status = 200
    state.response_body = b'{"upload_id": "u-1"}'
    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base=base,
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
    )
    assert h._sent_status == 200
    assert h.wfile.getvalue() == b'{"upload_id": "u-1"}'


def test_helper_surfaces_403_isolation_violation_verbatim(stub_upstream):
    state, base = stub_upstream
    state.response_status = 403
    state.response_body = b'{"error": "forbidden", "isolation_violation": true}'
    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base=base,
        upstream_path="/api/evf/upload/discard",
        forward_body_bytes=b'{}',
        forward_content_type="application/json",
        forward_api_key="k",
    )
    assert h._sent_status == 403
    # Verbatim body — not re-wrapped to ErrorSchema.
    assert h.wfile.getvalue() == b'{"error": "forbidden", "isolation_violation": true}'


def test_helper_surfaces_5xx_without_rewrap(stub_upstream):
    state, base = stub_upstream
    state.response_status = 503
    state.response_body = b'{"error": "upstream sad"}'
    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base=base,
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
    )
    # Surfaced verbatim — not remapped.
    assert h._sent_status == 503
    assert h.wfile.getvalue() == b'{"error": "upstream sad"}'


def test_helper_connection_refused_to_503(monkeypatch):
    """Simulate ConnectionRefusedError via urllib URLError(reason=...).

    OS variance (especially Windows) means a real "closed port" probe can
    surface as either refused or timeout. Patch the network call to assert
    the deterministic refused→503 contract.
    """
    import urllib.request as _u

    def _raise_refused(*a, **kw):
        import urllib.error
        raise urllib.error.URLError(ConnectionRefusedError(111, "refused"))

    monkeypatch.setattr(_u, "urlopen", _raise_refused)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://127.0.0.1:1",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 503
    assert h._error_payload is not None
    assert h._error_payload[1]["code"] == "ERR_RUNTIME_UNAVAILABLE"


def test_helper_other_url_error_to_502(monkeypatch):
    """Non-refused, non-timeout URLError → 502 ERR_RUNTIME_BAD_GATEWAY."""
    import urllib.request as _u

    def _raise_other(*a, **kw):
        import urllib.error
        raise urllib.error.URLError("dns failure or similar")

    monkeypatch.setattr(_u, "urlopen", _raise_other)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 502
    assert h._error_payload[1]["code"] == "ERR_RUNTIME_BAD_GATEWAY"


def test_helper_unexpected_exception_to_502(monkeypatch):
    """Bare unexpected Exception during transport → 502."""
    import urllib.request as _u

    def _raise_other(*a, **kw):
        raise RuntimeError("something weird")

    monkeypatch.setattr(_u, "urlopen", _raise_other)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 502
    assert h._error_payload[1]["code"] == "ERR_RUNTIME_BAD_GATEWAY"


def test_helper_socket_timeout_direct_to_504(monkeypatch):
    """A bare socket.timeout (not wrapped in URLError) → 504."""
    import urllib.request as _u

    def _raise_st(*a, **kw):
        raise socket.timeout("read timed out")

    monkeypatch.setattr(_u, "urlopen", _raise_st)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 504
    assert h._error_payload[1]["code"] == "ERR_RUNTIME_TIMEOUT"


def test_helper_timeout_to_504(stub_upstream):
    state, base = stub_upstream
    state.delay_seconds = 1.5
    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base=base,
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=0.3,
    )
    assert h._sent_status == 504
    assert h._error_payload is not None
    assert h._error_payload[1]["code"] == "ERR_RUNTIME_TIMEOUT"


# ── Per-endpoint tests ───────────────────────────────────────────────────────

class _FakeOrg:
    org_id = "org-abc"


_FAKE_ORG: object = None  # set by _patch_org to make session auth work


def _patch_org(monkeypatch, *, valid_key: str = "valid-key"):
    """Make get_org_by_api_key accept exactly ``valid_key`` and set up session auth."""
    global _FAKE_ORG
    _FAKE_ORG = _FakeOrg()

    def _lookup(raw_key: str):
        return _FakeOrg() if raw_key == valid_key else None
    monkeypatch.setattr(ds, "get_org_by_api_key", _lookup)


def test_evf_upload_happy_forwards_multipart(monkeypatch, stub_upstream):
    state, _ = stub_upstream
    state.response_status = 200
    state.response_body = b'{"upload_id": "u-7"}'
    _patch_org(monkeypatch)

    body = b"--boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"x.pdf\"\r\nContent-Type: application/pdf\r\n\r\n%PDF-1.4 fake\r\n--boundary--\r\n"
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "multipart/form-data; boundary=boundary",
            "Content-Length": str(len(body)),
        },
        body=body,
    )
    h._handle_evf_upload()
    assert h._sent_status == 200
    assert state.received_path == "/api/evf/upload"
    assert state.received_body == body
    assert state.received_headers.get("X-API-Key") == "valid-key"
    assert "multipart/form-data" in (state.received_headers.get("Content-Type") or "")


def test_evf_upload_missing_api_key_returns_401_no_upstream(monkeypatch, stub_upstream):
    state, _ = stub_upstream
    _patch_org(monkeypatch)
    h = _FakeHandler({"X-API-Key": "wrong", "Content-Length": "0"})
    h._handle_evf_upload()
    assert h._sent_status == 401
    assert h._error_payload[1]["code"] == "ERR_UNAUTHORIZED_INVALID_API_KEY"
    assert state.received_path is None  # upstream NOT reached


def test_evf_upload_oversize_returns_413_no_upstream(monkeypatch, stub_upstream):
    state, _ = stub_upstream
    _patch_org(monkeypatch)
    too_big = ds.EVF_UPLOAD_MAX_BYTES + 1
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "multipart/form-data; boundary=b",
            "Content-Length": str(too_big),
        },
        body=b"",  # rfile read won't actually be invoked because we reject on header
    )
    h._handle_evf_upload()
    assert h._sent_status == 413
    assert h._error_payload[1]["code"] == "ERR_PAYLOAD_TOO_LARGE"
    assert state.received_path is None  # upstream NOT reached


def test_evf_upload_confirm_happy_json_passthrough(monkeypatch, stub_upstream):
    state, _ = stub_upstream
    state.response_status = 200
    state.response_body = b'{"submission_id": "s-1", "intake_session_id": "i-1"}'
    _patch_org(monkeypatch)

    body = json.dumps({"upload_id": "u-1", "wq_session_id": "w-1", "confirmed_by_practitioner": True}).encode()
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
        },
        body=body,
    )
    h._handle_evf_upload_confirm()
    assert h._sent_status == 200
    assert state.received_path == "/api/evf/upload/confirm"
    assert json.loads(state.received_body) == json.loads(body)
    assert state.received_headers.get("Content-Type") == "application/json"


def test_evf_upload_discard_happy_and_cross_org_403_verbatim(monkeypatch, stub_upstream):
    state, _ = stub_upstream
    state.response_status = 403
    state.response_body = b'{"error": "forbidden"}'
    _patch_org(monkeypatch)

    body = json.dumps({"upload_id": "u-1", "object_key": "k", "wq_session_id": "w", "reason": "practitioner_discarded", "org_id": "other-org"}).encode()
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
        },
        body=body,
    )
    h._handle_evf_upload_discard()
    assert h._sent_status == 403
    assert h.wfile.getvalue() == b'{"error": "forbidden"}'
    assert state.received_path == "/api/evf/upload/discard"


# ── Auth gate also covers confirm + discard (parametrized cheap coverage) ────

@pytest.mark.parametrize(
    "method_name,path",
    [
        ("_handle_evf_upload_confirm", "/api/evf/upload/confirm"),
        ("_handle_evf_upload_discard", "/api/evf/upload/discard"),
    ],
)
def test_confirm_discard_missing_api_key_returns_401(monkeypatch, stub_upstream, method_name, path):
    state, _ = stub_upstream
    _patch_org(monkeypatch)
    h = _FakeHandler({"X-API-Key": "wrong", "Content-Length": "0"})
    getattr(h, method_name)()
    assert h._sent_status == 401
    assert state.received_path is None


@pytest.mark.parametrize(
    "method_name",
    ["_handle_evf_upload_confirm", "_handle_evf_upload_discard"],
)
def test_confirm_discard_oversize_returns_413(monkeypatch, stub_upstream, method_name):
    state, _ = stub_upstream
    _patch_org(monkeypatch)
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "application/json",
            "Content-Length": str(ds.EVF_UPLOAD_MAX_BYTES + 1),
        },
        body=b"",
    )
    getattr(h, method_name)()
    assert h._sent_status == 413
    assert state.received_path is None


def test_helper_http_error_with_failing_read_and_headers(monkeypatch):
    """HTTPError where .read() and .headers.get() both raise → defensive defaults."""
    import urllib.request as _u
    import urllib.error

    class _BadHeaders:
        def get(self, *a, **kw):
            raise RuntimeError("bad headers")

    class _BadHTTPError(urllib.error.HTTPError):
        def __init__(self):
            self.code = 500
            self.headers = _BadHeaders()

        def read(self):
            raise RuntimeError("bad body")

    def _raise(*a, **kw):
        raise _BadHTTPError()

    monkeypatch.setattr(_u, "urlopen", _raise)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    # Even with broken HTTPError, the helper surfaces upstream code (500) and
    # defaults: empty body + application/json.
    assert h._sent_status == 500


def test_helper_url_error_wrapping_socket_timeout_to_504(monkeypatch):
    """URLError whose reason IS socket.timeout → 504 (the wrapping path)."""
    import urllib.request as _u

    def _raise(*a, **kw):
        import urllib.error
        raise urllib.error.URLError(socket.timeout("read timed out"))

    monkeypatch.setattr(_u, "urlopen", _raise)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 504
    assert h._error_payload[1]["code"] == "ERR_RUNTIME_TIMEOUT"


@pytest.mark.parametrize(
    "method_name",
    ["_handle_evf_upload", "_handle_evf_upload_confirm", "_handle_evf_upload_discard"],
)
def test_invalid_content_length_treated_as_zero(monkeypatch, stub_upstream, method_name):
    state, _ = stub_upstream
    state.response_status = 200
    state.response_body = b"{}"
    _patch_org(monkeypatch)
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "application/json",
            "Content-Length": "not-a-number",
        },
        body=b"",
    )
    getattr(h, method_name)()
    assert h._sent_status == 200
    assert state.received_body == b""


def test_evf_upload_post_read_oversize_returns_413(monkeypatch, stub_upstream):
    """Body actually read exceeds cap (header-claimed length lied) → 413."""
    state, _ = stub_upstream
    _patch_org(monkeypatch)

    too_big = ds.EVF_UPLOAD_MAX_BYTES + 1
    big_body = b"a" * too_big
    # Lie about Content-Length to bypass header gate; body exceeds cap.
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "multipart/form-data; boundary=b",
            # Header value within cap so first gate passes; rfile delivers more.
            "Content-Length": str(ds.EVF_UPLOAD_MAX_BYTES),
        },
        body=big_body,
    )
    # Force the rfile.read(length) to return more than length by patching read.
    real_rfile = h.rfile
    class _OverRead:
        def read(self, n):
            return big_body  # always returns oversize regardless of n
    h.rfile = _OverRead()
    h._handle_evf_upload()
    assert h._sent_status == 413
    assert h._error_payload[1]["code"] == "ERR_PAYLOAD_TOO_LARGE"
    assert state.received_path is None


def test_evf_upload_invalid_content_length_header_treated_as_zero(monkeypatch, stub_upstream):
    state, _ = stub_upstream
    state.response_status = 200
    state.response_body = b"{}"
    _patch_org(monkeypatch)
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "multipart/form-data; boundary=b",
            "Content-Length": "not-a-number",
        },
        body=b"",
    )
    h._handle_evf_upload()
    assert h._sent_status == 200
    assert state.received_body == b""


# ── Session auth tests ──────────────────────────────────────────────────────


def _require_api_key_only(monkeypatch):
    """Override _resolve_request_org to always fail — forces X-API-Key path.

    Used by session-auth-negative tests to ensure ``_resolve_request_org``
    returns ``None`` (simulating no active session and no valid X-API-Key).
    """
    def _no_auth(self_):
        self_._org = None
        return None
    monkeypatch.setattr(_FakeHandler, "_resolve_request_org", _no_auth)


def test_evf_upload_no_auth_returns_401(monkeypatch, stub_upstream):
    """No session, no X-API-Key → 401."""
    state, _ = stub_upstream
    _require_api_key_only(monkeypatch)
    h = _FakeHandler({"Content-Length": "0"})
    h._handle_evf_upload()
    assert h._sent_status == 401
    assert state.received_path is None


@pytest.mark.parametrize(
    "method_name",
    ["_handle_evf_upload_confirm", "_handle_evf_upload_discard"],
)
def test_confirm_discard_session_auth_legacy_fallback_when_secret_unset(monkeypatch, stub_upstream, method_name):
    """Phase-1 fallback covers confirm + discard handlers too."""
    state, _ = stub_upstream
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "")
    state.response_status = 200
    state.response_body = b"{}"
    h = _FakeHandler(
        {"Content-Type": "application/json", "Content-Length": "0"},
        body=b"{}",
    )
    h._org = _FakeOrg()
    getattr(h, method_name)()
    assert h._sent_status == 200
    assert state.received_headers.get("X-API-Key") == ds._EVF_UPLOAD_INTERNAL_KEY
    assert state.received_headers.get("X-Service-Trust") is None


def test_evf_upload_session_auth_legacy_fallback_when_secret_unset(monkeypatch, stub_upstream):
    """Phase-1 fallback (architect §5): when EVF_UPLOAD_TRUST_SECRET is unset,
    the dashboard still forwards the legacy loopback X-API-Key so a partial
    deploy cannot break the dev-loop. WQ-UNI-3039 trust-token path is the
    forward-going contract; the legacy fallback is removed in a follow-up
    ticket."""
    state, base = stub_upstream
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "")
    state.response_status = 200
    state.response_body = b'{"upload_id": "u-session"}'
    h = _FakeHandler(
        {
            "Content-Type": "multipart/form-data; boundary=b",
            "Content-Length": "0",
        },
        body=b"--boundary\r\n--boundary--\r\n",
    )
    h._org = _FakeOrg()
    h._handle_evf_upload()
    assert h._sent_status == 200
    assert state.received_headers.get("X-API-Key") == ds._EVF_UPLOAD_INTERNAL_KEY
    # No trust headers minted in fallback path.
    assert state.received_headers.get("X-Service-Trust") is None
    assert state.received_headers.get("X-Original-Org-Id") is None


def test_evf_upload_session_auth_mints_trust_token(monkeypatch, stub_upstream):
    """WQ-UNI-3039 — session-authenticated upload mints a per-request
    trust token asserting the session-resolved org_id. The legacy
    loopback X-API-Key is NOT forwarded in this path."""
    state, base = stub_upstream
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "x" * 32)
    state.response_status = 200
    state.response_body = b'{"upload_id": "u-session"}'
    h = _FakeHandler(
        {
            "Content-Type": "multipart/form-data; boundary=b",
            "Content-Length": "0",
        },
        body=b"--boundary\r\n--boundary--\r\n",
    )
    h._org = _FakeOrg()  # org_id == "org-abc"
    h._handle_evf_upload()
    assert h._sent_status == 200
    # Trust headers present and asserting the session-resolved org.
    tok = state.received_headers.get("X-Service-Trust")
    assert tok is not None and tok.startswith("v1.")
    assert state.received_headers.get("X-Original-Org-Id") == "org-abc"
    # No X-API-Key forwarded on the trust-token path.
    assert state.received_headers.get("X-API-Key") is None


def test_evf_upload_confirm_session_auth_mints_trust_token(monkeypatch, stub_upstream):
    state, base = stub_upstream
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "x" * 32)
    state.response_status = 200
    state.response_body = b'{"submission_id": "s-1"}'
    h = _FakeHandler(
        {"Content-Type": "application/json", "Content-Length": "0"},
        body=b"{}",
    )
    h._org = _FakeOrg()
    h._handle_evf_upload_confirm()
    assert h._sent_status == 200
    assert state.received_headers.get("X-Service-Trust") is not None
    assert state.received_headers.get("X-Original-Org-Id") == "org-abc"
    assert state.received_headers.get("X-API-Key") is None


def test_evf_upload_discard_session_auth_mints_trust_token(monkeypatch, stub_upstream):
    state, base = stub_upstream
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "x" * 32)
    state.response_status = 200
    state.response_body = b'{"discarded": true}'
    h = _FakeHandler(
        {"Content-Type": "application/json", "Content-Length": "0"},
        body=b"{}",
    )
    h._org = _FakeOrg()
    h._handle_evf_upload_discard()
    assert h._sent_status == 200
    assert state.received_headers.get("X-Service-Trust") is not None
    assert state.received_headers.get("X-Original-Org-Id") == "org-abc"
    assert state.received_headers.get("X-API-Key") is None


def test_evf_upload_sdk_caller_passes_through_x_api_key_unchanged(monkeypatch, stub_upstream):
    """SDK direct caller (X-API-Key inbound) — dashboard MUST forward the
    raw key unchanged and NOT mint a trust token (architect §3 'must not
    mint a trust token; forward the raw X-API-Key unchanged')."""
    state, base = stub_upstream
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "x" * 32)
    _patch_org(monkeypatch)
    state.response_status = 200
    state.response_body = b"{}"
    h = _FakeHandler(
        {
            "X-API-Key": "valid-key",
            "Content-Type": "multipart/form-data; boundary=b",
            "Content-Length": "0",
        },
        body=b"--boundary\r\n--boundary--\r\n",
    )
    h._handle_evf_upload()
    assert h._sent_status == 200
    assert state.received_headers.get("X-API-Key") == "valid-key"
    assert state.received_headers.get("X-Service-Trust") is None
    assert state.received_headers.get("X-Original-Org-Id") is None


def test_mint_service_trust_helper_unset_secret_raises():
    import os as _os
    saved = _os.environ.pop("EVF_UPLOAD_TRUST_SECRET", None)
    try:
        # Reload module to pick up env. Easier: monkeypatch the constant.
        original = ds._EVF_UPLOAD_TRUST_SECRET
        ds._EVF_UPLOAD_TRUST_SECRET = ""
        try:
            with pytest.raises(RuntimeError):
                ds._mint_service_trust("org-X", "submit")
        finally:
            ds._EVF_UPLOAD_TRUST_SECRET = original
    finally:
        if saved is not None:
            _os.environ["EVF_UPLOAD_TRUST_SECRET"] = saved


def test_mint_service_trust_helper_returns_token_pair(monkeypatch):
    monkeypatch.setattr(ds, "_EVF_UPLOAD_TRUST_SECRET", "secret-32-bytes-padded-padded-padded")
    tok, org = ds._mint_service_trust("org-X", "submit")
    assert tok.startswith("v1.")
    assert org == "org-X"


def test_internal_mtls_context_unset_returns_none(monkeypatch):
    monkeypatch.setattr(ds, "_OBEXGATE_INTERNAL_CA_BUNDLE", "")
    monkeypatch.setattr(ds, "_OBEXGATE_DASHBOARD_CLIENT_CERT", "")
    monkeypatch.setattr(ds, "_OBEXGATE_DASHBOARD_CLIENT_KEY", "")
    assert ds._internal_mtls_context() is None


def test_internal_mtls_context_when_set_builds_ssl_context(monkeypatch):
    """When all four env vars are set, the helper builds an SSLContext via
    ``ssl.create_default_context`` + ``load_cert_chain``. Mock the ssl
    module so we don't need actual cert files on disk."""
    monkeypatch.setattr(ds, "_OBEXGATE_INTERNAL_CA_BUNDLE", "/tmp/ca.pem")
    monkeypatch.setattr(ds, "_OBEXGATE_DASHBOARD_CLIENT_CERT", "/tmp/client.pem")
    monkeypatch.setattr(ds, "_OBEXGATE_DASHBOARD_CLIENT_KEY", "/tmp/client.key")

    captured = {}

    class _FakeCtx:
        def load_cert_chain(self, certfile, keyfile):
            captured["certfile"] = certfile
            captured["keyfile"] = keyfile

    def _fake_create(cafile):
        captured["cafile"] = cafile
        return _FakeCtx()

    import ssl as _ssl
    monkeypatch.setattr(_ssl, "create_default_context", _fake_create)
    ctx = ds._internal_mtls_context()
    assert isinstance(ctx, _FakeCtx)
    assert captured == {
        "cafile": "/tmp/ca.pem",
        "certfile": "/tmp/client.pem",
        "keyfile": "/tmp/client.key",
    }


def test_helper_ssl_error_maps_to_502_mtls_required(monkeypatch):
    """ssl.SSLError raised directly during transport → 502 ERR_MTLS_REQUIRED."""
    import ssl
    import urllib.request as _u

    def _raise_ssl(*a, **kw):
        raise ssl.SSLError("CERTIFICATE_VERIFY_FAILED")

    monkeypatch.setattr(_u, "urlopen", _raise_ssl)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 502
    assert h._error_payload[1]["code"] == "ERR_MTLS_REQUIRED"


def test_helper_url_error_wrapping_ssl_error_maps_to_502_mtls_required(monkeypatch):
    """URLError(reason=ssl.SSLError) → 502 ERR_MTLS_REQUIRED."""
    import ssl
    import urllib.error
    import urllib.request as _u

    def _raise(*a, **kw):
        raise urllib.error.URLError(ssl.SSLError("handshake failed"))

    monkeypatch.setattr(_u, "urlopen", _raise)

    h = _FakeHandler({})
    h._pass_through_to_runtime(
        upstream_base="http://nowhere.invalid",
        upstream_path="/api/evf/upload",
        forward_body_bytes=b"x",
        forward_content_type="application/json",
        forward_api_key="k",
        read_timeout=2.0,
    )
    assert h._sent_status == 502
    assert h._error_payload[1]["code"] == "ERR_MTLS_REQUIRED"
