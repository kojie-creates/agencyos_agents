"""
Tests for ExecutionPathValidator — WQ-UNI-008
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.multi_framework.execution_path_validator import (
    ExecutionPathValidator,
    EvidenceSource,
    MAX_EVENT_AGE_SECONDS,
)


def _make_event(
    event_id: str = "evt-001",
    trace_id: str = "trace_abc123",
    event_type: str = "rtk_cross_framework_violation",
    timestamp_offset_seconds: int = 0,
) -> MagicMock:
    """Create a mock EventRecord with a configurable timestamp."""
    event = MagicMock()
    event.event_id = event_id
    event.trace_id = trace_id
    event.event_type = event_type
    ts = datetime.now(timezone.utc) - timedelta(seconds=timestamp_offset_seconds)
    event.timestamp = ts.isoformat()
    return event


def _make_log(events: list) -> MagicMock:
    """Create a mock ImmutableEventLog returning the given events."""
    log = MagicMock()
    log.get_events.return_value = events
    return log


class TestValidatesAgainstImmutableEventLogNotTestFixture:
    """test_validates_against_immutable_event_log_not_test_fixture"""

    def test_validates_against_immutable_event_log_not_test_fixture(self):
        """
        A valid non-test trace_id found in the ImmutableEventLog with a
        fresh timestamp must be classified as REAL_EXECUTION and is_valid=True.
        """
        fresh_event = _make_event(trace_id="trace_abc123", timestamp_offset_seconds=10)
        log = _make_log([fresh_event])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate("trace_abc123")

        assert result.is_valid is True
        assert result.source == EvidenceSource.REAL_EXECUTION
        log.get_events.assert_called_once_with(trace_id="trace_abc123")

    def test_real_trace_id_not_in_log_returns_not_found(self):
        """A non-test trace_id absent from the log must return NOT_FOUND."""
        log = _make_log([])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate("trace_xyz789")

        assert result.is_valid is False
        assert result.source == EvidenceSource.NOT_FOUND


class TestRejectsEvidenceFromTestPathOnly:
    """test_rejects_evidence_from_test_path_only"""

    @pytest.mark.parametrize("bad_trace_id", [
        "test_trace_001",
        "fixture_abc",
        "mock_compliance",
        "stub_framework_data",
        "TEST_UPPER_CASE",
        "fixture_",
    ])
    def test_rejects_evidence_from_test_path_only(self, bad_trace_id: str):
        """
        Trace IDs with test/fixture prefixes must be rejected as TEST_FIXTURE,
        regardless of whether the log contains matching events.
        """
        fresh_event = _make_event(trace_id=bad_trace_id, timestamp_offset_seconds=5)
        log = _make_log([fresh_event])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate(bad_trace_id)

        assert result.is_valid is False
        assert result.source == EvidenceSource.TEST_FIXTURE
        # The ImmutableEventLog must NOT be queried for test trace IDs.
        log.get_events.assert_not_called()

    def test_real_prefix_not_rejected(self):
        """
        A trace_id that does not start with any test prefix must not be
        rejected on prefix alone.
        """
        fresh_event = _make_event(trace_id="prod_trace_001", timestamp_offset_seconds=5)
        log = _make_log([fresh_event])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate("prod_trace_001")

        assert result.source != EvidenceSource.TEST_FIXTURE
        assert result.is_valid is True


class TestStaleEventLogEntryFlaggedUnverifiable:
    """test_stale_event_log_entry_flagged_unverifiable"""

    def test_stale_event_log_entry_flagged_unverifiable(self):
        """
        An event log entry older than MAX_EVENT_AGE_SECONDS must be
        classified as STALE and is_valid=False.
        """
        stale_offset = MAX_EVENT_AGE_SECONDS + 60  # 1 minute past the limit.
        stale_event = _make_event(
            trace_id="trace_real_001",
            timestamp_offset_seconds=stale_offset,
        )
        log = _make_log([stale_event])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate("trace_real_001")

        assert result.is_valid is False
        assert result.source == EvidenceSource.STALE

    def test_fresh_event_within_max_age_passes(self):
        """An event within MAX_EVENT_AGE_SECONDS must not be flagged stale."""
        fresh_event = _make_event(
            trace_id="trace_fresh_001",
            timestamp_offset_seconds=MAX_EVENT_AGE_SECONDS - 60,  # 1 minute before limit.
        )
        log = _make_log([fresh_event])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate("trace_fresh_001")

        assert result.is_valid is True
        assert result.source == EvidenceSource.REAL_EXECUTION

    def test_custom_max_age_respected(self):
        """
        A custom max_age_seconds parameter must be respected by validate().
        An event 30s old with max_age_seconds=10 must be flagged STALE.
        """
        event = _make_event(trace_id="trace_custom", timestamp_offset_seconds=30)
        log = _make_log([event])
        validator = ExecutionPathValidator(event_log=log)
        result = validator.validate("trace_custom", max_age_seconds=10)

        assert result.is_valid is False
        assert result.source == EvidenceSource.STALE
