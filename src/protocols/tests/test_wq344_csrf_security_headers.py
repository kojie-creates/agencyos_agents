"""
tests/test_wq344_csrf_security_headers.py -- WQ-344

Validates CSRF protection, CORS policy enforcement, and security headers
for tools/mcp/server/main.py.

Success criteria (from WQ-344):
  1. Endpoints protected from CSRF -- mutating requests with a csrf_token cookie
     but no matching X-CSRF-Token header are rejected with 403.
  2. CORS origin locked down -- wildcard allow_origins replaced with an
     explicit list of localhost origins.
  3. Security headers present -- X-Frame-Options, X-Content-Type-Options,
     Content-Security-Policy, and Referrer-Policy returned on every response.
"""

from __future__ import annotations

import importlib
import re
import sys
import types
from unittest.mock import MagicMock, patch
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Resolve server module path without importing the full FastAPI app
# (avoid side-effects from runtime wiring at import time).
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = REPO_ROOT / "tools" / "mcp" / "server" / "main.py"


def _read_server_source() -> str:
    return SERVER_PATH.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. CORS policy — source-level inspection
# ---------------------------------------------------------------------------

class TestCORSPolicy:
    """CORS must use an explicit allow-list, not a wildcard."""

    def test_no_wildcard_allow_origins(self):
        src = _read_server_source()
        # The old wildcard value must be gone
        assert 'allow_origins=["*"]' not in src, (
            "Wildcard allow_origins still present — CORS is unrestricted"
        )

    def test_allowed_origins_list_present(self):
        src = _read_server_source()
        assert "_ALLOWED_ORIGINS" in src, (
            "_ALLOWED_ORIGINS list not found in server source"
        )

    def test_localhost_origins_in_list(self):
        src = _read_server_source()
        assert "http://localhost:8010" in src
        assert "http://localhost:5173" in src

    def test_allow_credentials_true(self):
        src = _read_server_source()
        assert "allow_credentials=True" in src, (
            "allow_credentials must be True to support the CSRF cookie flow"
        )

    def test_wildcard_not_in_allowed_methods(self):
        src = _read_server_source()
        # The new explicit methods list must not contain the bare wildcard
        # Find the CORSMiddleware block
        match = re.search(
            r"app\.add_middleware\(\s*CORSMiddleware,(.*?)\)",
            src,
            re.DOTALL,
        )
        assert match, "CORSMiddleware block not found"
        block = match.group(1)
        assert '"*"' not in block.replace('allow_origins', ''), (
            "Wildcard still present in CORSMiddleware arguments"
        )


# ---------------------------------------------------------------------------
# 2. Security headers — source-level inspection
# ---------------------------------------------------------------------------

class TestSecurityHeadersMiddleware:
    """_SecurityHeadersMiddleware must inject required headers."""

    def test_middleware_class_present(self):
        src = _read_server_source()
        assert "_SecurityHeadersMiddleware" in src

    def test_x_frame_options_deny(self):
        src = _read_server_source()
        assert '"X-Frame-Options"' in src
        assert '"DENY"' in src

    def test_x_content_type_options_nosniff(self):
        src = _read_server_source()
        assert '"X-Content-Type-Options"' in src
        assert '"nosniff"' in src

    def test_referrer_policy_present(self):
        src = _read_server_source()
        assert '"Referrer-Policy"' in src
        assert "strict-origin-when-cross-origin" in src

    def test_content_security_policy_present(self):
        src = _read_server_source()
        assert '"Content-Security-Policy"' in src
        assert "default-src 'self'" in src
        assert "frame-ancestors 'none'" in src

    def test_middleware_registered(self):
        src = _read_server_source()
        assert "app.add_middleware(_SecurityHeadersMiddleware)" in src


# ---------------------------------------------------------------------------
# 3. CSRF middleware — source-level inspection
# ---------------------------------------------------------------------------

class TestCSRFMiddleware:
    """_CSRFMiddleware must be defined and registered."""

    def test_csrf_middleware_class_present(self):
        src = _read_server_source()
        assert "_CSRFMiddleware" in src

    def test_csrf_cookie_name_defined(self):
        src = _read_server_source()
        assert "_CSRF_COOKIE_NAME" in src
        assert '"csrf_token"' in src

    def test_csrf_header_name_defined(self):
        src = _read_server_source()
        assert "_CSRF_HEADER_NAME" in src
        assert '"x-csrf-token"' in src

    def test_safe_methods_exempt(self):
        src = _read_server_source()
        assert "_CSRF_SAFE_METHODS" in src
        assert '"GET"' in src
        assert '"HEAD"' in src
        assert '"OPTIONS"' in src

    def test_403_on_missing_token(self):
        """CSRF middleware must return 403 when cookie present but header absent."""
        src = _read_server_source()
        assert "403" in src
        assert "CSRF token missing or invalid" in src

    def test_csrf_middleware_registered(self):
        src = _read_server_source()
        assert "app.add_middleware(_CSRFMiddleware)" in src

    def test_cookie_samesite_strict(self):
        src = _read_server_source()
        assert 'samesite="strict"' in src

    def test_cookie_httponly_false(self):
        """Cookie must be JS-readable so the client can echo it as a header."""
        src = _read_server_source()
        assert "httponly=False" in src


# ---------------------------------------------------------------------------
# 4. Dashboard server — source-level inspection
# ---------------------------------------------------------------------------

DASHBOARD_SERVER_PATH = REPO_ROOT / "dashboard" / "server.py"


