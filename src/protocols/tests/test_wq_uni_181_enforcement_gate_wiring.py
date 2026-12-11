"""
WQ-UNI-181 — ImmutableEventLog Integration Tests
=================================================
Validates that EnforcementGate and ConditionEvaluator write to ImmutableEventLog
as required by success criterion 5:
  "Truth Keeper confirms remediation invocations land in ImmutableEventLog
   with full input to condition to outcome trace."

Tests:
  1. BLOCKED_WITH_PATH decision is logged to ImmutableEventLog with full context
  2. Condition evaluations are logged to ImmutableEventLog with input->outcome trace
  3. Logging failures are non-blocking (don't affect enforcement decision)
  4. No log entries created when event_log is None (backwards compatibility)
  5. condition_evaluation entries contain full input-to-outcome trace
  6. enforcement_decision entries contain complete decision record
"""

from __future__ import annotations

import os
import tempfile
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    EnforcementDecision,
    ResolutionType,
    ViolationTier,
    UnknownControlError,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionEvaluator,
    ConditionContext,
    ConditionType,
    UnblockingCondition,
    ConditionEvaluationResult,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_condition_context(
    event_log=None,
    trace_id="trace-test-001",
    turn_number=1,
    sequence=1,
    attestation_store_path=None,
    current_time="2026-04-15T00:00:00Z",
    region="US-CA",
    jurisdiction="US-CA",
) -> ConditionContext:
    """Build a ConditionContext for testing.

    WQ-UNI-247: region and jurisdiction are passed through to append_event
    per WQ-UNI-204's fail-closed boundary.
    """
    return ConditionContext(
        event_log=event_log,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        attestation_store_path=attestation_store_path,
        current_time=current_time,
        region=region,
        jurisdiction=jurisdiction,
        topology_resolved=True,
    )


