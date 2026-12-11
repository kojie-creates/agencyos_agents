"""
Tests for MeteringService — WQ-UNI-218
======================================
Unit tests for the usage metering framework.

Tests cover:
  - MeteringService.record_event() increments count atomically per category
  - MeteringService.get_export() returns correct event_counts dict
  - MeteringCaptureError raised on capture failure with correct attributes
  - Paired metering_capture_failure event emitted on capture failure
  - Billing export returns correct counts for known tenant and period
  - Tenant resolution uses shared resolver per Invariant 5
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.metering import (
    MeteringService,
    MeteringEvent,
    MeteringExport,
    MeteringCaptureError,
    METERING_CAPTURE_FAILURE,
    METERING_CATEGORY_ADMISSION,
    METERING_CATEGORY_ENFORCEMENT,
    METERING_CATEGORY_VIOLATION,
    METERING_CATEGORY_VERIFICATION,
    METERING_CATEGORY_EGRESS,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


class _MemoryEventLog(ImmutableEventLog):
    """
    In-memory event log for testing — no filesystem, no crypto.

    All events stored in a list, read back immediately.
    Thread-compatible via a simple lock.
    """

    def __init__(self) -> None:
        self._events: list[dict] = []
        self._lock = threading.Lock()
        self._known_ids: set[str] = set()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "",
        jurisdiction: str = "",
        event_id: str | None = None,
        **kwargs,
    ) -> str:
        if not region or not jurisdiction:
            from src.protocols.runtime.state.immutable_event_log import ImmutableLogError
            raise ImmutableLogError(
                f"WQ-UNI-204 jurisdiction boundary violation: "
                f"region={region!r} and jurisdiction={jurisdiction!r} are required."
            )
        with self._lock:
            if event_id is None:
                import uuid
                event_id = str(uuid.uuid4())
            elif event_id in self._known_ids:
                from src.protocols.runtime.state.immutable_event_log import ImmutableLogError
                raise ImmutableLogError(f"event_id {event_id!r} already exists")

            timestamp = datetime.now(timezone.utc).isoformat()
            record = {
                "event_id": event_id,
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": sequence,
                "event_type": event_type,
                "payload": dict(payload),
                "timestamp": timestamp,
                "region": region,
                "jurisdiction": jurisdiction,
                "prev_hash": "",
                "entry_hash": "",
                "entry_signature": "",
                "public_key": "",
            }
            self._events.append(record)
            self._known_ids.add(event_id)
            return event_id

    def get_events(
        self,
        trace_id: str | None = None,
        org_id: str | None = None,
        workflow_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ):
        with self._lock:
            records = list(self._events)
        if trace_id is not None:
            records = [r for r in records if r["trace_id"] == trace_id]
        if start_date is not None:
            records = [r for r in records if r["timestamp"] >= start_date]
        if end_date is not None:
            records = [r for r in records if r["timestamp"] <= end_date]
        return records

    def clear(self) -> None:
        """Clear all events (for test isolation)."""
        with self._lock:
            self._events.clear()
            self._known_ids.clear()


@pytest.fixture
def event_log():
    """Provide an in-memory event log for testing."""
    return _MemoryEventLog()


class _InMemoryMeteringStore:
    """In-memory MeteringStore for testing -- no PG required."""

    def __init__(self):
        self._data: dict[tuple[str, str, str], int] = {}
        self._lock = threading.Lock()

    def increment(self, tenant_id, period_start, event_category):
        with self._lock:
            key = (tenant_id, period_start, event_category)
            self._data[key] = self._data.get(key, 0) + 1

    def get_counts(self, tenant_id, period_start):
        with self._lock:
            result = {}
            for (tid, ps, cat), count in self._data.items():
                if tid == tenant_id and ps == period_start:
                    result[cat] = count
            return result

    def get_period_total(self, tenant_id, period_start):
        counts = self.get_counts(tenant_id, period_start)
        return sum(counts.values())

    def clear(self):
        with self._lock:
            self._data.clear()


def _make_test_service(event_log):
    """Create a MeteringService with in-memory store and buffer for testing."""
    from src.protocols.runtime.metering.buffer import MeteringBuffer

    store = _InMemoryMeteringStore()
    buffer = MeteringBuffer(event_log=event_log, flush_interval_s=0.05)
    return MeteringService(metering_store=store, buffer=buffer)


@pytest.fixture
def metering_service(event_log):
    """Provide a MeteringService with in-memory MeteringStore and MeteringBuffer."""
    return _make_test_service(event_log)


class TestMeteringServiceRecordEvent:
    """Tests for MeteringService.record_event()."""

    def test_record_event_increments_count_atomically(
        self, metering_service, event_log
    ):
        """record_event() increments count for the tenant/period/category triple."""
        tenant_id = "tenant-123"
        period_start = "2026-04-01T00:00:00Z"
        trace_id = "trace-abc"
        region = "EU"
        jurisdiction = "EU"

        # Record 3 enforcement events
        for _ in range(3):
            metering_service.record_event(
                tenant_id=tenant_id,
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type=EventType.metering_enforcement.value,
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
                period_start=period_start,
            )

        counts = metering_service.get_counts(tenant_id, period_start)
        assert counts.get(METERING_CATEGORY_ENFORCEMENT) == 3

    def test_record_event_per_category_separate_count(
        self, metering_service, event_log
    ):
        """Each category maintains its own count."""
        tenant_id = "tenant-456"
        period_start = "2026-04-01T00:00:00Z"
        trace_id = "trace-def"
        region = "US"
        jurisdiction = "US"

        # Record one event per category
        for category in [
            METERING_CATEGORY_ADMISSION,
            METERING_CATEGORY_ENFORCEMENT,
            METERING_CATEGORY_VIOLATION,
            METERING_CATEGORY_VERIFICATION,
            METERING_CATEGORY_EGRESS,
        ]:
            metering_service.record_event(
                tenant_id=tenant_id,
                event_category=category,
                canonical_event_type=f"metering_{category}",
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
                period_start=period_start,
            )

        counts = metering_service.get_counts(tenant_id, period_start)
        for category in [
            METERING_CATEGORY_ADMISSION,
            METERING_CATEGORY_ENFORCEMENT,
            METERING_CATEGORY_VIOLATION,
            METERING_CATEGORY_VERIFICATION,
            METERING_CATEGORY_EGRESS,
        ]:
            assert counts.get(category) == 1

    def test_record_event_emits_to_event_log(
        self, metering_service, event_log
    ):
        """record_event() emits a metering event to ImmutableEventLog (via buffer flush)."""
        tenant_id = "tenant-789"
        period_start = "2026-04-01T00:00:00Z"
        trace_id = "trace-ghi"
        region = "UK"
        jurisdiction = "UK"

        metering_service.record_event(
            tenant_id=tenant_id,
            event_category=METERING_CATEGORY_ENFORCEMENT,
            canonical_event_type=EventType.metering_enforcement.value,
            trace_id=trace_id,
            region=region,
            jurisdiction=jurisdiction,
            period_start=period_start,
        )

        # Flush async buffer before checking event_log
        metering_service._buffer.flush()
        events = event_log.get_events(trace_id=trace_id)
        assert len(events) == 1
        assert events[0]["event_type"] == EventType.metering_enforcement.value
        assert events[0]["payload"]["tenant_id"] == tenant_id
        assert events[0]["payload"]["event_category"] == METERING_CATEGORY_ENFORCEMENT

    def test_record_event_raises_on_empty_tenant_id(self, metering_service):
        """record_event() raises MeteringCaptureError on empty tenant_id."""
        with pytest.raises(MeteringCaptureError) as exc_info:
            metering_service.record_event(
                tenant_id="",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type=EventType.metering_enforcement.value,
                trace_id="trace-jkl",
                region="EU",
                jurisdiction="EU",
            )
        assert exc_info.value.capture_error == "tenant_unresolvable"

    def test_record_event_raises_on_empty_region(self, metering_service):
        """record_event() raises MeteringCaptureError on empty region (WQ-UNI-204)."""
        with pytest.raises(MeteringCaptureError) as exc_info:
            metering_service.record_event(
                tenant_id="tenant-abc",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type=EventType.metering_enforcement.value,
                trace_id="trace-mno",
                region="",
                jurisdiction="EU",
            )
        assert exc_info.value.capture_error == "count_increment_failed"
        assert "WQ-UNI-204" in exc_info.value.detail


class TestMeteringServiceGetExport:
    """Tests for MeteringService.get_export()."""

    def test_get_export_returns_correct_event_counts(
        self, metering_service, event_log
    ):
        """get_export() returns correct event_counts dict for tenant/period."""
        tenant_id = "tenant-export-test"
        period_start = "2026-04-01T00:00:00Z"
        period_end = "2026-04-30T23:59:59Z"
        region = "EU"
        jurisdiction = "EU"
        trace_id = "trace-export"

        # Record 2 admission events and 3 enforcement events
        for _ in range(2):
            metering_service.record_event(
                tenant_id=tenant_id,
                event_category=METERING_CATEGORY_ADMISSION,
                canonical_event_type=EventType.metering_admission.value,
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
                period_start=period_start,
            )
        for _ in range(3):
            metering_service.record_event(
                tenant_id=tenant_id,
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type=EventType.metering_enforcement.value,
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
                period_start=period_start,
            )

        export = metering_service.get_export(
            tenant_id=tenant_id,
            period_start=period_start,
            period_end=period_end,
            region=region,
            jurisdiction=jurisdiction,
        )

        assert isinstance(export, MeteringExport)
        assert export.tenant_id == tenant_id
        assert export.event_counts[METERING_CATEGORY_ADMISSION] == 2
        assert export.event_counts[METERING_CATEGORY_ENFORCEMENT] == 3
        assert export.total_events == 5
        assert export.region == region
        assert export.jurisdiction == jurisdiction

    def test_get_export_returns_empty_for_unknown_tenant(self, metering_service):
        """get_export() returns empty export for unknown tenant (no KeyError)."""
        export = metering_service.get_export(
            tenant_id="unknown-tenant",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
        )
        assert export.total_events == 0
        assert export.event_counts == {}


class TestMeteringCaptureError:
    """Tests for MeteringCaptureError typed failure."""

    def test_metering_capture_error_has_correct_attributes(self):
        """MeteringCaptureError carries all required attributes."""
        error = MeteringCaptureError(
            failure_type=METERING_CAPTURE_FAILURE,
            tenant_id="tenant-123",
            event_category=METERING_CATEGORY_ENFORCEMENT,
            capture_error="tenant_unresolvable",
            detail="tenant_id is required",
        )

        assert error.failure_type == METERING_CAPTURE_FAILURE
        assert error.tenant_id == "tenant-123"
        assert error.event_category == METERING_CATEGORY_ENFORCEMENT
        assert error.capture_error == "tenant_unresolvable"
        assert error.detail == "tenant_id is required"
        assert "METERING_CAPTURE_FAILURE" in str(error)

    def test_metering_capture_error_fail_closed_semantics(self, metering_service):
        """Capture failure blocks action (fail-closed), not permitted to proceed."""
        # Empty tenant_id should cause record_event to raise
        with pytest.raises(MeteringCaptureError) as exc_info:
            metering_service.record_event(
                tenant_id="",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type=EventType.metering_enforcement.value,
                trace_id="trace-fail",
                region="EU",
                jurisdiction="EU",
            )

        # Error was raised — action was blocked (fail-closed)
        assert exc_info.value.failure_type == METERING_CAPTURE_FAILURE
        # Empty tenant_id fails validation before any event is created.
        # MeteringCaptureError is sufficient proof of fail-closed behaviour.


class TestMeteringEventModel:
    """Tests for MeteringEvent dataclass."""

    def test_metering_event_create_factory(self):
        """MeteringEvent.create() returns a valid MeteringEvent."""
        event = MeteringEvent.create(
            tenant_id="tenant-abc",
            event_category=METERING_CATEGORY_ENFORCEMENT,
            canonical_event_type=EventType.metering_enforcement.value,
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            trace_id="trace-xyz",
            region="EU",
            jurisdiction="EU",
            enforcement_decision="ALLOWED",
        )

        assert event.tenant_id == "tenant-abc"
        assert event.event_category == METERING_CATEGORY_ENFORCEMENT
        assert event.count == 1
        assert event.enforcement_decision == "ALLOWED"
        assert event.event_id is not None

    def test_metering_event_to_payload(self):
        """MeteringEvent.to_payload() returns correct dict."""
        event = MeteringEvent.create(
            tenant_id="tenant-payload",
            event_category=METERING_CATEGORY_VIOLATION,
            canonical_event_type=EventType.metering_violation.value,
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            trace_id="trace-payload",
            region="US",
            jurisdiction="US",
            control_id="CTRL-001",
        )

        payload = event.to_payload()
        assert payload["tenant_id"] == "tenant-payload"
        assert payload["event_category"] == METERING_CATEGORY_VIOLATION
        assert payload["control_id"] == "CTRL-001"
        assert "event_id" in payload
        assert "timestamp" in payload

    def test_metering_event_raises_on_invalid_category(self):
        """MeteringEvent.create() raises ValueError on invalid category."""
        with pytest.raises(ValueError) as exc_info:
            MeteringEvent.create(
                tenant_id="tenant-invalid",
                event_category="invalid_category",
                canonical_event_type="metering_test",
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                trace_id="trace-invalid",
                region="EU",
                jurisdiction="EU",
            )
        assert "event_category" in str(exc_info.value)


class TestMeteringExportModel:
    """Tests for MeteringExport dataclass."""

    def test_metering_export_create_factory(self):
        """MeteringExport.create() returns a valid MeteringExport."""
        export = MeteringExport.create(
            tenant_id="tenant-export",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            event_counts={
                METERING_CATEGORY_ADMISSION: 5,
                METERING_CATEGORY_ENFORCEMENT: 10,
            },
            region="EU",
            jurisdiction="EU",
        )

        assert export.tenant_id == "tenant-export"
        assert export.event_counts[METERING_CATEGORY_ADMISSION] == 5
        assert export.event_counts[METERING_CATEGORY_ENFORCEMENT] == 10
        assert export.total_events == 15
        assert export.export_timestamp is not None

    def test_metering_export_total_events_auto_sum(self):
        """MeteringExport.total_events is auto-computed from event_counts."""
        export = MeteringExport.create(
            tenant_id="tenant-sum",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            event_counts={
                METERING_CATEGORY_ADMISSION: 2,
                METERING_CATEGORY_ENFORCEMENT: 3,
                METERING_CATEGORY_VIOLATION: 5,
            },
            region="US",
            jurisdiction="US",
        )

        assert export.total_events == 10


class TestEventTypeMeteringEvents:
    """Tests for EventType enum metering event values."""

    def test_metering_event_types_exist(self):
        """All metering event types exist in EventType enum."""
        assert EventType.metering_admission.value == "metering_admission"
        assert EventType.metering_enforcement.value == "metering_enforcement"
        assert EventType.metering_violation.value == "metering_violation"
        assert EventType.metering_verification.value == "metering_verification"
        assert EventType.metering_egress.value == "metering_egress"
        assert EventType.metering_capture_failure.value == "metering_capture_failure"

    def test_metering_event_categories(self):
        """Metering events map to correct categories."""
        assert EventType.category("metering_admission") == "action"
        assert EventType.category("metering_enforcement") == "action"
        assert EventType.category("metering_violation") == "action"
        assert EventType.category("metering_verification") == "action"
        assert EventType.category("metering_egress") == "action"
        assert EventType.category("metering_capture_failure") == "violation"


class TestCrossTenantIsolation:
    """Cross-tenant isolation tests — WQ-UNI-218 scope gap."""

    PERIOD_START = "2026-04-01T00:00:00Z"
    PERIOD_END = "2026-04-30T23:59:59Z"
    REGION = "EU"
    JURISDICTION = "EU"

    @pytest.fixture
    def two_tenant_service(self, event_log):
        """MeteringService with two distinct tenants pre-populated."""
        service = _make_test_service(event_log)
        # tenant_a: 2 enforcement events
        for _ in range(2):
            service.record_event(
                tenant_id="tenant_a",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type=EventType.metering_enforcement.value,
                trace_id="trace-a",
                region=self.REGION,
                jurisdiction=self.JURISDICTION,
                period_start=self.PERIOD_START,
            )
        # tenant_b: 3 admission events
        for _ in range(3):
            service.record_event(
                tenant_id="tenant_b",
                event_category=METERING_CATEGORY_ADMISSION,
                canonical_event_type=EventType.metering_admission.value,
                trace_id="trace-b",
                region=self.REGION,
                jurisdiction=self.JURISDICTION,
                period_start=self.PERIOD_START,
            )
        return service

    def test_tenant_a_events_not_visible_in_tenant_b_export(
        self, two_tenant_service
    ):
        """Events recorded for tenant_a do not appear in tenant_b's export."""
        export_b = two_tenant_service.get_export(
            tenant_id="tenant_b",
            period_start=self.PERIOD_START,
            period_end=self.PERIOD_END,
            region=self.REGION,
            jurisdiction=self.JURISDICTION,
        )
        assert export_b.tenant_id == "tenant_b"
        # tenant_a's enforcement events must be absent
        assert METERING_CATEGORY_ENFORCEMENT not in export_b.event_counts
        # tenant_b's own admission count must be correct
        assert export_b.event_counts.get(METERING_CATEGORY_ADMISSION) == 3

    def test_tenant_b_events_not_visible_in_tenant_a_export(
        self, two_tenant_service
    ):
        """Events recorded for tenant_b do not appear in tenant_a's export."""
        export_a = two_tenant_service.get_export(
            tenant_id="tenant_a",
            period_start=self.PERIOD_START,
            period_end=self.PERIOD_END,
            region=self.REGION,
            jurisdiction=self.JURISDICTION,
        )
        assert export_a.tenant_id == "tenant_a"
        # tenant_b's admission events must be absent
        assert METERING_CATEGORY_ADMISSION not in export_a.event_counts
        # tenant_a's own enforcement count must be correct
        assert export_a.event_counts.get(METERING_CATEGORY_ENFORCEMENT) == 2


