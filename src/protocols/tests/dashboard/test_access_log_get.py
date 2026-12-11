"""WQ-UNI-3100 — GET /api/access-log route handler tests.

Covers:
  * 200 with entries returned for authenticated requests
  * 401 for unauthenticated requests (no session)
  * Filter params narrow results correctly
  * Empty log file returns {"entries": [], "total": 0}
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds
from src.protocols.runtime.audit.access_log import AccessLog


# ── Fake Handler ─────────────────────────────────────────────────────────────

class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeHandler:
    """Minimal stand-in that exercises _handle_access_log_get."""

    def __init__(self, query_string: str = "", session=None):
        self.headers = _FakeHeaders()
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._sent_headers: list = []
        self._session = session  # None = unauthenticated
        self._json_payload: Optional[dict] = None
        self._error_payload: Optional[tuple] = None
        # parsed attribute used by handler
        self._parsed = urlparse(f"/api/access-log?{query_string}")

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

    def _serve_error(self, status: int, payload: dict) -> None:
        self._sent_status = status
        self._error_payload = (status, payload)

    def _serve_json(self, payload: dict) -> None:
        self._sent_status = 200
        self._json_payload = payload


# Bind the real method under test onto _FakeHandler
_FakeHandler._handle_access_log_get = ds.Handler._handle_access_log_get  # type: ignore[attr-defined]


# ── Fixtures ─────────────────────────────────────────────────────────────────

_FAKE_SESSION = ("user-1", "org-1")


@pytest.fixture()
def tmp_log(tmp_path, monkeypatch):
    """Patch PROJECT_ROOT so AccessLog reads from a temp dir."""
    monkeypatch.setattr(ds, "PROJECT_ROOT", tmp_path)
    return tmp_path / "runtime_state" / "access_log.jsonl"


def _write_entries(log_path: Path, entries: list[dict]) -> None:
    """Write raw JSONL entries to the log file."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\n")


_ENTRY_DEFAULTS = {
    "log_id": "aaaaaaaa-0000-0000-0000-000000000001",
    "actor_id": "user:user-1",
    "timestamp": "2026-04-30T10:00:00+00:00",
    "method": "GET",
    "endpoint": "/api/agents",
    "status_code": 200,
    "outcome": "success",
    "duration_ms": 15,
    "org_id": "org-1",
}


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestAccessLogGet:

    def test_200_with_entries_authenticated(self, tmp_log):
        """Authenticated request returns 200 with entries and total."""
        _write_entries(tmp_log, [_ENTRY_DEFAULTS])

        h = _FakeHandler(session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload is not None
        assert h._json_payload["total"] == 1
        entries = h._json_payload["entries"]
        assert len(entries) == 1
        assert entries[0]["log_id"] == _ENTRY_DEFAULTS["log_id"]
        assert entries[0]["outcome"] == "success"

    def test_401_unauthenticated(self, tmp_log):
        """Request with no session returns 401 ERR_UNAUTHORIZED."""
        _write_entries(tmp_log, [_ENTRY_DEFAULTS])

        h = _FakeHandler(session=None)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 401
        assert h._error_payload is not None
        assert h._error_payload[1]["code"] == "ERR_UNAUTHORIZED"

    def test_filter_outcome_narrows_results(self, tmp_log):
        """Passing outcome filter returns only matching entries."""
        success_entry = dict(_ENTRY_DEFAULTS, log_id="aaa-1", outcome="success")
        error_entry = dict(
            _ENTRY_DEFAULTS,
            log_id="bbb-2",
            outcome="error",
            status_code=500,
        )
        _write_entries(tmp_log, [success_entry, error_entry])

        h = _FakeHandler(query_string="outcome=error", session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload["total"] == 1
        assert h._json_payload["entries"][0]["outcome"] == "error"

    def test_empty_log_returns_zero_total(self, tmp_log):
        """When the log file does not exist, total is 0 and entries is []."""
        # tmp_log path does not exist yet — no entries written
        h = _FakeHandler(session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._sent_status == 200
        assert h._json_payload["total"] == 0
        assert h._json_payload["entries"] == []

    def test_actor_id_filter_narrows_results(self, tmp_log):
        """actor_id filter returns only entries matching that actor."""
        entry_a = dict(_ENTRY_DEFAULTS, log_id="aaa-1", actor_id="user:alice")
        entry_b = dict(_ENTRY_DEFAULTS, log_id="bbb-2", actor_id="user:bob")
        _write_entries(tmp_log, [entry_a, entry_b])

        h = _FakeHandler(query_string="actor_id=user%3Aalice", session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._json_payload["total"] == 1
        assert h._json_payload["entries"][0]["actor_id"] == "user:alice"

    def test_limit_and_offset_pagination(self, tmp_log):
        """limit and offset correctly paginate results; total reflects pre-slice count."""
        entries = [
            dict(_ENTRY_DEFAULTS, log_id=f"id-{i:04d}", timestamp=f"2026-04-30T10:00:{i:02d}+00:00")
            for i in range(5)
        ]
        _write_entries(tmp_log, entries)

        h = _FakeHandler(query_string="limit=2&offset=1", session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        assert h._json_payload["total"] == 5
        assert len(h._json_payload["entries"]) == 2

    def test_response_shape_matches_access_log_response(self, tmp_log):
        """Response contains exactly 'entries' and 'total' keys."""
        h = _FakeHandler(session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        keys = set(h._json_payload.keys())
        assert keys == {"entries", "total"}

    def test_entry_fields_match_access_log_entry_shape(self, tmp_log):
        """Each entry contains all expected AccessLogEntry fields."""
        _write_entries(tmp_log, [_ENTRY_DEFAULTS])

        h = _FakeHandler(session=_FAKE_SESSION)
        h._handle_access_log_get(h._parsed)

        entry = h._json_payload["entries"][0]
        expected_fields = {
            "log_id", "actor_id", "timestamp", "method",
            "endpoint", "status_code", "outcome", "duration_ms", "org_id",
        }
        assert expected_fields.issubset(set(entry.keys()))
