"""
Tests for WQ-UNI-238a — GAP-207-1: ai_system_id as required top-level EventRecord field.

Covers:
  1. EventRecord with valid ai_system_id constructs successfully
  2. EventRecord with empty ai_system_id raises ValueError
  3. EventRecord with missing ai_system_id raises TypeError (keyword-only enforcement)
  4. append_event raises ValueError when ai_system_id is empty string
  5. append_event stores ai_system_id on the resulting EventRecord
  6. append_event raises TypeError when ai_system_id keyword is omitted

Run with: python -m pytest runtime/diagnostics/test_wq238a_ai_system_id.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.state.immutable_event_log import (
    EventRecord,
    ImmutableEventLog,
)


# ---------------------------------------------------------------------------
# Schema tests — EventRecord dataclass
# ---------------------------------------------------------------------------


def test_event_record_with_valid_ai_system_id_constructs() -> None:
    """EventRecord with a non-empty ai_system_id constructs without error."""
    record = EventRecord(
        event_id="e-238a-1",
        trace_id="trace-238a",
        turn_number=1,
        sequence=1,
        event_type="system_event",
        payload={},
        timestamp="2026-04-22T00:00:00+00:00",
        ai_system_id="my-ai-system-v1",
    )
    assert record.ai_system_id == "my-ai-system-v1"


def test_event_record_empty_ai_system_id_raises_value_error() -> None:
    """EventRecord with ai_system_id='' raises ValueError in __post_init__."""
    with pytest.raises(ValueError, match="ai_system_id is required"):
        EventRecord(
            event_id="e-238a-2",
            trace_id="trace-238a",
            turn_number=1,
            sequence=1,
            event_type="system_event",
            payload={},
            timestamp="2026-04-22T00:00:00+00:00",
            ai_system_id="",
        )


def test_event_record_missing_ai_system_id_raises_value_error() -> None:
    """EventRecord without ai_system_id kwarg defaults to '' and raises ValueError."""
    # ai_system_id defaults to "" which is caught by __post_init__ as ValueError,
    # not TypeError — the field has a default sentinel of "" for schema readability.
    with pytest.raises(ValueError, match="ai_system_id is required"):
        EventRecord(
            event_id="e-238a-3",
            trace_id="trace-238a",
            turn_number=1,
            sequence=1,
            event_type="system_event",
            payload={},
            timestamp="2026-04-22T00:00:00+00:00",
        )  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# append_event tests — ImmutableEventLog
# ---------------------------------------------------------------------------


@pytest.fixture
def log(tmp_path: Path) -> ImmutableEventLog:
    """Fresh ImmutableEventLog with crypto disabled for speed."""
    return ImmutableEventLog(tmp_path / "events.jsonl", enable_crypto=False)


def test_append_event_raises_value_error_on_empty_ai_system_id(
    log: ImmutableEventLog,
) -> None:
    """append_event raises ValueError when ai_system_id is empty string."""
    with pytest.raises(ValueError, match="ai_system_id is required"):
        log.append_event(
            trace_id="trace-238a",
            turn_number=1,
            sequence=1,
            event_type="system_event",
            payload={},
            region="EU",
            jurisdiction="EU",
            ai_system_id="",
        )


def test_append_event_stores_ai_system_id_on_record(
    log: ImmutableEventLog,
) -> None:
    """append_event stores ai_system_id on the written EventRecord."""
    event_id = log.append_event(
        trace_id="trace-238a",
        turn_number=1,
        sequence=1,
        event_type="system_event",
        payload={"detail": "art12 test"},
        region="EU",
        jurisdiction="EU",
        ai_system_id="my-ai-system-v1",
    )
    records = log.get_events(trace_id="trace-238a")
    assert len(records) == 1
    assert records[0].event_id == event_id
    assert records[0].ai_system_id == "my-ai-system-v1"


def test_append_event_missing_ai_system_id_raises_type_error(
    log: ImmutableEventLog,
) -> None:
    """append_event raises TypeError when ai_system_id keyword is omitted entirely."""
    with pytest.raises(TypeError):
        log.append_event(  # type: ignore[call-arg]
            trace_id="trace-238a",
            turn_number=1,
            sequence=1,
            event_type="system_event",
            payload={},
            region="EU",
            jurisdiction="EU",
        )
