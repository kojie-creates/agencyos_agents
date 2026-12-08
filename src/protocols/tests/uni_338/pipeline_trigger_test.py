"""
WQ-UNI-338A — EVF-to-PRISM pipeline trigger tests.

Run: python -m pytest tests/uni_338/pipeline_trigger_test.py -v --cov=dashboard.server --cov-report=term
"""

from __future__ import annotations

import sys
import json
import uuid
from pathlib import Path
from unittest.mock import patch, MagicMock
from io import BytesIO

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest

from dashboard.server import Handler


# ── helpers ────────────────────────────────────────────────────────────────────

def make_mock_backend():
    """Build a mock Backend with stubbed select/insert for pipeline handlers."""
    mock = MagicMock()
    mock.select.return_value = []
    mock.insert.return_value = []
    return mock


def make_handler(body_bytes: bytes, path="/api/pipeline/evf-to-prism/submit"):
    """Construct a minimal Handler-like object with just the attrs _handle_pipeline_submit needs."""
    from dashboard.server import Handler

    # Create a bare object that behaves like a Handler instance for our method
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

class TestSubmitPipelineRejectsUnfinalizedSession:
    """POST /api/pipeline/evf-to-prism/submit returns ERR_SESSION_NOT_FINALIZED
    when the session has no assessed_at (not finalized)."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            # Session exists but assessed_at is null (not finalized)
            mock_backend.select.side_effect = [
                [{"session_reference": "sess-123", "assessed_at": None}],
            ]
            mock_backend_factory.return_value = mock_backend

            body = json.dumps({"session_id": "sess-123", "assessment_id": "a-id-456"}).encode()
            handler = make_handler(body)
            # Wire in the real method
            handler._handle_pipeline_submit = Handler._handle_pipeline_submit.__get__(handler, Handler)

            handler._handle_pipeline_submit()

            assert handler._serve_error_called, "Expected _serve_error to be called"
            code, err = handler._serve_error_args
            assert code == 400
            assert err["code"] == "ERR_SESSION_NOT_FINALIZED"


class TestSubmitPipelineRejectsMissingAssessmentId:
    """POST /api/pipeline/evf-to-prism/submit returns ERR_ASSESSMENT_ID_MISSING
    when assessment_id is absent from the JSON body."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend_factory.return_value = mock_backend

            body = json.dumps({"session_id": "sess-123"}).encode()  # no assessment_id
            handler = make_handler(body)
            handler._handle_pipeline_submit = Handler._handle_pipeline_submit.__get__(handler, Handler)

            handler._handle_pipeline_submit()

            assert handler._serve_error_called
            code, err = handler._serve_error_args
            assert code == 400
            assert err["code"] == "ERR_ASSESSMENT_ID_MISSING"

    def test_rejects_empty_body(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend_factory.return_value = mock_backend

            body = b""  # empty body
            h = make_handler(body, path="/api/pipeline/evf-to-prism/submit")
            h._handle_pipeline_submit = Handler._handle_pipeline_submit.__get__(h, Handler)
            h.headers.get.return_value = "0"

            h._handle_pipeline_submit()

            assert h._serve_error_called
            code, err = h._serve_error_args
            assert code == 400
            assert err["code"] == "ERR_ASSESSMENT_ID_MISSING"


class TestSubmitPipelineCreatesJobRow:
    """POST /api/pipeline/evf-to-prism/submit inserts a row into
    evf_prism_pipeline_jobs when all validations pass."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.side_effect = [
                [{"session_reference": "sess-123", "assessed_at": "2026-04-20T00:00:00Z"}],
                [{"assessment_id": "a-id-456"}],
            ]
            mock_backend_factory.return_value = mock_backend

            body = json.dumps({"session_id": "sess-123", "assessment_id": "a-id-456"}).encode()
            handler = make_handler(body)
            handler._handle_pipeline_submit = Handler._handle_pipeline_submit.__get__(handler, Handler)

            handler._handle_pipeline_submit()

            insert_calls = [
                c for c in mock_backend.insert.call_args_list
                if c[0][0] == "evf_prism_pipeline_jobs"
            ]
            assert insert_calls, f"Expected insert to evf_prism_pipeline_jobs, got {mock_backend.insert.call_args_list}"
            args = insert_calls[0][0]  # positional args: (table, rows)
            payload = args[1][0]  # rows[0]
            assert payload["job_id"] is not None
            assert len(payload["job_id"]) == 36  # UUIDv4
            assert payload["assessment_id"] == "a-id-456"
            assert payload["session_id"] == "sess-123"
            assert payload["status"] == "queued"


class TestSubmitPipelineReturns202WithJobId:
    """POST /api/pipeline/evf-to-prism/submit returns HTTP 202 with
    {job_id, assessment_id, status: "queued"} when successful."""

    def test(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.side_effect = [
                [{"session_reference": "sess-123", "assessed_at": "2026-04-20T00:00:00Z"}],
                [{"assessment_id": "a-id-456"}],
            ]
            mock_backend_factory.return_value = mock_backend

            body = json.dumps({"session_id": "sess-123", "assessment_id": "a-id-456"}).encode()
            handler = make_handler(body)
            handler._handle_pipeline_submit = Handler._handle_pipeline_submit.__get__(handler, Handler)

            handler._handle_pipeline_submit()

            assert handler._response_code == 202
            handler._wfile.seek(0)
            response_body = json.loads(handler._wfile.read().decode())
            assert "job_id" in response_body
            assert response_body["assessment_id"] == "a-id-456"
            assert response_body["status"] == "queued"


class TestTriggerEvfToPrismPipelineFunction:
    """Module-level trigger_evf_to_prism_pipeline() creates a job and returns job_id."""

    def test_creates_job_and_returns_job_id(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.side_effect = [
                [{"session_reference": "sess-123", "assessed_at": "2026-04-20T00:00:00Z"}],
                [{"assessment_id": "a-id-456"}],
            ]
            mock_backend_factory.return_value = mock_backend

            from dashboard.server import trigger_evf_to_prism_pipeline

            job_id = trigger_evf_to_prism_pipeline("sess-123", "a-id-456")

            assert job_id is not None
            assert len(job_id) == 36  # UUIDv4

            insert_calls = [c for c in mock_backend.insert.call_args_list if c[0][0] == "evf_prism_pipeline_jobs"]
            assert insert_calls

    def test_raises_on_unfinalized_session(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.return_value = [{"session_reference": "sess-123", "assessed_at": None}]
            mock_backend_factory.return_value = mock_backend

            from dashboard.server import trigger_evf_to_prism_pipeline

            with pytest.raises(ValueError, match="ERR_SESSION_NOT_FINALIZED"):
                trigger_evf_to_prism_pipeline("sess-123", "a-id-456")

    def test_raises_on_missing_assessment(self):
        with patch("runtime.persistence.factory.get_backend") as mock_backend_factory:
            mock_backend = make_mock_backend()
            mock_backend.select.side_effect = [
                [{"session_reference": "sess-123", "assessed_at": "2026-04-20T00:00:00Z"}],
                [],  # no diagnostic found
            ]
            mock_backend_factory.return_value = mock_backend

            from dashboard.server import trigger_evf_to_prism_pipeline

            with pytest.raises(ValueError, match="ERR_ASSESSMENT_NOT_FOUND"):
                trigger_evf_to_prism_pipeline("sess-123", "a-id-456")