class TestEnforcementDecisionLogging:
    """Test ImmutableEventLog integration in EnforcementGate.evaluate()."""

    def test_blocked_with_path_decision_logged_to_event_log(self):
        """BLOCKED_WITH_PATH decision must be written to ImmutableEventLog.

        Both condition_evaluation and enforcement_decision events are written
        when condition_context.event_log is configured, as required by the
        full input-to-condition-to-outcome trace criterion.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_enforcement_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            gate = EnforcementGate()

            condition = UnblockingCondition(
                condition_id="cond-001",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "test-system"},
                description="Attestation must exist for UCL-015",
            )

            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-blocked-001",
                turn_number=5,
                sequence=1,
            )

            decision = gate.evaluate(
                violation_id="viol-001",
                control_id="UCL-015",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[condition],
                active_exception=False,
                condition_context=ctx,
                event_log=event_log,
            )

            assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH

            # Verify both events were written:
            # 1. condition_evaluation (from ConditionEvaluator.evaluate_all)
            # 2. enforcement_decision (from EnforcementGate.evaluate)
            events = event_log.get_events(trace_id="trace-blocked-001")
            assert len(events) == 2

            # Separate events by type
            cond_evts = [e for e in events if e.event_type == "condition_evaluation"]
            enforce_evts = [e for e in events if e.event_type == "enforcement_decision"]

            assert len(cond_evts) == 1
            assert len(enforce_evts) == 1

            # Verify enforcement_decision event
            evt = enforce_evts[0]
            assert evt.event_type == "enforcement_decision"
            assert evt.payload["decision_id"] == decision.decision_id
            assert evt.payload["enforcement_state"] == "blocked_with_path"
            assert evt.payload["control_id"] == "UCL-015"
            assert evt.payload["violation_id"] == "viol-001"
            assert evt.payload["tier"] == "t2"
            assert evt.payload["resolution_type"] == "existence"
            assert len(evt.payload["unblocking_conditions"]) == 1
            assert evt.payload["unblocking_conditions"][0]["condition_id"] == "cond-001"
            assert evt.payload["exception_eligible"] is True
            assert evt.payload["authority_required"] == "governance-authority"

            # Verify condition_evaluation event
            cond_evt = cond_evts[0]
            assert cond_evt.event_type == "condition_evaluation"
            assert cond_evt.payload["condition_id"] == "cond-001"

    def test_blocked_with_path_without_event_log_still_returns_decision(self):
        """Without event_log, BLOCKED_WITH_PATH decision still returns normally."""
        gate = EnforcementGate()

        condition = UnblockingCondition(
            condition_id="cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "test-system"},
            description="Attestation must exist",
        )

        decision = gate.evaluate(
            violation_id="viol-001",
            control_id="UCL-015",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            active_exception=False,
            # No event_log passed
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH
        assert decision.decision_id is not None

    def test_logging_failure_is_non_blocking(self):
        """Event log write failure must not prevent the decision from being returned."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_enforcement_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            # Corrupt the log path to cause a write failure
            with patch.object(event_log, "_write_line", side_effect=OSError("disk full")):
                gate = EnforcementGate()

                condition = UnblockingCondition(
                    condition_id="cond-001",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={"control_id": "UCL-015", "system_id": "test-system"},
                    description="Attestation must exist",
                )

                ctx = _make_condition_context(event_log=event_log)

                # Must not raise — logging failure is non-blocking
                decision = gate.evaluate(
                    violation_id="viol-001",
                    control_id="UCL-015",
                    resolution_type=ResolutionType.EXISTENCE,
                    unblocking_conditions=[condition],
                    active_exception=False,
                    condition_context=ctx,
                    event_log=event_log,
                )

                assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH
                assert decision.decision_id is not None

    def test_enforcement_decision_event_contains_complete_record(self):
        """enforcement_decision event payload must contain complete decision record."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_enforcement_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            gate = EnforcementGate()

            condition = UnblockingCondition(
                condition_id="cond-block-001",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "sys-xyz"},
                description="Attestation required",
            )

            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-complete-001",
                turn_number=10,
                sequence=3,
            )

            decision = gate.evaluate(
                violation_id="viol-complete-001",
                control_id="UCL-015",
                resolution_type=ResolutionType.VALIDITY,
                unblocking_conditions=[condition],
                active_exception=False,
                condition_context=ctx,
                event_log=event_log,
            )

            # Get only enforcement_decision events (there will also be a condition_evaluation)
            events = event_log.get_events(trace_id="trace-complete-001")
            enforce_evts = [e for e in events if e.event_type == "enforcement_decision"]
            assert len(enforce_evts) == 1
            evt = enforce_evts[0]

            # Verify complete record in payload
            payload = evt.payload
            assert "decision_id" in payload
            assert "enforcement_state" in payload
            assert "violation_id" in payload
            assert "control_id" in payload
            assert "tier" in payload
            assert "resolution_type" in payload
            assert "unblocking_conditions" in payload
            assert "exception_eligible" in payload
            assert "authority_required" in payload
            assert "temporal_context" in payload

            # Verify unblocking conditions detail
            uc = payload["unblocking_conditions"][0]
            assert uc["condition_id"] == "cond-block-001"
            assert uc["condition_type"] == "attestation_exists"
            assert uc["parameters"]["control_id"] == "UCL-015"
            assert uc["parameters"]["system_id"] == "sys-xyz"

    def test_blocked_hard_not_logged(self):
        """BLOCKED_HARD decisions are not logged (no remediation path)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_enforcement_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            gate = EnforcementGate()

            # T1 control → BLOCKED_HARD (no remediation)
            decision = gate.evaluate(
                violation_id="viol-t1-001",
                control_id="UCL-001",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[],
                active_exception=False,
                event_log=event_log,
            )

            assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

            # No events should be written for BLOCKED_HARD
            events = event_log.get_events()
            assert len(events) == 0


