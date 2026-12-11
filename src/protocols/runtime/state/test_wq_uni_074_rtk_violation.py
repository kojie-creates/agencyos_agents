"""
Tests for WQ-UNI-074: RTK cross-framework violation event type registration and writer.

Coverage:
  1. EventType enum contains rtk_cross_framework_violation
  2. EventType.category() maps rtk_cross_framework_violation to "action"
  3. Write/read round-trip via RtkCrossFrameworkViolationWriter and ImmutableEventLog

# WQ-UNI-074
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog
from src.protocols.runtime.diagnostics.causal_trace import RTK_CROSS_FRAMEWORK_VIOLATION, EVENT_TYPES
from src.protocols.runtime.state.rtk_cross_framework_violation_writer import (
    RtkCrossFrameworkViolationRecord,
    RtkCrossFrameworkViolationWriter,
)


# ---------------------------------------------------------------------------
# Test 1: Enum registration
# ---------------------------------------------------------------------------

def test_event_type_enum_contains_rtk_cross_framework_violation():
    """rtk_cross_framework_violation must be registered in EventType enum."""  # WQ-UNI-074
    assert hasattr(EventType, "rtk_cross_framework_violation"), (
        "EventType enum is missing rtk_cross_framework_violation"
    )
    assert EventType.rtk_cross_framework_violation.value == "rtk_cross_framework_violation"


def test_causal_trace_constant_registered():
    """RTK_CROSS_FRAMEWORK_VIOLATION constant must exist in causal_trace and be in EVENT_TYPES."""  # WQ-UNI-074
    assert RTK_CROSS_FRAMEWORK_VIOLATION == "rtk_cross_framework_violation"
    assert RTK_CROSS_FRAMEWORK_VIOLATION in EVENT_TYPES


# ---------------------------------------------------------------------------
# Test 2: category() mapping
# ---------------------------------------------------------------------------

def test_category_maps_rtk_cross_framework_violation_to_action():
    """EventType.category() must map rtk_cross_framework_violation to 'action'."""  # WQ-UNI-074
    result = EventType.category("rtk_cross_framework_violation")
    assert result == "action", (
        f"Expected category 'action' for rtk_cross_framework_violation, got {result!r}"
    )


def test_category_via_enum_value():
    """category() must return 'action' when called with the enum's .value."""  # WQ-UNI-074
    result = EventType.category(EventType.rtk_cross_framework_violation.value)
    assert result == "action"


# ---------------------------------------------------------------------------
# Test 3: Write/read round-trip
# ---------------------------------------------------------------------------

def _make_violation() -> RtkCrossFrameworkViolationRecord:
    return RtkCrossFrameworkViolationRecord(
        violation_id="viol_001",
        source_framework="ucl",
        target_framework="gdpr",
        rule_id="rule_rtk_xfw_42",
        actor_id="actor_xyz",
        violation_type="cross_boundary_write",
        detected_at="2026-04-14T00:00:00+00:00",
        blocked=True,
        region="EU",
        jurisdiction="DE",
    )


def test_writer_write_returns_event_id():
    """RtkCrossFrameworkViolationWriter.write() must return a non-empty event_id string."""  # WQ-UNI-074
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = Path(tmpdir) / "events.jsonl"
        log = ImmutableEventLog(log_path)
        writer = RtkCrossFrameworkViolationWriter(event_log=log)
        event_id = writer.write(
            violation=_make_violation(),
            trace_id="trace_test_001",
            turn_number=1,
            sequence=1,
        )
        assert isinstance(event_id, str)
        assert len(event_id) > 0


def test_writer_round_trip_event_type():
    """Written event must have event_type == 'rtk_cross_framework_violation'."""  # WQ-UNI-074
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = Path(tmpdir) / "events.jsonl"
        log = ImmutableEventLog(log_path)
        writer = RtkCrossFrameworkViolationWriter(event_log=log)
        writer.write(
            violation=_make_violation(),
            trace_id="trace_test_002",
            turn_number=1,
            sequence=1,
        )
        events = log.get_events(trace_id="trace_test_002")
        assert len(events) == 1
        assert events[0].event_type == "rtk_cross_framework_violation"


def test_writer_round_trip_payload_fields():
    """Written event payload must contain all RtkCrossFrameworkViolationRecord fields."""  # WQ-UNI-074
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = Path(tmpdir) / "events.jsonl"
        log = ImmutableEventLog(log_path)
        writer = RtkCrossFrameworkViolationWriter(event_log=log)
        violation = _make_violation()
        writer.write(
            violation=violation,
            trace_id="trace_test_003",
            turn_number=1,
            sequence=1,
        )
        events = log.get_events(trace_id="trace_test_003")
        payload = events[0].payload
        assert payload["violation_id"] == "viol_001"
        assert payload["source_framework"] == "ucl"
        assert payload["target_framework"] == "gdpr"
        assert payload["rule_id"] == "rule_rtk_xfw_42"
        assert payload["actor_id"] == "actor_xyz"
        assert payload["violation_type"] == "cross_boundary_write"
        assert payload["detected_at"] == "2026-04-14T00:00:00+00:00"
        assert payload["blocked"] is True
        assert payload["source"] == "runtime.state"


def test_writer_event_type_class_attribute():
    """RtkCrossFrameworkViolationWriter.EVENT_TYPE must equal the causal_trace constant."""  # WQ-UNI-074
    assert RtkCrossFrameworkViolationWriter.EVENT_TYPE == RTK_CROSS_FRAMEWORK_VIOLATION


def test_violation_record_is_frozen():
    """RtkCrossFrameworkViolationRecord must be immutable (frozen dataclass)."""  # WQ-UNI-074
    record = _make_violation()
    with pytest.raises((AttributeError, TypeError)):
        record.blocked = False  # type: ignore[misc]
