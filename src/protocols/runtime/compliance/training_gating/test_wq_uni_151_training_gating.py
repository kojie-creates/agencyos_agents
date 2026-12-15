# WQ-UNI-151
"""
WQ-UNI-151 — Training Completion Gating Engine Tests.

Covers:
  - TrainingGatingEngine.check_training_completion():
      happy path (all requirements satisfied)
      missing training
      expired training (strict and allow_expired=True)
      mixed missing+expired
      allow_expired=True with missing record
      personnel with no records at all
  - ConditionEvaluator wiring: TRAINING_COMPLETED condition evaluates correctly
  - EnforcementGate gate 6: ALLOWED when training condition satisfied
  - ConditionContext.training_engine injection
"""

from __future__ import annotations

import json
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.security_training import (
    CompletionStatus,
    PersonnelCategory,
    SecurityTrainingEngine,
)
from src.protocols.runtime.compliance.security_training.schema import TrainingRecord
from src.protocols.runtime.compliance.training_gating import (
    TrainingCompletionResult,
    TrainingGatingEngine,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionEvaluator,
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _future(days: int = 365) -> str:
    """Return an ISO date string that is `days` in the future from now."""
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


def _past(days: int = 10) -> str:
    """Return an ISO date string that is `days` in the past from now."""
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")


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


@pytest.fixture
def gating_engine() -> TrainingGatingEngine:
    return TrainingGatingEngine()


# ---------------------------------------------------------------------------
# TrainingGatingEngine tests
# ---------------------------------------------------------------------------

class TestTrainingGatingEngineHappyPath:
    def test_all_requirements_satisfied(self, gating_engine):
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
                "expiry_date": _future(365),
                "score": 95.0,
            },
            {
                "record_id": "TR-alice-DATA-PROT-001-def",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "DATA-PROT-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2025-01-01",
                "due_date": "2025-02-01",
                "completed_date": "2025-01-20",
                "expiry_date": _future(365),
                "score": 88.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001", "DATA-PROT-001"],
            training_engine=engine,
        )
        assert result.satisfied is True
        assert len(result.completed_records) == 2
        assert len(result.missing_records) == 0
        assert len(result.expired_records) == 0

    def test_missing_training(self, gating_engine):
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
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001", "DATA-PROT-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert len(result.completed_records) == 1
        assert "DATA-PROT-001" in result.missing_records
        assert len(result.expired_records) == 0

    def test_expired_training_strict(self, gating_engine):
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2024-01-01",
                "due_date": "2024-02-01",
                "completed_date": "2024-01-15",
                "expiry_date": _past(10),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.expired_records

    def test_expired_training_allow_expired_true(self, gating_engine):
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2024-01-01",
                "due_date": "2024-02-01",
                "completed_date": "2024-01-15",
                "expiry_date": _past(10),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
            allow_expired=True,
        )
        assert result.satisfied is True
        assert len(result.expired_records) == 1

    def test_allow_expired_true_with_missing_still_unsatisfied(self, gating_engine):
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
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001", "DATA-PROT-001"],
            training_engine=engine,
            allow_expired=True,
        )
        assert result.satisfied is False
        assert "DATA-PROT-001" in result.missing_records

    def test_personnel_not_in_engine(self, gating_engine):
        engine = _make_training_engine_with_records([])
        result = gating_engine.check_training_completion(
            personnel_id="bob",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.missing_records

    def test_in_progress_training_not_satisfied(self, gating_engine):
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.in_progress,
                "assigned_date": "2025-01-01",
                "due_date": "2025-02-01",
                "completed_date": None,
                "expiry_date": None,
                "score": None,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.missing_records

    def test_overdue_training_not_satisfied(self, gating_engine):
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.overdue,
                "assigned_date": "2024-01-01",
                "due_date": "2024-02-01",
                "completed_date": None,
                "expiry_date": None,
                "score": None,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.missing_records

    def test_record_not_matching_personnel_id_skipped(self, gating_engine):
        """Line 107: record not matching personnel_id is skipped (continue)."""
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-bob-AI-SYS-001-abc",
                "personnel_id": "bob",  # different personnel
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2025-01-01",
                "due_date": "2025-02-01",
                "completed_date": "2025-01-15",
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.missing_records

    def test_record_not_in_requirement_ids_skipped(self, gating_engine):
        """Line 108: record with requirement_id not in requirement_ids is skipped."""
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-OTHER-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "OTHER-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2025-01-01",
                "due_date": "2025-02-01",
                "completed_date": "2025-01-15",
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.missing_records

    def test_expired_record_with_expiry_date_set(self, gating_engine):
        """Line 112: completed record with expiry_date in past → expired."""
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2024-01-01",
                "due_date": "2024-02-01",
                "completed_date": "2024-01-15",
                "expiry_date": _past(10),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.expired_records
        assert len(result.completed_records) == 0

    def test_completed_record_without_expiry_date(self, gating_engine):
        """Line 113: completed record with no expiry_date → goes straight to completed."""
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
                "expiry_date": None,
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.satisfied is True
        assert len(result.completed_records) == 1
        assert "TR-alice-AI-SYS-001-abc" in result.completed_records

    def test_missing_and_expired_together(self, gating_engine):
        """Line 148: missing > 0 and expired > 0 → mixed reason."""
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2024-01-01",
                "due_date": "2024-02-01",
                "completed_date": "2024-01-15",
                "expiry_date": _past(10),
                "score": 95.0,
            },
            {
                "record_id": "TR-alice-DATA-PROT-001-def",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "DATA-PROT-001",
                "status": CompletionStatus.in_progress,
                "assigned_date": "2025-01-01",
                "due_date": "2025-02-01",
                "completed_date": None,
                "expiry_date": None,
                "score": None,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001", "DATA-PROT-001"],
            training_engine=engine,
        )
        assert result.satisfied is False
        assert "AI-SYS-001" in result.expired_records
        assert "DATA-PROT-001" in result.missing_records
        assert "missing" in result.reason and "expired" in result.reason

    def test_indeterminate_field_defaults_to_false(self, gating_engine):
        """indeterminate field defaults to False on TrainingCompletionResult."""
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
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])
        result = gating_engine.check_training_completion(
            personnel_id="alice",
            requirement_ids=["AI-SYS-001"],
            training_engine=engine,
        )
        assert result.indeterminate is False