class TestConditionEvaluationLogging:
    """Test ImmutableEventLog integration in ConditionEvaluator.evaluate_all()."""

    def test_condition_evaluation_logged_to_event_log(self):
        """Each condition evaluation must be written to ImmutableEventLog."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_condition_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            evaluator = ConditionEvaluator()

            conditions = [
                UnblockingCondition(
                    condition_id="eval-cond-001",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={"control_id": "UCL-015", "system_id": "test-sys"},
                    description="Attestation must exist",
                ),
            ]

            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-condition-001",
                turn_number=3,
                sequence=10,
            )

            results = evaluator.evaluate_all(tuple(conditions), ctx)

            assert len(results) == 1
            assert results[0].condition_id == "eval-cond-001"

            # Verify condition_evaluation event was written
            events = event_log.get_events(trace_id="trace-condition-001")
            assert len(events) == 1
            evt = events[0]
            assert evt.event_type == "condition_evaluation"
            assert evt.payload["condition_id"] == "eval-cond-001"
            assert evt.payload["condition_type"] == "attestation_exists"
            assert "parameters" in evt.payload
            assert "satisfied" in evt.payload
            assert "reason" in evt.payload
            assert "evaluated_at" in evt.payload
            assert "temporal_context" in evt.payload

    def test_multiple_conditions_logged_with_sequential_sequences(self):
        """Multiple condition evaluations must be logged with distinct sequence numbers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_multi_condition_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            evaluator = ConditionEvaluator()

            conditions = [
                UnblockingCondition(
                    condition_id="multi-cond-001",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={"control_id": "UCL-015", "system_id": "sys-a"},
                    description="Attestation 1",
                ),
                UnblockingCondition(
                    condition_id="multi-cond-002",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={"control_id": "UCL-015", "system_id": "sys-b"},
                    description="Attestation 2",
                ),
            ]

            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-multi-001",
                turn_number=4,
                sequence=20,
            )

            results = evaluator.evaluate_all(tuple(conditions), ctx)

            assert len(results) == 2

            events = event_log.get_events(trace_id="trace-multi-001")
            assert len(events) == 2

            # Events should have different sequences (base seq 20 + index)
            sequences = {e.sequence for e in events}
            assert sequences == {20, 21}

            # Verify each event maps to correct condition
            cond_ids = {e.payload["condition_id"] for e in events}
            assert cond_ids == {"multi-cond-001", "multi-cond-002"}

    def test_condition_evaluation_logging_failure_is_non_blocking(self):
        """Condition evaluation log failure must not prevent result from being returned."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_condition_fail_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            evaluator = ConditionEvaluator()

            conditions = [
                UnblockingCondition(
                    condition_id="fail-cond-001",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={"control_id": "UCL-015", "system_id": "test"},
                    description="Attestation must exist",
                ),
            ]

            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-fail-001",
                turn_number=6,
                sequence=1,
            )

            # Corrupt the log to cause write failure
            with patch.object(event_log, "_write_line", side_effect=OSError("disk full")):
                # Must not raise — logging failure is non-blocking
                results = evaluator.evaluate_all(tuple(conditions), ctx)
                assert len(results) == 1
                assert results[0].condition_id == "fail-cond-001"
                assert results[0].satisfied is False  # Still evaluates correctly

    def test_no_event_log_no_log_entries(self):
        """Without event_log, no log entries are created."""
        evaluator = ConditionEvaluator()

        conditions = [
            UnblockingCondition(
                condition_id="nolog-cond-001",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "test"},
                description="Attestation required",
            ),
        ]

        # No event_log in context
        ctx = _make_condition_context(event_log=None)

        results = evaluator.evaluate_all(tuple(conditions), ctx)

        assert len(results) == 1
        assert results[0].satisfied is False  # attestation not found

    def test_condition_evaluation_full_input_to_outcome_trace(self):
        """condition_evaluation event must contain full input-to-outcome trace."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "test_full_trace_log.jsonl")
            event_log = ImmutableEventLog(log_path)

            evaluator = ConditionEvaluator()

            condition = UnblockingCondition(
                condition_id="full-trace-cond",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "full-sys"},
                description="Full trace condition",
            )

            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-full-001",
                turn_number=7,
                sequence=100,
            )

            results = evaluator.evaluate_all(tuple([condition]), ctx)

            assert len(results) == 1
            result = results[0]

            events = event_log.get_events(trace_id="trace-full-001")
            assert len(events) == 1
            evt = events[0]

            # Verify full input->outcome trace
            payload = evt.payload
            assert payload["condition_id"] == result.condition_id
            assert payload["condition_type"] == result.condition_type.value
            assert payload["parameters"] == condition.parameters
            assert payload["satisfied"] == result.satisfied
            assert payload["reason"] == result.reason
            assert payload["evaluated_at"] == result.evaluated_at
            assert payload["temporal_context"] == result.temporal_context
            assert payload["condition_description"] == condition.description


