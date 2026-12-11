"""
Tests for MeteringBuffer -- WQ-UNI-3178 (Item 4b)
==================================================
Unit tests for the batched async ImmutableEventLog write buffer.

Tests cover:
  - append() buffers events and flush_batch_size triggers immediate flush
  - flush() writes buffered events to ImmutableEventLog
  - Failed event_log writes are re-queued for retry
  - start()/stop() lifecycle
  - pending_count() reflects buffer state
"""

from __future__ import annotations

from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.metering.buffer import MeteringBuffer
from src.protocols.runtime.metering.metering_models import (
    MeteringEvent,
    METERING_CATEGORY_ENFORCEMENT,
    METERING_CATEGORY_ADMISSION,
)


@pytest.fixture
def mock_event_log():
    """Return a MagicMock ImmutableEventLog."""
    event_log = MagicMock()
    event_log.append_event.return_value = "evt-001"
    return event_log


@pytest.fixture
def sample_event():
    """Return a valid MeteringEvent for testing."""
    return MeteringEvent.create(
        tenant_id="tenant-buf",
        event_category=METERING_CATEGORY_ENFORCEMENT,
        canonical_event_type="metering_enforcement",
        period_start="2026-05-01T00:00:00Z",
        period_end="2026-06-01T00:00:00Z",
        trace_id="trace-buf",
        region="EU",
        jurisdiction="EU",
    )


class TestMeteringBufferAppend:
    """Tests for MeteringBuffer.append()."""

    def test_append_adds_to_buffer(self, mock_event_log, sample_event):
        """append() adds event to internal buffer."""
        buffer = MeteringBuffer(event_log=mock_event_log, flush_batch_size=10)
        buffer.append(sample_event)
        assert buffer.pending_count() == 1

    def test_append_triggers_flush_at_batch_size(self, mock_event_log):
        """append() triggers immediate flush when buffer reaches flush_batch_size."""
        buffer = MeteringBuffer(event_log=mock_event_log, flush_batch_size=3)

        event = MeteringEvent.create(
            tenant_id="t1",
            event_category=METERING_CATEGORY_ADMISSION,
            canonical_event_type="metering_admission",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            trace_id="t1",
            region="EU",
            jurisdiction="EU",
        )

        # Append 3 events - the 3rd triggers immediate flush
        buffer.append(event)
        buffer.append(event)
        assert buffer.pending_count() == 2  # Not yet flushed
        buffer.append(event)  # This triggers flush
        assert buffer.pending_count() == 0  # Flushed

    def test_append_does_not_flush_below_batch_size(self, mock_event_log, sample_event):
        """append() does NOT flush when buffer is below threshold."""
        buffer = MeteringBuffer(event_log=mock_event_log, flush_batch_size=100)
        buffer.append(sample_event)
        assert buffer.pending_count() == 1
        mock_event_log.append_event.assert_not_called()


