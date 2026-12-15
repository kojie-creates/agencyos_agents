"""
Tests for WQ-236 Immutable Event Log Storage.

Run with: python -m pytest runtime/diagnostics/test_wq236_immutable_event_log.py -v
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

import pytest

from src.protocols.runtime.state.immutable_event_log import (
    EventRecord,
    ImmutableEventLog,
    ImmutableLogError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    """Temporary log file path."""
    return tmp_path / "events.jsonl"


@pytest.fixture
def log(log_path: Path) -> ImmutableEventLog:
    """Fresh ImmutableEventLog with a clean temp log file."""
    return ImmutableEventLog(log_path)


# ---------------------------------------------------------------------------
# Schema — EventRecord frozen dataclass
# ---------------------------------------------------------------------------


def test_event_record_is_frozen() -> None:
    """EventRecord cannot be modified after construction."""
    record = EventRecord(
        event_id="e1",
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={"foo": "bar"},
        timestamp="2026-04-11T00:00:00+00:00",
    )
    with pytest.raises(Exception):  # frozen dataclass — any mutation raises
        record.event_id = "e2"  # type: ignore


# ---------------------------------------------------------------------------
# Append-only — no update / no delete
# ---------------------------------------------------------------------------


def test_no_update_method_exists(log: ImmutableEventLog) -> None:
    """ImmutableEventLog exposes no update method."""
    assert not hasattr(log, "update_event")
    assert not hasattr(log, "delete_event")
    assert not hasattr(log, "append_or_update")


def test_append_returns_event_id(log: ImmutableEventLog) -> None:
    """append_event returns a non-empty string event_id."""
    eid = log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "o1", "workflow_id": "w1"},
    )
    assert isinstance(eid, str)
    assert len(eid) > 0


def test_append_writes_jsonl_line(log_path: Path, log: ImmutableEventLog) -> None:
    """append_event writes exactly one JSON line per event."""
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    with open(log_path, "r", encoding="utf-8") as fh:
        lines = [ln.strip() for ln in fh if ln.strip()]
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed["event_id"]  # uuid4 format
    assert parsed["trace_id"] == "trace_1_1"
    assert parsed["turn_number"] == 1
    assert parsed["sequence"] == 1
    assert parsed["event_type"] == "ingress_event"
    assert parsed["payload"] == {}


def test_append_rejects_duplicate_event_id(log: ImmutableEventLog) -> None:
    """
    append_event raises ImmutableLogError when the given event_id already exists.
    """
    eid = log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    with pytest.raises(ImmutableLogError):
        log.append_event(
            ai_system_id="test-system",
            trace_id="trace_1_2",
            turn_number=1,
            sequence=2,
            event_type="ingress_event",
            payload={},
            event_id=eid,  # duplicate id — must raise
        )


def test_multiple_appends_all_persisted(log: ImmutableEventLog) -> None:
    """Every append_event call produces exactly one new line; nothing is overwritten."""
    for i in range(1, 4):
        log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
            trace_id=f"trace_1_{i}",
            turn_number=1,
            sequence=i,
            event_type="ingress_event",
            payload={},
        )
    records = log.get_events()
    assert len(records) == 3


# ---------------------------------------------------------------------------
# Timestamp ordering
# ---------------------------------------------------------------------------


def test_get_events_returns_timestamp_ordered(log: ImmutableEventLog) -> None:
    """get_events() without filters returns records in chronological timestamp order."""

    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    time.sleep(0.01)
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_2",
        turn_number=1,
        sequence=2,
        event_type="routing_decision",
        payload={},
    )
    time.sleep(0.01)
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_3",
        turn_number=1,
        sequence=3,
        event_type="gate_evaluation",
        payload={},
    )
    records = log.get_events()
    timestamps = [r.timestamp for r in records]
    assert timestamps == sorted(timestamps)


# ---------------------------------------------------------------------------
# Query by trace_id
# ---------------------------------------------------------------------------


def test_get_events_by_trace_id(log: ImmutableEventLog) -> None:
    """get_events(trace_id=...) returns only events for that trace, in sequence order."""
    for seq, et in enumerate(["ingress_event", "routing_decision", "gate_evaluation"], 1):
        log.append_event(
            ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
            turn_number=1,
            sequence=seq,
            event_type=et,
            payload={},
        )
    # Other trace
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_2_1",
        turn_number=2,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    records = log.get_events(trace_id="trace_1_1")
    assert len(records) == 3
    assert all(r.trace_id == "trace_1_1" for r in records)
    sequences = [r.sequence for r in records]
    assert sequences == sorted(sequences)


def test_get_events_by_trace_id_timestamp_tiebreak(log: ImmutableEventLog) -> None:
    """When two events share a trace_id and sequence, timestamp is the tiebreaker."""
    # Identical trace_id and sequence via direct log manipulation would be
    # needed to test tiebreak precisely; here we verify the sort key is applied.
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    records = log.get_events(trace_id="trace_1_1")
    timestamps = [r.timestamp for r in records]
    assert timestamps == sorted(timestamps)


def test_get_events_unknown_trace_returns_empty(log: ImmutableEventLog) -> None:
    """get_events(trace_id=unknown) returns an empty list."""
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    records = log.get_events(trace_id="trace_99_1")
    assert records == []


# ---------------------------------------------------------------------------
# Query by org_id / workflow_id
# ---------------------------------------------------------------------------


def test_get_events_by_org_id(log: ImmutableEventLog) -> None:
    """get_events(org_id=...) returns events whose payload contains that org_id."""
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_a", "workflow_id": "wf_1"},
    )
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_2_1",
        turn_number=2,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_b", "workflow_id": "wf_2"},
    )
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_3_1",
        turn_number=3,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_a", "workflow_id": "wf_3"},
    )
    records = log.get_events(org_id="org_a")
    assert len(records) == 2
    assert all(r.payload.get("org_id") == "org_a" for r in records)


def test_get_events_by_workflow_id(log: ImmutableEventLog) -> None:
    """get_events(workflow_id=...) returns events whose payload contains that workflow_id."""
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_a", "workflow_id": "wf_x"},
    )
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_2_1",
        turn_number=2,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_b", "workflow_id": "wf_y"},
    )
    records = log.get_events(workflow_id="wf_x")
    assert len(records) == 1
    assert records[0].payload.get("workflow_id") == "wf_x"


def test_get_events_by_org_and_workflow(log: ImmutableEventLog) -> None:
    """org_id and workflow_id filters are AND-combined."""
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_a", "workflow_id": "wf_x"},
    )
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_2_1",
        turn_number=2,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_a", "workflow_id": "wf_y"},
    )
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_3_1",
        turn_number=3,
        sequence=1,
        event_type="ingress_event",
        payload={"org_id": "org_b", "workflow_id": "wf_x"},
    )
    records = log.get_events(org_id="org_a", workflow_id="wf_x")
    assert len(records) == 1
    assert records[0].trace_id == "trace_1_1"


# ---------------------------------------------------------------------------
# Deterministic retrieval
# ---------------------------------------------------------------------------


def test_get_events_returns_fresh_list_each_call(log: ImmutableEventLog) -> None:
    """Each call to get_events() returns a new list object; mutations don't leak."""
    log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
        trace_id="trace_1_1",
        turn_number=1,
        sequence=1,
        event_type="ingress_event",
        payload={},
    )
    result1 = log.get_events()
    result2 = log.get_events()
    assert result1 is not result2
    assert result1 == result2


# ---------------------------------------------------------------------------
# Full historical record preserved
# ---------------------------------------------------------------------------


def test_no_delete_method_preserves_all_records(log: ImmutableEventLog) -> None:
    """All appended events remain retrievable; no delete method exists."""
    for i in range(5):
        log.append_event(
        ai_system_id="test-system",
        region="EU",
        jurisdiction="EU",
            trace_id=f"trace_1_{i + 1}",
            turn_number=1,
            sequence=i + 1,
            event_type="ingress_event",
            payload={"seq": i + 1},
        )
    assert len(log.get_events()) == 5
    assert not hasattr(log, "delete_event")
    assert not hasattr(log, "remove_event")
    assert not hasattr(log, "delete_events")
