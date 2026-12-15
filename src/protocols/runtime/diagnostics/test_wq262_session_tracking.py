"""
Tests for WQ-UNI-262 — GAP-207-3: session_id and session window tracking on EventRecord.

Covers:
  1. EventRecord with session_id=None and session_window=None succeeds (backward compat)
  2. EventRecord with session_id UUID and open session_window (start only) succeeds
  3. EventRecord with session_id UUID and closed session_window (start+end) succeeds
  4. MissingSessionContext is importable and raisable independently of EventRecord
  5. MissingSessionContext carries the message string passed to it
  6. Regression guard: constructing EventRecord without ai_system_id still raises ValueError

Run with: python -m pytest runtime/diagnostics/test_wq262_session_tracking.py -v
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.state.immutable_event_log import (
    EventRecord,
    MissingSessionContext,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BASE_KWARGS: dict = dict(
    event_id="e-262-test",
    trace_id="trace-262",
    turn_number=1,
    sequence=1,
    event_type="system_event",
    payload={"detail": "session tracking test"},
    timestamp="2026-04-22T10:00:00+00:00",
    ai_system_id="test-system-262",
)


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------


def test_event_record_no_session_fields_defaults_to_none() -> None:
    """session_id and session_window default to None (backward compatibility)."""
    record = EventRecord(**_BASE_KWARGS)
    assert record.session_id is None
    assert record.session_window is None


def test_event_record_open_session_window() -> None:
    """EventRecord with session_id and an open session_window (start only) constructs."""
    record = EventRecord(
        **_BASE_KWARGS,
        session_id="550e8400-e29b-41d4-a716-446655440000",
        session_window={"start": "2026-04-22T10:00:00+00:00"},
    )
    assert record.session_id == "550e8400-e29b-41d4-a716-446655440000"
    assert record.session_window == {"start": "2026-04-22T10:00:00+00:00"}
    assert "end" not in record.session_window


def test_event_record_closed_session_window() -> None:
    """EventRecord with session_id and a closed session_window (start+end) constructs."""
    record = EventRecord(
        **_BASE_KWARGS,
        session_id="550e8400-e29b-41d4-a716-446655440001",
        session_window={
            "start": "2026-04-22T10:00:00+00:00",
            "end": "2026-04-22T10:45:00+00:00",
        },
    )
    assert record.session_id == "550e8400-e29b-41d4-a716-446655440001"
    assert record.session_window["end"] == "2026-04-22T10:45:00+00:00"


def test_missing_session_context_is_importable_and_raisable() -> None:
    """MissingSessionContext can be raised and caught independently of EventRecord."""
    with pytest.raises(MissingSessionContext):
        raise MissingSessionContext(
            "session_id is required for Art. 12 period-of-use logging "
            "(WQ-UNI-262 / GAP-207-3)"
        )


def test_missing_session_context_carries_message() -> None:
    """MissingSessionContext preserves the message string passed to it."""
    msg = "session_id required here"
    exc = MissingSessionContext(msg)
    assert str(exc) == msg


def test_ai_system_id_still_enforced_regression_guard() -> None:
    """Regression guard: ai_system_id enforcement is unchanged by WQ-UNI-262."""
    with pytest.raises(ValueError, match="ai_system_id is required"):
        EventRecord(
            event_id="e-262-reg",
            trace_id="trace-262-reg",
            turn_number=1,
            sequence=1,
            event_type="system_event",
            payload={},
            timestamp="2026-04-22T10:00:00+00:00",
            ai_system_id="",
        )
