"""
WQ-UNI-181 — Wire remediation evaluators into enforcement_gate (BLOCKED_WITH_PATH resolver)

Tests verify:
1. BLOCKED_WITH_PATH is reachable for Tier-2 control with resolution path
2. When conditions are satisfied, BLOCKED_WITH_PATH → ALLOWED
3. When conditions are unsatisfied, stays BLOCKED_WITH_PATH
4. BLOCKED_HARD has no resolution path (T1 controls)
5. ConditionEvaluator.evaluate_all() returns results for all conditions
"""

import os
import pytest
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    UnblockingCondition,
    ConditionType,
    UnknownControlError,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionEvaluator,
    ConditionContext,
    ConditionEvaluationResult,
)
from src.protocols.runtime.compliance.security_training import (
    CompletionStatus,
    PersonnelCategory,
    SecurityTrainingEngine,
)
from src.protocols.runtime.compliance.security_training.schema import TrainingRecord
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


class _MockControlViolationWriter:
    """Captures records written via write()."""

    def __init__(self):
        self.records = []

    def write(self, violation, trace_id=None, turn_number=None, sequence=None):
        self.records.append(violation)
        return f"evt-{uuid.uuid4().hex[:8]}"


class TestEnforcementGateWiring:
    """Test condition evaluator wiring in EnforcementGate."""

    def test_blocked_with_path_reachable_for_tier2(self):
        """Tier-2 control with EXISTENCE resolution returns BLOCKED_WITH_PATH."""
        gate = EnforcementGate()

        condition = UnblockingCondition(
            condition_id="test-cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "test-system"},
            description="Attestation must exist for UCL-015",
        )

        decision = gate.evaluate(
            violation_id="viol-001",
            control_id="UCL-015",  # T2 control
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            active_exception=False,
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH
        assert len(decision.unblocking_conditions) == 1
        assert decision.exception_eligible is True

    def test_blocked_with_path_to_allowed_when_satisfied(self):
        """When all conditions are satisfied, BLOCKED_WITH_PATH → ALLOWED."""
        gate = EnforcementGate()

        condition = UnblockingCondition(
            condition_id="test-cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "test-system"},
            description="Attestation must exist for UCL-015",
        )

        # Mock context where condition is satisfied
        mock_context = MagicMock(spec=ConditionContext)
        mock_context.attestation_store_path = "/tmp/test"
        mock_context.current_time = "2026-04-15T00:00:00Z"

        # Create a fake attestation file
        import os
        import json
        os.makedirs("/tmp/test", exist_ok=True)
        attestation_path = os.path.join("/tmp/test", "attestation_UCL-015_test-system.json")
        with open(attestation_path, "w") as f:
            json.dump({
                "control_id": "UCL-015",
                "system_id": "test-system",
                "window_end": "2026-12-31T23:59:59Z"
            }, f)

        try:
            decision = gate.evaluate(
                violation_id="viol-001",
                control_id="UCL-015",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[condition],
                active_exception=False,
                condition_context=mock_context,
            )

            # Condition is satisfied → ALLOWED
            assert decision.enforcement_state == EnforcementState.ALLOWED
        finally:
            # Cleanup
            if os.path.exists(attestation_path):
                os.remove(attestation_path)
            if os.path.exists("/tmp/test"):
                os.rmdir("/tmp/test")

    def test_blocked_with_path_unsatisfied_conditions(self):
        """When conditions are unsatisfied, stays BLOCKED_WITH_PATH."""
        gate = EnforcementGate()

        condition = UnblockingCondition(
            condition_id="test-cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "nonexistent-system"},
            description="Attestation must exist for UCL-015",
        )

        # Use a temp directory that definitely doesn't exist and won't be created
        import tempfile
        non_existent_path = os.path.join(tempfile.gettempdir(), "test_nonexistent_" + "a1b2c3d4e5f6")
        # Make absolutely sure it doesn't exist
        if os.path.exists(non_existent_path):
            os.rmdir(non_existent_path)

        # Mock context where condition is NOT satisfied (no attestation store)
        mock_context = MagicMock(spec=ConditionContext)
        mock_context.attestation_store_path = non_existent_path
        mock_context.current_time = "2026-04-15T00:00:00Z"

        decision = gate.evaluate(
            violation_id="viol-001",
            control_id="UCL-015",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            active_exception=False,
            condition_context=mock_context,
        )

        # Condition not satisfied → stays BLOCKED_WITH_PATH
        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH

    def test_blocked_hard_no_path_for_tier1(self):
        """Tier-1 control returns BLOCKED_HARD with no resolution path."""
        gate = EnforcementGate()

        condition = UnblockingCondition(
            condition_id="test-cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-001", "system_id": "test-system"},
            description="Attestation must exist",
        )

        decision = gate.evaluate(
            violation_id="viol-001",
            control_id="UCL-001",  # T1 control
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            active_exception=False,
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
        assert len(decision.unblocking_conditions) == 0
        assert decision.exception_eligible is False

    def test_no_condition_context_returns_blocked_with_path(self):
        """Without condition_context, T2/T3 returns BLOCKED_WITH_PATH (not evaluated)."""
        gate = EnforcementGate()

        condition = UnblockingCondition(
            condition_id="test-cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "test-system"},
            description="Attestation must exist",
        )

        # No condition_context provided
        decision = gate.evaluate(
            violation_id="viol-001",
            control_id="UCL-015",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            active_exception=False,
            # condition_context=None (default)
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH


class TestConditionEvaluatorEvaluateAll:
    """Test ConditionEvaluator.evaluate_all() method."""

    def test_evaluate_all_returns_all_results(self):
        """evaluate_all returns results for all conditions in order."""
        evaluator = ConditionEvaluator()

        conditions = [
            UnblockingCondition(
                condition_id="cond-001",
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameters={"control_id": "UCL-015", "system_id": "test"},
                description="Test condition 1",
            ),
            UnblockingCondition(
                condition_id="cond-002",
                condition_type=ConditionType.ACTOR_ROLE_ASSIGNED,
                parameters={"actor_id": "user-001", "required_role": "Engineering"},
                description="Test condition 2",
            ),
        ]

        # Use a non-existent path so attestation lookup fails gracefully
        non_existent_path = os.path.join(os.path.dirname(__file__), "nonexistent_test_path")

        # Mock context with all required attributes
        mock_context = MagicMock(spec=ConditionContext)
        mock_context.current_time = "2026-04-15T00:00:00Z"
        mock_context.attestation_store_path = non_existent_path  # Will fail - no attestation found
        mock_context.actor_store = None  # Will fail - actor store not configured

        results = evaluator.evaluate_all(tuple(conditions), mock_context)

        assert len(results) == 2
        assert all(isinstance(r, ConditionEvaluationResult) for r in results)
        assert results[0].condition_id == "cond-001"
        assert results[1].condition_id == "cond-002"
        # Both should be unsatisfied
        assert all(r.satisfied is False for r in results)

    def test_evaluate_all_handles_errors_gracefully(self):
        """evaluate_all returns unsatisfied for failed evaluations, doesn't raise."""
        evaluator = ConditionEvaluator()

        # Invalid condition type - should not raise, should return unsatisfied
        condition = UnblockingCondition(
            condition_id="invalid-cond",
            condition_type="INVALID_TYPE",  # type: ignore
            parameters={},
            description="Invalid condition",
        )

        mock_context = MagicMock(spec=ConditionContext)
        mock_context.current_time = "2026-04-15T00:00:00Z"

        results = evaluator.evaluate_all([condition], mock_context)

        assert len(results) == 1
        assert results[0].satisfied is False
        assert "error" in results[0].reason.lower()


# ---------------------------------------------------------------------------
# Helpers for WQ-UNI-151 tests
# ---------------------------------------------------------------------------

def _make_training_engine_with_records(records: list[dict]) -> SecurityTrainingEngine:
    """Create a SecurityTrainingEngine pre-populated with given record dicts."""
    engine = SecurityTrainingEngine()
    for r in records:
        record = TrainingRecord(
            record_id=r["record_id"],
            personnel_id=r["personnel_id"],
            personnel_category=r["personnel_category"],
            requirement_id=r["requirement_id"],
            status=r["status"],
            assigned_date=r["assigned_date"],
            due_date=r["due_date"],
            completed_date=r.get("completed_date"),
            expiry_date=r.get("expiry_date"),
            score=r.get("score"),
            attempts=r.get("attempts", 1),
        )
        engine._records[record.record_id] = record
    return engine


# ---------------------------------------------------------------------------
# WQ-UNI-151: Training fail-closed pre-gate tests
# ---------------------------------------------------------------------------

class TestEnforcementGateTrainingPreGate:
    """WQ-UNI-151: Training fail-closed pre-gate — training_engine unavailable."""

    def test_training_engine_none_with_training_condition_returns_blocked_hard(self):
        """training_engine is None + TRAINING_COMPLETED condition → BLOCKED_HARD."""
        gate = EnforcementGate()
        condition = UnblockingCondition(
            condition_id="train-pregate-001",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": '["AI-SYS-001"]',
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        context = ConditionContext(training_engine=None, topology_resolved=True)
        decision = gate.evaluate(
            violation_id="v001",
            control_id="UCL-017",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            condition_context=context,
        )
        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
        assert decision.tier == ViolationTier.T1
        assert decision.violation_id == "TRAINING_STATUS_UNDETERMINED"
        assert decision.control_id == "UCL-017"
        assert decision.exception_eligible is False

    def test_training_engine_configured_does_not_trigger_pregate(self):
        """training_engine is set → pre-gate skipped, normal gate evaluation runs."""
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2025-01-01",
                "due_date": "2025-02-01",
                "completed_date": "2025-01-15",
                "expiry_date": (datetime.now(timezone.utc) + timedelta(days=365)).strftime("%Y-%m-%d"),
                "score": 95.0,
            },
        ])
        gate = EnforcementGate()
        condition = UnblockingCondition(
            condition_id="train-pregate-002",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": '["AI-SYS-001"]',
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        context = ConditionContext(training_engine=engine, topology_resolved=True)
        decision = gate.evaluate(
            violation_id="v002",
            control_id="UCL-017",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            condition_context=context,
        )
        # Condition is satisfied → ALLOWED
        assert decision.enforcement_state == EnforcementState.ALLOWED

    def test_non_training_condition_does_not_trigger_pregate(self):
        """Non-TRAINING_COMPLETED conditions → pre-gate skipped."""
        gate = EnforcementGate()
        other_condition = UnblockingCondition(
            condition_id="attest-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "test-system"},
            description="attestation_exists:UCL-015:test-system",
        )
        context = ConditionContext(training_engine=None, topology_resolved=True)
        decision = gate.evaluate(
            violation_id="v003",
            control_id="UCL-015",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[other_condition],
            condition_context=context,
        )
        # Without attestation_store_path, returns BLOCKED_WITH_PATH (not pre-gate BLOCKED_HARD)
        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH


# ---------------------------------------------------------------------------
# WQ-UNI-2962: Gate 3 T1/BLOCKED_HARD emits ucl_control_violation
# ---------------------------------------------------------------------------

class TestEnforcementGateGate3CVR:
    """WQ-UNI-2962: Gate 3 fires for T1 control and emits ucl_control_violation event."""

    def test_gate3_emits_ucl_control_violation_event(self, tmp_path):
        """
        When Gate 3 (T1/BLOCKED_HARD) fires, the ImmutableEventLog receives
        a ucl_control_violation event with all three CVR triplet fields populated.
        """
        log_path = tmp_path / "gate3_test_event_log.jsonl"
        event_log = ImmutableEventLog(log_path=log_path)

        gate = EnforcementGate()
        context = ConditionContext(
            training_engine=None,
            topology_resolved=True,
            trace_id="trace-gate3-test",
            turn_number=7,
            sequence=3,
            region="EU",
            jurisdiction="EU",
        )

        decision = gate.evaluate(
            violation_id="viol-gate3-001",
            control_id="UCL-001",  # T1 control
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
            condition_context=context,
            event_log=event_log,
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
        assert decision.tier == ViolationTier.T1

        # Read the event log and find ucl_control_violation event
        events = list(event_log.get_events())
        cvr_events = [e for e in events if e.event_type == EventType.ucl_control_violation.value]
        assert len(cvr_events) == 1, f"Expected 1 ucl_control_violation event, got {len(cvr_events)}. Events: {[e.event_type for e in events]}"

        payload = cvr_events[0].payload
        assert payload["control_id"] == "UCL-001"
        assert payload["violation_type"] == "tier1_blocked_hard"
        assert payload["blocked"] is True
        # Verify triplet fields are populated
        assert payload.get("consequence_owner") == "Engineering"
        assert payload.get("accountable_role") == "Architect"
        assert "ucl_criticality_registry.py" in payload.get("ownership_basis", "")

    def test_gate3_cvr_triplet_fields_all_populated(self, tmp_path):
        """
        CVR for Gate 3 must have consequence_owner, accountable_role, AND
        ownership_basis — omitting any raises UNCONSTRUCTABLE_UNOWNED_VIOLATION.
        """
        log_path = tmp_path / "gate3_triplet_test.jsonl"
        event_log = ImmutableEventLog(log_path=log_path)

        gate = EnforcementGate()
        context = ConditionContext(
            training_engine=None,
            topology_resolved=True,
            trace_id="trace-triplet-test",
            turn_number=1,
            sequence=1,
            region="EU",
            jurisdiction="EU",
        )

        decision = gate.evaluate(
            violation_id="viol-triplet-001",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
            condition_context=context,
            event_log=event_log,
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

        events = list(event_log.get_events())
        cvr_event = next(e for e in events if e.event_type == EventType.ucl_control_violation.value)
        payload = cvr_event.payload

        # All three triplet fields must be present and non-empty
        assert payload.get("consequence_owner") not in (None, ""), \
            "consequence_owner must be populated"
        assert payload.get("accountable_role") not in (None, ""), \
            "accountable_role must be populated"
        assert payload.get("ownership_basis") not in (None, ""), \
            "ownership_basis must be populated"
        # ownership_basis must not contain speculative language
        speculative_terms = ["derived from", "inferred", "assumed", "likely", "presumed"]
        for term in speculative_terms:
            assert term.lower() not in payload.get("ownership_basis", "").lower(), \
                f"ownership_basis must not contain speculative term: {term}"

    def test_gate3_no_event_log_does_not_crash(self):
        """
        When event_log=None, Gate 3 still returns BLOCKED_HARD without raising.
        CVR emission failure must not break enforcement (non-blocking pattern).
        """
        gate = EnforcementGate()
        context = ConditionContext(
            training_engine=None,
            topology_resolved=True,
        )

        decision = gate.evaluate(
            violation_id="viol-no-log",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
            condition_context=context,
            event_log=None,  # explicitly None
        )

        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
        assert decision.tier == ViolationTier.T1

    def test_gate3_t1_control_not_t2(self, tmp_path):
        """
        Gate 3 only fires for T1; T2 (UCL-015) goes to Gate 6 BLOCKED_WITH_PATH.
        Ensures Gate 3 is specifically T1-tier blocking, not general blocking.
        """
        log_path = tmp_path / "gate3_not_t2_test.jsonl"
        event_log = ImmutableEventLog(log_path=log_path)

        gate = EnforcementGate()
        context = ConditionContext(
            training_engine=None,
            topology_resolved=True,
        )

        # UCL-015 is T2 — must NOT produce BLOCKED_HARD
        decision = gate.evaluate(
            violation_id="viol-t2-test",
            control_id="UCL-015",  # T2
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[
                UnblockingCondition(
                    condition_id="cond-t2-001",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={"control_id": "UCL-015", "system_id": "test-system"},
                    description="Attestation must exist",
                )
            ],
            active_exception=False,
            condition_context=context,
            event_log=event_log,
        )

        # Without condition_context.attestation_store_path, T2 returns BLOCKED_WITH_PATH
        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH
        assert decision.tier == ViolationTier.T2

        # No ucl_control_violation event should be emitted for T2
        events = list(event_log.get_events())
        cvr_events = [e for e in events if e.event_type == EventType.ucl_control_violation.value]
        assert len(cvr_events) == 0, "T2 must not emit ucl_control_violation at Gate 3"
