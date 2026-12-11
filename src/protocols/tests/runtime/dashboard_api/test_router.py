"""Tests for dashboard API router — MOCK-BR-003.

Covers all 6 endpoints, 400 on ValueError, 500 on unexpected error.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.dashboard_api.pipeline import DashboardPipeline
from src.protocols.runtime.dashboard_api.router import router


@pytest.fixture
def app() -> FastAPI:
    """FastAPI app wrapping the dashboard router."""
    app = FastAPI(title="Dashboard Test App")
    app.include_router(router)
    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """TestClient backed by the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def mock_pipeline() -> MagicMock:
    """Mock DashboardPipeline with standard return values."""
    p = MagicMock(spec=DashboardPipeline)
    p.get_overview.return_value = {
        "total_controls": 10,
        "gap_count": 2,
        "coverage_pct": 80.0,
        "attestation_status": "active",
        "last_updated": "2026-05-05T00:00:00Z",
    }
    p.get_coverage.return_value = {
        "SOC2_TSC": {"total_requirements": 16, "total_controls": 5,
                      "controls": ["C1", "C2"], "coverage_pct": 100.0},
        "HIPAA": {"total_requirements": 10, "total_controls": 0,
                  "controls": [], "coverage_pct": 0.0},
    }
    p.get_coverage_detail.return_value = {
        "framework_id": "SOC2_TSC",
        "total_requirements": 16,
        "total_controls": 5,
        "controls": ["CTRL-001", "CTRL-002"],
        "coverage_pct": 100.0,
        "requirements": [
            {"req_id": "CC1.1", "title": "Control Environment",
             "status": "satisfied", "artifact_count": 2},
        ],
    }
    p.get_gaps.return_value = [
        {
            "framework_id": "HIPAA",
            "requirement_ids": ["164.308(a)(1)"],
            "total_requirements": 10,
            "gap_type": "no_active_controls",
            "framework_name": "HIPAA",
        },
    ]
    p.get_alerts.return_value = [
        {
            "alert_id": "alert-001",
            "type": "new_gap",
            "framework_id": "LGPD",
            "message": "New coverage gap detected",
            "severity": "high",
            "detected_at": "2026-05-05T00:00:00Z",
        },
    ]
    p.get_evidence_summary.return_value = {
        "total_requirements": 44,
        "satisfied": 30,
        "missing": 10,
        "stale": 4,
        "per_framework": [
            {"framework_id": "SOC2_TSC", "framework_name": "SOC 2 TSC",
             "total": 16, "satisfied": 12, "missing": 2, "stale": 2},
        ],
    }
    return p


@pytest.fixture(autouse=True)
def _setup_pipeline(mock_pipeline: MagicMock):
    """Inject mock pipeline before each test, clean up after."""
    from src.protocols.runtime.dashboard_api import pipeline as pkg
    pkg._pipeline = mock_pipeline
    yield
    pkg._pipeline = None


# ===========================================================================
# GET /overview
# ===========================================================================

class TestGetOverview:
    def test_returns_200(self, client: TestClient):
        """GET /overview returns 200 with overview data."""
        resp = client.get("/api/v1/dashboard/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_controls"] == 10
        assert data["gap_count"] == 2
        assert data["coverage_pct"] == 80.0

    def test_on_value_error(self, client: TestClient, mock_pipeline: MagicMock):
        """ValueError returns 400."""
        mock_pipeline.get_overview.side_effect = ValueError("Bad data")
        resp = client.get("/api/v1/dashboard/overview")
        assert resp.status_code == 400

    def test_on_internal_error(self, client: TestClient, mock_pipeline: MagicMock):
        """Unexpected exception returns 500."""
        mock_pipeline.get_overview.side_effect = RuntimeError("DB down")
        resp = client.get("/api/v1/dashboard/overview")
        assert resp.status_code == 500


# ===========================================================================
# GET /coverage
# ===========================================================================

