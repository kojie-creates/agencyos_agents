# coding: utf-8
# WQ-UNI-3451
"""
Tests for EU database submission adapter (eu_db_submission_adapter.py).

Covers: SubmissionStatus enum, SubmissionResult, SubmissionAdapter ABC,
HttpEuDbAdapter, FilesystemQueueAdapter, get_submission_adapter() factory,
and relaxed Art49RegistrationPayload status validation.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter_schema import Art63FilterCondition
from src.protocols.runtime.compliance.eu_ai_act.art6_4_self_assessment import (
    Art49RegistrationPayload,
)
from src.protocols.runtime.compliance.eu_ai_act.eu_db_submission_adapter import (
    SubmissionStatus,
    SubmissionResult,
    SubmissionAdapter,
    HttpEuDbAdapter,
    FilesystemQueueAdapter,
    get_submission_adapter,
)


def _make_payload(
    submission_status: str = "prepared_not_submitted",
    registration_id: str = "art49-test-3451",
) -> Art49RegistrationPayload:
    """Factory helper for creating a minimal valid Art49RegistrationPayload."""
    return Art49RegistrationPayload(
        registration_id=registration_id,
        system_id="sys-3451",
        provider_name="Test Provider",
        provider_country="IE",
        provider_contact="test@example.test",
        system_name="Test System",
        system_description="Test description.",
        annex_iii_area="education",
        art6_3_condition=Art63FilterCondition.PREPARATORY_TASK,
        self_assessment_ref="art64-sys-3451",
        evidence_refs=("evidence://test-3451",),
        public_summary="Test summary for Article 49.",
        prepared_at=datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc),
        placed_on_market_date=datetime(2099, 1, 1, tzinfo=timezone.utc),
        submission_status=submission_status,
    )


# ---------------------------------------------------------------------------
# SubmissionStatus enum
# ---------------------------------------------------------------------------

class TestSubmissionStatus:
    """REQ-3451-001"""

    def test_all_five_values_exist(self):
        values = {s.value for s in SubmissionStatus}
        assert values == {
            "prepared_not_submitted",
            "queued_for_submission",
            "submitted_pending_acknowledgement",
            "acknowledged",
            "rejected",
        }

    def test_enum_is_str_subclass(self):
        assert issubclass(SubmissionStatus, str)
        assert SubmissionStatus.PREPARED_NOT_SUBMITTED == "prepared_not_submitted"


# ---------------------------------------------------------------------------
# SubmissionResult
# ---------------------------------------------------------------------------

class TestSubmissionResult:
    """REQ-3451-008"""

    def test_result_holds_payload_and_status(self):
        payload = _make_payload()
        result = SubmissionResult(
            status=SubmissionStatus.QUEUED_FOR_SUBMISSION,
            message="Queued",
            payload=payload,
        )
        assert result.status == SubmissionStatus.QUEUED_FOR_SUBMISSION
        assert result.message == "Queued"
        assert result.payload is payload

    def test_result_is_frozen(self):
        payload = _make_payload()
        result = SubmissionResult(
            status=SubmissionStatus.ACKNOWLEDGED,
            message="ok",
            payload=payload,
        )
        with pytest.raises(Exception):
            result.status = SubmissionStatus.REJECTED  # type: ignore[misc]


# ---------------------------------------------------------------------------
# SubmissionAdapter ABC
# ---------------------------------------------------------------------------

class TestSubmissionAdapterABC:
    """REQ-3451-002"""

    def test_cannot_instantiate_abstract_adapter(self):
        with pytest.raises(TypeError):
            SubmissionAdapter()  # type: ignore[abstract]

    def test_subclass_must_implement_all_methods(self):
        class IncompleteAdapter(SubmissionAdapter):
            def submit(self, payload):
                pass  # pragma: no cover

        with pytest.raises(TypeError):
            IncompleteAdapter()  # type: ignore[abstract]

    def test_full_subclass_is_valid(self):
        class CompleteAdapter(SubmissionAdapter):
            def submit(self, payload):
                return SubmissionResult(
                    status=SubmissionStatus.QUEUED_FOR_SUBMISSION,
                    message="ok",
                    payload=payload,
                )

            def acknowledge(self, payload):
                return SubmissionResult(
                    status=SubmissionStatus.ACKNOWLEDGED,
                    message="ok",
                    payload=payload,
                )

            def record_rejection(self, payload, reason):
                return SubmissionResult(
                    status=SubmissionStatus.REJECTED,
                    message=reason,
                    payload=payload,
                )

        adapter = CompleteAdapter()
        payload = _make_payload()
        result = adapter.submit(payload)
        assert result.status == SubmissionStatus.QUEUED_FOR_SUBMISSION


# ---------------------------------------------------------------------------
# Fake adapters for testing
# ---------------------------------------------------------------------------

class FakeHttpAdapter(SubmissionAdapter):
    """Fake HTTP adapter that always succeeds."""

    def submit(self, payload):
        new_payload = Art49RegistrationPayload(
            **{
                **payload.__dict__,
                "submission_status": (
                    SubmissionStatus.SUBMITTED_PENDING_ACKNOWLEDGEMENT.value
                ),
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.SUBMITTED_PENDING_ACKNOWLEDGEMENT,
            message="Submitted (fake)",
            payload=new_payload,
        )

    def acknowledge(self, payload):
        new_payload = Art49RegistrationPayload(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.ACKNOWLEDGED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.ACKNOWLEDGED,
            message="Acknowledged (fake)",
            payload=new_payload,
        )

    def record_rejection(self, payload, reason):
        new_payload = Art49RegistrationPayload(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.REJECTED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.REJECTED,
            message=f"Rejected: {reason} (fake)",
            payload=new_payload,
        )


class FakeFilesystemAdapter(SubmissionAdapter):
    """Fake filesystem adapter that uses a temp directory."""

    def __init__(self, temp_dir: Path):
        self._temp_dir = temp_dir

    def submit(self, payload):
        new_payload = Art49RegistrationPayload(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.QUEUED_FOR_SUBMISSION.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.QUEUED_FOR_SUBMISSION,
            message="Queued (fake)",
            payload=new_payload,
        )

    def acknowledge(self, payload):
        new_payload = Art49RegistrationPayload(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.ACKNOWLEDGED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.ACKNOWLEDGED,
            message="Acknowledged (fake)",
            payload=new_payload,
        )

    def record_rejection(self, payload, reason):
        new_payload = Art49RegistrationPayload(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.REJECTED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.REJECTED,
            message=f"Rejected: {reason} (fake)",
            payload=new_payload,
        )


# ---------------------------------------------------------------------------
# HttpEuDbAdapter
# ---------------------------------------------------------------------------

class TestHttpEuDbAdapter:
    """REQ-UNI-3451-003"""

    def test_requires_url(self):
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="EU_DB_SUBMISSION_URL is required"):
                HttpEuDbAdapter()

    def test_constructor_accepts_explicit_url(self):
        adapter = HttpEuDbAdapter(url="http://example.test/submit")
        assert adapter._url == "http://example.test/submit"

    def test_constructor_reads_env(self):
        with patch.dict(
            os.environ,
            {"EU_DB_SUBMISSION_URL": "http://env.test/submit"},
            clear=True,
        ):
            adapter = HttpEuDbAdapter()
            assert adapter._url == "http://env.test/submit"

    def test_submit_2xx_sets_submitted_pending_acknowledgement(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result = adapter.submit(payload)
        assert result.status == SubmissionStatus.SUBMITTED_PENDING_ACKNOWLEDGEMENT
        assert result.payload.submission_status == "submitted_pending_acknowledgement"

    def test_acknowledge_sets_acknowledged(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result = adapter.acknowledge(payload)
        assert result.status == SubmissionStatus.ACKNOWLEDGED
        assert result.payload.submission_status == "acknowledged"

    def test_record_rejection_sets_rejected(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result = adapter.record_rejection(payload, "Invalid registration")
        assert result.status == SubmissionStatus.REJECTED
        assert result.payload.submission_status == "rejected"
        assert "Invalid registration" in result.message

    def test_original_payload_unchanged_after_submit(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        original_status = payload.submission_status
        result = adapter.submit(payload)
        assert payload.submission_status == original_status  # immutable
        assert result.payload.submission_status != original_status

    def test_real_adapter_acknowledge(self):
        """Coverage: HttpEuDbAdapter.acknowledge produces ACKNOWLEDGED."""
        adapter = HttpEuDbAdapter(url="http://example.test/submit")
        payload = _make_payload()
        result = adapter.acknowledge(payload)
        assert result.status == SubmissionStatus.ACKNOWLEDGED
        assert result.payload.submission_status == "acknowledged"

    def test_real_adapter_record_rejection(self):
        """Coverage: HttpEuDbAdapter.record_rejection produces REJECTED."""
        adapter = HttpEuDbAdapter(url="http://example.test/submit")
        payload = _make_payload()
        result = adapter.record_rejection(payload, "Missing required fields")
        assert result.status == SubmissionStatus.REJECTED
        assert result.payload.submission_status == "rejected"
        assert "Missing required fields" in result.message

    def test_submit_http_2xx(self):
        """Coverage: HttpEuDbAdapter.submit on HTTP 200."""
        from unittest.mock import MagicMock

        adapter = HttpEuDbAdapter(url="http://example.test/submit")
        payload = _make_payload()
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            result = adapter.submit(payload)

        assert result.status == SubmissionStatus.SUBMITTED_PENDING_ACKNOWLEDGEMENT
        assert result.payload.submission_status == "submitted_pending_acknowledgement"

    def test_submit_http_error(self):
        """Coverage: HttpEuDbAdapter.submit on non-2xx response."""
        from unittest.mock import MagicMock

        adapter = HttpEuDbAdapter(url="http://example.test/submit")
        payload = _make_payload()
        mock_response = MagicMock()
        mock_response.status = 500
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            result = adapter.submit(payload)

        assert result.status == SubmissionStatus.REJECTED
        assert "HTTP 500" in result.message

    def test_submit_exception(self):
        """Coverage: HttpEuDbAdapter.submit on network exception."""
        adapter = HttpEuDbAdapter(url="http://example.test/submit")
        payload = _make_payload()

        with patch(
            "urllib.request.urlopen",
            side_effect=OSError("Connection refused"),
        ):
            result = adapter.submit(payload)

        # On exception, status unchanged and payload is original
        assert result.status.value == payload.submission_status
        assert result.payload is payload
        assert "Connection refused" in result.message


# ---------------------------------------------------------------------------
# FilesystemQueueAdapter
# ---------------------------------------------------------------------------

class TestFilesystemQueueAdapter:
    """REQ-3451-004"""

    def test_submit_queues_and_sets_status(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = FilesystemQueueAdapter(queue_dir=tmpdir)
            payload = _make_payload()
            result = adapter.submit(payload)

            assert result.status == SubmissionStatus.QUEUED_FOR_SUBMISSION
            assert result.payload.submission_status == "queued_for_submission"

    def test_submit_writes_to_jsonl_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = FilesystemQueueAdapter(queue_dir=tmpdir)
            payload = _make_payload()
            adapter.submit(payload)

            queue_file = Path(tmpdir) / "submission_queue.jsonl"
            assert queue_file.exists()
            lines = queue_file.read_text().strip().split("\n")
            assert len(lines) == 1
            entry = json.loads(lines[0])
            assert entry["submission_status"] == "queued_for_submission"
            assert entry["registration_id"] == "art49-test-3451"
            assert "queued_at" in entry

    def test_submit_appends_multiple_entries(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = FilesystemQueueAdapter(queue_dir=tmpdir)
            adapter.submit(_make_payload(registration_id="art49-a"))
            adapter.submit(_make_payload(registration_id="art49-b"))

            queue_file = Path(tmpdir) / "submission_queue.jsonl"
            lines = queue_file.read_text().strip().split("\n")
            assert len(lines) == 2

    def test_acknowledge_sets_acknowledged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = FilesystemQueueAdapter(queue_dir=tmpdir)
            payload = _make_payload(submission_status="queued_for_submission")
            result = adapter.acknowledge(payload)
            assert result.status == SubmissionStatus.ACKNOWLEDGED
            assert result.payload.submission_status == "acknowledged"

    def test_record_rejection_sets_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = FilesystemQueueAdapter(queue_dir=tmpdir)
            payload = _make_payload()
            result = adapter.record_rejection(payload, "Missing fields")
            assert result.status == SubmissionStatus.REJECTED
            assert result.payload.submission_status == "rejected"


# ---------------------------------------------------------------------------
# get_submission_adapter() factory
# ---------------------------------------------------------------------------

class TestGetSubmissionAdapter:
    """REQ-3451-005"""

    def test_disabled_returns_none(self):
        with patch.dict(os.environ, {}, clear=True):
            adapter = get_submission_adapter()
            assert adapter is None

    def test_explicit_disabled_returns_none(self):
        with patch.dict(
            os.environ, {"EU_DB_SUBMISSION_MODE": "disabled"}, clear=True
        ):
            adapter = get_submission_adapter()
            assert adapter is None

    def test_http_mode_returns_http_adapter(self):
        with patch.dict(
            os.environ,
            {
                "EU_DB_SUBMISSION_MODE": "http",
                "EU_DB_SUBMISSION_URL": "http://example.test/submit",
            },
            clear=True,
        ):
            adapter = get_submission_adapter()
            assert isinstance(adapter, HttpEuDbAdapter)

    def test_filesystem_mode_returns_filesystem_adapter(self):
        with patch.dict(
            os.environ, {"EU_DB_SUBMISSION_MODE": "filesystem"}, clear=True
        ):
            adapter = get_submission_adapter()
            assert isinstance(adapter, FilesystemQueueAdapter)

    def test_unknown_mode_returns_none(self):
        with patch.dict(
            os.environ, {"EU_DB_SUBMISSION_MODE": "unknown"}, clear=True
        ):
            adapter = get_submission_adapter()
            assert adapter is None


# ---------------------------------------------------------------------------
# Art49RegistrationPayload: relaxed status validation
# ---------------------------------------------------------------------------

class TestPayloadStatusValidation:
    """REQ-3451-006, REQ-3451-010"""

    def test_default_status_is_prepared_not_submitted(self):
        payload = _make_payload()
        assert payload.submission_status == "prepared_not_submitted"

    def test_accepts_all_valid_status_values(self):
        for status in SubmissionStatus:
            payload = _make_payload(submission_status=status.value)
            assert payload.submission_status == status.value

    def test_rejects_invalid_status(self):
        with pytest.raises(ValueError, match="submission_status must be one of"):
            _make_payload(submission_status="invalid_status")

    def test_rejects_empty_status(self):
        with pytest.raises(ValueError, match="submission_status must be one of"):
            _make_payload(submission_status="")


# ---------------------------------------------------------------------------
# Ack/rejection callbacks produce new payloads
# ---------------------------------------------------------------------------

class TestAdapterCallbacks:
    """REQ-3451-007"""

    def test_submit_returns_new_payload_instance(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result = adapter.submit(payload)
        assert result.payload is not payload
        assert result.payload.submission_status != payload.submission_status

    def test_acknowledge_returns_new_payload_instance(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result = adapter.acknowledge(payload)
        assert result.payload is not payload
        assert result.payload.submission_status == "acknowledged"

    def test_rejection_returns_new_payload_instance(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result = adapter.record_rejection(payload, "test reason")
        assert result.payload is not payload
        assert result.payload.submission_status == "rejected"

    def test_full_lifecycle_transitions(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        assert payload.submission_status == "prepared_not_submitted"

        result1 = adapter.submit(payload)
        assert result1.payload.submission_status == "submitted_pending_acknowledgement"

        result2 = adapter.acknowledge(result1.payload)
        assert result2.payload.submission_status == "acknowledged"

    def test_rejection_lifecycle(self):
        adapter = FakeHttpAdapter()
        payload = _make_payload()
        result1 = adapter.submit(payload)
        result2 = adapter.record_rejection(result1.payload, "Invalid data")
        assert result2.payload.submission_status == "rejected"
        # Original payload still unchanged
        assert payload.submission_status == "prepared_not_submitted"


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    """REQ-3451-010"""

    def test_existing_constructor_unchanged(self):
        """The payload constructor still works without passing submission_status."""
        payload = Art49RegistrationPayload(
            registration_id="art49-test-3451",
            system_id="sys-3451",
            provider_name="Test Provider",
            provider_country="IE",
            provider_contact="test@example.test",
            system_name="Test System",
            system_description="Test description.",
            annex_iii_area="education",
            art6_3_condition=Art63FilterCondition.PREPARATORY_TASK,
            self_assessment_ref="art64-sys-3451",
            evidence_refs=("evidence://test-3451",),
            public_summary="Test summary.",
            prepared_at=datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc),
            placed_on_market_date=datetime(2099, 1, 1, tzinfo=timezone.utc),
        )
        assert payload.submission_status == "prepared_not_submitted"

    def test_to_dict_default_status(self):
        payload = _make_payload()
        data = payload.to_dict()
        assert data["submission_status"] == "prepared_not_submitted"

    def test_to_dict_after_status_change(self):
        payload = _make_payload(submission_status="acknowledged")
        data = payload.to_dict()
        assert data["submission_status"] == "acknowledged"
