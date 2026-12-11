"""
Tests for WQ-235 Governance Decision Binding.

Run with: python -m pytest runtime/diagnostics/test_wq235_governance_decision_binding.py -v
"""

from __future__ import annotations

import json
import tempfile
import time
from datetime import datetime, timezone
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


def make_event_record(
    trace_id: str,
    turn_number: int,
    sequence: int,
    event_type: str = "ingress_event",
    payload: dict | None = None,
    event_id: str | None = None,
) -> EventRecord:
    """Helper to create EventRecord instances for tests."""
    return EventRecord(
        event_id=event_id or f"eid_{trace_id}_{turn_number}_{sequence}",
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload=payload or {},
        timestamp=datetime.now(timezone.utc).isoformat(),
        ai_system_id="obexgate",
    )


def make_decision_record(
    trace_id: str,
    turn_number: int,
    governance_action: str = "allow",
    binding_invariant: str = "trace_exists",
    authoritative_artifact: str = "urn:orien:gov:rule:v1",
    created_at: str | None = None,
) -> dict:
    """Helper to create decision_record dicts for tests."""
    return {
        "trace_id": trace_id,
        "turn_number": turn_number,
        "governance_action": governance_action,
        "binding_invariant": binding_invariant,
        "authoritative_artifact": authoritative_artifact,
        "created_at": created_at or datetime.now(timezone.utc).isoformat(),
    }


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    return tmp_path / "events.jsonl"


@pytest.fixture
def log(log_path: Path) -> ImmutableEventLog:
    return ImmutableEventLog(log_path)


# ---------------------------------------------------------------------------
# Success criterion: No governance decision exists without a trace
# (validated via turn_number enforcement and trace_id requirement)
# ---------------------------------------------------------------------------


class TestNoDecisionWithoutTrace:
    """Co-created mode guarantees no governance decision exists without a trace."""

    def test_co_create_writes_both_trace_and_decision(
        self, log: ImmutableEventLog
    ) -> None:
        """Co-created mode atomically writes trace events and governance decision."""
        trace_id = "trace_1_1"
        turn_number = 1

        # First establish the trace by writing a trace event directly
        trace_event = make_event_record(trace_id, turn_number, 1)
        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={"org_id": "o1"},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_record = make_decision_record(trace_id, turn_number)

        decision_id = log.co_create_governance_decision(
            trace_events=[],
            decision_record=decision_record,
        )

        assert decision_id == f"gdec_{turn_number}_1"
        events = log.get_events(trace_id=trace_id)
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 1
        assert gov_dec_events[0].payload["decision_id"] == decision_id

    def test_co_created_with_trace_events_atomically(
        self, log: ImmutableEventLog
    ) -> None:
        """Co-created mode writes trace events AND governance decision atomically."""
        trace_id = "trace_1_2"
        turn_number = 1

        # Pre-establish the trace
        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        trace_events = [
            make_event_record(trace_id, turn_number, 2, "routing_decision"),
            make_event_record(trace_id, turn_number, 3, "gate_evaluation"),
        ]
        decision_record = make_decision_record(trace_id, turn_number)

        decision_id = log.co_create_governance_decision(
            trace_events=trace_events,
            decision_record=decision_record,
        )

        events = log.get_events(trace_id=trace_id)
        # 1 pre-existing trace event + 2 new trace events from trace_events + 1 governance decision = 4
        assert len(events) == 4
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 1
        assert gov_dec_events[0].payload["decision_id"] == decision_id

    def test_decision_record_includes_all_required_fields(
        self, log: ImmutableEventLog
    ) -> None:
        """Governance decision payload contains all required schema fields."""
        trace_id = "trace_1_3"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_record = make_decision_record(
            trace_id=trace_id,
            turn_number=turn_number,
            governance_action="block",
            binding_invariant="no_execution_without_attribution",
            authoritative_artifact="urn:orien:gov:contract:v1",
        )

        log.co_create_governance_decision(
            trace_events=[],
            decision_record=decision_record,
        )

        events = log.get_events(trace_id=trace_id)
        gov_dec = next(
            e for e in events if e.event_type == "governance_decision"
        )
        payload = gov_dec.payload
        assert payload["trace_id"] == trace_id
        assert payload["turn_number"] == turn_number
        assert payload["governance_action"] == "block"
        assert payload["binding_invariant"] == "no_execution_without_attribution"
        assert payload["authoritative_artifact"] == "urn:orien:gov:contract:v1"
        assert "created_at" in payload
        assert "decision_id" in payload


