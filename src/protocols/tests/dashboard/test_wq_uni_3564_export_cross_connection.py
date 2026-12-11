"""WQ-UNI-3564 REQ-3564-006 — /api/discovery/export cross-connection regression.

Reproduces the WQ-UNI-3559 break: a scan on handler instance A must be
visible to an export on a FRESH handler instance B (http.server builds a
new handler per connection). Fake-handler pattern from
tests/dashboard/test_3514_export_wiring.py.

Cases:
  1. DEMO_MODE=0, cross-connection scan -> export (primary regression, red-first)
  2. DEMO_MODE=0, no scan at all -> discovery_scan null (honest empty state)
  3. DEMO_MODE=1 -> 3558 rev1 behavior byte-for-byte; typed global never set
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock, patch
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


# ---------------------------------------------------------------------------
# Fake handler (pattern from test_3514_export_wiring.py:34-77)
# ---------------------------------------------------------------------------

class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeExportHandler:
    """Handler for exercising discovery scan + export routes.

    Deliberately does NOT pre-set ``_last_scan``: a fresh instance mimics
    a fresh HTTP connection (new handler per connection).
    """

    def __init__(self, body: bytes = b"", session=object()):
        self.headers = _FakeHeaders()
        if body:
            self.headers["Content-Length"] = str(len(body))
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._session = session
        self._json_payload: Optional[dict] = None
        self._error_payload: Optional[tuple] = None

    def send_response(self, status: int) -> None:
        self._sent_status = status

    def send_header(self, k: str, v: str) -> None:
        pass

    def end_headers(self) -> None:
        pass

    def _cors(self) -> None:
        pass

    def _authenticate_session(self):
        return self._session

    def _serve_error(self, status: int, payload: dict) -> None:
        self._sent_status = status
        self._error_payload = (status, payload)

    def _serve_json(self, payload: dict) -> None:
        self._sent_status = 200
        self._json_payload = payload


_FakeExportHandler._handle_discovery_scan = ds.Handler._handle_discovery_scan  # type: ignore[attr-defined]
_FakeExportHandler._handle_discovery_export = ds.Handler._handle_discovery_export  # type: ignore[attr-defined]


def _parsed(query: str) -> ParseResult:
    return ParseResult(
        scheme="", netloc="", path="/api/discovery/export",
        params="", query=query, fragment="",
    )


# ---------------------------------------------------------------------------
# Fixtures (REQ-3564-007: reset BOTH discovery globals)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _reset_discovery_globals():
    ds._LAST_DISCOVERY_SCAN.clear()
    ds._LAST_DISCOVERY_SCAN_RESULT = None
    yield
    ds._LAST_DISCOVERY_SCAN.clear()
    ds._LAST_DISCOVERY_SCAN_RESULT = None


@pytest.fixture
def demo_off(monkeypatch):
    monkeypatch.setattr(ds, "DEMO_MODE", False)


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(ds, "DEMO_MODE", True)
    monkeypatch.setattr(ds, "seed_data", seed_data, raising=False)


def _make_mock_scan_result():
    """Minimal ScanResult mimicking a real live scan (3514 factory)."""
    from src.protocols.runtime.discovery.schema import (
        AgentRiskLevel,
        DiscoveredAgent,
        RiskClassification,
        ScanResult,
        ScanSummary,
    )

    agent = DiscoveredAgent(
        agent_id="agent-1",
        agent_name="TestAgent",
        agent_type="llm",
        discovered_at="2026-05-21T00:00:00Z",
        source_provider="ollama",
        endpoint="http://localhost:11434",
        metadata={},
        source_label="live_lan",
    )
    classification = RiskClassification(
        agent_id="agent-1",
        risk_level=AgentRiskLevel.HIGH,
        risk_score=0.85,
        risk_factors=("ungoverned",),
        recommended_action="Register and govern",
        auto_register_witness=True,
    )
    summary = ScanSummary(
        total_agents_found=1,
        critical_count=0,
        high_count=1,
        medium_count=0,
        low_count=0,
        already_registered_count=0,
        new_ungoverned_count=1,
    )
    return ScanResult(
        scan_id="scan-test-001",
        environment_id="env-test",
        scanned_at="2026-05-21T00:00:00Z",
        providers_used=("ollama",),
        discovered_agents=(agent,),
        risk_classifications=(classification,),
        summary=summary,
        source_label="live_lan",
        provider_statuses={"ollama": "active"},
    )


def _run_live_scan(handler: "_FakeExportHandler") -> None:
    mock_scan = _make_mock_scan_result()
    with patch("runtime.discovery.run_scan", return_value=mock_scan), \
         patch("runtime.discovery.format_report", return_value=MagicMock()), \
         patch("runtime.discovery.witness_bridge.WitnessBridge") as mock_bridge_cls, \
         patch("dashboard.server._broadcast_sse"):
        mock_bridge_cls.return_value.process_scan_result.return_value = []
        handler._handle_discovery_scan()
    assert handler._sent_status == 200


# ---------------------------------------------------------------------------
# Case 1 — DEMO_MODE=0, cross-connection (the WQ-UNI-3559 break)
# ---------------------------------------------------------------------------

def test_export_on_fresh_handler_after_scan_includes_scan(demo_off):
    """Scan on handler A, export on FRESH handler B -> scan is present."""
    body = json.dumps({"environment_id": "env-test"}).encode()
    handler_a = _FakeExportHandler(body=body)
    _run_live_scan(handler_a)

    # Fresh instance — never touched by the scan (new connection).
    handler_b = _FakeExportHandler()
    handler_b._handle_discovery_export(_parsed("format=json"))

    assert handler_b._sent_status == 200, handler_b._error_payload
    output = json.loads(handler_b.wfile.getvalue())
    discovery_scan = output.get("discovery_scan")
    assert discovery_scan is not None, (
        "discovery_scan must not be null on a fresh connection after a scan"
    )
    assert discovery_scan["scan_id"] == "scan-test-001"
    assert output["findings_summary"]["scan_available"] is True


# ---------------------------------------------------------------------------
# Case 2 — DEMO_MODE=0, no scan at all (honest empty state preserved)
# ---------------------------------------------------------------------------

def test_export_without_any_scan_returns_null_discovery_scan(demo_off):
    handler = _FakeExportHandler()
    handler._handle_discovery_export(_parsed("format=json"))

    assert handler._sent_status == 200, handler._error_payload
    output = json.loads(handler.wfile.getvalue())
    assert output.get("discovery_scan") is None, (
        "discovery_scan must be null when no scan has been run"
    )
    assert output["findings_summary"]["scan_available"] is False


# ---------------------------------------------------------------------------
# Case 3 — DEMO_MODE=1 (WQ-UNI-3558 rev1 behavior byte-for-byte)
# ---------------------------------------------------------------------------

def test_demo_scan_then_fresh_export_json_preserves_3558_shape(demo_on):
    handler_a = _FakeExportHandler()
    with patch("dashboard.server._broadcast_sse"):
        handler_a._handle_discovery_scan()
    assert handler_a._sent_status == 200

    # Demo path must never set the typed global.
    assert ds._LAST_DISCOVERY_SCAN_RESULT is None

    handler_b = _FakeExportHandler()
    handler_b._handle_discovery_export(_parsed("format=json"))
    assert handler_b._sent_status == 200, handler_b._error_payload
    out = json.loads(handler_b.wfile.getvalue())
    # Built-in scan section stays None under DEMO_MODE (3558 rev1).
    assert out.get("discovery_scan") is None
    # Stamped demo snapshot attached post-serialization; marker hoisted.
    assert out["data_provenance"] == "demo_seed"
    assert out["demo_scan"]["data_provenance"] == "demo_seed"
    with ds._DISCOVERY_LOCK:
        cached = dict(ds._LAST_DISCOVERY_SCAN)
    assert out["demo_scan"] == json.loads(json.dumps(cached, default=str))


def test_demo_scan_then_fresh_export_md_opens_with_warning(demo_on):
    handler_a = _FakeExportHandler()
    with patch("dashboard.server._broadcast_sse"):
        handler_a._handle_discovery_scan()
    assert handler_a._sent_status == 200
    assert ds._LAST_DISCOVERY_SCAN_RESULT is None

    handler_b = _FakeExportHandler()
    handler_b._handle_discovery_export(_parsed("format=md"))
    assert handler_b._sent_status == 200, handler_b._error_payload
    content = handler_b.wfile.getvalue().decode("utf-8")
    assert content.startswith("> **DEMO DATA**")
    assert "not live enforcement evidence" in content
