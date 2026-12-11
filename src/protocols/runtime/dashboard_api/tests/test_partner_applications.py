"""Tests for WQ-UNI-512 partner applications POST endpoint."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """TestClient with partner_applications router."""
    from src.protocols.runtime.dashboard_api.partner_applications import router
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


VALID_PAYLOAD = {
    "organisation_name": "Test Org",
    "registered_address": "123 Test Street, London, UK, SW1A 1AA",
    "jurisdiction": "UK",
    "contact_name": "John Doe",
    "contact_email": "john@test.com",
    "contact_phone": "+44123456789",
    "partner_tier": "Tier 1",
    "years_in_operation": 3,
    "regulatory_specialisms": ["EU AI Act", "GDPR"],
}


class TestSubmitPartnerApplication:
    """POST /api/partner-applications."""

    def test_valid_submission_returns_200(self, client):
        """Happy path — valid payload returns success with application_id."""
        mock_backend = MagicMock()
        mock_backend.insert.return_value = {
            "data": [{"id": "550e8400-e29b-41d4-a716-446655440000"}]
        }

        with patch(
            "runtime.dashboard_api.partner_applications._get_supabase",
            return_value=mock_backend,
        ):
            resp = client.post("/api/partner-applications", json=VALID_PAYLOAD)

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["application_id"] == "550e8400-e29b-41d4-a716-446655440000"

    def test_missing_required_fields_returns_422(self, client):
        """Missing required fields returns FastAPI validation error."""
        resp = client.post("/api/partner-applications", json={})

        assert resp.status_code == 422
        body = resp.json()
        assert "detail" in body

    def test_invalid_email_returns_422(self, client):
        """Invalid email format returns validation error."""
        payload = {**VALID_PAYLOAD, "contact_email": "not-an-email"}
        resp = client.post("/api/partner-applications", json=payload)

        assert resp.status_code == 422

    def test_invalid_jurisdiction_returns_422(self, client):
        """Invalid jurisdiction value returns validation error."""
        payload = {**VALID_PAYLOAD, "jurisdiction": "INVALID"}
        resp = client.post("/api/partner-applications", json=payload)

        assert resp.status_code == 422

    def test_empty_specialisms_returns_422(self, client):
        """Empty regulatory_specialisms returns validation error."""
        payload = {**VALID_PAYLOAD, "regulatory_specialisms": []}
        resp = client.post("/api/partner-applications", json=payload)

        assert resp.status_code == 422

    def test_short_org_name_returns_422(self, client):
        """Organisation name under 2 chars returns validation error."""
        payload = {**VALID_PAYLOAD, "organisation_name": "A"}
        resp = client.post("/api/partner-applications", json=payload)

        assert resp.status_code == 422

    def test_supabase_error_returns_500(self, client):
        """Supabase backend failure returns 500."""
        mock_backend = MagicMock()
        mock_backend.insert.side_effect = RuntimeError("DB connection failed")

        with patch(
            "runtime.dashboard_api.partner_applications._get_supabase",
            return_value=mock_backend,
        ):
            resp = client.post("/api/partner-applications", json=VALID_PAYLOAD)

        assert resp.status_code == 500

    def test_years_in_operation_zero_returns_422(self, client):
        """years_in_operation < 1 returns validation error."""
        payload = {**VALID_PAYLOAD, "years_in_operation": 0}
        resp = client.post("/api/partner-applications", json=payload)

        assert resp.status_code == 422