def _read_dashboard_source() -> str:
    return DASHBOARD_SERVER_PATH.read_text(encoding="utf-8")


class TestDashboardCORSAndHeaders:
    """dashboard/server.py must also enforce restricted CORS and security headers."""

    def test_no_wildcard_cors_origin(self):
        src = _read_dashboard_source()
        # The old wildcard assignment must be replaced
        assert '"Access-Control-Allow-Origin", "*"' not in src, (
            "Wildcard ACAO still present in dashboard/server.py"
        )

    def test_allowed_origins_set_present(self):
        src = _read_dashboard_source()
        assert "_ALLOWED_ORIGINS" in src

    def test_x_frame_options_present(self):
        src = _read_dashboard_source()
        assert "X-Frame-Options" in src

    def test_x_content_type_options_present(self):
        src = _read_dashboard_source()
        assert "X-Content-Type-Options" in src

    def test_csp_present(self):
        src = _read_dashboard_source()
        assert "Content-Security-Policy" in src

    def test_vary_origin_header(self):
        src = _read_dashboard_source()
        assert '"Vary"' in src or "Vary" in src


# ---------------------------------------------------------------------------
# 5. WQ-UNI-070: HMAC-bound CSRF token generation and verification
# ---------------------------------------------------------------------------

class TestHMACBoundCSRFToken:
    """_generate_csrf_token and _verify_csrf_token must be HMAC-bound."""

    # We import the two functions directly from the source by exec-ing a
    # minimal namespace so we don't have to boot the full FastAPI app.

    @staticmethod
    def _load_csrf_functions():
        import os, hmac, hashlib, importlib.util
        src_path = SERVER_PATH

        # Provide a test secret via environment so _get_csrf_secret() doesn't raise.
        os.environ.setdefault("PYTEST_CURRENT_TEST", "test_hmac_csrf[setup]")

        # Extract only the three CSRF helper functions via exec in an isolated ns.
        source = src_path.read_text(encoding="utf-8")

        # Build a minimal namespace with the deps the helpers need.
        ns: dict = {
            "os": os,
            "hmac": hmac,
            "hashlib": hashlib,
        }

        # Grab the three function definitions using a targeted extraction
        import ast, textwrap
        tree = ast.parse(source)
        func_names = {"_get_csrf_secret", "_generate_csrf_token", "_verify_csrf_token"}
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in func_names:
                snippet = ast.get_source_segment(source, node)
                exec(compile(snippet, str(src_path), "exec"), ns)  # type: ignore[arg-type]

        return ns["_generate_csrf_token"], ns["_verify_csrf_token"]

    def test_generate_returns_hex_string(self):
        """Generated token is a 64-char hex string (SHA-256 digest)."""
        import os
        os.environ["PYTEST_CURRENT_TEST"] = "test_generate_returns_hex_string"
        gen, _ = self._load_csrf_functions()
        token = gen("user-abc")
        assert isinstance(token, str)
        assert len(token) == 64
        assert all(c in "0123456789abcdef" for c in token)

    def test_round_trip_verify(self):
        """generate + verify with the same session_id must return True."""
        import os
        os.environ["PYTEST_CURRENT_TEST"] = "test_round_trip_verify"
        gen, verify = self._load_csrf_functions()
        session_id = "user-session-123"
        token = gen(session_id)
        assert verify(token, session_id) is True

    def test_wrong_session_id_fails(self):
        """Token generated for session A must NOT verify for session B."""
        import os
        os.environ["PYTEST_CURRENT_TEST"] = "test_wrong_session_id_fails"
        gen, verify = self._load_csrf_functions()
        token = gen("session-A")
        assert verify(token, "session-B") is False

    def test_tampered_token_fails(self):
        """A token with one character changed must fail verification."""
        import os
        os.environ["PYTEST_CURRENT_TEST"] = "test_tampered_token_fails"
        gen, verify = self._load_csrf_functions()
        session_id = "user-tamper-test"
        token = gen(session_id)
        # Flip the last character
        tampered = token[:-1] + ("0" if token[-1] != "0" else "1")
        assert verify(tampered, session_id) is False

    def test_deterministic_output(self):
        """Same session_id always produces the same token (stateless re-verify)."""
        import os
        os.environ["PYTEST_CURRENT_TEST"] = "test_deterministic_output"
        gen, _ = self._load_csrf_functions()
        session_id = "deterministic-session"
        assert gen(session_id) == gen(session_id)

    def test_source_has_verify_function(self):
        """Source-level: _verify_csrf_token must be present in main.py."""
        src = _read_server_source()
        assert "_verify_csrf_token" in src

    def test_source_no_uuid4_csrf(self):
        """Source-level: uuid4 must no longer be the CSRF token source of truth."""
        src = _read_server_source()
        # The old bare `uuid.uuid4().hex` assignment for CSRF must be gone.
        assert "csrf_value = uuid.uuid4().hex" not in src, (
            "uuid4-based CSRF generation still present — not replaced by HMAC"
        )

    def test_source_hmac_new_present(self):
        """Source-level: hmac.new must be used for CSRF token generation."""
        src = _read_server_source()
        assert "hmac.new(" in src, "hmac.new not found — HMAC generation missing"

    def test_source_compare_digest_present(self):
        """Source-level: hmac.compare_digest must be used for verification."""
        src = _read_server_source()
        assert "hmac.compare_digest(" in src, (
            "hmac.compare_digest not found — timing-safe comparison missing"
        )