class TestGetCoverage:
    def test_returns_200(self, client: TestClient):
        """GET /coverage returns 200."""
        resp = client.get("/api/v1/dashboard/coverage")
        assert resp.status_code == 200
        data = resp.json()
        assert "SOC2_TSC" in data
        assert "HIPAA" in data

    def test_on_value_error(self, client: TestClient, mock_pipeline: MagicMock):
        """ValueError returns 400."""
        mock_pipeline.get_coverage.side_effect = ValueError("Bad data")
        resp = client.get("/api/v1/dashboard/coverage")
        assert resp.status_code == 400

    def test_on_internal_error(self, client: TestClient, mock_pipeline: MagicMock):
        """Exception returns 500."""
        mock_pipeline.get_coverage.side_effect = RuntimeError("fail")
        resp = client.get("/api/v1/dashboard/coverage")
        assert resp.status_code == 500


# ===========================================================================
# GET /coverage/{framework_id}
# ===========================================================================

class TestGetCoverageDetail:
    def test_returns_200(self, client: TestClient):
        """GET /coverage/SOC2_TSC returns 200."""
        resp = client.get("/api/v1/dashboard/coverage/SOC2_TSC")
        assert resp.status_code == 200
        data = resp.json()
        assert data["framework_id"] == "SOC2_TSC"
        assert len(data["requirements"]) == 1

    def test_on_value_error(self, client: TestClient, mock_pipeline: MagicMock):
        """ValueError returns 400."""
        mock_pipeline.get_coverage_detail.side_effect = ValueError(
            "Unknown framework 'FAKE'"
        )
        resp = client.get("/api/v1/dashboard/coverage/FAKE")
        assert resp.status_code == 400

    def test_on_internal_error(self, client: TestClient, mock_pipeline: MagicMock):
        """Exception returns 500."""
        mock_pipeline.get_coverage_detail.side_effect = RuntimeError("fail")
        resp = client.get("/api/v1/dashboard/coverage/SOC2_TSC")
        assert resp.status_code == 500


# ===========================================================================
# GET /gaps
# ===========================================================================

class TestGetGaps:
    def test_returns_200(self, client: TestClient):
        """GET /gaps returns 200 with gap list."""
        resp = client.get("/api/v1/dashboard/gaps")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["framework_id"] == "HIPAA"

    def test_on_value_error(self, client: TestClient, mock_pipeline: MagicMock):
        """ValueError returns 400."""
        mock_pipeline.get_gaps.side_effect = ValueError("Bad data")
        resp = client.get("/api/v1/dashboard/gaps")
        assert resp.status_code == 400

    def test_on_internal_error(self, client: TestClient, mock_pipeline: MagicMock):
        """Exception returns 500."""
        mock_pipeline.get_gaps.side_effect = RuntimeError("fail")
        resp = client.get("/api/v1/dashboard/gaps")
        assert resp.status_code == 500


# ===========================================================================
# GET /alerts
# ===========================================================================

class TestGetAlerts:
    def test_returns_200(self, client: TestClient):
        """GET /alerts returns 200 with alert list."""
        resp = client.get("/api/v1/dashboard/alerts")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["type"] == "new_gap"

    def test_on_internal_error(self, client: TestClient, mock_pipeline: MagicMock):
        """Exception returns 500."""
        mock_pipeline.get_alerts.side_effect = RuntimeError("fail")
        resp = client.get("/api/v1/dashboard/alerts")
        assert resp.status_code == 500


# ===========================================================================
# GET /evidence-summary
# ===========================================================================

class TestGetEvidenceSummary:
    def test_returns_200(self, client: TestClient):
        """GET /evidence-summary returns 200."""
        resp = client.get("/api/v1/dashboard/evidence-summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_requirements"] == 44
        assert data["satisfied"] == 30

    def test_on_value_error(self, client: TestClient, mock_pipeline: MagicMock):
        """ValueError returns 400."""
        mock_pipeline.get_evidence_summary.side_effect = ValueError("Bad data")
        resp = client.get("/api/v1/dashboard/evidence-summary")
        assert resp.status_code == 400

    def test_on_internal_error(self, client: TestClient, mock_pipeline: MagicMock):
        """Exception returns 500."""
        mock_pipeline.get_evidence_summary.side_effect = RuntimeError("fail")
        resp = client.get("/api/v1/dashboard/evidence-summary")
        assert resp.status_code == 500
