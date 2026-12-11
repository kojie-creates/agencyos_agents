"""
WQ-203 — Session Compression Tests (T-201-01 through T-201-15)

Tests for runtime/memory/compression.py and the read_all / get_all_events
interaction defined in context/governance/session_compression_contract.md S6.3.
"""

from __future__ import annotations

import json
import copy
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest


def _make_event(
    *,
    what: str = "event",
    when: str | None = None,
    why: str = "significance",
    who: list[str] | None = None,
    where: str = "runtime/memory",
    how: str = "append()",
    extra: dict | None = None,
) -> dict[str, Any]:
    """Build a minimal memory_event dict for testing."""
    e: dict[str, Any] = {
        "what": what,
        "when": when or datetime.now(timezone.utc).isoformat(),
        "why": why,
        "who": who or ["agent-a"],
        "where": where,
        "how": how,
    }
    if extra:
        e.update(extra)
    return e


def _old_timestamp(days_ago: int, hour: int = 12) -> str:
    """Return an ISO timestamp N days in the past."""
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    dt = dt.replace(hour=hour, minute=0, second=0, microsecond=0)
    return dt.isoformat()


def _fixed_now() -> datetime:
    """Return a stable 'now' for tests."""
    return datetime(2026, 4, 7, 12, 0, 0, tzinfo=timezone.utc)


def _old_ts(days_ago: int, hour: int = 12) -> str:
    """Timestamp relative to _fixed_now."""
    dt = _fixed_now() - timedelta(days=days_ago)
    dt = dt.replace(hour=hour, minute=0, second=0, microsecond=0)
    return dt.isoformat()


# ---------------------------------------------------------------------------
# T-201-01: < 200 events, no eligible window -> empty list
# ---------------------------------------------------------------------------
class TestT20101:
    def test_below_threshold_returns_empty(self):
        from src.protocols.runtime.memory.compression import compress_session

        store = [_make_event(when=_old_ts(3, h)) for h in range(10)]
        result = compress_session(store, now=_fixed_now())
        assert result == []


# ---------------------------------------------------------------------------
# T-201-02: 200+ events, single day window with 5+ events older than 24h -> 1 summary
# ---------------------------------------------------------------------------
class TestT20102:
    def test_200_events_one_day_window(self):
        from src.protocols.runtime.memory.compression import compress_session

        day = _old_ts(5)  # 5 days ago
        store = [
            _make_event(what=f"event-{i}", when=_old_ts(5, hour=i % 24))
            for i in range(200)
        ]
        result = compress_session(store, now=_fixed_now())
        assert len(result) == 1


# ---------------------------------------------------------------------------
# T-201-03: Summary event carries all required fields
# ---------------------------------------------------------------------------
class TestT20103:
    def test_summary_has_required_fields(self):
        from src.protocols.runtime.memory.compression import compress_session

        store = [
            _make_event(what=f"e-{i}", when=_old_ts(5, hour=i % 24)) for i in range(200)
        ]
        result = compress_session(store, now=_fixed_now())
        assert len(result) >= 1
        s = result[0]
        assert s["compression_marker"] == "summary"
        cr = s["compressed_range"]
        assert isinstance(cr, dict)
        assert isinstance(cr["start"], str) and len(cr["start"]) > 0
        assert isinstance(cr["end"], str) and len(cr["end"]) > 0
        assert isinstance(cr["source_count"], int) and cr["source_count"] >= 1
        for f in ("what", "when", "why", "who", "where", "how"):
            assert f in s


# ---------------------------------------------------------------------------
# T-201-04: who is union, deduplicated, sorted
# ---------------------------------------------------------------------------
class TestT20104:
    def test_who_union_dedup_sorted(self):
        from src.protocols.runtime.memory.compression import compress_session

        store = []
        for i in range(200):
            who = ["bravo", "alpha"] if i % 2 == 0 else ["charlie", "alpha"]
            store.append(
                _make_event(what=f"e-{i}", when=_old_ts(5, hour=i % 24), who=who)
            )
        result = compress_session(store, now=_fixed_now())
        assert len(result) >= 1
        assert result[0]["who"] == ["alpha", "bravo", "charlie"]