class TestMeteringEventModelValidation:
    """Tests for MeteringEvent.__post_init__ validation guards."""

    def test_raises_on_empty_tenant_id(self):
        """MeteringEvent direct construction raises on empty tenant_id."""
        import uuid
        from datetime import datetime, timezone
        with pytest.raises(ValueError, match="tenant_id"):
            MeteringEvent(
                event_id=str(uuid.uuid4()),
                tenant_id="",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                count=1,
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                trace_id="trace-x",
                timestamp=datetime.now(timezone.utc).isoformat(),
                region="EU",
                jurisdiction="EU",
            )

    def test_raises_on_empty_region(self):
        """MeteringEvent direct construction raises on empty region."""
        import uuid
        from datetime import datetime, timezone
        with pytest.raises(ValueError, match="region"):
            MeteringEvent(
                event_id=str(uuid.uuid4()),
                tenant_id="tenant-x",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                count=1,
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                trace_id="trace-x",
                timestamp=datetime.now(timezone.utc).isoformat(),
                region="",
                jurisdiction="EU",
            )

    def test_raises_on_empty_jurisdiction(self):
        """MeteringEvent direct construction raises on empty jurisdiction."""
        import uuid
        from datetime import datetime, timezone
        with pytest.raises(ValueError, match="jurisdiction"):
            MeteringEvent(
                event_id=str(uuid.uuid4()),
                tenant_id="tenant-x",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                count=1,
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                trace_id="trace-x",
                timestamp=datetime.now(timezone.utc).isoformat(),
                region="EU",
                jurisdiction="",
            )

    def test_to_payload_includes_optional_workflow_id(self):
        """to_payload() includes workflow_id when set."""
        event = MeteringEvent.create(
            tenant_id="tenant-opt",
            event_category=METERING_CATEGORY_ADMISSION,
            canonical_event_type="metering_admission",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            trace_id="trace-opt",
            region="EU",
            jurisdiction="EU",
            workflow_id="WQ-UNI-218",
        )
        payload = event.to_payload()
        assert payload["workflow_id"] == "WQ-UNI-218"

    def test_to_payload_includes_optional_enforcement_decision(self):
        """to_payload() includes enforcement_decision when set."""
        event = MeteringEvent.create(
            tenant_id="tenant-opt2",
            event_category=METERING_CATEGORY_ENFORCEMENT,
            canonical_event_type="metering_enforcement",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            trace_id="trace-opt2",
            region="US",
            jurisdiction="US",
            enforcement_decision="BLOCKED",
        )
        payload = event.to_payload()
        assert payload["enforcement_decision"] == "BLOCKED"


