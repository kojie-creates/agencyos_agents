# coding: utf-8
# WQ-UNI-3449
"""
Tests for RegulatoryEventStore + get_regulatory_event_feed().

REQ-3449-013: Unit tests for RegulatoryEventStore (append/list/filter)
and feed aggregation (merge with and without landscape monitor).
"""

from __future__ import annotations

from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_event_feed import (
    RegulatoryEventStore,
    get_regulatory_event_feed,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_events import (
    RegulatoryEvent,
    RegulatoryEventKind,
)


# ---------------------------------------------------------------------------
# RegulatoryEventStore tests
# ---------------------------------------------------------------------------

class TestRegulatoryEventStore:
    def test_append_and_list_all(self):
        store = RegulatoryEventStore()
        ev = _make_event("ev-001")
        store.append(ev)
        items = store.list_all()
        assert len(items) == 1
        assert items[0].event_id == "ev-001"

    def test_list_preserves_insertion_order(self):
        store = RegulatoryEventStore()
        store.append(_make_event("ev-001"))
        store.append(_make_event("ev-002"))
        store.append(_make_event("ev-003"))
        ids = [e.event_id for e in store.list_all()]
        assert ids == ["ev-001", "ev-002", "ev-003"]

    def test_list_by_kind_filters_correctly(self):
        store = RegulatoryEventStore()
        store.append(_make_event("ev-001", kind=RegulatoryEventKind.ECJ_RULING))
        store.append(_make_event("ev-002", kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED))
        store.append(_make_event("ev-003", kind=RegulatoryEventKind.ECJ_RULING))

        ecj_events = store.list_by_kind(RegulatoryEventKind.ECJ_RULING)
        assert len(ecj_events) == 2
        assert all(e.kind == RegulatoryEventKind.ECJ_RULING for e in ecj_events)

        commission_events = store.list_by_kind(RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED)
        assert len(commission_events) == 1

        natl_events = store.list_by_kind(RegulatoryEventKind.NATIONAL_LAW_AMENDMENT)
        assert len(natl_events) == 0

    def test_clear_removes_all(self):
        store = RegulatoryEventStore()
        store.append(_make_event("ev-001"))
        store.append(_make_event("ev-002"))
        assert len(store.list_all()) == 2
        store.clear()
        assert len(store.list_all()) == 0

    def test_empty_store(self):
        store = RegulatoryEventStore()
        assert store.list_all() == []
        assert store.list_by_kind(RegulatoryEventKind.ECJ_RULING) == []


# ---------------------------------------------------------------------------
# get_regulatory_event_feed tests
# ---------------------------------------------------------------------------

class TestGetRegulatoryEventFeed:
    def test_feed_from_store_only(self):
        store = RegulatoryEventStore()
        ev1 = RegulatoryEvent(
            event_id="ev-001",
            kind=RegulatoryEventKind.ECJ_RULING,
            source="ECJ Case C-123",
            summary="Test ruling about biometrics",
            affected_dimensions=("intended_purpose",),
            affected_annex_iii_categories=("biometric",),
            effective_date="2026-07-01",
            url="https://example.com/ruling",
            detected_at="2026-05-20T00:00:00Z",
        )
        store.append(ev1)

        feed = get_regulatory_event_feed(event_store=store, landscape_monitor=None)
        assert len(feed) == 1
        entry = feed[0]
        assert entry["type"] == "external_regulatory"
        assert entry["event_id"] == "ev-001"
        assert entry["kind"] == "ecj_ruling"
        assert entry["source"] == "ECJ Case C-123"
        assert entry["summary"] == "Test ruling about biometrics"
        assert entry["affected_dimensions"] == ["intended_purpose"]
        assert entry["affected_categories"] == ["biometric"]
        assert entry["effective_date"] == "2026-07-01"
        assert entry["url"] == "https://example.com/ruling"
        assert entry["detected_at"] == "2026-05-20T00:00:00Z"

    def test_feed_empty_store(self):
        store = RegulatoryEventStore()
        feed = get_regulatory_event_feed(event_store=store, landscape_monitor=None)
        assert feed == []

    def test_external_events_before_landscape_changes(self):
        store = RegulatoryEventStore()
        store.append(
            RegulatoryEvent(
                event_id="external-1",
                kind=RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
                source="EU Commission",
                summary="External event",
                detected_at="2026-05-20T00:00:00Z",
                effective_date="2026-07-01",
            )
        )

        # Create a mock landscape monitor that returns one change
        class MockLandscapeMonitor:
            def check_for_changes(self):
                from src.protocols.runtime.risk.regulatory_monitor import (
                    LandscapeChangeEvent,
                    LandscapeChangeType,
                )
                return [
                    LandscapeChangeEvent(
                        event_id="landscape-1",
                        framework_id="SOC2_TSC",
                        change_type=LandscapeChangeType.FRAMEWORK_ADDED,
                        detail="New framework added",
                        affected_controls=[],
                        detected_at="2026-05-20T00:00:00Z",
                    )
                ]

        feed = get_regulatory_event_feed(
            event_store=store, landscape_monitor=MockLandscapeMonitor()
        )
        assert len(feed) == 2
        assert feed[0]["type"] == "external_regulatory"
        assert feed[1]["type"] == "internal_landscape"

    def test_landscape_monitor_exception_is_graceful(self):
        store = RegulatoryEventStore()
        store.append(
            RegulatoryEvent(
                event_id="external-1",
                kind=RegulatoryEventKind.SUPERVISOR_RECLASSIFICATION_REQUEST,
                source="Supervisor",
                summary="Event",
                detected_at="2026-05-20T00:00:00Z",
                effective_date="2026-07-01",
            )
        )

        class BrokenMonitor:
            def check_for_changes(self):
                raise RuntimeError("simulated failure")

        feed = get_regulatory_event_feed(
            event_store=store, landscape_monitor=BrokenMonitor()
        )
        assert len(feed) == 1  # Only external event
        assert feed[0]["type"] == "external_regulatory"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(
    event_id: str = "ev-001",
    kind: RegulatoryEventKind = RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
) -> RegulatoryEvent:
    return RegulatoryEvent(
        event_id=event_id,
        kind=kind,
        source="Test source",
        summary=f"Summary for {event_id}",
        detected_at="2026-05-20T00:00:00Z",
        effective_date="2026-07-01",
    )