# ---------------------------------------------------------------------------
# T-201-05: where contains all source values
# ---------------------------------------------------------------------------
class TestT20105:
    def test_where_all_sources(self):
        from src.protocols.runtime.memory.compression import compress_session

        store = []
        locations = ["runtime/memory", "runtime/router", "runtime/entry"]
        for i in range(200):
            store.append(
                _make_event(
                    what=f"e-{i}",
                    when=_old_ts(5, hour=i % 24),
                    where=locations[i % len(locations)],
                )
            )
        result = compress_session(store, now=_fixed_now())
        assert len(result) >= 1
        where = result[0]["where"]
        for loc in locations:
            assert loc in where


# ---------------------------------------------------------------------------
# T-201-06: what prefixed with [COMPRESSED N events, date]
# ---------------------------------------------------------------------------
class TestT20106:
    def test_what_prefix(self):
        from src.protocols.runtime.memory.compression import compress_session

        store = [
            _make_event(what=f"e-{i}", when=_old_ts(5, hour=i % 24)) for i in range(200)
        ]
        result = compress_session(store, now=_fixed_now())
        assert len(result) >= 1
        what = result[0]["what"]
        day_str = (_fixed_now() - timedelta(days=5)).strftime("%Y-%m-%d")
        assert what.startswith("[COMPRESSED ")
        assert day_str in what
        assert f"{len(store)} events" in what or "events," in what


# ---------------------------------------------------------------------------
# T-201-07: why <= 300 chars
# ---------------------------------------------------------------------------
class TestT20107:
    def test_why_max_300(self):
        from src.protocols.runtime.memory.compression import compress_session

        long_why = "x" * 500
        store = [
            _make_event(what=f"e-{i}", when=_old_ts(5, hour=i % 24), why=long_why)
            for i in range(200)
        ]
        result = compress_session(store, now=_fixed_now())
        assert len(result) >= 1
        assert len(result[0]["why"]) <= 300


# ---------------------------------------------------------------------------
# T-201-08: Events from today never compressed
# ---------------------------------------------------------------------------
class TestT20108:
    def test_today_events_not_compressed(self):
        from src.protocols.runtime.memory.compression import compress_session

        now = _fixed_now()
        # All events are from today (within 24h)
        store = [
            _make_event(what=f"e-{i}", when=(now - timedelta(hours=i % 12)).isoformat())
            for i in range(200)
        ]
        result = compress_session(store, now=now)
        assert result == []


# ---------------------------------------------------------------------------
# T-201-09: Already-compressed events excluded from compression input
# ---------------------------------------------------------------------------
class TestT20109:
    def test_already_compressed_excluded(self):
        from src.protocols.runtime.memory.compression import compress_session

        day_str = (_fixed_now() - timedelta(days=10)).strftime("%Y-%m-%d")
        summary = _make_event(
            what=f"[COMPRESSED 5 events, {day_str}] a; b; c; d; e",
            when=_old_ts(10),
        )
        summary["compression_marker"] = "summary"
        summary["compressed_range"] = {
            "start": _old_ts(10, 0),
            "end": _old_ts(10, 23),
            "source_count": 5,
        }

        # 199 normal events (below 200 threshold) + 1 summary = 200 total
        # But only 199 uncompressed, so count trigger not met
        store = [summary] + [
            _make_event(what=f"e-{i}", when=_old_ts(5, hour=i % 24)) for i in range(199)
        ]
        result = compress_session(store, now=_fixed_now())
        # 199 < 200, so no trigger (unless byte/age triggers fire)
        # Confirm the summary is not re-compressed by checking source_count
        # if any results come back, none should include the prior summary's events
        for s in result:
            assert s.get("compressed_range", {}).get("source_count", 0) <= 199