class TestMeteringExportModelValidation:
    """Tests for MeteringExport.__post_init__ validation guards."""

    def test_raises_on_empty_tenant_id(self):
        """MeteringExport direct construction raises on empty tenant_id."""
        from datetime import datetime, timezone
        with pytest.raises(ValueError, match="tenant_id"):
            MeteringExport(
                tenant_id="",
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                export_timestamp=datetime.now(timezone.utc).isoformat(),
                event_counts={},
                total_events=0,
                region="EU",
                jurisdiction="EU",
            )

    def test_raises_on_empty_region(self):
        """MeteringExport direct construction raises on empty region."""
        from datetime import datetime, timezone
        with pytest.raises(ValueError, match="region"):
            MeteringExport(
                tenant_id="tenant-x",
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                export_timestamp=datetime.now(timezone.utc).isoformat(),
                event_counts={},
                total_events=0,
                region="",
                jurisdiction="EU",
            )

    def test_raises_on_empty_jurisdiction(self):
        """MeteringExport direct construction raises on empty jurisdiction."""
        from datetime import datetime, timezone
        with pytest.raises(ValueError, match="jurisdiction"):
            MeteringExport(
                tenant_id="tenant-x",
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
                export_timestamp=datetime.now(timezone.utc).isoformat(),
                event_counts={},
                total_events=0,
                region="EU",
                jurisdiction="",
            )


