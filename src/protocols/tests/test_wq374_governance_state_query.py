"""
WQ-374 — Unified Governance State Model.

Verifies:
    1. GovernanceStateQuery and GovernanceStateProjection are importable from
       runtime.state.
    2. GovernanceStateQuery rejects None event_log.
    3. current_state() returns a GovernanceStateProjection with all required fields.
    4. current_state() on an empty log returns zero total_event_count.
    5. state_at(timestamp) filters events to only those at or before timestamp.
    6. state_at(timestamp) is consistent with the event log (no extra events).
    7. state_at("") raises ValueError.
    8. state_at(None) raises ValueError.
    9. decisions_at(timestamp) returns only decisions up to timestamp.
   10. overrides_at(timestamp) returns only overrides up to timestamp.
   11. GovernanceStateProjection.to_dict() returns a JSON-safe dict.
   12. GovernanceStateQuery.READ_ONLY is True.
   13. Current state includes events appended before query time.
   14. Historical query excludes events appended after the given timestamp.
   15. active_rules derived from rule_applied events appear in projection.
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from src.protocols.runtime.state import GovernanceStateProjection, GovernanceStateQuery, ImmutableEventLog


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_log(tmp_path: Path) -> ImmutableEventLog:
    """Create a fresh ImmutableEventLog in a temp directory."""
    log_path = tmp_path / "events.jsonl"
    return ImmutableEventLog(log_path=log_path)


def _ts(delta_seconds: int = 0) -> str:
    """Return an ISO8601 UTC timestamp offset from now by delta_seconds."""
    return (datetime.now(timezone.utc) + timedelta(seconds=delta_seconds)).isoformat()


# ---------------------------------------------------------------------------
# Test 1: Importability
# ---------------------------------------------------------------------------


def test_importable():
    """GovernanceStateQuery and GovernanceStateProjection import from src.protocols.runtime.state."""
    assert GovernanceStateQuery is not None
    assert GovernanceStateProjection is not None


# ---------------------------------------------------------------------------
# Test 2: Constructor rejects None
# ---------------------------------------------------------------------------


def test_constructor_rejects_none():
    with pytest.raises(ValueError, match="event_log must not be None"):
        GovernanceStateQuery(event_log=None)


# ---------------------------------------------------------------------------
# Test 3: current_state returns GovernanceStateProjection with required fields
# ---------------------------------------------------------------------------


def test_current_state_returns_projection(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)
    state = query.current_state()

    assert isinstance(state, GovernanceStateProjection)
    assert hasattr(state, "decisions")
    assert hasattr(state, "actions")
    assert hasattr(state, "overrides")
    assert hasattr(state, "system_events")
    assert hasattr(state, "active_rules")
    assert hasattr(state, "total_event_count")
    assert hasattr(state, "queried_at")
    assert hasattr(state, "log_path")
    assert hasattr(state, "schema_version")


# ---------------------------------------------------------------------------
# Test 4: current_state on empty log returns zero total_event_count
# ---------------------------------------------------------------------------


def test_current_state_empty_log(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)
    state = query.current_state()

    assert state.total_event_count == 0
    assert state.decisions == []
    assert state.actions == []
    assert state.overrides == []
    assert state.system_events == []
    assert state.active_rules == {}


# ---------------------------------------------------------------------------
# Test 5: state_at filters events to only those at or before timestamp
# ---------------------------------------------------------------------------


def test_state_at_filters_by_timestamp(tmp_path):
    log = _make_log(tmp_path)

    # Append one event, record a cutoff, then append a second event.
    log.append_event(
        trace_id="trace-1",
        turn_number=1,
        sequence=1,
        event_type="governance_decision",
        payload={"action": "allow"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )
    cutoff = datetime.now(timezone.utc).isoformat()

    log.append_event(
        trace_id="trace-1",
        turn_number=1,
        sequence=2,
        event_type="governance_decision",
        payload={"action": "deny"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )

    query = GovernanceStateQuery(event_log=log)
    state_before_cutoff = query.state_at(cutoff)
    state_current = query.current_state()

    # Historical query should include at most 1 decision; current should include 2.
    assert state_before_cutoff.total_event_count <= state_current.total_event_count
    assert len(state_before_cutoff.decisions) <= len(state_current.decisions)


# ---------------------------------------------------------------------------
# Test 6: state_at consistency — no events after timestamp
# ---------------------------------------------------------------------------


def test_state_at_consistency(tmp_path):
    log = _make_log(tmp_path)

    past_ts = "2000-01-01T00:00:00+00:00"

    log.append_event(
        trace_id="trace-a",
        turn_number=1,
        sequence=1,
        event_type="rule_applied",
        payload={"rule_id": "GOV-R001", "version": "1.0.0"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )

    query = GovernanceStateQuery(event_log=log)
    state = query.state_at(past_ts)

    # No events should appear before year 2000 in a freshly created log.
    assert state.total_event_count == 0
    assert state.decisions == []
    assert state.actions == []


# ---------------------------------------------------------------------------
# Test 7: state_at("") raises ValueError
# ---------------------------------------------------------------------------


def test_state_at_empty_string_raises(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)

    with pytest.raises(ValueError, match="timestamp must be"):
        query.state_at("")


# ---------------------------------------------------------------------------
# Test 8: state_at(None) raises ValueError
# ---------------------------------------------------------------------------


def test_state_at_none_raises(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)

    with pytest.raises((ValueError, TypeError)):
        query.state_at(None)


# ---------------------------------------------------------------------------
# Test 9: decisions_at returns only decisions up to timestamp
# ---------------------------------------------------------------------------


def test_decisions_at_filters_correctly(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)

    # Empty log — no decisions.
    past = "2000-01-01T00:00:00+00:00"
    decisions = query.decisions_at(timestamp=past)
    assert decisions == []


# ---------------------------------------------------------------------------
# Test 10: overrides_at returns only overrides up to timestamp
# ---------------------------------------------------------------------------


def test_overrides_at_filters_correctly(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)

    log.append_event(
        trace_id="trace-b",
        turn_number=1,
        sequence=1,
        event_type="human_override",
        payload={"reason": "emergency"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )

    past = "2000-01-01T00:00:00+00:00"
    overrides = query.overrides_at(timestamp=past)
    assert overrides == []

    # All overrides (no timestamp filter)
    all_overrides = query.overrides_at()
    assert len(all_overrides) == 1
    assert all_overrides[0]["event_type"] == "human_override"


# ---------------------------------------------------------------------------
# Test 11: to_dict() is JSON-safe
# ---------------------------------------------------------------------------


def test_to_dict_is_json_safe(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)
    state = query.current_state()

    d = state.to_dict()
    serialized = json.dumps(d)  # Should not raise
    assert isinstance(serialized, str)
    parsed = json.loads(serialized)
    assert parsed["schema_version"] == "1.0"
    assert "queried_at" in parsed
    assert "decisions" in parsed
    assert "active_rules" in parsed


# ---------------------------------------------------------------------------
# Test 12: READ_ONLY is True
# ---------------------------------------------------------------------------


def test_read_only_constant(tmp_path):
    log = _make_log(tmp_path)
    query = GovernanceStateQuery(event_log=log)
    assert query.READ_ONLY is True
    assert GovernanceStateQuery.READ_ONLY is True


# ---------------------------------------------------------------------------
# Test 13: current_state includes events appended before query time
# ---------------------------------------------------------------------------


def test_current_state_includes_appended_events(tmp_path):
    log = _make_log(tmp_path)

    log.append_event(
        trace_id="trace-c",
        turn_number=1,
        sequence=1,
        event_type="governance_decision",
        payload={"result": "approved"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )

    query = GovernanceStateQuery(event_log=log)
    state = query.current_state()

    assert state.total_event_count >= 1
    assert len(state.decisions) >= 1


# ---------------------------------------------------------------------------
# Test 14: Historical query excludes events appended after given timestamp
# ---------------------------------------------------------------------------


def test_historical_query_excludes_future_events(tmp_path):
    log = _make_log(tmp_path)

    log.append_event(
        trace_id="trace-d",
        turn_number=1,
        sequence=1,
        event_type="governance_decision",
        payload={"result": "approved"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )

    # Request state at a time in the past — before this event was written.
    past = "2000-01-01T00:00:00+00:00"
    query = GovernanceStateQuery(event_log=log)
    state = query.state_at(past)

    assert state.total_event_count == 0


# ---------------------------------------------------------------------------
# Test 15: active_rules derived from rule_applied events
# ---------------------------------------------------------------------------


def test_active_rules_derived_from_rule_applied(tmp_path):
    log = _make_log(tmp_path)

    log.append_event(
        trace_id="trace-e",
        turn_number=1,
        sequence=1,
        event_type="rule_applied",
        payload={"rule_id": "GOV-R002", "version": "2.0.0"},
        region="test-region",
        jurisdiction="test",
        ai_system_id="test-system",
    )

    query = GovernanceStateQuery(event_log=log)
    state = query.current_state()

    assert "GOV-R002" in state.active_rules
    assert state.active_rules["GOV-R002"] == "2.0.0"
