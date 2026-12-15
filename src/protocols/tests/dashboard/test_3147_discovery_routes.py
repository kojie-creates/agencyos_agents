"""WQ-UNI-3147 — dashboard /api/discovery/{scan,last} route tests."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Optional

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds
import dashboard.seed_data as seed_data


class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeHandler:
    """Stand-in for BaseHTTPRequestHandler exercising discovery routes."""

    def __init__(self, body: bytes = b"", session=object()):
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


_FakeHandler._handle_discovery_scan = ds.Handler._handle_discovery_scan  # type: ignore[attr-defined]
_FakeHandler._handle_discovery_last = ds.Handler._handle_discovery_last  # type: ignore[attr-defined]


@pytest.fixture(autouse=True)
def _reset_last_scan():
    ds._LAST_DISCOVERY_SCAN.clear()
    yield
    ds._LAST_DISCOVERY_SCAN.clear()


def test_scan_unauthenticated_returns_401():
    body = json.dumps({"environment_id": "env-1"}).encode()
    h = _FakeHandler(body=body, session=None)
    h._handle_discovery_scan()
    assert h._sent_status == 401


def test_scan_invalid_json_returns_400():
    h = _FakeHandler(body=b"{not json", session=object())
    h._handle_discovery_scan()
    assert h._sent_status == 400


def test_scan_missing_environment_id_returns_400():
    h = _FakeHandler(body=b"{}", session=object())
    h._handle_discovery_scan()
    assert h._sent_status == 400


def test_scan_invalid_providers_returns_400():
    body = json.dumps(
        {"environment_id": "e", "providers": "not-a-list"}
    ).encode()
    h = _FakeHandler(body=body, session=object())
    h._handle_discovery_scan()
    assert h._sent_status == 400


def test_demo_discovery_recommendations_are_labeled_as_demo_seed():
    result = seed_data.discovery_scan_result()

    recommendation = result["recommendations"][0]

    assert recommendation["source_provider"] == "demo_seed"
    assert recommendation["evidence_mode"] == "demo_seed"
    assert recommendation["evidence_path"] == "dashboard/seed_data.py"


def test_activation_body_maps_to_discovery_activation_config():
    body = {
        "environment_id": "local-windows",
        "activation": {
            "environment_scope": {
                "cidr_ranges": ["127.0.0.1/32"],
                "vpc_vnet_ids": [],
                "envs_in_scope": ["local"],
            },
            "ai_runtime_inventory": {
                "known_ports": [11434],
                "custom_endpoints": [],
                "api_gateway_base_urls": [],
            },
            "scan_authorization": {
                "scan_mode": "passive",
                "authorized_by": "Felix",
                "authorized_role": "operator",
                "authorized_at": "2026-05-20T00:00:00Z",
                "scope_limit": "local machine only",
            },
            "log_sources": {
                "vpc_flow_logs": False,
                "dns_query_logs": False,
                "proxy_egress_logs": False,
                "log_export_mechanism": "none",
            },
            "identity_fabric": {
                "cloud_provider": "on_prem",
                "iam_credential_scope": "none",
            },
            "existing_governance": {
                "registered_agent_ids": [],
                "registration_export_format": "json",
            },
            "deployment_context": {
                "topology_tier": 1,
                "jurisdiction": "US",
                "sovereign_constraints": "local pilot",
            },
        },
    }

    config = ds._discovery_activation_config_from_body(body)

    assert config.identity_fabric.cloud_provider == "on_prem"
    assert config.environment_scope.cidr_ranges == ("127.0.0.1/32",)
    assert config.ai_runtime_inventory.known_ports == (11434,)
    assert config.scan_authorization.scan_mode == "passive"
    assert config.deployment_context.topology_tier == 1


def test_scan_executes_and_caches_result():
    body = json.dumps({"environment_id": "env-x"}).encode()
    h = _FakeHandler(body=body, session=object())
    h._handle_discovery_scan()
    assert h._sent_status == 200
    assert h._json_payload is not None
    payload = h._json_payload
    assert "scan" in payload and "report" in payload and "recommendations" in payload
    assert payload["scan"]["environment_id"] == "env-x"
    assert ds._LAST_DISCOVERY_SCAN  # cache populated


def test_last_unauthenticated_returns_401():
    h = _FakeHandler(session=None)
    h._handle_discovery_last()
    assert h._sent_status == 401


def test_last_returns_404_when_no_scan_yet():
    h = _FakeHandler(session=object())
    h._handle_discovery_last()
    assert h._sent_status == 404


def test_last_returns_cached_scan():
    ds._LAST_DISCOVERY_SCAN.update({"scan": {"scan_id": "abc"}})
    h = _FakeHandler(session=object())
    h._handle_discovery_last()
    assert h._sent_status == 200
    assert h._json_payload == {"scan": {"scan_id": "abc"}}
