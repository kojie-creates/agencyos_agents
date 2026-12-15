"""WQ-UNI-3514 closure correction — export wiring integration tests.

Verifies that discovery_scan in export output is non-null after a scan,
fixing the defect where self._last_scan was never assigned.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds


# ---------------------------------------------------------------------------
# Fake handler (extends the 3147 pattern)
# ---------------------------------------------------------------------------

class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeExportHandler:
    """Handler for exercising discovery scan + export routes."""

    def __init__(self, body: bytes = b"", query: str = "format=json", session=object()):
        self.headers = _FakeHeaders()
        if body:
            self.headers["Content-Length"] = str(len(body))
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._sent_headers: list = []
        self._session = session
        self._json_payload: Optional[dict] = None
        self._error_payload: Optional[tuple] = None
        self._query = query
        self._last_scan = None  # WQ-UNI-3514: export reads this

    def send_response(self, status: int) -> None:
        self._sent_status = status

    def send_header(self, k: str, v: str) -> None:
        self._sent_headers.append((k, v))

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


# Attach the real handler methods
_FakeExportHandler._handle_discovery_scan = ds.Handler._handle_discovery_scan  # type: ignore[attr-defined]
_FakeExportHandler._handle_discovery_export = ds.Handler._handle_discovery_export  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _reset_last_scan():
    ds._LAST_DISCOVERY_SCAN.clear()
    ds._LAST_DISCOVERY_SCAN_RESULT = None  # WQ-UNI-3564 typed global
    yield
    ds._LAST_DISCOVERY_SCAN.clear()
    ds._LAST_DISCOVERY_SCAN_RESULT = None  # WQ-UNI-3564 typed global


def _make_mock_scan_result():
    """Build a minimal ScanResult that mimics a real live scan."""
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


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_live_scan_stores_last_scan_on_handler():
    """After a live scan, handler._last_scan is set to the ScanResult."""
    mock_scan = _make_mock_scan_result()

    with patch("runtime.discovery.run_scan", return_value=mock_scan), \
         patch("runtime.discovery.format_report", return_value=MagicMock()), \
         patch("runtime.discovery.witness_bridge.WitnessBridge") as mock_bridge_cls, \
         patch("dashboard.server._broadcast_sse"):
        mock_bridge_cls.return_value.process_scan_result.return_value = []

        body = json.dumps({"environment_id": "env-test"}).encode()
        h = _FakeExportHandler(body=body, session=object())
        h._handle_discovery_scan()

        assert h._sent_status == 200
        assert h._last_scan is not None, (
            "handler._last_scan must be assigned after live scan"
        )
        assert h._last_scan.scan_id == "scan-test-001"


def test_export_after_scan_returns_non_null_discovery_scan():
    """End-to-end: scan → export produces discovery_scan with truthful labels."""
    mock_scan = _make_mock_scan_result()

    with patch("runtime.discovery.run_scan", return_value=mock_scan), \
         patch("runtime.discovery.format_report", return_value=MagicMock()), \
         patch("runtime.discovery.witness_bridge.WitnessBridge") as mock_bridge_cls, \
         patch("dashboard.server._broadcast_sse"):
        mock_bridge_cls.return_value.process_scan_result.return_value = []

        body = json.dumps({"environment_id": "env-test"}).encode()
        h = _FakeExportHandler(body=body, session=object())

        # Step 1: run scan
        h._handle_discovery_scan()
        assert h._sent_status == 200

        # Step 2: export
        from urllib.parse import ParseResult
        parsed = ParseResult(
            scheme="", netloc="", path="/api/discovery/export",
            params="", query="format=json", fragment="",
        )
        h._handle_discovery_export(parsed)

        assert h._sent_status == 200
        output = json.loads(h.wfile.getvalue())
        discovery_scan = output.get("discovery_scan")
        assert discovery_scan is not None, (
            "discovery_scan must not be null after a live scan"
        )
        # Truthful labels
        assert discovery_scan["source_label"] == "live_lan"
        assert discovery_scan["scan_id"] == "scan-test-001"
        assert discovery_scan["providers_used"] == ["ollama"]
        assert discovery_scan["summary"]["total_agents_found"] == 1

        # Limitations must still be present and truthful
        limitations = output.get("limitations", [])
        assert isinstance(limitations, list), "limitations must be a list"
        # After a live scan, "not_scanned" must not appear in limitations
        assert not any(
            lim.get("status") == "not_scanned" and lim.get("source") == "discovery_scan"
            for lim in limitations
        ), "after a live scan, limitations must not claim 'not_scanned' for discovery_scan"

        # Preflight should also be present
        assert output.get("preflight") is not None, "preflight must be present"
        assert output["preflight"]["overall_status"] in ("ready", "partial")


def test_export_without_scan_returns_null_discovery_scan():
    """Export with no prior scan: discovery_scan is null (honest empty state)."""
    from urllib.parse import ParseResult

    h = _FakeExportHandler(session=object())
    parsed = ParseResult(
        scheme="", netloc="", path="/api/discovery/export",
        params="", query="format=json", fragment="",
    )
    h._handle_discovery_export(parsed)

    assert h._sent_status == 200
    output = json.loads(h.wfile.getvalue())
    assert output.get("discovery_scan") is None, (
        "discovery_scan must be null when no scan has been run"
    )
    # Findings should report honest empty state
    findings = output.get("findings_summary", {})
    assert findings.get("empty_state_reason") is not None or findings.get("total_findings") == 0