# ---------------------------------------------------------------------------
# T-201-10: read_all with summary excludes source events in compressed range
# ---------------------------------------------------------------------------
class TestT20110:
    def test_read_all_excludes_compressed_sources(self):
        from src.protocols.runtime.memory.memory_store import _filter_compressed

        source_when = "2026-04-02T12:00:00+00:00"
        summary = {
            "what": "[COMPRESSED 5 events, 2026-04-02] a; b",
            "when": "2026-04-02T08:00:00+00:00",
            "why": "test",
            "who": ["agent-a"],
            "where": "test",
            "how": "test",
            "compression_marker": "summary",
            "compressed_range": {
                "start": "2026-04-02T08:00:00+00:00",
                "end": "2026-04-02T20:00:00+00:00",
                "source_count": 5,
            },
        }
        source = _make_event(what="source-event", when=source_when)
        outside = _make_event(what="outside-event", when="2026-04-01T12:00:00+00:00")

        store = [outside, source, summary]
        filtered = _filter_compressed(store)

        whats = [e["what"] for e in filtered]
        assert "outside-event" in whats
        assert summary["what"] in whats
        assert "source-event" not in whats


# ---------------------------------------------------------------------------
# T-201-11: get_all_events returns both summaries and sources
# ---------------------------------------------------------------------------
class TestT20111:
    def test_get_all_events_returns_all(self):
        """get_all_events returns the full _store including summaries and sources."""
        # This is a property of memory_store.get_all_events — it returns list(_store)
        # without filtering. We verify via the public contract.
        from src.protocols.runtime.memory.memory_store import get_all_events, _store

        original_len = len(_store)
        # get_all_events returns a copy of _store
        all_events = get_all_events()
        assert len(all_events) == original_len
        # It's a copy, not the same object
        assert all_events is not _store


# ---------------------------------------------------------------------------
# T-201-12: what truncation at 2000 chars with [...N more]
# ---------------------------------------------------------------------------
class TestT20112:
    def test_what_truncation(self):
        from src.protocols.runtime.memory.compression import compress_session

        # Create events with long what values to exceed 2000 chars
        store = [
            _make_event(
                what="A" * 100 + f"-{i}",
                when=_old_ts(5, hour=i % 24),
            )
            for i in range(200)
        ]
        result = compress_session(store, now=_fixed_now())
        assert len(result) >= 1
        what = result[0]["what"]
        assert len(what) <= 2000
        assert "[..." in what
        assert "more]" in what


# ---------------------------------------------------------------------------
# T-201-13: Byte-size trigger at >= 500 KB
# ---------------------------------------------------------------------------
class TestT20113:
    def test_byte_size_trigger(self):
        from src.protocols.runtime.memory.compression import compress_session

        # < 200 events but large payloads to exceed 500 KB
        big_what = "X" * 10_000
        store = [
            _make_event(what=big_what, when=_old_ts(5, hour=i % 24))
            for i in range(60)  # 60 events * ~10KB each = ~600KB
        ]
        assert len(store) < 200
        total_bytes = sum(len(json.dumps(e)) for e in store)
        assert total_bytes >= 500_000, f"Test setup: need >= 500KB, got {total_bytes}"

        result = compress_session(store, now=_fixed_now())
        # Trigger should fire; window with 5+ events older than 24h should produce summary
        assert len(result) >= 1


# ---------------------------------------------------------------------------
# T-201-14: Age trigger at >= 30 days
# ---------------------------------------------------------------------------
class TestT20114:
    def test_age_trigger(self):
        from src.protocols.runtime.memory.compression import compress_session

        # < 200 events, small size, but events > 30 days old
        store = [
            _make_event(what=f"e-{i}", when=_old_ts(35, hour=i % 24))
            for i in range(10)  # well under 200
        ]
        total_bytes = sum(len(json.dumps(e)) for e in store)
        assert total_bytes < 500_000
        assert len(store) < 200

        result = compress_session(store, now=_fixed_now())
        # Age trigger fires; 10 events on same day, older than 24h -> 1 summary
        assert len(result) >= 1


# ---------------------------------------------------------------------------
# T-201-15: Source events remain in store after compression (append-only)
# ---------------------------------------------------------------------------
class TestT20115:
    def test_append_only_invariant(self):
        from src.protocols.runtime.memory.compression import compress_session

        store = [
            _make_event(what=f"e-{i}", when=_old_ts(5, hour=i % 24)) for i in range(200)
        ]
        original = copy.deepcopy(store)
        result = compress_session(store, now=_fixed_now())

        # compress_session must not mutate the input
        assert store == original
        # Source events are still there
        assert len(store) == 200
        # Summaries are separate — caller would append them
        assert len(result) >= 1
        for s in result:
            assert s not in store
