"""
Tests for bounded_query() semantic filtering — WQ-072.

Covers:
  - operational events are excluded from bounded_query() results
  - semantic events pass through bounded_query() unchanged
  - mixed event lists return only semantic events
  - all-operational store returns empty list
  - empty store returns empty list
  - cap (TIER_2_INJECTION_CAP) is still applied before filtering
"""

from __future__ import annotations

from unittest.mock import patch

from . import memory_access


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _semantic_event(n: int) -> dict:
    """Flat event with a semantic `what` that passes event_filter classification."""
    return {
        "what": f"decision resolved for item {n}",
        "when": f"2026-04-01T{n:02d}:00:00+00:00",
        "why": "architectural boundary established after review of competing options",
        "who": ["Router"],
        "where": "runtime/router",
        "how": "direct implementation",
    }


def _operational_event(n: int) -> dict:
    """Flat event with an operational `what` that event_filter excludes."""
    return {
        "what": "/verify executed",
        "when": f"2026-04-01T{n:02d}:30:00+00:00",
        "why": "First verified this session",
        "who": ["Router"],
        "where": "runtime/router",
        "how": "command dispatch",
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestBoundedQuerySemanticFilter:

    def test_operational_events_excluded(self):
        """bounded_query() returns empty list when all retrieved events are operational."""
        events = [_operational_event(1), _operational_event(2)]
        with patch.object(memory_access.memory_retrieval, "query", return_value=events):
            result = memory_access.bounded_query()
        assert result == []

    def test_semantic_events_pass_through(self):
        """bounded_query() returns semantic events unchanged."""
        events = [_semantic_event(1), _semantic_event(2)]
        with patch.object(memory_access.memory_retrieval, "query", return_value=events):
            result = memory_access.bounded_query()
        assert len(result) == 2
        assert result[0]["what"] == "decision resolved for item 1"
        assert result[1]["what"] == "decision resolved for item 2"

    def test_mixed_events_returns_only_semantic(self):
        """bounded_query() filters operational events from mixed list."""
        events = [
            _semantic_event(1),
            _operational_event(2),
            _semantic_event(3),
            _operational_event(4),
        ]
        with patch.object(memory_access.memory_retrieval, "query", return_value=events):
            result = memory_access.bounded_query()
        assert len(result) == 2
        assert result[0]["what"] == "decision resolved for item 1"
        assert result[1]["what"] == "decision resolved for item 3"

    def test_empty_store_returns_empty(self):
        """bounded_query() returns empty list when store is empty."""
        with patch.object(memory_access.memory_retrieval, "query", return_value=[]):
            result = memory_access.bounded_query()
        assert result == []

    def test_all_operational_returns_empty(self):
        """bounded_query() returns empty list when all events are operational noise."""
        events = [_operational_event(i) for i in range(5)]
        with patch.object(memory_access.memory_retrieval, "query", return_value=events):
            result = memory_access.bounded_query()
        assert result == []

    def test_cap_applied_before_filter(self):
        """bounded_query() passes TIER_2_INJECTION_CAP limit to retrieval."""
        with patch.object(memory_access.memory_retrieval, "query", return_value=[]) as mock_q:
            memory_access.bounded_query()
        mock_q.assert_called_once_with(
            who=None,
            where=None,
            how=None,
            when_from=None,
            when_to=None,
            limit=memory_access.TIER_2_INJECTION_CAP,
        )

    def test_original_flat_event_returned(self):
        """bounded_query() returns the original flat event dict, not a wrapped envelope."""
        event = _semantic_event(1)
        with patch.object(memory_access.memory_retrieval, "query", return_value=[event]):
            result = memory_access.bounded_query()
        assert len(result) == 1
        assert result[0] is event
        assert "payload" not in result[0]

    def test_chronological_order_preserved(self):
        """bounded_query() preserves chronological order of semantic events."""
        events = [_semantic_event(1), _semantic_event(2), _semantic_event(3)]
        with patch.object(memory_access.memory_retrieval, "query", return_value=events):
            result = memory_access.bounded_query()
        whats = [e["what"] for e in result]
        assert whats == [
            "decision resolved for item 1",
            "decision resolved for item 2",
            "decision resolved for item 3",
        ]
