"""
WQ-UNI-338B — EVF-to-PRISM pipeline status endpoint tests.

Run: python -m pytest tests/uni_338/pipeline_status_test.py -v --cov=dashboard.server --cov-report=term
"""

from __future__ import annotations

import json
import sys
import uuid
from io import BytesIO
from pathlib import Path
from unittest.mock import patch, MagicMock

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest

from dashboard.server import Handler


# ── helpers ────────────────────────────────────────────────────────────────────

def make_mock_backend():
    """Build a mock Backend with stubbed select for pipeline status handler."""
    mock = MagicMock()
    mock.select.return_value = []
    return mock


def make_handler(body_bytes: bytes = b"", path="/api/pipeline/evf-to-prism/status/test-job-id"):
    """Construct a minimal Handler-like object with just the attrs _handle_pipeline_status needs."""
    class FakeHandler:
        def __init__(self):
            self.path = path
            self.headers = MagicMock()
            self.headers.get.return_value = str(len(body_bytes))
            self.rfile = BytesIO(body_bytes)
            self._wfile = BytesIO()
            self._cors_called = False
            self._serve_error_called = False
            self._serve_error_args = None
            self._response_code = None

        def _cors(self):
            self._cors_called = True

        def _serve_error(self, code: int, err):
            self._serve_error_called = True
            self._serve_error_args = (code, err)
            self.send_response(code)
            self.end_headers()

        def send_response(self, code: int):
            self._response_code = code

        def end_headers(self):
            pass

        def send_header(self, keyword, value):
            pass

        @property
        def wfile(self):
            return self._wfile

    return FakeHandler()


# ────────────────────────────────────────────────────────────────────────────
# TESTS
# ────────────────────────────────────────────────────────────────────────────

class TestStatusReturns404ForUnknownJobId:
    """GET /api/pipeline/evf-to-prism/status/{job_id} returns 404 when job_id
    is not found in evf_prism_pipeline_jobs."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.return_value = []  # no rows found
            mock_backend_factory.return_value = mock_backend

            handler = make_handler(path="/api/pipeline/evf-to-prism/status/nonexistent-job-123")
            handler._handle_pipeline_status = Handler._handle_pipeline_status.__get__(handler, Handler)

            handler._handle_pipeline_status(None, "nonexistent-job-123")

            assert handler._serve_error_called, "Expected _serve_error to be called for unknown job"
            code, err = handler._serve_error_args
            assert code == 404
            assert err["code"] == "ERR_JOB_NOT_FOUND"


class TestStatusReturnsQueuedState:
    """GET /api/pipeline/evf-to-prism/status/{job_id} returns 200 with
    queued state when the job has not yet started."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.return_value = [
                {
                    "job_id": "job-abc-123",
                    "assessment_id": "assess-xyz-456",
                    "session_id": "sess-789",
                    "status": "queued",
                    "package_id": None,
                    "error": None,
                    "started_at": None,
                    "completed_at": None,
                }
            ]
            mock_backend_factory.return_value = mock_backend

            handler = make_handler(path="/api/pipeline/evf-to-prism/status/job-abc-123")
            handler._handle_pipeline_status = Handler._handle_pipeline_status.__get__(handler, Handler)

            handler._handle_pipeline_status(None, "job-abc-123")

            assert handler._response_code == 200
            handler._wfile.seek(0)
            body = json.loads(handler._wfile.read().decode())
            assert body["job_id"] == "job-abc-123"
            assert body["assessment_id"] == "assess-xyz-456"
            assert body["status"] == "queued"
            assert body["package_id"] is None
            assert body["error"] is None
            assert body["started_at"] is None
            assert body["completed_at"] is None


class TestStatusReturnsCompletedStateWithPackageId:
    """GET /api/pipeline/evf-to-prism/status/{job_id} returns 200 with
    completed state and package_id when the job succeeded."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.return_value = [
                {
                    "job_id": "job-completed-001",
                    "assessment_id": "assess-done-002",
                    "session_id": "sess-333",
                    "status": "completed",
                    "package_id": "pkg-abc-789",
                    "error": None,
                    "started_at": "2026-04-20T10:00:00Z",
                    "completed_at": "2026-04-20T10:05:00Z",
                }
            ]
            mock_backend_factory.return_value = mock_backend

            handler = make_handler(path="/api/pipeline/evf-to-prism/status/job-completed-001")
            handler._handle_pipeline_status = Handler._handle_pipeline_status.__get__(handler, Handler)

            handler._handle_pipeline_status(None, "job-completed-001")

            assert handler._response_code == 200
            handler._wfile.seek(0)
            body = json.loads(handler._wfile.read().decode())
            assert body["job_id"] == "job-completed-001"
            assert body["status"] == "completed"
            assert body["package_id"] == "pkg-abc-789"
            assert body["error"] is None
            assert body["started_at"] == "2026-04-20T10:00:00Z"
            assert body["completed_at"] == "2026-04-20T10:05:00Z"


class TestStatusReturnsFailedStateWithError:
    """GET /api/pipeline/evf-to-prism/status/{job_id} returns 200 with
    failed state and error message when the job failed."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.return_value = [
                {
                    "job_id": "job-failed-001",
                    "assessment_id": "assess-fail-002",
                    "session_id": "sess-444",
                    "status": "failed",
                    "package_id": None,
                    "error": "PRISM package validation failed: missing required field 'domain_evaluations'",
                    "started_at": "2026-04-20T11:00:00Z",
                    "completed_at": "2026-04-20T11:02:00Z",
                }
            ]
            mock_backend_factory.return_value = mock_backend

            handler = make_handler(path="/api/pipeline/evf-to-prism/status/job-failed-001")
            handler._handle_pipeline_status = Handler._handle_pipeline_status.__get__(handler, Handler)

            handler._handle_pipeline_status(None, "job-failed-001")

            assert handler._response_code == 200
            handler._wfile.seek(0)
            body = json.loads(handler._wfile.read().decode())
            assert body["job_id"] == "job-failed-001"
            assert body["status"] == "failed"
            assert body["package_id"] is None
            assert "validation failed" in body["error"]
            assert body["started_at"] == "2026-04-20T11:00:00Z"
            assert body["completed_at"] == "2026-04-20T11:02:00Z"