class TestEventTypeRegistry:
    """Test that enforcement_decision and condition_evaluation are registered."""

    def test_enforcement_decision_event_type_exists(self):
        """EventType.enforcement_decision must exist and equal 'enforcement_decision'."""
        assert hasattr(EventType, "enforcement_decision")
        assert EventType.enforcement_decision.value == "enforcement_decision"

    def test_condition_evaluation_event_type_exists(self):
        """EventType.condition_evaluation must exist and equal 'condition_evaluation'."""
        assert hasattr(EventType, "condition_evaluation")
        assert EventType.condition_evaluation.value == "condition_evaluation"

    def test_enforcement_decision_category_is_decision(self):
        """enforcement_decision category must be 'decision'."""
        assert EventType.category("enforcement_decision") == "decision"

    def test_condition_evaluation_category_is_check(self):
        """condition_evaluation category must be 'check'."""
        assert EventType.category("condition_evaluation") == "check"


class TestWQUNI247RegionJurisdictionMigration:
    """WQ-UNI-247 — enforcement_gate + condition_evaluator append_event call
    sites must pass region and jurisdiction sourced from ConditionContext per
    WQ-UNI-204's fail-closed data-residency boundary.
    """

    def test_condition_context_carries_region_jurisdiction_binding(self):
        """ConditionContext must expose region and jurisdiction fields."""
        ctx = ConditionContext(region="EU-IE", jurisdiction="EU-IE",
topology_resolved=True)
        assert ctx.region == "EU-IE"
        assert ctx.jurisdiction == "EU-IE"

    def test_enforcement_decision_event_written_with_region_jurisdiction(self):
        """enforcement_decision events must carry region/jurisdiction from the
        ConditionContext (WQ-UNI-204 fail-closed accepts the write,
topology_resolved=True)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "wq247_enforcement.jsonl")
            event_log = ImmutableEventLog(log_path)

            gate = EnforcementGate()
            condition = UnblockingCondition(
                condition_id="cond-247",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "sys-247"},
                description="WQ-UNI-247 region/jurisdiction migration",
            )
            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-247-enf",
                region="EU-IE",
                jurisdiction="EU-IE",
            )

            decision = gate.evaluate(
                violation_id="viol-247",
                control_id="UCL-015",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[condition],
                active_exception=False,
                condition_context=ctx,
                event_log=event_log,
            )

            assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH

            events = event_log.get_events(trace_id="trace-247-enf")
            # At minimum both condition_evaluation + enforcement_decision land
            assert len(events) >= 2
            types = {e.event_type for e in events}
            assert "enforcement_decision" in types
            assert "condition_evaluation" in types
            # WQ-UNI-204 binding is present on each record
            for evt in events:
                assert evt.region == "EU-IE"
                assert evt.jurisdiction == "EU-IE"

    def test_condition_evaluation_event_written_with_region_jurisdiction(self):
        """condition_evaluator append_event call site must forward region
        and jurisdiction from the ConditionContext."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "wq247_cond.jsonl")
            event_log = ImmutableEventLog(log_path)

            evaluator = ConditionEvaluator()
            condition = UnblockingCondition(
                condition_id="cond-247-eval",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "sys-247"},
                description="WQ-UNI-247 evaluator binding",
            )
            ctx = _make_condition_context(
                event_log=event_log,
                trace_id="trace-247-cond",
                region="UK",
                jurisdiction="UK",
            )

            evaluator.evaluate_all(tuple([condition]), ctx)

            events = event_log.get_events(trace_id="trace-247-cond")
            assert len(events) == 1
            assert events[0].event_type == "condition_evaluation"
            assert events[0].region == "UK"
            assert events[0].jurisdiction == "UK"