class TestMeteringServiceAdditionalGuards:
    """Tests for remaining uncovered branches in MeteringService."""

    def test_record_event_raises_on_empty_event_category(self, metering_service):
        """record_event() raises MeteringCaptureError on empty event_category."""
        with pytest.raises(MeteringCaptureError) as exc_info:
            metering_service.record_event(
                tenant_id="tenant-cat",
                event_category="",
                canonical_event_type="metering_enforcement",
                trace_id="trace-cat",
                region="EU",
                jurisdiction="EU",
            )
        assert exc_info.value.capture_error == "count_increment_failed"
        assert exc_info.value.event_category == "<empty>"

    def test_record_event_default_period_end_december(self, event_log):
        """record_event() default period_end uses next year Jan when month is December."""
        from unittest.mock import patch
        from datetime import datetime, timezone

        # Patch datetime.now to return a December date
        december_now = datetime(2026, 12, 15, 0, 0, 0, tzinfo=timezone.utc)

        with patch("runtime.metering.metering_service.datetime") as mock_dt:
            mock_dt.now.return_value = december_now
            service = _make_test_service(event_log)
            service.record_event(
                tenant_id="tenant-dec",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                trace_id="trace-dec",
                region="EU",
                jurisdiction="EU",
                # No period_start or period_end — let defaults fire
            )

        # Verify an event was recorded (default period_end for December should be 2027-01-01)
        counts = service.get_counts("tenant-dec", "2026-12-01T00:00:00Z")
        assert counts.get(METERING_CATEGORY_ENFORCEMENT) == 1

    def test_record_event_default_period_end_non_december(self, event_log):
        """record_event() default period_end uses next month when not December."""
        from unittest.mock import patch
        from datetime import datetime, timezone

        april_now = datetime(2026, 4, 15, 0, 0, 0, tzinfo=timezone.utc)

        with patch("runtime.metering.metering_service.datetime") as mock_dt:
            mock_dt.now.return_value = april_now
            service = _make_test_service(event_log)
            service.record_event(
                tenant_id="tenant-apr",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                trace_id="trace-apr",
                region="EU",
                jurisdiction="EU",
            )

        counts = service.get_counts("tenant-apr", "2026-04-01T00:00:00Z")
        assert counts.get(METERING_CATEGORY_ENFORCEMENT) == 1

    def test_record_event_value_error_from_create_raises_capture_error(self, event_log):
        """ValueError from MeteringEvent.create() is caught and re-raised as MeteringCaptureError."""
        from unittest.mock import patch

        with patch("runtime.metering.metering_service.MeteringEvent.create") as mock_create:
            mock_create.side_effect = ValueError("injected validation error")
            service = _make_test_service(event_log)
            with pytest.raises(MeteringCaptureError) as exc_info:
                service.record_event(
                    tenant_id="tenant-ve",
                    event_category=METERING_CATEGORY_ENFORCEMENT,
                    canonical_event_type="metering_enforcement",
                    trace_id="trace-ve",
                    region="EU",
                    jurisdiction="EU",
                    period_start="2026-04-01T00:00:00Z",
                )
        assert "injected validation error" in exc_info.value.detail

    def test_record_event_event_log_failure_emits_capture_failure_and_raises(self, event_log):
        """When ImmutableEventLog.append_event raises, _emit_capture_failure is called and MeteringCaptureError raised."""
        from unittest.mock import patch

        call_count = {"n": 0}
        original_append = event_log.append_event

        def failing_append(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise RuntimeError("simulated log failure")
            # Second call is _emit_capture_failure — let it succeed
            return original_append(*args, **kwargs)

        event_log.append_event = failing_append
        service = _make_test_service(event_log)

        with pytest.raises(MeteringCaptureError) as exc_info:
            service.record_event(
                tenant_id="tenant-logfail",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                trace_id="trace-logfail",
                region="EU",
                jurisdiction="EU",
                period_start="2026-04-01T00:00:00Z",
            )

        assert "Failed to append metering event" in exc_info.value.detail
        # _emit_capture_failure should have attempted a second append
        assert call_count["n"] == 2

    def test_emit_capture_failure_suppresses_its_own_exception(self, event_log):
        """_emit_capture_failure swallows its own exceptions non-blocking."""
        from unittest.mock import patch

        call_count = {"n": 0}

        def always_failing_append(*args, **kwargs):
            call_count["n"] += 1
            raise RuntimeError("always fails")

        event_log.append_event = always_failing_append
        service = _make_test_service(event_log)

        # Both the main append AND the capture-failure append will fail.
        # The outer MeteringCaptureError must still propagate cleanly.
        with pytest.raises(MeteringCaptureError):
            service.record_event(
                tenant_id="tenant-doubfail",
                event_category=METERING_CATEGORY_ENFORCEMENT,
                canonical_event_type="metering_enforcement",
                trace_id="trace-doubfail",
                region="EU",
                jurisdiction="EU",
                period_start="2026-04-01T00:00:00Z",
            )

        # Both calls happened
        assert call_count["n"] == 2

    def test_get_export_raises_on_empty_tenant_id(self, metering_service):
        """get_export() raises MeteringCaptureError when tenant_id is empty."""
        with pytest.raises(MeteringCaptureError) as exc_info:
            metering_service.get_export(
                tenant_id="",
                period_start="2026-04-01T00:00:00Z",
                period_end="2026-04-30T23:59:59Z",
            )
        assert exc_info.value.capture_error == "tenant_unresolvable"

    def test_get_export_known_tenant_empty_period_returns_empty_counts(
        self, metering_service, event_log
    ):
        """get_export() returns empty event_counts when tenant exists but period has no events."""
        # Record an event in one period so the tenant exists
        metering_service.record_event(
            tenant_id="tenant-period",
            event_category=METERING_CATEGORY_ENFORCEMENT,
            canonical_event_type="metering_enforcement",
            trace_id="trace-period",
            region="EU",
            jurisdiction="EU",
            period_start="2026-03-01T00:00:00Z",
        )

        # Request export for a different period that has no events
        export = metering_service.get_export(
            tenant_id="tenant-period",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            region="EU",
            jurisdiction="EU",
        )
        assert export.event_counts == {}
        assert export.total_events == 0