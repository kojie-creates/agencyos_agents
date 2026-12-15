"""
Tests for memory_retrieval.query() — recency window behavior (WQ-039).

Covers:
  - bounded query returns newest N events, not oldest N
  - chronological order is preserved within the returned window
  - limit larger than total events returns all events
  - no-limit query returns all events in full chronological order
"""

from __future__ import annotations

from unittest.mock import patch

from . import memory_retrieval


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(n: int) -> dict:
    """Make a minimal valid memory_event with a sortable timestamp."""
    return {
        "what": f"event {n}",
        "when": f"2026-03-31T{n:02d}:00:00+00:00",
        "why": f"reason {n}",
        "who": ["Router"],
        "where": "test/location",
        "how": f"test path {n}",
    }


def _events(count: int) -> list[dict]:
    """Return `count` events in chronological order (oldest first)."""
    return [_make_event(i) for i in range(1, count + 1)]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_bounded_query_returns_newest_n():
    """Query with limit=3 on 10 events should return the 3 most recent."""
    events = _events(10)
    with patch("runtime.memory.memory_store.get_all_events", return_value=events):
        result = memory_retrieval.query(limit=3)

    assert len(result) == 3
    assert result[0]["what"] == "event 8"
    assert result[1]["what"] == "event 9"
    assert result[2]["what"] == "event 10"


def test_bounded_query_preserves_chronological_order_within_window():
    """The 3 newest events must still be returned oldest-first within the window."""
    events = _events(5)
    with patch("runtime.memory.memory_store.get_all_events", return_value=events):
        result = memory_retrieval.query(limit=3)

    whens = [r["when"] for r in result]
    assert whens == sorted(whens), "events within window must be chronological"


def test_bounded_query_limit_larger_than_store_returns_all():
    """When limit >= total events, all events are returned."""
    events = _events(5)
    with patch("runtime.memory.memory_store.get_all_events", return_value=events):
        result = memory_retrieval.query(limit=20)

    assert len(result) == 5
    assert result[0]["what"] == "event 1"
    assert result[-1]["what"] == "event 5"


def test_no_limit_returns_all_events_chronological():
    """Without a limit, all events are returned in full chronological order."""
    events = _events(7)
    with patch("runtime.memory.memory_store.get_all_events", return_value=events):
        result = memory_retrieval.query()

    assert len(result) == 7
    for i, event in enumerate(result, start=1):
        assert event["what"] == f"event {i}"


def test_bounded_query_limit_one_returns_single_newest():
    """limit=1 must return exactly the single most recent event."""
    events = _events(5)
    with patch("runtime.memory.memory_store.get_all_events", return_value=events):
        result = memory_retrieval.query(limit=1)

    assert len(result) == 1
    assert result[0]["what"] == "event 5"


def test_bounded_query_empty_store_returns_empty():
    """Empty store must return empty list regardless of limit."""
    with patch("runtime.memory.memory_store.get_all_events", return_value=[]):
        result = memory_retrieval.query(limit=20)

    assert result == []


def test_bounded_query_with_filter_returns_newest_matching():
    """With a filter applied, limit still takes newest N matching events."""
    events = _events(10)
    # Mark events 3, 6, 9 with a distinct where field
    for e in events:
        n = int(e["what"].split()[-1])
        if n in (3, 6, 9):
            e["where"] = "special/location"
        else:
            e["where"] = "test/location"

    with patch("runtime.memory.memory_store.get_all_events", return_value=events):
        result = memory_retrieval.query(where="special/location", limit=2)

    assert len(result) == 2
    assert result[0]["what"] == "event 6"
    assert result[1]["what"] == "event 9"
