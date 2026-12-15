"""
Tests for GDPR Art.17 erasure executor for workflow upload store -- WQ-UNI-3010.

Covers:
  - execute_workflow_uploads_erasure happy path
  - Empty keys (NOT_FOUND path)
  - Partial deletion failures
  - Input validation (empty org_id / request_id)
  - _sha_from_key helper
  - _build_purged_event helper
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.gdpr.art17.schema import StoreErasureStatus
from src.protocols.runtime.workflow.upload_art17 import (
    WORKFLOW_UPLOAD_STORE_ID,
    WorkflowErasureResult,
    _build_purged_event,
    _sha_from_key,
    execute_workflow_uploads_erasure,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_engine():
    return MagicMock()


@pytest.fixture
def mock_r2_client():
    return MagicMock()


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


class TestInputValidation:
    """execute_workflow_uploads_erasure rejects invalid inputs."""

    def test_empty_org_id_raises(self, mock_engine, mock_r2_client):
        with pytest.raises(ValueError, match="org_id is required"):
            execute_workflow_uploads_erasure(
                engine=mock_engine,
                request_id="req-1",
                org_id="",
                r2_client=mock_r2_client,
                bucket="bucket",
            )

    def test_empty_request_id_raises(self, mock_engine, mock_r2_client):
        with pytest.raises(ValueError, match="request_id is required"):
            execute_workflow_uploads_erasure(
                engine=mock_engine,
                request_id="",
                org_id="org1",
                r2_client=mock_r2_client,
                bucket="bucket",
            )


# ---------------------------------------------------------------------------
# Core erasure
# ---------------------------------------------------------------------------


class TestExecuteErasure:
    """execute_workflow_uploads_erasure core logic."""

    def test_happy_path_erases_all_keys(self, mock_engine, mock_r2_client):
        """All keys deleted successfully; status=ERASED."""
        mock_r2_client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "workflow-uploads/org1/sess1/abc.pdf"},
                {"Key": "workflow-uploads/org1/sess2/def.pdf"},
            ]
        }

        result = execute_workflow_uploads_erasure(
            engine=mock_engine,
            request_id="req-1",
            org_id="org1",
            r2_client=mock_r2_client,
            bucket="bucket",
        )

        assert isinstance(result, WorkflowErasureResult)
        assert result.org_id == "org1"
        assert result.request_id == "req-1"
        assert result.keys_enumerated == 2
        assert result.keys_deleted == 2
        assert result.failures == []
        assert result.status == StoreErasureStatus.ERASED
        assert len(result.purged_events) == 2
        # Both delete_object calls made
        assert mock_r2_client.delete_object.call_count == 2
        # Engine status updated to ERASED
        mock_engine.update_store_status.assert_called_once_with(
            "req-1", WORKFLOW_UPLOAD_STORE_ID, StoreErasureStatus.ERASED,
        )

    def test_no_keys_returns_not_found(self, mock_engine, mock_r2_client):
        """When no keys match, status=NOT_FOUND."""
        mock_r2_client.list_objects_v2.return_value = {"Contents": []}

        result = execute_workflow_uploads_erasure(
            engine=mock_engine,
            request_id="req-1",
            org_id="org1",
            r2_client=mock_r2_client,
            bucket="bucket",
        )

        assert result.keys_enumerated == 0
        assert result.keys_deleted == 0
        assert result.failures == []
        assert result.status == StoreErasureStatus.NOT_FOUND
        assert result.purged_events == []
        mock_engine.update_store_status.assert_called_once_with(
            "req-1", WORKFLOW_UPLOAD_STORE_ID, StoreErasureStatus.NOT_FOUND,
        )
        # No delete attempted
        mock_r2_client.delete_object.assert_not_called()

    def test_partial_failures_returns_failed(self, mock_engine, mock_r2_client):
        """When some deletions fail, status=FAILED."""
        mock_r2_client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "workflow-uploads/org1/sess1/abc.pdf"},
                {"Key": "workflow-uploads/org1/sess2/def.pdf"},
            ]
        }
        # First delete succeeds, second fails
        mock_r2_client.delete_object.side_effect = [None, RuntimeError("network error")]

        result = execute_workflow_uploads_erasure(
            engine=mock_engine,
            request_id="req-1",
            org_id="org1",
            r2_client=mock_r2_client,
            bucket="bucket",
        )

        assert result.keys_enumerated == 2
        assert result.keys_deleted == 1
        assert len(result.failures) == 1
        assert "network error" in result.failures[0]
        assert result.status == StoreErasureStatus.FAILED
        assert len(result.purged_events) == 1  # only the successful one
        mock_engine.update_store_status.assert_called_once_with(
            "req-1", WORKFLOW_UPLOAD_STORE_ID, StoreErasureStatus.FAILED,
        )

    def test_all_failures_returns_failed(self, mock_engine, mock_r2_client):
        """When all deletions fail, status=FAILED, no purge events."""
        mock_r2_client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "workflow-uploads/org1/sess1/abc.pdf"},
            ]
        }
        mock_r2_client.delete_object.side_effect = RuntimeError("network error")

        result = execute_workflow_uploads_erasure(
            engine=mock_engine,
            request_id="req-1",
            org_id="org1",
            r2_client=mock_r2_client,
            bucket="bucket",
        )

        assert result.keys_enumerated == 1
        assert result.keys_deleted == 0
        assert len(result.failures) == 1
        assert result.status == StoreErasureStatus.FAILED
        assert len(result.purged_events) == 0

    def test_uses_upload_id_resolver(self, mock_engine, mock_r2_client):
        """upload_id_resolver maps keys to upload_ids."""
        mock_r2_client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "workflow-uploads/org1/sess1/abc.pdf"},
            ]
        }

        def resolver(key: str) -> str:
            return f"resolved-{key.split('/')[-1]}"

        result = execute_workflow_uploads_erasure(
            engine=mock_engine,
            request_id="req-1",
            org_id="org1",
            r2_client=mock_r2_client,
            bucket="bucket",
            upload_id_resolver=resolver,
        )

        assert result.keys_deleted == 1
        assert len(result.purged_events) == 1
        assert result.purged_events[0]["upload_id"] == "resolved-abc.pdf"

    def test_prefix_scoped_to_org(self, mock_engine, mock_r2_client):
        """Prefix is workflow-uploads/{org_id}/."""
        mock_r2_client.list_objects_v2.return_value = {"Contents": []}

        execute_workflow_uploads_erasure(
            engine=mock_engine,
            request_id="req-1",
            org_id="org42",
            r2_client=mock_r2_client,
            bucket="my-bucket",
        )

        mock_r2_client.list_objects_v2.assert_called_once_with(
            Bucket="my-bucket", Prefix="workflow-uploads/org42/"
        )

    def test_workflow_upload_store_id_constant(self):
        assert WORKFLOW_UPLOAD_STORE_ID == "workflow_uploads"


# ---------------------------------------------------------------------------
# _sha_from_key
# ---------------------------------------------------------------------------


class TestShaFromKey:
    """_sha_from_key extracts SHA from object key."""

    def test_with_pdf_extension(self):
        result = _sha_from_key("workflow-uploads/org1/sess1/abc123def.pdf")
        assert result == "abc123def"

    def test_without_pdf_extension(self):
        result = _sha_from_key("workflow-uploads/org1/sess1/abc123def")
        assert result == "abc123def"

    def test_empty_tail(self):
        result = _sha_from_key("prefix/org/sess/")
        assert result == ""


# ---------------------------------------------------------------------------
# _build_purged_event
# ---------------------------------------------------------------------------


class TestBuildPurgedEvent:
    """_build_purged_event builds correct event dict."""

    def test_event_structure(self):
        event = _build_purged_event(
            upload_id="upload-abc",
            org_id="org1",
            retention_policy="art17_erasure",
            r2_key="workflow-uploads/org1/sess1/abc.pdf",
            erasure_request_id="req-1",
        )
        assert isinstance(event, dict)
        assert event["upload_id"] == "upload-abc"
        assert event["org_id"] == "org1"
        assert event["object_key"] == "workflow-uploads/org1/sess1/abc.pdf"
        assert event["retention_policy"] == "art17_erasure"
        assert event["erasure_request_id"] == "req-1"
        assert "event_id" in event

# ---------------------------------------------------------------------------
# WorkflowErasureResult dataclass
# ---------------------------------------------------------------------------


class TestWorkflowErasureResult:
    """WorkflowErasureResult produces expected shapes."""

    def test_default_purged_events_empty(self):
        result = WorkflowErasureResult(
            org_id="org1",
            request_id="req-1",
            keys_enumerated=0,
            keys_deleted=0,
            failures=[],
            status=StoreErasureStatus.ERASED,
        )
        assert result.purged_events == []

    def test_with_purged_events(self):
        result = WorkflowErasureResult(
            org_id="org1",
            request_id="req-1",
            keys_enumerated=2,
            keys_deleted=2,
            failures=[],
            status=StoreErasureStatus.ERASED,
            purged_events=[{"key": "obj1"}, {"key": "obj2"}],
        )
        assert len(result.purged_events) == 2
