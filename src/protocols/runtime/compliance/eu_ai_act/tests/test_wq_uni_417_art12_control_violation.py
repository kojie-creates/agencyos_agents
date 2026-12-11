"""
WQ-UNI-417 — Art. 12 Transparency Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when verify_audit_trail_completeness()
   finds gaps (missing trace and/or missing PRISM explanation)
2. Compliant path (no gaps) does NOT emit
3. Missing control_writer (None) does not crash

WQ-UNI-417 control_id: UCL-027
WQ-UNI-417 violation_type: "art12_logging_violation"
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from dataclasses import dataclass, replace

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_engine import Art12TransparencyEngine
from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_store import DecisionTransparencyStore


# ---------------------------------------------------------------------------
# Mock event types for testing
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MockEventRecord:
    event_id: str
    trace_id: str
    turn_number: int
    sequence: int
    event_type: str
    payload: dict
    timestamp: str
    region: str
    jurisdiction: str


class MockImmutableEventLog:
    """
    Minimal ImmutableEventLog mock that stores events in memory.
    Supports get_events() with optional trace_id filter and governance_decision events.
    """

    def __init__(self, events=None):
        self._events: list[MockEventRecord] = events or []
        self._lock = threading.Lock()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        ai_system_id: str | None = None,
        event_id: str | None = None,
    ) -> str:
        eid = event_id or str(uuid.uuid4())
        event = MockEventRecord(
            event_id=eid,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            jurisdiction=jurisdiction,
        )
        with self._lock:
            self._events.append(event)
        return eid

    def get_events(self, trace_id: str | None = None):
        with self._lock:
            if trace_id is None:
                return list(self._events)
            return [e for e in self._events if e.trace_id == trace_id]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestArt12ControlViolationIntegration:
    """Test ControlViolationWriter integration in Art12TransparencyEngine."""

    def test_violation_path_emits_record_when_gaps_found(self):
        """verify_audit_trail_completeness() with gaps emits ControlViolationRecord."""
        # Arrange: governance decision with no causal trace and no explanation
        mock_log = MockImmutableEventLog()
        mock_writer = MagicMock()

        # Add a governance_decision event but no trace events
        mock_log.append_event(
            trace_id="trace-001",
            turn_number=1,
            sequence=1,
            event_type="governance_decision",
            payload={
                "decision_id": "gdec-001",
                "trace_id": "trace-001",
                "governance_action": "allow",
            },
        )

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            control_writer=mock_writer,
        )

        # Act
        report = engine.verify_audit_trail_completeness()

        # Assert: gap found, violation emitted
        assert len(report.gaps) == 1
        assert report.gaps[0].gap_type == "both_missing"
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-027"
        assert record.violation_type == "art12_logging_violation"

    def test_compliant_path_no_emit_when_no_gaps(self):
        """verify_audit_trail_completeness() with no gaps does NOT emit."""
        # Arrange: governance decision with trace AND explanation (via mock)
        mock_log = MockImmutableEventLog()
        mock_writer = MagicMock()
        mock_expl_generator = MagicMock()
        mock_expl_generator.get_explanation_by_trace.return_value = MagicMock()  # explanation exists
        mock_expl_generator._explanations = {}

        # Add governance_decision event
        mock_log.append_event(
            trace_id="trace-002",
            turn_number=1,
            sequence=1,
            event_type="governance_decision",
            payload={
                "decision_id": "gdec-002",
                "trace_id": "trace-002",
                "governance_action": "allow",
            },
        )
        # Add trace event (non-governance_decision)
        mock_log.append_event(
            trace_id="trace-002",
            turn_number=1,
            sequence=2,
            event_type="some_trace_event",
            payload={"step": "1"},
        )

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            control_writer=mock_writer,
            explanation_generator=mock_expl_generator,
        )

        # Act
        report = engine.verify_audit_trail_completeness()

        # Assert: no gaps
        assert len(report.gaps) == 0
        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        mock_log = MockImmutableEventLog()
        mock_log.append_event(
            trace_id="trace-003",
            turn_number=1,
            sequence=1,
            event_type="governance_decision",
            payload={
                "decision_id": "gdec-003",
                "trace_id": "trace-003",
                "governance_action": "block",
            },
        )

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            control_writer=None,  # None writer
        )

        # Act + Assert: should not raise
        report = engine.verify_audit_trail_completeness()
        assert report is not None
        assert len(report.gaps) == 1  # gap still detected and reported


# ---------------------------------------------------------------------------
# WQ-ATTEST-13: create_transparency_record + getters coverage (art12 59% -> >=90%)
# Real behavior: build a DecisionTransparencyRecord from a seeded governance
# decision, retrieve it, and the not-found error path.
# ---------------------------------------------------------------------------

class TestArt12TransparencyRecord:
    """create_transparency_record + get_transparency_record/store (WQ-ATTEST-13)."""

    def _engine_with_decision(self):
        mock_log = MockImmutableEventLog()
        mock_log.append_event(
            trace_id="trace-rec", turn_number=1, sequence=1,
            event_type="governance_decision",
            payload={"decision_id": "gdec-rec", "trace_id": "trace-rec",
                     "governance_action": "allow", "authoritative_artifact": "art://x"},
        )
        return Art12TransparencyEngine(event_log=mock_log, control_writer=MagicMock())

    def test_create_transparency_record_builds_and_stores(self):
        """A governance decision yields a stored DecisionTransparencyRecord."""
        engine = self._engine_with_decision()
        rec = engine.create_transparency_record(
            trace_id="trace-rec",
            system_behavior_description="Allowed the action after policy check",
        )
        assert rec.trace_id == "trace-rec"
        assert rec.decision_id == "gdec-rec"
        assert rec.governance_action == "allow"
        assert rec.system_behavior_description == "Allowed the action after policy check"
        # stored + retrievable by trace_id and decision_id
        assert engine.get_transparency_record(trace_id="trace-rec") is not None
        assert engine.get_transparency_record(decision_id="gdec-rec") is not None
        assert engine.get_transparency_store() is not None

    def test_create_transparency_record_unknown_trace_raises(self):
        """No governance decision for the trace_id raises ValueError."""
        engine = Art12TransparencyEngine(
            event_log=MockImmutableEventLog(), control_writer=MagicMock())
        with pytest.raises(ValueError, match="No governance decision found"):
            engine.create_transparency_record(
                trace_id="missing", system_behavior_description="x")

    def test_get_transparency_record_unknown_id_returns_none(self):
        """Retrieving an unknown trace_id/decision_id returns None (not an error)."""
        engine = self._engine_with_decision()
        assert engine.get_transparency_record(trace_id="nope") is None
        assert engine.get_transparency_record(decision_id="nope") is None
        assert engine.get_transparency_record() is None  # neither provided

    def test_resolve_decision_by_explicit_decision_id(self):
        """create_transparency_record resolves via explicit decision_id branch."""
        mock_log = MockImmutableEventLog()
        mock_log.append_event(trace_id="t-x", turn_number=1, sequence=1,
                              event_type="governance_decision",
                              payload={"decision_id": "gd-explicit", "trace_id": "t-x",
                                       "governance_action": "warn"})
        engine = Art12TransparencyEngine(event_log=mock_log, control_writer=MagicMock())
        rec = engine.create_transparency_record(
            trace_id="t-x", system_behavior_description="warned",
            decision_id="gd-explicit")
        assert rec.decision_id == "gd-explicit"
        assert rec.governance_action == "warn"

    def _real_generator_with_explanation(self, decision_id, trace_id):
        """Seed a REAL ExplanationGenerator (faithful integration, not a fake)."""
        from src.protocols.runtime.prism.explanation_generator import ExplanationGenerator, DataItem
        gen = ExplanationGenerator()
        gen.generate_explanation(
            decision_id=decision_id, trace_id=trace_id,
            decision_rationale="Policy check passed; action permitted",
            factors=["authority_valid", "consent_confirmed"],
            regulatory_basis=["EU AI Act Art 12"],
            data_items=[DataItem(item_id="di-1", item_name="record",
                                 data_category="operational", source="warehouse",
                                 purpose="governance", retention_days=30)],
            confidence=0.95,
        )
        return gen

    def test_explanation_ref_resolved_via_real_generator(self):
        """create_transparency_record picks up the PRISM explanation_id (real generator)."""
        mock_log = MockImmutableEventLog()
        mock_log.append_event(trace_id="t-exp", turn_number=1, sequence=1,
                              event_type="governance_decision",
                              payload={"decision_id": "gd-exp", "trace_id": "t-exp",
                                       "governance_action": "allow"})
        gen = self._real_generator_with_explanation("gd-exp", "t-exp")
        engine = Art12TransparencyEngine(
            event_log=mock_log, control_writer=MagicMock(), explanation_generator=gen)
        rec = engine.create_transparency_record(
            trace_id="t-exp", system_behavior_description="allowed")
        # explanation ref resolved (by trace) and embedded in the record
        assert rec.prism_explanation_ref != ""

    def test_completeness_no_gap_when_trace_and_explanation_present(self):
        """A decision WITH causal trace + real explanation → no gap (explanation_only branch off)."""
        mock_log = MockImmutableEventLog()
        mock_log.append_event(trace_id="t-full", turn_number=1, sequence=1,
                              event_type="governance_decision",
                              payload={"decision_id": "gd-full", "trace_id": "t-full",
                                       "governance_action": "allow"})
        mock_log.append_event(trace_id="t-full", turn_number=1, sequence=2,
                              event_type="causal_trace_event",
                              payload={"decision_id": "gd-full"})
        gen = self._real_generator_with_explanation("gd-full", "t-full")
        engine = Art12TransparencyEngine(
            event_log=mock_log, control_writer=MagicMock(), explanation_generator=gen)
        report = engine.verify_audit_trail_completeness()
        # decision is fully documented → not in the gap set
        assert all(g.decision_id != "gd-full" for g in report.gaps)

    def test_explanation_resolved_by_decision_id_fallback(self):
        """When trace lookup misses, _has_explanation/_get_explanation_ref fall back to
        decision_id matching (real generator, explanation stored under a different trace)."""
        mock_log = MockImmutableEventLog()
        # governance decision on trace t-main, but explanation was generated under t-other
        mock_log.append_event(trace_id="t-main", turn_number=1, sequence=1,
                              event_type="governance_decision",
                              payload={"decision_id": "gd-fb", "trace_id": "t-main",
                                       "governance_action": "allow"})
        mock_log.append_event(trace_id="t-main", turn_number=1, sequence=2,
                              event_type="causal_trace_event", payload={"decision_id": "gd-fb"})
        gen = self._real_generator_with_explanation("gd-fb", "t-other")  # different trace
        engine = Art12TransparencyEngine(
            event_log=mock_log, control_writer=MagicMock(), explanation_generator=gen)
        # completeness: trace present + explanation findable by decision_id fallback → no gap
        report = engine.verify_audit_trail_completeness()
        assert all(g.decision_id != "gd-fb" for g in report.gaps)
        # create_transparency_record: explanation ref resolved via decision_id fallback
        rec = engine.create_transparency_record(
            trace_id="t-main", system_behavior_description="allowed", decision_id="gd-fb")
        assert rec.prism_explanation_ref != ""