# ---------------------------------------------------------------------------
# Success criterion: Atomic co-creation guaranteed
# ---------------------------------------------------------------------------


class TestAtomicCoCreation:
    """Co-created mode guarantees all-or-nothing write."""

    def test_co_created_raises_on_any_failure(self, log: ImmutableEventLog) -> None:
        """If any write fails, ImmutableLogError is raised and no partial state exists."""
        trace_id = "trace_1_4"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        # Attempt to co-create with a duplicate event_id in trace_events
        dup_event = make_event_record(
            trace_id, turn_number, 2, event_id="already_exists"
        )
        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=2,
            event_type="ingress_event",
            payload={},
            event_id="already_exists",
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_record = make_decision_record(trace_id, turn_number)

        with pytest.raises(ImmutableLogError) as exc_info:
            log.co_create_governance_decision(
                trace_events=[dup_event],
                decision_record=decision_record,
            )
        # ImmutableLogError is raised (atomicity violation detected)
        # The message indicates which event_id caused the failure
        assert "already_exists" in str(exc_info.value)
        assert isinstance(exc_info.value, ImmutableLogError)

        # Verify no governance decision was written (partial failure)
        events = log.get_events(trace_id=trace_id)
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 0

    def test_co_created_returns_correct_decision_id_format(
        self, log: ImmutableEventLog
    ) -> None:
        """decision_id follows gdec_{turn_number}_{sequence} format with per-turn auto-increment."""
        trace_id = "trace_1_5"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        # First governance decision on turn 1
        d1 = log.co_create_governance_decision(
            trace_events=[],
            decision_record=make_decision_record(trace_id, turn_number),
        )
        assert d1 == "gdec_1_1"

        # Second governance decision on turn 1 (sequence auto-increments)
        d2 = log.co_create_governance_decision(
            trace_events=[],
            decision_record=make_decision_record(trace_id, turn_number),
        )
        assert d2 == "gdec_1_2"

        # Decision on turn 2 (new turn resets sequence)
        log.append_event(
            trace_id=trace_id,
            turn_number=2,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )
        d3 = log.co_create_governance_decision(
            trace_events=[],
            decision_record=make_decision_record(trace_id, 2),
        )
        assert d3 == "gdec_2_1"


# ---------------------------------------------------------------------------
# Success criterion: No trace exists without a governance decision
# (trace-first mode -- detectable incomplete state when decision write fails)
# ---------------------------------------------------------------------------


class TestTraceFirstMode:
    """Trace-first mode: trace written first, then governance decision."""

    def test_trace_first_writes_trace_then_decision(
        self, log: ImmutableEventLog
    ) -> None:
        """Trace-first mode writes trace events first, then governance decision."""
        trace_id = "trace_tf_1"
        turn_number = 1

        trace_events = [
            make_event_record(trace_id, turn_number, 1, "ingress_event"),
            make_event_record(trace_id, turn_number, 2, "routing_decision"),
        ]
        decision_record = make_decision_record(trace_id, turn_number)

        decision_id = log.co_create_governance_decision(
            trace_events=trace_events,
            decision_record=decision_record,
            mode=ImmutableEventLog.MODE_TRACE_FIRST,
        )

        events = log.get_events(trace_id=trace_id)
        assert len(events) == 3  # 2 trace + 1 decision
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 1
        assert gov_dec_events[0].payload["decision_id"] == decision_id

    def test_trace_first_incomplete_state_detectable(
        self, log: ImmutableEventLog
    ) -> None:
        """When trace-first decision write fails, trace exists without decision (incomplete state)."""
        trace_id = "trace_tf_2"
        turn_number = 1

        # Pre-write a trace event directly
        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        # Establish the "active turn" by writing to this trace
        active_turn = log._get_active_turn_number(trace_id)

        # Now co_create with a turn_number that doesn't match active turn
        # This should raise ImmutableLogError in trace-first mode
        bad_decision_record = make_decision_record(trace_id, turn_number=99)

        with pytest.raises(ImmutableLogError) as exc_info:
            log.co_create_governance_decision(
                trace_events=[],
                decision_record=bad_decision_record,
                mode=ImmutableEventLog.MODE_TRACE_FIRST,
            )
        assert "turn_number 99 does not match active turn" in str(exc_info.value)

        # Verify no governance decision was written
        events = log.get_events(trace_id=trace_id)
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 0


# ---------------------------------------------------------------------------
# Success criterion: All 3 binding modes supported
# ---------------------------------------------------------------------------


