"""WQ-UNI-3558 REQ-3558-009 (rev1) — discovery export demo labeling.

Fake-handler pattern from tests/dashboard/test_3514_export_wiring.py.
DEMO_MODE=1: JSON export hoists data_provenance + includes demo_scan;
md export opens with the DEMO DATA blockquote. DEMO_MODE=0: byte-level
absence of marker / demo_scan / warning (live path unchanged).
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import ParseResult

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
DASHBOARD_DIR = _PROJECT_ROOT / "dashboard"
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import dashboard.server as ds  # noqa: E402
import seed_data  # noqa: E402


class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeExportHandler:
    def __init__(self, query: str = "format=json", session=object()):
        self.headers = _FakeHeaders()
        self.rfile = io.BytesIO(b"")
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._session = session
        self._error_payload = None
        self._query = query
        self._last_scan = None

    def send_response(self, status):
        self._sent_status = status

    def send_header(self, k, v):
        pass

    def end_headers(self):
        pass

    def _cors(self):
        pass

    def _authenticate_session(self):
        return self._session

    def _serve_error(self, status, payload):
        self._sent_status = status
        self._error_payload = (status, payload)


_FakeExportHandler._handle_discovery_export = ds.Handler._handle_discovery_export  # type: ignore[attr-defined]


def _parsed(query: str) -> ParseResult:
    return ParseResult(
        scheme="", netloc="", path="/api/discovery/export",
        params="", query=query, fragment="",
    )


@pytest.fixture(autouse=True)
def _reset_cache():
    ds._LAST_DISCOVERY_SCAN.clear()
    yield
    ds._LAST_DISCOVERY_SCAN.clear()


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(ds, "DEMO_MODE", True)
    monkeypatch.setattr(ds, "seed_data", seed_data, raising=False)


@pytest.fixture
def demo_off(monkeypatch):
    monkeypatch.setattr(ds, "DEMO_MODE", False)


def _seed_cache():
    result = seed_data.discovery_scan_result()
    with ds._DISCOVERY_LOCK:
        ds._LAST_DISCOVERY_SCAN.clear()
        ds._LAST_DISCOVERY_SCAN.update(result)


# ── DEMO_MODE=1, cache populated ─────────────────────────────────────────

def test_demo_json_export_hoists_marker_and_includes_demo_scan(demo_on):
    _seed_cache()
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=json"))
    assert h._sent_status == 200, h._error_payload
    out = json.loads(h.wfile.getvalue())
    assert out["data_provenance"] == "demo_seed"
    assert out["demo_scan"]["data_provenance"] == "demo_seed"
    assert out["demo_scan"]["scan"]["status"] == "completed"
    # built-in scan section still driven solely by self._last_scan (None)
    assert out.get("discovery_scan") is None


def test_demo_md_export_opens_with_warning_block(demo_on):
    _seed_cache()
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=md"))
    assert h._sent_status == 200, h._error_payload
    content = h.wfile.getvalue().decode("utf-8")
    assert content.startswith("> **DEMO DATA**")
    assert "not live enforcement evidence" in content


# ── DEMO_MODE=1, cache empty (no scan yet) ───────────────────────────────

def test_demo_json_export_without_scan_still_stamped(demo_on):
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=json"))
    assert h._sent_status == 200, h._error_payload
    out = json.loads(h.wfile.getvalue())
    assert out["data_provenance"] == "demo_seed"
    assert "demo_scan" not in out


def test_demo_md_export_without_scan_still_warns(demo_on):
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=md"))
    assert h._sent_status == 200, h._error_payload
    assert h.wfile.getvalue().decode("utf-8").startswith("> **DEMO DATA**")


# ── DEMO_MODE=0 — live path unchanged ────────────────────────────────────

def test_live_json_export_has_no_marker_or_demo_scan(demo_off):
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=json"))
    assert h._sent_status == 200, h._error_payload
    raw = h.wfile.getvalue().decode("utf-8")
    out = json.loads(raw)
    assert "data_provenance" not in out
    assert "demo_scan" not in out
    assert "demo_seed" not in raw


def test_live_md_export_has_no_warning_block(demo_off):
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=md"))
    assert h._sent_status == 200, h._error_payload
    content = h.wfile.getvalue().decode("utf-8")
    assert "DEMO DATA" not in content


def test_live_json_export_byte_identical_even_with_stale_cache(demo_off):
    """A populated cache must not leak into the live export."""
    _seed_cache()
    h = _FakeExportHandler()
    h._handle_discovery_export(_parsed("format=json"))
    raw = h.wfile.getvalue().decode("utf-8")
    assert "demo_scan" not in raw
    assert "data_provenance" not in json.loads(raw)


# ── REQ-3558-011 — /api/export blanket rule (warning header helper) ─────

def test_req011_pdf_body_gains_warning_when_demo_on(demo_on):
    out = ds._demo_export_warning_html("<h1>report</h1>")
    assert out.startswith('<p style=')
    assert "DEMO DATA" in out
    assert out.endswith("<h1>report</h1>")


def test_req011_pdf_body_unchanged_when_demo_off(demo_off):
    assert ds._demo_export_warning_html("<h1>report</h1>") == "<h1>report</h1>"


# ── REQ-3558-011 — /api/export handler drives the warning into the PDF ──

class _PdfExportHandler(_FakeExportHandler):
    def __init__(self, query: str = "workflow=wf-1"):
        super().__init__(query=query)
        self.headers["X-API-Key"] = "test-key"

    def _serve_json(self, payload):
        self._sent_status = 200

    def _write_access_log(self, status):
        pass


_PdfExportHandler._handle_export = ds.Handler._handle_export  # type: ignore[attr-defined]


class _Baseline:
    workflow_name = "wf-1"
    assessed_at = "2026-07-01T00:00:00Z"
    gap_labels: list = []


class _Org:
    org_id = "org-x"
    name = "Org X"
    plan_tier = ds.PlanTier.PRO if hasattr(ds, "PlanTier") else None


@pytest.mark.parametrize("flag,expect_warning", [(True, True), (False, False)])
def test_req011_handle_export_pdf_warning(monkeypatch, flag, expect_warning):
    monkeypatch.setattr(ds, "DEMO_MODE", flag)
    monkeypatch.setattr(ds, "seed_data", seed_data, raising=False)
    monkeypatch.setattr(ds, "get_org_by_api_key", lambda key: _Org())
    monkeypatch.setattr(ds, "load_baseline", lambda org_id, wf: _Baseline())
    captured = {}

    def fake_build_pdf(context, body_html):
        captured["body_html"] = body_html
        return b"%PDF-fake"

    monkeypatch.setattr(ds, "build_pdf", fake_build_pdf)

    h = _PdfExportHandler()
    h._handle_export(_parsed("workflow=wf-1"))

    assert h._sent_status == 200, h._error_payload
    assert h.wfile.getvalue() == b"%PDF-fake"
    assert ("DEMO DATA" in captured["body_html"]) is expect_warning