# ---------------------------------------------------------------------------
# ConditionEvaluator wiring tests
# ---------------------------------------------------------------------------

class TestConditionEvaluatorTrainingCompleted:
    def _make_context(self, training_engine: SecurityTrainingEngine) -> ConditionContext:
        return ConditionContext(training_engine=training_engine)

    def test_training_condition_satisfied(self):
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
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])
        condition = UnblockingCondition(
            condition_id="train-001",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": json.dumps(["AI-SYS-001"]),
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        evaluator = ConditionEvaluator()
        result = evaluator.evaluate(condition, self._make_context(engine))
        assert result.satisfied is True

    def test_training_condition_not_configured(self):
        condition = UnblockingCondition(
            condition_id="train-002",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": json.dumps(["AI-SYS-001"]),
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        evaluator = ConditionEvaluator()
        result = evaluator.evaluate(condition, ConditionContext(training_engine=None))
        assert result.satisfied is False
        assert "not configured" in result.reason

    def test_training_condition_missing_requirement(self):
        engine = _make_training_engine_with_records([])
        condition = UnblockingCondition(
            condition_id="train-003",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "bob",
                "requirement_ids": json.dumps(["AI-SYS-001"]),
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:bob:['AI-SYS-001']",
        )
        evaluator = ConditionEvaluator()
        result = evaluator.evaluate(condition, self._make_context(engine))
        assert result.satisfied is False
        assert "missing" in result.reason

    def test_training_condition_invalid_requirement_ids(self):
        engine = _make_training_engine_with_records([])
        condition = UnblockingCondition(
            condition_id="train-004",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": "not-a-json-list",
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:not-a-json-list",
        )
        evaluator = ConditionEvaluator()
        result = evaluator.evaluate(condition, self._make_context(engine))
        assert result.satisfied is False
        assert "invalid requirement_ids" in result.reason

    def test_training_condition_allow_expired_parameter(self):
        engine = _make_training_engine_with_records([
            {
                "record_id": "TR-alice-AI-SYS-001-abc",
                "personnel_id": "alice",
                "personnel_category": PersonnelCategory.EMPLOYEE,
                "requirement_id": "AI-SYS-001",
                "status": CompletionStatus.completed,
                "assigned_date": "2024-01-01",
                "due_date": "2024-02-01",
                "completed_date": "2024-01-15",
                "expiry_date": _past(10),
                "score": 95.0,
            },
        ])
        condition = UnblockingCondition(
            condition_id="train-005",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": json.dumps(["AI-SYS-001"]),
                "allow_expired": "true",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        evaluator = ConditionEvaluator()
        result = evaluator.evaluate(condition, self._make_context(engine))
        assert result.satisfied is True


# ---------------------------------------------------------------------------
# EnforcementGate gate 6 wiring tests
# ---------------------------------------------------------------------------

class TestEnforcementGateTrainingIntegration:
    """Verify that when TRAINING_COMPLETED conditions are satisfied, gate 6 returns ALLOWED."""

    def test_gate6_all_conditions_satisfied_includes_training(self):
        """Training condition satisfied → ALLOWED (uses UCL-015 which is T2)."""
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
                "expiry_date": _future(365),
                "score": 95.0,
            },
        ])

        gate = EnforcementGate()
        training_condition = UnblockingCondition(
            condition_id="train-gate6-001",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": json.dumps(["AI-SYS-001"]),
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        context = ConditionContext(training_engine=engine, topology_resolved=True)
        # UCL-032 is a T2 control (PQC Deadline Compliance)
        decision = gate.evaluate(
            violation_id="v001",
            control_id="UCL-015",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[training_condition],
            condition_context=context,
        )
        # T2 + EXISTENCE + satisfied training condition → ALLOWED
        assert decision.enforcement_state == EnforcementState.ALLOWED

    def test_gate6_training_condition_unsatisfied_blocked_with_path(self):
        """Training condition NOT satisfied → BLOCKED_WITH_PATH."""
        engine = _make_training_engine_with_records([])  # No records

        gate = EnforcementGate()
        training_condition = UnblockingCondition(
            condition_id="train-gate6-002",
            condition_type=ConditionType.TRAINING_COMPLETED,
            parameters={
                "personnel_id": "alice",
                "requirement_ids": json.dumps(["AI-SYS-001"]),
                "allow_expired": "false",
                "system_id": "test-system",
            },
            description="training_completed:alice:['AI-SYS-001']",
        )
        context = ConditionContext(training_engine=engine, topology_resolved=True)
        decision = gate.evaluate(
            violation_id="v002",
            control_id="UCL-032",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[training_condition],
            condition_context=context,
        )
        # T2 + EXISTENCE + unsatisfied training condition → BLOCKED_WITH_PATH
        assert decision.enforcement_state == EnforcementState.BLOCKED_WITH_PATH
        assert decision.exception_eligible is True
