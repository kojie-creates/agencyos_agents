"""
WQ-UNI-2961 — EnforcementGate BLOCKED_HARD path must emit enforcement_decision log
=================================================================================

Tests that Gate 3 (T1 tier → BLOCKED_HARD) and Gate 4 (STRUCTURAL resolution →
BLOCKED_HARD) both call _log_enforcement_decision, matching the existing pattern
on BLOCKED_WITH_PATH and BLOCKED_EXCEPTION.
"""

import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    UnblockingCondition,
    ConditionType,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


class TestBlockedHardEnforcementDecisionLogged:
    """WQ-UNI-2961: BLOCKED_HARD gates must produce enforcement_decision events."""

    @pytest.fixture
    def temp_log(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "events.jsonl"
            log = ImmutableEventLog(log_path)
            yield log

    @pytest.fixture
    def trace_context(self):
        return ConditionContext(
            topology_resolved=True,
            trace_id="trace-wq-uni-2961",
            turn_number=1,
            sequence=1,
            region="US",
            jurisdiction="US-CA",
        )

    def test_gate3_t1_blocked_hard_emits_enforcement_decision_event(self, temp_log, trace_context):
        """Gate 3 (T1 tier → BLOCKED_HARD) must emit an enforcement_decision event."""
        gate = EnforcementGate()

        decision = gate.evaluate(
            violation_id="v-gate3-test",
            control_id="UCL-001",  # T1 control
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
            event_log=temp_log,
            condition_context=trace_context,
        )

        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD

        events = temp_log.get_events(trace_id="trace-wq-uni-2961")
        enforcement_events = [
            e for e in events
            if e.event_type == EventType.enforcement_decision.value
        ]
        assert len(enforcement_events) == 1, (
            f"Expected exactly 1 enforcement_decision event for Gate 3 BLOCKED_HARD, "
            f"got {len(enforcement_events)}"
        )
        payload = enforcement_events[0].payload
        assert payload["enforcement_state"] == EnforcementState.BLOCKED_HARD.value
        assert payload["control_id"] == "UCL-001"
        assert payload["violation_id"] == "v-gate3-test"

    def test_gate4_structural_blocked_hard_emits_enforcement_decision_event(self, temp_log, trace_context):
        """Gate 4 (STRUCTURAL resolution → BLOCKED_HARD) must emit an enforcement_decision event."""
        gate = EnforcementGate()

        decision = gate.evaluate(
            violation_id="v-gate4-test",
            control_id="UCL-003",  # T2 control
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
            active_exception=False,
            event_log=temp_log,
            condition_context=trace_context,
        )

        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD

        events = temp_log.get_events(trace_id="trace-wq-uni-2961")
        enforcement_events = [
            e for e in events
            if e.event_type == EventType.enforcement_decision.value
        ]
        assert len(enforcement_events) == 1, (
            f"Expected exactly 1 enforcement_decision event for Gate 4 BLOCKED_HARD, "
            f"got {len(enforcement_events)}"
        )
        payload = enforcement_events[0].payload
        assert payload["enforcement_state"] == EnforcementState.BLOCKED_HARD.value
        assert payload["control_id"] == "UCL-003"
        assert payload["violation_id"] == "v-gate4-test"

    def test_blocked_hard_no_event_log_still_returns_decision(self):
        """Without event_log, BLOCKED_HARD still returns a valid decision (no-op log)."""
        gate = EnforcementGate()

        decision = gate.evaluate(
            violation_id="v-no-log",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
            event_log=None,
        )

        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD
        assert decision.decision_id  # decision_id must be populated