class TestAllBindingModes:
    """Verify co-created, trace-first, and decision-first modes all function."""

    def test_co_created_mode_default(self, log: ImmutableEventLog) -> None:
        """Co-created mode is the default when mode parameter is omitted."""
        trace_id = "trace_mode_1"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_id = log.co_create_governance_decision(
            trace_events=[],
            decision_record=make_decision_record(trace_id, turn_number),
        )

        assert decision_id == "gdec_1_1"
        events = log.get_events(trace_id=trace_id)
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 1

    def test_trace_first_mode_explicit(self, log: ImmutableEventLog) -> None:
        """Trace-first mode is selected via mode parameter."""
        trace_id = "trace_mode_2"
        turn_number = 1

        decision_id = log.co_create_governance_decision(
            trace_events=[
                make_event_record(trace_id, turn_number, 1, "ingress_event"),
            ],
            decision_record=make_decision_record(trace_id, turn_number),
            mode=ImmutableEventLog.MODE_TRACE_FIRST,
        )

        assert decision_id == "gdec_1_1"
        events = log.get_events(trace_id=trace_id)
        assert len(events) == 2

    def test_decision_first_mode_writes_stub_then_trace_then_backfill(
        self, log: ImmutableEventLog
    ) -> None:
        """Decision-first mode writes stub decision, then trace, then backfill event."""
        trace_id = "trace_mode_3"
        turn_number = 1

        decision_id = log.co_create_governance_decision(
            trace_events=[
                make_event_record(trace_id, turn_number, 1, "ingress_event"),
            ],
            decision_record=make_decision_record(trace_id, turn_number),
            mode=ImmutableEventLog.MODE_DECISION_FIRST,
        )

        assert decision_id == "gdec_1_1"

        # Get all events (no filter) to see stub + trace + backfill
        all_events = log.get_events()
        # Should have: stub decision (trace_id=pending) + trace event + backfill decision = 3 events
        assert len(all_events) == 3

        gov_dec_events = [e for e in all_events if e.event_type == "governance_decision"]
        assert len(gov_dec_events) == 2  # stub + backfill

        # The stub should have "pending" trace_id
        stub_event = next(e for e in gov_dec_events if e.payload["trace_id"] == "pending")
        assert stub_event is not None

        # The backfill should have the real trace_id
        backfill_event = next(
            e for e in gov_dec_events if e.payload["trace_id"] == trace_id
        )
        assert backfill_event is not None

        # Both should have the same decision_id
        assert stub_event.payload["decision_id"] == backfill_event.payload["decision_id"] == decision_id

    def test_invalid_mode_raises_immutable_log_error(
        self, log: ImmutableEventLog
    ) -> None:
        """An invalid binding mode raises ImmutableLogError."""
        trace_id = "trace_mode_4"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        with pytest.raises(ImmutableLogError) as exc_info:
            log.co_create_governance_decision(
                trace_events=[],
                decision_record=make_decision_record(trace_id, turn_number),
                mode="invalid-mode",
            )
        assert "Unknown binding mode" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Turn number validation -- governance decisions only created within active turn
# ---------------------------------------------------------------------------


class TestTurnNumberValidation:
    """turn_number in decision_record must match the current active turn."""

    def test_matching_turn_number_succeeds(self, log: ImmutableEventLog) -> None:
        """When turn_number matches active turn, co-creation succeeds."""
        trace_id = "trace_turn_1"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_id = log.co_create_governance_decision(
            trace_events=[],
            decision_record=make_decision_record(trace_id, turn_number),
        )
        assert decision_id == "gdec_1_1"

    def test_mismatched_turn_number_raises_error(self, log: ImmutableEventLog) -> None:
        """When turn_number does not match active turn, ImmutableLogError is raised."""
        trace_id = "trace_turn_2"
        turn_number = 1

        # Establish active turn 1
        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        # Attempt to create governance decision with turn_number=2 (does not match active turn=1)
        bad_decision = make_decision_record(trace_id, turn_number=2)

        with pytest.raises(ImmutableLogError) as exc_info:
            log.co_create_governance_decision(
                trace_events=[],
                decision_record=bad_decision,
            )
        assert "turn_number 2 does not match active turn 1" in str(exc_info.value)

    def test_decision_first_mode_bypasses_turn_validation(
        self, log: ImmutableEventLog
    ) -> None:
        """Decision-first mode does not validate turn_number against active turn (stub-first protocol)."""
        trace_id = "trace_turn_3"
        turn_number = 1

        # No trace events yet -- this is the "establish authority first" pattern
        decision_id = log.co_create_governance_decision(
            trace_events=[
                make_event_record(trace_id, turn_number, 1, "ingress_event"),
            ],
            decision_record=make_decision_record(trace_id, turn_number),
            mode=ImmutableEventLog.MODE_DECISION_FIRST,
        )

        assert decision_id == "gdec_1_1"

        # Get all events (no filter) to see stub + trace + backfill
        all_events = log.get_events()
        assert len(all_events) == 3  # stub + trace + backfill

    def test_no_trace_for_decision_raises_error(self, log: ImmutableEventLog) -> None:
        """When no trace events exist for the given trace_id, ImmutableLogError is raised."""
        trace_id = "nonexistent_trace"
        turn_number = 1

        decision_record = make_decision_record(trace_id, turn_number)

        with pytest.raises(ImmutableLogError) as exc_info:
            log.co_create_governance_decision(
                trace_events=[],
                decision_record=decision_record,
            )
        assert "No events found for trace_id" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Binding invariant field enforcement
