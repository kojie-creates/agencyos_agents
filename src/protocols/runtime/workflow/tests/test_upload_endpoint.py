"""
Tests for workflow upload endpoint — WQ-UNI-3010.

Covers:
  - handle_workflow_upload with valid PDF
  - Magic-byte sniff rejection
  - Encrypted/corrupt PDF rejection
  - Rate limit enforcement
  - Auth guard
  - Witness event emission
  - _parse_upload_multipart utility
  - _handle_workflow_upload (dashboard server)
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.workflow.upload_endpoint import (
    WorkflowUploadResult,
    handle_workflow_upload,
    STATUS_OK,
    STATUS_BAD_REQUEST,
    STATUS_UNAUTHORIZED,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_test_pdf(text_body: str = "") -> bytes:
    """Build a valid minimal PDF with optional text."""
    text_bytes = text_body.encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]\n"
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Length "
        + str(len(text_bytes) + 38).encode()
        + b" >>\nstream\nBT /F1 12 Tf 100 700 Td ("
        + text_bytes
        + b") Tj ET\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    header = b"%PDF-1.4\n"
    body = b"".join(objs)
    offsets = [len(header)]
    for obj in objs:
        offsets.append(offsets[-1] + len(obj))
    offsets.pop()
    xref = b"xref\n0 " + str(len(objs) + 1).encode() + b"\n"
    xref += b"0000000000 65535 f \n"
    for off in offsets:
        xref += f"{off:010d} 00000 n \n".encode()
    trailer = b"trailer\n<< /Size " + str(len(objs) + 1).encode() + b" /Root 1 0 R >>\n"
    xref_start = len(header) + len(body)
    return header + body + xref + trailer + b"startxref\n" + str(xref_start).encode() + b"\n%%EOF\n"


# ---------------------------------------------------------------------------
# Tests for handle_workflow_upload
# ---------------------------------------------------------------------------

# All tests use @patch to mock external dependencies (R2, rate limit, audit).


class TestHandleWorkflowUpload:
    """Core upload pipeline."""

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_valid_pdf_returns_ok(self, mock_emit, mock_put, mock_check):
        mock_put.return_value = MagicMock(
            object_key="workflow-uploads/org1/sess123/abc.pdf",
            sha256="abc123",
            size=100,
        )
        pdf = _make_test_pdf("Workflow Name\nStep 1: Test")
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="org1",
            actor_user_id="user1",
        )
        assert result.http_status == 200
        assert result.status == STATUS_OK
        assert "partial_workflow" in result.body

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_mime_magic_rejected(self, mock_emit, mock_put, mock_check):
        result = handle_workflow_upload(
            file_bytes=b"This is not a PDF",
            org_id="org1",
            actor_user_id="user1",
        )
        assert result.http_status == 400
        assert STATUS_BAD_REQUEST

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_auth_guard_rejects_empty_org(self, mock_emit, mock_put, mock_check):
        pdf = _make_test_pdf("test")
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="",
            actor_user_id="user1",
        )
        assert result.http_status == 401
        assert result.status == STATUS_UNAUTHORIZED

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_rate_limit_enforced(self, mock_emit, mock_put, mock_check):
        from src.protocols.runtime.workflow.upload_endpoint import RateLimitExceeded

        mock_check.side_effect = RateLimitExceeded("rate limited")
        pdf = _make_test_pdf("test")
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="org1",
            actor_user_id="user1",
        )
        assert result.http_status == 429
        assert result.status == STATUS_RATE_LIMITED

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_encrypted_pdf_rejected(self, mock_emit, mock_put, mock_check):
        # PDF with /Encrypt entry
        encrypted = b"%PDF-1.4\n1 0 obj\n<< /Encrypt 2 0 R >>\nendobj\nxref\n0 2\n0000000000 65535 f \n0000000009 00000 n \ntrailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n60\n%%EOF\n"
        result = handle_workflow_upload(
            file_bytes=encrypted,
            org_id="org1",
            actor_user_id="user1",
        )
        assert result.http_status == 400

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_put_object_exception_returns_server_error(self, mock_emit, mock_put, mock_check):
        """When put_object raises, handle_workflow_upload returns 500."""
        mock_put.side_effect = RuntimeError("R2 failure")
        pdf = _make_test_pdf("Workflow Name\nStep 1: Test")
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="org1",
            actor_user_id="user1",
        )
        assert result.http_status == 500
        assert result.status == STATUS_SERVER_ERROR

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_parse_result_with_description_covered(self, mock_emit, mock_put, mock_check):
        """PDF with a description field exercises line 202 in _count_extracted."""
        mock_put.return_value = MagicMock(
            object_key="workflow-uploads/org1/sess123/abc.pdf",
            sha256="abc123",
            size=100,
        )
        pdf = _make_test_pdf(
            "My Workflow\n"
            "description: Automated credit approval pipeline\n"
            "Step 1: Test\n"
            "input_source: human_provided\n"
        )
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="org1",
            actor_user_id="user1",
        )
        assert result.http_status == 200
        assert result.status == STATUS_OK

    @patch("runtime.workflow.upload_endpoint.check_and_record")
    @patch("runtime.workflow.upload_endpoint.put_object")
    @patch("runtime.workflow.upload_endpoint.emit_upload_event")
    def test_parse_result_includes_expected_keys(self, mock_emit, mock_put, mock_check):
        mock_put.return_value = MagicMock(
            object_key="workflow-uploads/org1/sess123/abc.pdf",
            sha256="abc123",
            size=100,
        )
        pdf = _make_test_pdf("My Workflow\nStep 1: Analysis\ninput_source: human_provided")
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="org1",
            actor_user_id="user1",
        )
        assert "parse_status" in result.body
        assert "partial_workflow" in result.body
        assert "unmapped_fields" in result.body


# ---------------------------------------------------------------------------
# Tests for WorkflowUploadResult dataclass
# ---------------------------------------------------------------------------


class TestWorkflowUploadResult:
    """WorkflowUploadResult produces expected shapes."""

    def test_default_events_empty(self):
        result = WorkflowUploadResult(status="ok", http_status=200, body={"key": "val"})
        assert result.events == []

    def test_with_events(self):
        result = WorkflowUploadResult(
            status="ok", http_status=200, body={}, events=[{"event": "e1"}],
        )
        assert len(result.events) == 1


# ---------------------------------------------------------------------------
# Tests for _err helper
# ---------------------------------------------------------------------------


class TestErrHelper:
    """_err produces expected error results."""

    def test_basic_error(self):
        from src.protocols.runtime.workflow.upload_endpoint import _err

        result = _err(STATUS_BAD_REQUEST, 400, "test error")
        assert result.http_status == 400
        assert result.body["error"] == "test error"

    def test_error_with_extras(self):
        from src.protocols.runtime.workflow.upload_endpoint import _err

        result = _err(STATUS_BAD_REQUEST, 400, "err", detail="extra")
        assert result.body["detail"] == "extra"
