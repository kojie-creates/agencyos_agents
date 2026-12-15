"""
Tests for usage_visibility/api.py — WQ-UNI-219.
"""

import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone

from src.protocols.runtime.usage_visibility.api import (
    router,
    _build_success_response,
    _build_error_response,
    _get_error_http_status,
)
from src.protocols.runtime.usage_visibility.auth import AuthenticatedPrincipal
from src.protocols.runtime.usage_visibility.schemas import (
    UsageResponseMeta,
    SuccessResponse,
    ErrorResponse,
    SCHEMA_VERSION,
)
from src.protocols.runtime.usage_visibility.exceptions import (
    UnauthorizedError,
    ForbiddenError,
    InvalidPeriodError,
    InvalidMetricError,
    TENANT_SCOPE_MISMATCH,
    UNAUTHORIZED,
    FORBIDDEN,
    INVALID_ROLE,
    INVALID_PERIOD,
    INVALID_METRIC,
    METRICS_NOT_AVAILABLE,
    SCHEMA_VERSION_MISMATCH,
)


class TestBuildSuccessResponse:
    """Tests for _build_success_response helper."""

    def test_returns_success_response(self):
        response = _build_success_response(
            data={"events": 42},
            org_id="tenant-123",
        )
        assert isinstance(response, SuccessResponse)
        assert response.status == "success"
        assert response.data == {"events": 42}

    def test_meta_has_schema_version(self):
        response = _build_success_response(
            data={},
            org_id="tenant-123",
        )
        assert response.meta.schema_version == SCHEMA_VERSION == "1.0"


class TestBuildErrorResponse:
    """Tests for _build_error_response helper."""

    def test_returns_error_response(self):
        error = ForbiddenError(role="Engineering", action="READ_USAGE_METRICS")
        response = _build_error_response(error, org_id="tenant-123")
        assert isinstance(response, ErrorResponse)
        assert response.status == "error"
        assert response.error["code"] == FORBIDDEN


class TestGetErrorHttpStatus:
    """Tests for _get_error_http_status helper."""

    def test_tenant_scope_mismatch(self):
        assert _get_error_http_status(
            type("E", (), {"code": TENANT_SCOPE_MISMATCH})()
        ) == 403

    def test_unauthorized(self):
        assert _get_error_http_status(
            type("E", (), {"code": UNAUTHORIZED})()
        ) == 401

    def test_forbidden(self):
        assert _get_error_http_status(
            type("E", (), {"code": FORBIDDEN})()
        ) == 403

    def test_invalid_role(self):
        assert _get_error_http_status(
            type("E", (), {"code": INVALID_ROLE})()
        ) == 403

    def test_invalid_period(self):
        assert _get_error_http_status(
            type("E", (), {"code": INVALID_PERIOD})()
        ) == 400

    def test_invalid_metric(self):
        assert _get_error_http_status(
            type("E", (), {"code": INVALID_METRIC})()
        ) == 400

    def test_metrics_not_available(self):
        assert _get_error_http_status(
            type("E", (), {"code": METRICS_NOT_AVAILABLE})()
        ) == 503

    def test_schema_version_mismatch(self):
        assert _get_error_http_status(
            type("E", (), {"code": SCHEMA_VERSION_MISMATCH})()
        ) == 500

    def test_unknown_error(self):
        assert _get_error_http_status(
            type("E", (), {"code": "UNKNOWN"})()
        ) == 500


class TestRouter:
    """Tests for FastAPI router configuration."""

    def test_router_exists(self):
        assert router is not None

    def test_router_has_correct_prefix(self):
        assert router.prefix == "/usage"

    def test_router_has_usage_tag(self):
        assert "usage" in router.tags