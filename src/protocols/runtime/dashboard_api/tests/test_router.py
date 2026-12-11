"""Tests for Dashboard API router risk endpoints — MOCK-BR-004.

REQ IDs: 016, 017, 018, 019
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.dashboard_api.pipeline import DashboardPipeline


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_pipeline():
    """Create a fully-mocked DashboardPipeline."""
    pipe = MagicMock(spec=DashboardPipeline)
    pipe.get_risk_overview.return_value = {
        "frameworks": {
            "SOC2_TSC": {"LOW": 1, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
        },
        "total_scores": 1,
        "computed_at": "2026-05-05T12:00:00",
    }
    pipe.get_risk_detail.return_value = [
        {
            "control_id": "CTRL-001",
            "framework_id": "SOC2_TSC",
            "risk_level": "low",
        },
    ]
    pipe.get_drift_alerts.return_value = [
        {
            "alert_id": "drift-001",
            "control_id": "CTRL-001",
            "framework_id": "SOC2_TSC",
            "drift_type": "effectiveness_decay",
            "severity": "high",
        },
    ]
    pipe.get_regulatory_changes.return_value = [
        {
            "event_id": "reg-001",
            "framework_id": "GDPR",
            "change_type": "requirement_added",
            "detail": "New requirement",
        },
    ]
    return pipe


@pytest.fixture
def client(mock_pipeline):
    """TestClient with mocked pipeline."""
    with patch("runtime.dashboard_api.router.get_pipeline", return_value=mock_pipeline):
        # Import here to pick up patched get_pipeline
        from src.protocols.runtime.dashboard_api.router import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        yield client


# ---------------------------------------------------------------------------
# GET /risk/overview
# ---------------------------------------------------------------------------

class TestRiskOverviewEndpoint:
    """REQ 016 — GET /api/v1/dashboard/risk/overview."""

    def test_returns_200(self, client, mock_pipeline):
        """Happy path returns 200 with risk overview data."""
        response = client.get("/api/v1/dashboard/risk/overview")
        assert response.status_code == 200
        data = response.json()
        assert "frameworks" in data
        assert data["total_scores"] == 1

    def test_returns_500_on_error(self, client, mock_pipeline):
        """Pipeline exception becomes 500."""
        mock_pipeline.get_risk_overview.side_effect = RuntimeError("boom")
        response = client.get("/api/v1/dashboard/risk/overview")
        assert response.status_code == 500
        assert "boom" in response.json()["detail"]

    def test_returns_400_on_value_error(self, client, mock_pipeline):
        """ValueError becomes 400."""
        mock_pipeline.get_risk_overview.side_effect = ValueError("bad request")
        response = client.get("/api/v1/dashboard/risk/overview")
        assert response.status_code == 400
        assert "bad request" in response.json()["detail"]


# ---------------------------------------------------------------------------
# GET /risk/{framework_id}
# ---------------------------------------------------------------------------

class TestRiskDetailEndpoint:
    """REQ 017 — GET /api/v1/dashboard/risk/{framework_id}."""

    def test_returns_200(self, client, mock_pipeline):
        """Happy path returns 200 with risk detail list."""
        response = client.get("/api/v1/dashboard/risk/SOC2_TSC")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert data[0]["control_id"] == "CTRL-001"

    def test_returns_500_on_error(self, client, mock_pipeline):
        """Pipeline exception becomes 500."""
        mock_pipeline.get_risk_detail.side_effect = RuntimeError("boom")
        response = client.get("/api/v1/dashboard/risk/SOC2_TSC")
        assert response.status_code == 500

    def test_returns_400_on_value_error(self, client, mock_pipeline):
        """ValueError becomes 400."""
        mock_pipeline.get_risk_detail.side_effect = ValueError("bad fw")
        response = client.get("/api/v1/dashboard/risk/SOC2_TSC")
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# GET /risk/drift-alerts
# ---------------------------------------------------------------------------

class TestDriftAlertsEndpoint:
    """REQ 018 — GET /api/v1/dashboard/risk/drift-alerts."""

    def test_returns_200(self, client, mock_pipeline):
        """Happy path returns 200 with drift alerts list."""
        response = client.get("/api/v1/dashboard/risk/drift-alerts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert data[0]["alert_id"] == "drift-001"

    def test_returns_500_on_error(self, client, mock_pipeline):
        """Pipeline exception becomes 500."""
        mock_pipeline.get_drift_alerts.side_effect = RuntimeError("boom")
        response = client.get("/api/v1/dashboard/risk/drift-alerts")
        assert response.status_code == 500

    def test_returns_400_on_value_error(self, client, mock_pipeline):
        """ValueError becomes 400."""
        mock_pipeline.get_drift_alerts.side_effect = ValueError("bad")
        response = client.get("/api/v1/dashboard/risk/drift-alerts")
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# GET /risk/regulatory-changes
# ---------------------------------------------------------------------------

class TestRegulatoryChangesEndpoint:
    """REQ 019 — GET /api/v1/dashboard/risk/regulatory-changes."""

    def test_returns_200(self, client, mock_pipeline):
        """Happy path returns 200 with regulatory changes list."""
        response = client.get("/api/v1/dashboard/risk/regulatory-changes")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert data[0]["event_id"] == "reg-001"

    def test_returns_500_on_error(self, client, mock_pipeline):
        """Pipeline exception becomes 500."""
        mock_pipeline.get_regulatory_changes.side_effect = RuntimeError("boom")
        response = client.get("/api/v1/dashboard/risk/regulatory-changes")
        assert response.status_code == 500

    def test_returns_400_on_value_error(self, client, mock_pipeline):
        """ValueError becomes 400."""
        mock_pipeline.get_regulatory_changes.side_effect = ValueError("bad")
        response = client.get("/api/v1/dashboard/risk/regulatory-changes")
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# Route isolation
# ---------------------------------------------------------------------------

class TestRouteIsolation:
    """Verify risk routes do not interfere with existing routes."""

    def test_existing_overview_still_works(self, client, mock_pipeline):
        """GET /overview still functions."""
        mock_pipeline.get_overview.return_value = {"total_controls": 10}
        response = client.get("/api/v1/dashboard/overview")
        assert response.status_code == 200
        assert response.json()["total_controls"] == 10
