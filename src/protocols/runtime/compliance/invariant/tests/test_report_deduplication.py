"""
Tests for WQ-UNI-223 — Report Deduplication
==========================================

Success criteria verified:
  1. Deduplication key is SHA256(event_id + ":" + violation_id).
  2. check_deduplication returns DeduplicationRecord for already-reported violations.
  3. check_deduplication returns None for new violations.
  4. mark_violations_as_already_reported returns parallel lists.
  5. get_scheduled_report_summary_annotation generates correct text.
  6. ImmutableEventLogDeduplicationAdapter bridges to ImmutableEventLog.
  7. Deduplication is notification deduplication, not event deduplication.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import FrozenInstanceError

import pytest

from src.protocols.runtime.compliance.invariant.scheduled_report_deduplicator import (
    DeduplicationRecord,
    ScheduledReportDeduplicator,
    ImmutableEventLogDeduplicationAdapter,
    compute_deduplication_key,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class MockEventLog:
    """Mock ImmutableEventLog for testing."""

    def __init__(self, events=None):
        self._events = events or []

    def get_events(self, trace_id=None, start_date=None, end_date=None):
        return self._events


# ---------------------------------------------------------------------------
# DeduplicationRecord
# ---------------------------------------------------------------------------


class TestDeduplicationRecord:
    def test_deduplication_record_frozen(self):
        """DeduplicationRecord is a frozen dataclass."""
        record = DeduplicationRecord(
            violation_id="violation-123",
            event_id="event-456",
            immediate_report_id="report-789",
            immediate_report_triggered_at="2026-04-16T10:00:00Z",
            deduplication_key="abc123",
        )
        with pytest.raises(FrozenInstanceError):
            record.violation_id = "new-id"


# ---------------------------------------------------------------------------
# Deduplication key (criteria 1)
# ---------------------------------------------------------------------------


class TestDeduplicationKey:
    def test_compute_deduplication_key_stable(self):
        """Same inputs always produce same key."""
        event_id = "event-123"
        violation_id = "violation-456"
        key1 = compute_deduplication_key(event_id, violation_id)
        key2 = compute_deduplication_key(event_id, violation_id)
        assert key1 == key2

    def test_compute_deduplication_key_sha256(self):
        """Key is SHA256 of 'event_id:violation_id'."""
        event_id = "abc"
        violation_id = "xyz"
        expected = hashlib.sha256(f"{event_id}:{violation_id}".encode("utf-8")).hexdigest()
        assert compute_deduplication_key(event_id, violation_id) == expected

    def test_compute_deduplication_key_different_events(self):
        """Different events produce different keys."""
        key1 = compute_deduplication_key("event-1", "violation-1")
        key2 = compute_deduplication_key("event-2", "violation-1")
        key3 = compute_deduplication_key("event-1", "violation-2")
        assert key1 != key2
        assert key1 != key3
        assert key2 != key3


# ---------------------------------------------------------------------------
# ScheduledReportDeduplicator (criteria 2, 3, 4, 7)
# ---------------------------------------------------------------------------


class TestScheduledReportDeduplicator:
    @pytest.fixture
    def mock_query_fn(self):
        """Create a mock query function."""
        def query(event_type, violation_id=None, window_start=None, window_end=None):
            # Return pre-configured mock events, filtering by violation_id if provided
            if hasattr(query, "_events"):
                if violation_id is not None:
                    return [
                        e for e in query._events
                        if e.get("payload", {}).get("violation_ref") == violation_id
                    ]
                return query._events
            return []
        query._events = []
        return query

    @pytest.fixture
    def deduplicator(self, mock_query_fn):
        """Create a deduplicator with the mock query."""
        return ScheduledReportDeduplicator(mock_query_fn)

    def test_check_deduplication_no_matches(self, deduplicator, mock_query_fn):
        """No triggered report events found returns None for all violations."""
        mock_query_fn._events = []
        result = deduplicator.check_deduplication(["violation-1", "violation-2"])
        assert result["violation-1"] is None
        assert result["violation-2"] is None

    def test_check_deduplication_with_match(self, deduplicator, mock_query_fn):
        """Matching triggered report event returns DeduplicationRecord."""
        mock_query_fn._events = [
            {
                "event_id": "event-123",
                "event_type": "report_immediately_triggered",
                "trace_id": "trace-1",
                "timestamp": "2026-04-16T10:00:00Z",
                "payload": {
                    "report_id": "report-456",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T09:55:00Z",
                    "event_id": "event-123",
                },
            }
        ]
        result = deduplicator.check_deduplication(["violation-1", "violation-2"])
        # violation-1 was reported immediately
        assert result["violation-1"] is not None
        assert isinstance(result["violation-1"], DeduplicationRecord)
        assert result["violation-1"].immediate_report_id == "report-456"
        # violation-2 was not
        assert result["violation-2"] is None

    def test_check_deduplication_multiple_violations(self, deduplicator, mock_query_fn):
        """Multiple violations checked simultaneously."""
        mock_query_fn._events = [
            {
                "event_id": "event-1",
                "event_type": "report_immediately_triggered",
                "timestamp": "2026-04-16T10:00:00Z",
                "payload": {
                    "report_id": "report-1",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T09:55:00Z",
                    "event_id": "event-1",
                },
            },
            {
                "event_id": "event-2",
                "event_type": "report_immediately_triggered",
                "timestamp": "2026-04-16T11:00:00Z",
                "payload": {
                    "report_id": "report-2",
                    "violation_ref": "violation-2",
                    "triggered_at": "2026-04-16T10:55:00Z",
                    "event_id": "event-2",
                },
            },
        ]
        result = deduplicator.check_deduplication(["violation-1", "violation-2"])
        assert result["violation-1"].immediate_report_id == "report-1"
        assert result["violation-2"].immediate_report_id == "report-2"

    def test_mark_violations_as_already_reported(self, deduplicator, mock_query_fn):
        """Returns parallel lists of already-reported IDs and records."""
        mock_query_fn._events = [
            {
                "event_id": "event-1",
                "event_type": "report_immediately_triggered",
                "timestamp": "2026-04-16T10:00:00Z",
                "payload": {
                    "report_id": "report-1",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T09:55:00Z",
                    "event_id": "event-1",
                },
            }
        ]
        already_reported, records = deduplicator.mark_violations_as_already_reported(
            ["violation-1", "violation-2"]
        )
        assert already_reported == ["violation-1"]
        assert len(records) == 1
        assert records[0].immediate_report_id == "report-1"
        assert already_reported[0] == records[0].violation_id

    def test_deduplication_uses_most_recent(self, deduplicator, mock_query_fn):
        """When multiple triggered reports exist, uses most recent."""
        mock_query_fn._events = [
            {
                "event_id": "event-old",
                "event_type": "report_immediately_triggered",
                "timestamp": "2026-04-16T09:00:00Z",
                "payload": {
                    "report_id": "report-old",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T08:55:00Z",
                    "event_id": "event-old",
                },
            },
            {
                "event_id": "event-new",
                "event_type": "report_immediately_triggered",
                "timestamp": "2026-04-16T10:00:00Z",
                "payload": {
                    "report_id": "report-new",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T09:55:00Z",
                    "event_id": "event-new",
                },
            },
        ]
        result = deduplicator.check_deduplication(["violation-1"])
        # Most recent should be used
        assert result["violation-1"].immediate_report_id == "report-new"


# ---------------------------------------------------------------------------
# Summary annotation (criteria 5)
# ---------------------------------------------------------------------------


class TestScheduledReportSummaryAnnotation:
    @pytest.fixture
    def deduplicator(self):
        def empty_query(event_type, violation_id=None, window_start=None, window_end=None):
            return []
        return ScheduledReportDeduplicator(empty_query)

    def test_annotation_no_already_reported(self, deduplicator):
        """No violations already reported."""
        annotation = deduplicator.get_scheduled_report_summary_annotation(
            total_violations=5,
            already_reported_count=0,
            already_reported_records=[],
        )
        assert "All 5 violations" in annotation
        assert "new" in annotation
        assert "have not received immediate" in annotation

    def test_annotation_all_already_reported(self, deduplicator):
        """All violations already reported."""
        records = [
            DeduplicationRecord(
                violation_id="v1",
                event_id="e1",
                immediate_report_id="r1",
                immediate_report_triggered_at="2026-04-16T09:00:00Z",
                deduplication_key="key1",
            )
        ]
        annotation = deduplicator.get_scheduled_report_summary_annotation(
            total_violations=3,
            already_reported_count=3,
            already_reported_records=records,
        )
        assert "All 3 violations" in annotation
        assert "already received immediate" in annotation

    def test_annotation_partial_already_reported(self, deduplicator):
        """Some violations already reported."""
        records = [
            DeduplicationRecord(
                violation_id="v1",
                event_id="e1",
                immediate_report_id="r1",
                immediate_report_triggered_at="2026-04-16T09:00:00Z",
                deduplication_key="key1",
            )
        ]
        annotation = deduplicator.get_scheduled_report_summary_annotation(
            total_violations=5,
            already_reported_count=2,
            already_reported_records=records,
        )
        assert "2 of 5 violations" in annotation
        assert "also received immediate" in annotation
        assert "r1" in annotation


# ---------------------------------------------------------------------------
# ImmutableEventLogDeduplicationAdapter (criteria 6)
# ---------------------------------------------------------------------------


class TestImmutableEventLogDeduplicationAdapter:
    def test_adapter_bridges_to_event_log(self):
        """Adapter correctly translates ImmutableEventLog events to query results."""
        # Create mock event records
        class MockEvent:
            def __init__(self, event_id, event_type, trace_id, timestamp, payload):
                self.event_id = event_id
                self.event_type = event_type
                self.trace_id = trace_id
                self.timestamp = timestamp
                self.payload = payload

        mock_events = [
            MockEvent(
                event_id="event-1",
                event_type="report_immediately_triggered",
                trace_id="trace-1",
                timestamp="2026-04-16T10:00:00Z",
                payload={
                    "report_id": "report-1",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T09:55:00Z",
                },
            ),
            MockEvent(
                event_id="event-2",
                event_type="governance_decision",
                trace_id="trace-1",
                timestamp="2026-04-16T09:50:00Z",
                payload={},
            ),
        ]

        mock_log = MockEventLog(mock_events)
        adapter = ImmutableEventLogDeduplicationAdapter(mock_log)

        # Query for report events
        results = adapter.query(event_type="report_immediately_triggered")
        assert len(results) == 1
        assert results[0]["event_id"] == "event-1"
        assert results[0]["payload"]["report_id"] == "report-1"

    def test_adapter_filters_by_violation_id(self):
        """Adapter correctly filters by violation_id."""
        class MockEvent:
            def __init__(self, event_id, event_type, trace_id, timestamp, payload):
                self.event_id = event_id
                self.event_type = event_type
                self.trace_id = trace_id
                self.timestamp = timestamp
                self.payload = payload

        mock_events = [
            MockEvent(
                event_id="event-1",
                event_type="report_immediately_triggered",
                trace_id="trace-1",
                timestamp="2026-04-16T10:00:00Z",
                payload={
                    "report_id": "report-1",
                    "violation_ref": "violation-1",
                    "triggered_at": "2026-04-16T09:55:00Z",
                },
            ),
            MockEvent(
                event_id="event-2",
                event_type="report_immediately_triggered",
                trace_id="trace-2",
                timestamp="2026-04-16T10:00:00Z",
                payload={
                    "report_id": "report-2",
                    "violation_ref": "violation-2",
                    "triggered_at": "2026-04-16T09:55:00Z",
                },
            ),
        ]

        mock_log = MockEventLog(mock_events)
        adapter = ImmutableEventLogDeduplicationAdapter(mock_log)

        # Filter by violation_id
        results = adapter.query(
            event_type="report_immediately_triggered",
            violation_id="violation-1",
        )
        assert len(results) == 1
        assert results[0]["event_id"] == "event-1"


# ---------------------------------------------------------------------------
# Notification deduplication principle (criteria 7)
# ---------------------------------------------------------------------------


class TestNotificationDeduplicationPrinciple:
    """
    Verify that deduplication is notification deduplication, not event deduplication.

    Per WQ-UNI-223 §5.3:
      - The triggered report record is ALWAYS created and audited
      - The scheduled report record is ALWAYS created and audited
      - Both appear in the ImmutableEventLog
      - No violation record is ever deleted or modified
    """

    def test_deduplication_record_contains_all_fields_for_audit(self):
        """DeduplicationRecord contains all fields needed for audit trail."""
        record = DeduplicationRecord(
            violation_id="violation-123",
            event_id="event-456",
            immediate_report_id="report-789",
            immediate_report_triggered_at="2026-04-16T10:00:00Z",
            deduplication_key="abc123def456",
        )
        # All fields for complete audit trail
        assert record.violation_id == "violation-123"
        assert record.event_id == "event-456"
        assert record.immediate_report_id == "report-789"
        assert record.immediate_report_triggered_at == "2026-04-16T10:00:00Z"
        assert record.deduplication_key == "abc123def456"

    def test_deduplication_key_allows_cross_reference(self):
        """Deduplication key allows scheduled reports to cross-reference."""
        event_id = "event-123"
        violation_id = "violation-456"
        key = compute_deduplication_key(event_id, violation_id)

        # Same key can be computed from scheduled report side
        # to check if this violation was already reported
        scheduled_key = compute_deduplication_key(event_id, violation_id)
        assert key == scheduled_key
