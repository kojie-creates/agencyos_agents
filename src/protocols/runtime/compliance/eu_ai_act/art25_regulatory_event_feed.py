# coding: utf-8
# WQ-UNI-3449
"""
runtime/compliance/eu_ai_act/art25_regulatory_event_feed.py -- WQ-UNI-3449

RegulatoryEventStore (in-memory, thread-safe) + feed aggregation function for
dashboard pipeline consumption.

Authority: WQ-UNI-3449 architect design (2026-05-20)
"""

from __future__ import annotations

import threading
from typing import Any, Optional

from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_events import (
    RegulatoryEvent,
    RegulatoryEventKind,
)


# ---------------------------------------------------------------------------
# RegulatoryEventStore -- in-memory, thread-safe
# ---------------------------------------------------------------------------

class RegulatoryEventStore:
    """In-memory store of ingested RegulatoryEvent records.

    Thread-safe; intended as a transient cache for dashboard feed consumption.
    """

    def __init__(self) -> None:
        self._events: list[RegulatoryEvent] = []
        self._lock = threading.RLock()

    def append(self, event: RegulatoryEvent) -> None:
        """Append a regulatory event to the store."""
        with self._lock:
            self._events.append(event)

    def list_all(self) -> list[RegulatoryEvent]:
        """Return all stored events in insertion order."""
        with self._lock:
            return list(self._events)

    def list_by_kind(self, kind: RegulatoryEventKind) -> list[RegulatoryEvent]:
        """Return events filtered by *kind*."""
        with self._lock:
            return [e for e in self._events if e.kind == kind]

    def clear(self) -> None:
        """Remove all events (test seam)."""
        with self._lock:
            self._events.clear()


# ---------------------------------------------------------------------------
# Feed aggregation function
# ---------------------------------------------------------------------------

def get_regulatory_event_feed(
    event_store: RegulatoryEventStore,
    landscape_monitor: Any | None = None,
) -> list[dict[str, Any]]:
    """Merge external regulatory events with internal landscape changes.

    Returns a unified list of dicts suitable for JSON serialization.
    External regulatory events appear before internal landscape changes.

    Each feed entry has shape:
        {
            "type": "external_regulatory" | "internal_landscape",
            "event_id": str,
            "kind": str,
            "source": str,
            "summary": str,
            "affected_dimensions": [...],
            "affected_categories": [...],
            "effective_date": str,
            "url": str,
            "detected_at": str,
        }
    """
    results: list[dict[str, Any]] = []

    # External regulatory events
    for event in event_store.list_all():
        results.append({
            "type": "external_regulatory",
            "event_id": event.event_id,
            "kind": event.kind.value,
            "source": event.source,
            "summary": event.summary,
            "affected_dimensions": list(event.affected_dimensions),
            "affected_categories": list(event.affected_annex_iii_categories),
            "effective_date": event.effective_date,
            "url": event.url,
            "detected_at": event.detected_at,
        })

    # Internal landscape changes (via RegulatoryLandscapeMonitor)
    if landscape_monitor is not None:
        try:
            changes = landscape_monitor.check_for_changes()
        except Exception:
            changes = []
        for change in changes:
            d = change.to_dict()
            results.append({
                "type": "internal_landscape",
                "event_id": d.get("event_id", ""),
                "kind": d.get("change_type", ""),
                "source": d.get("framework_id", ""),
                "summary": d.get("detail", ""),
                "affected_dimensions": [],
                "affected_categories": [],
                "effective_date": d.get("detected_at", ""),
                "url": "",
                "detected_at": d.get("detected_at", ""),
            })

    return results