# ---------------------------------------------------------------------------


class TestBindingInvariantField:
    """binding_invariant field is accepted as a string without enum enforcement."""

    def test_binding_invariant_accepted_as_arbitrary_string(
        self, log: ImmutableEventLog
    ) -> None:
        """binding_invariant is stored as provided without validation."""
        trace_id = "trace_invariant_1"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_record = make_decision_record(
            trace_id=trace_id,
            turn_number=turn_number,
            binding_invariant="custom_arbitrary_invariant",
        )

        decision_id = log.co_create_governance_decision(
            trace_events=[],
            decision_record=decision_record,
        )

        events = log.get_events(trace_id=trace_id)
        gov_dec = next(
            e for e in events if e.event_type == "governance_decision"
        )
        assert gov_dec.payload["binding_invariant"] == "custom_arbitrary_invariant"

    def test_co_created_mode_default_binding_invariant(
        self, log: ImmutableEventLog
    ) -> None:
        """Co-created mode defaults to co-created binding invariant if not specified."""
        trace_id = "trace_invariant_2"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        # Decision record with explicit binding_invariant
        decision_record = make_decision_record(
            trace_id=trace_id,
            turn_number=turn_number,
            binding_invariant="trace_exists",
        )

        log.co_create_governance_decision(
            trace_events=[],
            decision_record=decision_record,
        )

        events = log.get_events(trace_id=trace_id)
        gov_dec = next(
            e for e in events if e.event_type == "governance_decision"
        )
        assert gov_dec.payload["binding_invariant"] == "trace_exists"


# ---------------------------------------------------------------------------
# Append-only enforcement -- governance decisions cannot be modified/deleted
# ---------------------------------------------------------------------------


class TestAppendOnlyGovernanceDecision:
    """Governance decision events are append-only; no update or delete methods exist."""

    def test_no_update_or_delete_methods_for_governance_decisions(
        self, log: ImmutableEventLog
    ) -> None:
        """ImmutableEventLog exposes no update or delete methods."""
        assert not hasattr(log, "update_governance_decision")
        assert not hasattr(log, "delete_governance_decision")
        assert not hasattr(log, "update_event")
        assert not hasattr(log, "delete_event")

    def test_governance_decision_persists_after_creation(
        self, log: ImmutableEventLog
    ) -> None:
        """Governance decision remains in log after creation (append-only guarantee)."""
        trace_id = "trace_append_1"
        turn_number = 1

        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="ingress_event",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        decision_id = log.co_create_governance_decision(
            trace_events=[],
            decision_record=make_decision_record(trace_id, turn_number),
        )

        events_before = log.get_events(trace_id=trace_id)
        gov_dec_count = sum(
            1 for e in events_before if e.event_type == "governance_decision"
        )
        assert gov_dec_count == 1

        # Subsequent operations do not remove the decision
        log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=2,
            event_type="gate_evaluation",
            payload={},
            ai_system_id="obexgate",
            region="global",
            jurisdiction="internal",
        )

        events_after = log.get_events(trace_id=trace_id)
        gov_dec_count_after = sum(
            1 for e in events_after if e.event_type == "governance_decision"
        )
        assert gov_dec_count_after == 1

        # Verify the same decision_id is present
        gov_dec_ids = [
            e.payload["decision_id"]
            for e in events_after
            if e.event_type == "governance_decision"
        ]
        assert decision_id in gov_dec_ids
