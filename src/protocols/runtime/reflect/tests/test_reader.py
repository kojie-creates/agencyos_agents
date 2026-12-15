"""Tests for runtime/reflect/reader.py — WitnessStreamReader."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.reflect.reader import WitnessStreamReader


# -- fixtures ----------------------------------------------------------------


@pytest.fixture
def sample_events():
    """Generate a list of sample Witness events."""
    t0 = "2026-04-01T00:00:00+00:00"
    t1 = "2026-04-02T00:00:00+00:00"
    t2 = "2026-04-03T00:00:00+00:00"
    return [
        {
            "event_id": "ev-001",
            "event_type": "evf_intake.submitted",
            "session_id": "session-a",
            "emitted_at": t0,
            "dashboard_status": 200,
            "stub": False,
        },
        {
            "event_id": "ev-002",
            "event_type": "prism_report.generated",
            "session_id": "session-b",
            "emitted_at": t1,
            "dashboard_status": 202,
            "stub": False,
        },
        {
            "event_id": "ev-003",
            "event_type": "evf_intake.submitted",
            "session_id": "session-a",
            "emitted_at": t2,
            "dashboard_status": 422,
            "stub": False,
        },
    ]


@pytest.fixture
def jsonl_path(sample_events):
    """Write sample_events to a temp JSONL file and yield the path."""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".jsonl", delete=False
    ) as fh:
        for ev in sample_events:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        tmp_path = fh.name
    yield Path(tmp_path)
    # Cleanup.
    Path(tmp_path).unlink(missing_ok=True)


# -- tests -------------------------------------------------------------------


class TestWitnessStreamReader:
    def test_read_all(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        events = reader.query()
        assert len(events) == 3

    def test_filter_by_session(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        events = reader.query(filter={"session_id": "session-a"})
        assert len(events) == 2
        assert all(e["session_id"] == "session-a" for e in events)

    def test_filter_by_event_type(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        events = reader.query(filter={"event_type": "prism_report.generated"})
        assert len(events) == 1
        assert events[0]["event_id"] == "ev-002"

    def test_filter_no_match(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        events = reader.query(filter={"session_id": "nonexistent"})
        assert events == []

    def test_time_range_bounded(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        start = datetime.fromisoformat("2026-04-01T12:00:00+00:00")
        end = datetime.fromisoformat("2026-04-03T00:00:00+00:00")
        events = reader.query(time_range=(start, end))
        # ev-001 (00:00) is before start, ev-002 is inside, ev-003 is at boundary.
        assert len(events) == 2
        assert events[0]["event_id"] == "ev-002"

    def test_time_range_unbounded_start(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        end = datetime.fromisoformat("2026-04-02T00:00:00+00:00")
        events = reader.query(time_range=(None, end))
        assert len(events) == 2

    def test_time_range_unbounded_end(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        start = datetime.fromisoformat("2026-04-02T00:00:00+00:00")
        events = reader.query(time_range=(start, None))
        assert len(events) == 2  # ev-002 and ev-003

    def test_filter_and_time_range(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        start = datetime.fromisoformat("2026-04-02T00:00:00+00:00")
        end = datetime.fromisoformat("2026-04-04T00:00:00+00:00")
        events = reader.query(
            filter={"session_id": "session-a"},
            time_range=(start, end),
        )
        assert len(events) == 1
        assert events[0]["event_id"] == "ev-003"

    def test_file_not_found(self):
        reader = WitnessStreamReader(log_path=Path("/nonexistent/path.jsonl"))
        events = reader.query()
        assert events == []

    def test_malformed_line_skipped(self):
        """A malformed JSON line should be skipped without crashing."""
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", delete=False
        ) as fh:
            fh.write('{"event_id": "ev-001"}\n')
            fh.write("not-json\n")
            fh.write('{"event_id": "ev-002"}\n')
            tmp_path = fh.name

        try:
            reader = WitnessStreamReader(log_path=Path(tmp_path))
            events = reader.query()
            assert len(events) == 2
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_iterator(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        events = list(iter(reader))
        assert len(events) == 3

    def test_iter_stream(self, jsonl_path):
        reader = WitnessStreamReader(log_path=jsonl_path)
        count = sum(1 for _ in reader.iter_stream())
        assert count == 3