class TestMeteringBufferFlush:
    """Tests for MeteringBuffer.flush()."""

    def test_flush_writes_events_to_log(self, mock_event_log, sample_event):
        """flush() writes buffered events to ImmutableEventLog."""
        buffer = MeteringBuffer(event_log=mock_event_log)
        buffer.append(sample_event)
        buffer.append(sample_event)

        buffer.flush()

        assert mock_event_log.append_event.call_count == 2
        assert buffer.pending_count() == 0

    def test_flush_passes_correct_args(self, mock_event_log):
        """flush() passes correct arguments to ImmutableEventLog.append_event."""
        buffer = MeteringBuffer(event_log=mock_event_log)
        event = MeteringEvent.create(
            tenant_id="t-args",
            event_category=METERING_CATEGORY_ENFORCEMENT,
            canonical_event_type="metering_enforcement",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            trace_id="trace-args",
            region="US",
            jurisdiction="US",
        )
        buffer.append(event)
        buffer.flush()

        mock_event_log.append_event.assert_called_once()
        args, kwargs = mock_event_log.append_event.call_args
        assert kwargs["trace_id"] == "trace-args"
        assert kwargs["event_type"] == "metering_enforcement"
        assert kwargs["region"] == "US"
        assert kwargs["jurisdiction"] == "US"
        assert "tenant_id" in kwargs["payload"]

    def test_flush_empty_buffer_is_noop(self, mock_event_log):
        """flush() on empty buffer does nothing."""
        buffer = MeteringBuffer(event_log=mock_event_log)
        buffer.flush()
        mock_event_log.append_event.assert_not_called()

    def test_flush_failure_re_queues_events(self, mock_event_log, sample_event):
        """flush() re-queues events when ImmutableEventLog.append_event fails."""
        mock_event_log.append_event.side_effect = RuntimeError("log full")
        buffer = MeteringBuffer(event_log=mock_event_log)
        buffer.append(sample_event)
        buffer.append(sample_event)

        buffer.flush()

        # Events should be re-queued for retry
        assert buffer.pending_count() == 2
        # append_event was called for both events
        assert mock_event_log.append_event.call_count == 2

    def test_flush_partial_failure_re_queues_failed_only(self, mock_event_log):
        """flush() re-queues only the events that failed."""
        call_count = {"n": 0}

        def failing_append(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise RuntimeError("first fails")
            return "evt-ok"

        mock_event_log.append_event.side_effect = failing_append
        buffer = MeteringBuffer(event_log=mock_event_log)

        event_a = MeteringEvent.create(
            tenant_id="t-a", event_category=METERING_CATEGORY_ENFORCEMENT,
            canonical_event_type="metering_enforcement",
            period_start="2026-05-01T00:00:00Z", period_end="2026-06-01T00:00:00Z",
            trace_id="trace-a", region="EU", jurisdiction="EU",
        )
        event_b = MeteringEvent.create(
            tenant_id="t-b", event_category=METERING_CATEGORY_ADMISSION,
            canonical_event_type="metering_admission",
            period_start="2026-05-01T00:00:00Z", period_end="2026-06-01T00:00:00Z",
            trace_id="trace-b", region="EU", jurisdiction="EU",
        )

        buffer.append(event_a)
        buffer.append(event_b)
        buffer.flush()

        # One event should be re-queued (the failed one)
        assert buffer.pending_count() == 1
        assert mock_event_log.append_event.call_count == 2


class TestMeteringBufferLifecycle:
    """Tests for start/stop lifecycle."""

    def test_start_stop_lifecycle(self, mock_event_log, sample_event):
        """start()/stop() can be called and buffer flushes remaining on stop."""
        buffer = MeteringBuffer(event_log=mock_event_log, flush_interval_s=1.0)
        buffer.append(sample_event)
        assert buffer.pending_count() == 1

        buffer.stop(flush_remaining=True)
        assert buffer.pending_count() == 0
        mock_event_log.append_event.assert_called_once()

    def test_stop_no_flush_leaves_events(self, mock_event_log, sample_event):
        """stop(flush_remaining=False) does not flush events."""
        buffer = MeteringBuffer(event_log=mock_event_log)
        buffer.append(sample_event)
        buffer.stop(flush_remaining=False)
        assert buffer.pending_count() == 1

    def test_pending_count_after_multiple_appends(self, mock_event_log, sample_event):
        """pending_count() returns correct count after multiple appends."""
        buffer = MeteringBuffer(event_log=mock_event_log, flush_batch_size=100)
        buffer.append(sample_event)
        buffer.append(sample_event)
        buffer.append(sample_event)
        assert buffer.pending_count() == 3


class TestMeteringBufferEdgeCases:
    """Edge cases for MeteringBuffer."""

    def test_default_flush_interval(self, mock_event_log):
        """Default flush_interval_s is 0.5."""
        buffer = MeteringBuffer(event_log=mock_event_log)
        assert buffer._flush_interval_s == 0.5

    def test_default_flush_batch_size(self, mock_event_log):
        """Default flush_batch_size is 100."""
        buffer = MeteringBuffer(event_log=mock_event_log)
        assert buffer._flush_batch_size == 100
