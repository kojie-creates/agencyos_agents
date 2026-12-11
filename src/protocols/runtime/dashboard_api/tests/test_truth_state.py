"""TDD tests for WQ-UNI-3512 — truth state computation."""
from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock
from src.protocols.runtime.dashboard_api.truth_state import (
    TruthFlag,
    RouteTruth,
    GlobalTruth,
    compute_truth_state,
    build_truth_sse_payload,
    _compute_route_flags,
    _build_detail,
)


class TestTruthFlag:
    def test_all_six_flags_exist(self):
        assert TruthFlag.DEMO == "demo"
        assert TruthFlag.LIVE == "live"
        assert TruthFlag.HISTORICAL == "historical"
        assert TruthFlag.NOT_CONNECTED == "not_connected"
        assert TruthFlag.NOT_AUTHORIZED == "not_authorized"
        assert TruthFlag.NOT_SCANNED == "not_scanned"


class TestComputeTruthState:
    def test_demo_mode_true_produces_demo_flag(self):
        """org.demo_mode=True -> 'demo' flag on all routes."""
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=True)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        assert result.org_demo_mode is True
        assert result.sse_connected is True
        for route in result.routes:
            assert TruthFlag.DEMO in route.flags

    def test_live_mode_healthy_org(self):
        """Healthy org with SSE + no demo -> 'live' flag."""
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        assert result.org_demo_mode is False
        assert result.sse_connected is True
        assert result.auth_valid is True
        live_routes = [r for r in result.routes if TruthFlag.LIVE in r.flags]
        assert len(live_routes) > 0

    def test_historical_flag_when_data_exists(self):
        """Prior scan records -> 'historical' flag."""
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=True):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        discovery = [r for r in result.routes if r.route == "/discovery"]
        assert len(discovery) == 1
        assert TruthFlag.HISTORICAL in discovery[0].flags

    def test_not_scanned_discovery_zero_scans(self):
        """Discovery route + zero scans -> 'not_scanned' flag."""
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=False):
                    result = compute_truth_state("org-1", sse_clients)

        discovery = [r for r in result.routes if r.route == "/discovery"]
        assert len(discovery) == 1
        assert TruthFlag.NOT_SCANNED in discovery[0].flags

    def test_not_connected_when_sse_empty(self):
        """SSE clients empty -> 'not_connected' flag on all routes."""
        sse_clients: dict = {}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        assert result.sse_connected is False
        for route in result.routes:
            assert TruthFlag.NOT_CONNECTED in route.flags

    def test_not_authorized_when_org_not_found(self):
        """Org resolution fails -> 'not_authorized'."""
        sse_clients = {}
        with patch("runtime.dashboard_api.truth_state._resolve_org", return_value=None):
            result = compute_truth_state("unknown-org", sse_clients)

        assert result.auth_valid is False
        for route in result.routes:
            assert TruthFlag.NOT_AUTHORIZED in route.flags

    def test_independent_flags_live_and_historical(self):
        """Route can have both LIVE and HISTORICAL flags simultaneously."""
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=True):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        discovery = [r for r in result.routes if r.route == "/discovery"]
        assert len(discovery) == 1
        flags = discovery[0].flags
        assert TruthFlag.LIVE in flags
        assert TruthFlag.HISTORICAL in flags

    def test_all_routes_present(self):
        """Truth state includes all routes from PAGE_STATUS_REGISTRY."""
        from src.protocols.runtime.dashboard_api.page_status import PAGE_STATUS_REGISTRY

        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        registry_routes = set(PAGE_STATUS_REGISTRY.keys())
        truth_routes = {r.route for r in result.routes}
        assert registry_routes == truth_routes

    def test_computed_at_is_isoformat(self):
        """Timestamp is valid ISO 8601."""
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    result = compute_truth_state("org-1", sse_clients)

        from datetime import datetime
        parsed = datetime.fromisoformat(result.computed_at)
        assert parsed.tzinfo is not None


class TestBuildTruthSsePayload:
    def test_returns_valid_json_with_event_field(self):
        """Payload is valid JSON string with 'event' key."""
        import json
        sse_clients = {"org-1": set()}
        with patch("runtime.dashboard_api.truth_state._resolve_org") as mock_org:
            mock_org.return_value = MagicMock(demo_mode=False)
            with patch("runtime.dashboard_api.truth_state._has_historical_data", return_value=False):
                with patch("runtime.dashboard_api.truth_state._has_any_scan", return_value=True):
                    payload = build_truth_sse_payload("org-1", sse_clients)

        parsed = json.loads(payload)
        assert parsed["event"] == "truth_state.changed"
        assert "org_demo_mode" in parsed
        assert "sse_connected" in parsed
        assert "routes" in parsed
        assert "computed_at" in parsed


class TestBuildDetail:
    def test_demo_detail(self):
        detail = _build_detail([TruthFlag.DEMO], "Discovery")
        assert "demo data" in detail.lower()

    def test_live_detail(self):
        detail = _build_detail([TruthFlag.LIVE], "Governance")
        assert "live data" in detail.lower()

    def test_not_authorized_detail(self):
        detail = _build_detail([TruthFlag.NOT_AUTHORIZED], "Discovery")
        assert "not authorized" in detail.lower()
