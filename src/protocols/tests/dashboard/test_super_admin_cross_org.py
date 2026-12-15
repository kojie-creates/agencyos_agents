"""WQ-UNI-3102 — Super admin cross-org read access tests.

Covers:
  * _handle_access_log_get: super admin sees all orgs when no org_id param
  * _handle_access_log_get: super admin scopes to specific org via ?org_id=
  * _handle_access_log_get: non-super-admin is scoped to own org_id only
  * _handle_prism_report_list: session-first auth accepted (not just X-API-Key)
  * _handle_prism_report_detail: session-first auth accepted
  * _handle_report_history: session-first auth accepted
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds
from src.protocols.runtime.audit.access_log import AccessLog


# ── Shared fake handler infrastructure ───────────────────────────────────────

class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeHandler:
    """Minimal handler stand-in wired to real server methods."""

    def __init__(
        self,
        path: str = "/api/access-log",
        query: str = "",
        session=None,
        resolved_org=None,
        request_session=None,
    ):
        self.headers = _FakeHeaders()
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._sent_headers: list = []
        self._session = session
        self._resolved_org = resolved_org
        self._request_session = request_session
        self._json_payload: Optional[dict] = None
        self._error_payload: Optional[tuple] = None
        self.path = f"{path}?{query}" if query else path
        self._parsed = urlparse(self.path)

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

    def _authenticate_session(self):
        return self._session

    def _resolve_request_org(self):
        self._request_session = self._session
        return self._resolved_org

    def _serve_error(self, status: int, payload: dict) -> None:
        self._sent_status = status
        self._error_payload = (status, payload)

    def _serve_json(self, payload: dict) -> None:
        self._sent_status = 200
        self._json_payload = payload


# Bind real handler methods
_FakeHandler._handle_access_log_get = ds.Handler._handle_access_log_get  # type: ignore[attr-defined]
_FakeHandler._handle_prism_report_list = ds.Handler._handle_prism_report_list  # type: ignore[attr-defined]
_FakeHandler._handle_prism_report_detail = ds.Handler._handle_prism_report_detail  # type: ignore[attr-defined]
_FakeHandler._handle_report_history = ds.Handler._handle_report_history  # type: ignore[attr-defined]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _write_entries(log_path: Path, entries: list[dict]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\n")


_BASE_ENTRY = {
    "log_id": "00000000-0000-0000-0000-000000000001",
    "actor_id": "user:alice",
    "timestamp": "2026-04-30T10:00:00+00:00",
    "method": "GET",
    "endpoint": "/api/monitor",
    "status_code": 200,
    "outcome": "success",
    "duration_ms": 10,
    "org_id": "org-a",
}

_SUPER_ADMIN_SESSION = ("superuser", "system", ["admin"])
_ORG_ADMIN_SESSION = ("orguser", "org-a", ["admin"])


@pytest.fixture()
def tmp_log(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, "PROJECT_ROOT", tmp_path)
    return tmp_path / "runtime_state" / "access_log.jsonl"


# ── access-log: super admin cross-org tests ───────────────────────────────────

class TestAccessLogSuperAdminScoping:

    def test_super_admin_sees_all_orgs_by_default(self, tmp_log):
        """Super admin with no ?org_id= sees entries from all orgs."""
        entry_a = dict(_BASE_ENTRY, log_id="aaa-1", org_id="org-a")
        entry_b = dict(_BASE_ENTRY, log_id="bbb-2", org_id="org-b")
        _write_entries(tmp_log, [entry_a, entry_b])

        h = _FakeHandler(session=_SUPER_ADMIN_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload["total"] == 2

    def test_super_admin_scopes_to_specific_org(self, tmp_log):
        """Super admin passing ?org_id=org-b sees only org-b entries."""
        entry_a = dict(_BASE_ENTRY, log_id="aaa-1", org_id="org-a")
        entry_b = dict(_BASE_ENTRY, log_id="bbb-2", org_id="org-b")
        _write_entries(tmp_log, [entry_a, entry_b])

        h = _FakeHandler(query="org_id=org-b", session=_SUPER_ADMIN_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload["total"] == 1
        assert h._json_payload["entries"][0]["org_id"] == "org-b"

    def test_non_super_admin_scoped_to_own_org(self, tmp_log):
        """Regular org admin only sees their own org's entries."""
        entry_a = dict(_BASE_ENTRY, log_id="aaa-1", org_id="org-a")
        entry_b = dict(_BASE_ENTRY, log_id="bbb-2", org_id="org-b")
        _write_entries(tmp_log, [entry_a, entry_b])

        h = _FakeHandler(session=_ORG_ADMIN_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload["total"] == 1
        assert h._json_payload["entries"][0]["org_id"] == "org-a"

    def test_non_super_admin_cannot_scope_via_org_id_param(self, tmp_log):
        """org_id param is ignored for non-super-admin callers."""
        entry_a = dict(_BASE_ENTRY, log_id="aaa-1", org_id="org-a")
        entry_b = dict(_BASE_ENTRY, log_id="bbb-2", org_id="org-b")
        _write_entries(tmp_log, [entry_a, entry_b])

        # Regular caller tries to read org-b — should only get org-a
        h = _FakeHandler(query="org_id=org-b", session=_ORG_ADMIN_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload["total"] == 1
        assert h._json_payload["entries"][0]["org_id"] == "org-a"

    def test_401_unauthenticated(self, tmp_log):
        """No session returns 401."""
        h = _FakeHandler(session=None)
        h._handle_access_log_get(h._parsed)
        assert h._sent_status == 401


# ── prism report list: session-first auth ─────────────────────────────────────

class _FakeOrg:
    """Minimal org stand-in."""
    def __init__(self, org_id="org-a"):
        self.org_id = org_id


class TestPrismReportListSessionAuth:

    def test_401_when_no_auth(self, tmp_path, monkeypatch):
        """No session and no API key returns 401."""
        monkeypatch.setattr(ds, "PROJECT_ROOT", tmp_path)
        h = _FakeHandler(path="/api/prism/report", resolved_org=None, session=None)
        h._handle_prism_report_list(h._parsed)
        assert h._sent_status == 401

    def test_session_auth_accepted(self, tmp_path, monkeypatch):
        """Session cookie auth (no X-API-Key) is accepted and proceeds past auth gate."""
        monkeypatch.setattr(ds, "PROJECT_ROOT", tmp_path)
        # No reports on disk — expect 404 (not 401), which proves auth passed.
        h = _FakeHandler(
            path="/api/prism/report",
            session=_SUPER_ADMIN_SESSION,
            resolved_org=_FakeOrg("system"),
        )
        h._handle_prism_report_list(h._parsed)
        # 404 means auth passed; 401 would mean auth failed
        assert h._sent_status != 401


class TestPrismReportDetailSessionAuth:

    def test_401_when_no_auth(self):
        """No auth returns 401."""
        h = _FakeHandler(path="/api/prism/report/test-id", resolved_org=None, session=None)
        h._handle_prism_report_detail(h._parsed, "test-id")
        assert h._sent_status == 401

    def test_session_auth_accepted(self, monkeypatch):
        """Session auth is accepted — proceeds past auth gate (500/404 not 401)."""
        class _FakeClient:
            def _get(self, *a, **kw):
                return []

        import unittest.mock as mock
        import tools.ticketing as _tt
        with mock.patch.object(_tt, "default_client", return_value=_FakeClient()):
            h = _FakeHandler(
                path="/api/prism/report/test-id",
                session=_SUPER_ADMIN_SESSION,
                resolved_org=_FakeOrg("system"),
            )
            h._handle_prism_report_detail(h._parsed, "test-id")
        assert h._sent_status != 401


class TestReportHistorySessionAuth:

    def test_401_when_no_auth(self):
        """No auth returns 401."""
        h = _FakeHandler(path="/api/prism/report/sys-1/history", resolved_org=None, session=None)
        h._handle_report_history(h._parsed, "sys-1")
        assert h._sent_status == 401

    def test_session_auth_accepted(self, monkeypatch):
        """Session auth is accepted — proceeds past auth gate."""
        import unittest.mock as mock
        import tools.ticketing as _tt

        class _FakeClient:
            def _get(self, *a, **kw):
                return []

        with mock.patch.object(_tt, "default_client", return_value=_FakeClient()):
            h = _FakeHandler(
                path="/api/prism/report/sys-1/history",
                session=_SUPER_ADMIN_SESSION,
                resolved_org=_FakeOrg("system"),
            )
            h._handle_report_history(h._parsed, "sys-1")
        assert h._sent_status != 401
