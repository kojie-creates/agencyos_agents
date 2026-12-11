"""
WQ-UNI-064 — Autonomy Ladder Enforcement: Test Suite

Tests for autonomy_ladder_schema.py, autonomy_ladder_store.py, and autonomy_ladder_engine.py.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import Mock

from src.protocols.runtime.autonomy.autonomy_ladder_schema import (
    AutonomyLevel,
    TransitionType,
    LadderState,
    TransitionRecord,
    LadderTransitionReport,
    TransitionRejection,
    AUTONOMY_LEVELS,
    TRANSITION_TYPES,
    LEVEL_ORDER,
)
from src.protocols.runtime.autonomy.autonomy_ladder_store import (
    AutonomyLadderStore,
    get_autonomy_ladder_store,
    reset_store,
)
from src.protocols.runtime.autonomy.autonomy_ladder_engine import (
    AutonomyLadderEngine,
    AutonomyEnforcementError,
    create_autonomy_ladder_engine,
)


# ---------------------------------------------------------------------------
# AutonomyLevel tests
# ---------------------------------------------------------------------------

class TestAutonomyLevel:
    def test_levels_exist(self):
        assert AutonomyLevel.MANUAL == "level_0_manual"
        assert AutonomyLevel.ASSISTED == "level_1_assisted"
        assert AutonomyLevel.PARTIAL == "level_2_partial"
        assert AutonomyLevel.CONDITIONAL == "level_3_conditional"
        assert AutonomyLevel.HIGH == "level_4_high"
        assert AutonomyLevel.FULL == "level_5_full"

    def test_all_levels_in_frozenset(self):
        assert AutonomyLevel.MANUAL in AUTONOMY_LEVELS
        assert AutonomyLevel.FULL in AUTONOMY_LEVELS

    def test_level_ordering(self):
        assert LEVEL_ORDER[AutonomyLevel.MANUAL] == 0
        assert LEVEL_ORDER[AutonomyLevel.ASSISTED] == 1
        assert LEVEL_ORDER[AutonomyLevel.PARTIAL] == 2
        assert LEVEL_ORDER[AutonomyLevel.CONDITIONAL] == 3
        assert LEVEL_ORDER[AutonomyLevel.HIGH] == 4
        assert LEVEL_ORDER[AutonomyLevel.FULL] == 5


# ---------------------------------------------------------------------------
# TransitionType tests
# ---------------------------------------------------------------------------

class TestTransitionType:
    def test_types_exist(self):
        assert TransitionType.PROGRESSION == "progression"
        assert TransitionType.REGRESSION == "regression"
        assert TransitionType.EMERGENCY_REGRESSION == "emergency_regression"
        assert TransitionType.MAINTAINED == "maintained"

    def test_all_types_in_frozenset(self):
        assert TransitionType.PROGRESSION in TRANSITION_TYPES
        assert TransitionType.EMERGENCY_REGRESSION in TRANSITION_TYPES


# ---------------------------------------------------------------------------
# LadderState tests
# ---------------------------------------------------------------------------

class TestLadderState:
    def test_state_creation(self):
        state = LadderState(
            state_id="state_001",
            system_id="test_system",
            current_level=AutonomyLevel.PARTIAL,
            achieved_at="2026-04-14T00:00:00Z",
            achieved_by="test_user",
            evidence_summary="Test evidence",
            performance_metrics={"accuracy": 0.95},
            safety_incidents=0,
        )
        assert state.state_id == "state_001"
        assert state.current_level == AutonomyLevel.PARTIAL
        assert state.safety_incidents == 0

    def test_to_dict(self):
        state = LadderState(
            state_id="state_002",
            system_id="test",
            current_level=AutonomyLevel.ASSISTED,
            achieved_at="2026-04-14T00:00:00Z",
            achieved_by="tester",
            evidence_summary="evidence",
            performance_metrics={},
            safety_incidents=0,
            authorized_by="approver",
        )
        d = state.to_dict()
        assert d["state_id"] == "state_002"
        assert d["current_level"] == "level_1_assisted"
        assert d["authorized_by"] == "approver"

    def test_from_dict(self):
        d = {
            "state_id": "state_003",
            "system_id": "test",
            "current_level": "level_2_partial",
            "achieved_at": "2026-04-14T00:00:00Z",
            "achieved_by": "tester",
            "evidence_summary": "evidence",
            "performance_metrics": {"accuracy": 0.9},
            "safety_incidents": 1,
        }
        state = LadderState.from_dict(d)
        assert state.state_id == "state_003"
        assert state.current_level == AutonomyLevel.PARTIAL
        assert state.safety_incidents == 1


# ---------------------------------------------------------------------------
# TransitionRecord tests
# ---------------------------------------------------------------------------

class TestTransitionRecord:
    def test_progression_record(self):
        record = TransitionRecord(
            transition_id="trans_001",
            system_id="test_system",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="Improved performance metrics",
            evidence_provided=["test_results", "safety_audit"],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="system",
            authorized_by="human_approver",
        )
        assert record.transition_type == TransitionType.PROGRESSION
        assert record.authorized_by == "human_approver"

    def test_regression_record(self):
        record = TransitionRecord(
            transition_id="trans_002",
            system_id="test_system",
            from_level=AutonomyLevel.PARTIAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.REGRESSION,
            transition_reason="Safety concerns detected",
            evidence_provided=["incident_report"],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="system",
        )
        assert record.transition_type == TransitionType.REGRESSION
        assert record.authorized_by is None

    def test_rejected_record(self):
        record = TransitionRecord(
            transition_id="trans_003",
            system_id="test_system",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.PARTIAL,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="Skip level request",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="system",
            rejection_reason="Cannot skip levels",
        )
        assert record.rejection_reason is not None

    def test_to_dict(self):
        record = TransitionRecord(
            transition_id="trans_004",
            system_id="test",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="reason",
            evidence_provided=["evidence"],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="user",
        )
        d = record.to_dict()
        assert d["transition_type"] == "progression"
        assert len(d["evidence_provided"]) == 1


# ---------------------------------------------------------------------------
# LadderTransitionReport tests
# ---------------------------------------------------------------------------

class TestLadderTransitionReport:
    def test_report_creation(self):
        report = LadderTransitionReport(
            report_id="report_001",
            generated_at="2026-04-14T00:00:00Z",
            system_id="test_system",
            current_level=AutonomyLevel.PARTIAL,
            total_transitions=5,
            progressions=3,
            regressions=2,
            emergency_regressions=0,
            rejected_transitions=1,
            transition_history=[],
            average_time_at_level={"level_0_manual": 10.5},
        )
        assert report.total_transitions == 5
        assert report.progressions == 3


# ---------------------------------------------------------------------------
# TransitionRejection tests
# ---------------------------------------------------------------------------

class TestTransitionRejection:
    def test_rejection_creation(self):
        rejection = TransitionRejection(
            rejection_id="reject_001",
            system_id="test_system",
            requested_from_level=AutonomyLevel.MANUAL,
            requested_to_level=AutonomyLevel.PARTIAL,
            rejection_reason="Cannot skip levels",
            rejected_at="2026-04-14T00:00:00Z",
            rejected_by="autonomy_engine",
            missing_requirements=["intermediate level validation"],
        )
        assert rejection.rejection_reason == "Cannot skip levels"
        assert len(rejection.missing_requirements) == 1


# ---------------------------------------------------------------------------
# AutonomyLadderStore tests
# ---------------------------------------------------------------------------

class TestAutonomyLadderStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_autonomy.jsonl"
        store = AutonomyLadderStore(storage_path=store_path)
        return store, store_path

    def test_record_transition(self, temp_store):
        store, store_path = temp_store
        transition = TransitionRecord(
            transition_id="trans_100",
            system_id="test_system",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        )
        store.record_transition(transition)

        # Verify in-memory
        all_transitions = store.get_all_transitions()
        assert len(all_transitions) == 1
        assert all_transitions[0].transition_id == "trans_100"

        # Verify current state updated
        state = store.get_current_state("test_system")
        assert state is not None
        assert state.current_level == AutonomyLevel.ASSISTED

    def test_record_none_transition_raises(self, temp_store):
        store, _ = temp_store
        with pytest.raises(ValueError, match="Transition cannot be None"):
            store.record_transition(None)

    def test_record_rejection(self, temp_store):
        store, _ = temp_store
        rejection = TransitionRejection(
            rejection_id="reject_100",
            system_id="test_system",
            requested_from_level=AutonomyLevel.MANUAL,
            requested_to_level=AutonomyLevel.PARTIAL,
            rejection_reason="test",
            rejected_at="2026-04-14T00:00:00Z",
            rejected_by="engine",
            missing_requirements=[],
        )
        store.record_rejection(rejection)

        rejections = store.get_all_rejections()
        assert len(rejections) == 1
        assert rejections[0].rejection_id == "reject_100"

    def test_get_transitions_for_system(self, temp_store):
        store, _ = temp_store

        for i in range(3):
            store.record_transition(TransitionRecord(
                transition_id=f"trans_{i}",
                system_id="system_a",
                from_level=AutonomyLevel.MANUAL,
                to_level=AutonomyLevel.ASSISTED,
                transition_type=TransitionType.PROGRESSION,
                transition_reason="test",
                evidence_provided=[],
                transitioned_at=f"2026-04-14T0{i}:00:00Z",
                transitioned_by="tester",
            ))

        store.record_transition(TransitionRecord(
            transition_id="trans_b",
            system_id="system_b",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        ))

        system_a_transitions = store.get_transitions_for_system("system_a")
        assert len(system_a_transitions) == 3

    def test_get_transitions_by_type(self, temp_store):
        store, _ = temp_store

        store.record_transition(TransitionRecord(
            transition_id="trans_prog",
            system_id="test",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        ))

        store.record_transition(TransitionRecord(
            transition_id="trans_reg",
            system_id="test",
            from_level=AutonomyLevel.PARTIAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.REGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        ))

        progressions = store.get_transitions_by_type(TransitionType.PROGRESSION)
        assert len(progressions) == 1
        assert progressions[0].transition_id == "trans_prog"

    def test_generate_report(self, temp_store):
        store, _ = temp_store

        # Create initial state via transition
        store.record_transition(TransitionRecord(
            transition_id="trans_1",
            system_id="report_test",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        ))

        report = store.generate_report("report_test")
        assert report is not None
        assert report.current_level == AutonomyLevel.ASSISTED
        assert report.total_transitions == 1

    def test_query_with_filters(self, temp_store):
        store, _ = temp_store

        store.record_transition(TransitionRecord(
            transition_id="trans_1",
            system_id="system_a",
            from_level=AutonomyLevel.MANUAL,
            to_level=AutonomyLevel.ASSISTED,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        ))

        store.record_transition(TransitionRecord(
            transition_id="trans_2",
            system_id="system_b",
            from_level=AutonomyLevel.ASSISTED,
            to_level=AutonomyLevel.PARTIAL,
            transition_type=TransitionType.PROGRESSION,
            transition_reason="test",
            evidence_provided=[],
            transitioned_at="2026-04-14T00:00:00Z",
            transitioned_by="tester",
        ))

        # Filter by system
        system_a = store.query(system_id="system_a")
        assert len(system_a) == 1

        # Filter by from_level
        from_manual = store.query(from_level=AutonomyLevel.MANUAL)
        assert len(from_manual) == 1


# ---------------------------------------------------------------------------
# AutonomyLadderEngine tests
# ---------------------------------------------------------------------------

class TestAutonomyLadderEngine:
    @pytest.fixture
    def engine(self, tmp_path):
        """Create an engine with a temporary store."""
        store_path = tmp_path / "test_engine.jsonl"
        store = AutonomyLadderStore(storage_path=store_path)
        return create_autonomy_ladder_engine(store=store)

    def test_initial_transition_to_assisted(self, engine):
        # First transition from implicit MANUAL to ASSISTED
        transition = engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="Initial activation",
            evidence_provided=["safety_check"],
            transitioned_by="system",
            authorized_by="human_operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
        )
        assert transition.to_level == AutonomyLevel.ASSISTED
        assert transition.transition_type == TransitionType.PROGRESSION

    def test_progression_requires_authorization(self, engine):
        # First establish at MANUAL (implicit)
        with pytest.raises(AutonomyEnforcementError) as exc_info:
            engine.request_transition(
                system_id="test_system",
                target_level=AutonomyLevel.ASSISTED,
                transition_reason="test",
                evidence_provided=[],
                transitioned_by="system",
                authorized_by=None,  # Missing authorization
                safety_gate_passed=True,
                performance_threshold_met=True,
            )
        assert "authorization" in str(exc_info.value).lower()

    def test_progression_requires_safety_gate(self, engine):
        with pytest.raises(AutonomyEnforcementError) as exc_info:
            engine.request_transition(
                system_id="test_system",
                target_level=AutonomyLevel.ASSISTED,
                transition_reason="test",
                evidence_provided=[],
                transitioned_by="system",
                authorized_by="operator",
                safety_gate_passed=False,  # Safety gate failed
                performance_threshold_met=True,
            )
        assert "safety" in str(exc_info.value).lower()

    def test_level_skip_blocked(self, engine):
        with pytest.raises(AutonomyEnforcementError) as exc_info:
            engine.request_transition(
                system_id="test_system",
                target_level=AutonomyLevel.PARTIAL,  # Skip from MANUAL to PARTIAL
                transition_reason="test",
                evidence_provided=[],
                transitioned_by="system",
                authorized_by="operator",
                safety_gate_passed=True,
                performance_threshold_met=True,
                allow_level_skip=False,
            )
        assert "skip" in str(exc_info.value).lower()

    def test_level_skip_allowed_with_flag(self, engine):
        transition = engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.PARTIAL,
            transition_reason="Justified skip",
            evidence_provided=["special_approval"],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
            allow_level_skip=True,
        )
        assert transition.to_level == AutonomyLevel.PARTIAL

    def test_regression_always_allowed(self, engine):
        # First progress to PARTIAL
        engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.PARTIAL,
            transition_reason="Initial",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
            allow_level_skip=True,
        )

        # Regression should work without authorization
        transition = engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="Safety concerns",
            evidence_provided=["incident"],
            transitioned_by="system",
            authorized_by=None,  # No authorization needed for regression
            safety_gate_passed=True,
            performance_threshold_met=True,
        )
        assert transition.transition_type == TransitionType.REGRESSION

    def test_emergency_regress(self, engine):
        # First progress to PARTIAL
        engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.PARTIAL,
            transition_reason="Initial",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
            allow_level_skip=True,
        )

        # Emergency regression
        transition = engine.emergency_regress(
            system_id="test_system",
            target_level=AutonomyLevel.MANUAL,
            emergency_reason="Critical failure detected",
            transitioned_by="safety_system",
        )
        assert transition.transition_type == TransitionType.EMERGENCY_REGRESSION
        assert transition.authorized_by is None

    def test_emergency_regress_must_be_lower_level(self, engine):
        with pytest.raises(AutonomyEnforcementError) as exc_info:
            engine.emergency_regress(
                system_id="test_system",
                target_level=AutonomyLevel.PARTIAL,  # Higher than implicit MANUAL
                emergency_reason="test",
                transitioned_by="system",
            )
        assert "lower" in str(exc_info.value).lower()

    def test_get_current_level(self, engine):
        # Initially no state
        assert engine.get_current_level("new_system") is None

        # After transition
        engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="test",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
        )
        assert engine.get_current_level("test_system") == AutonomyLevel.ASSISTED

    def test_validate_current_level(self, engine):
        # Establish state
        engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="test",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
        )

        # Validate
        state = engine.validate_current_level(
            system_id="test_system",
            performance_metrics={"accuracy": 0.95},
            safety_incidents=0,
        )
        assert state.current_level == AutonomyLevel.ASSISTED

    def test_generate_report(self, engine):
        # Create some transitions
        engine.request_transition(
            system_id="test_system",
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="Initial",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
        )

        report = engine.generate_report("test_system")
        assert report is not None
        assert report.total_transitions >= 1

    def test_engine_with_trace_emitter(self):
        mock_trace = Mock()
        store = AutonomyLadderStore()
        engine = create_autonomy_ladder_engine(trace_emitter=mock_trace, store=store)

        engine.request_transition(
            system_id="test_trace",
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="test",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
        )

        assert mock_trace.emit.called


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_ladder_progression(self, tmp_path):
        """Test complete progression from MANUAL to FULL autonomy."""
        store_path = tmp_path / "integration.jsonl"
        store = AutonomyLadderStore(storage_path=store_path)
        engine = create_autonomy_ladder_engine(store=store)

        system_id = "progression_test"
        levels = [
            AutonomyLevel.ASSISTED,
            AutonomyLevel.PARTIAL,
            AutonomyLevel.CONDITIONAL,
            AutonomyLevel.HIGH,
            AutonomyLevel.FULL,
        ]

        for level in levels:
            transition = engine.request_transition(
                system_id=system_id,
                target_level=level,
                transition_reason=f"Progression to {level.value}",
                evidence_provided=["performance_metrics", "safety_audit"],
                transitioned_by="system",
                authorized_by="human_operator",
                safety_gate_passed=True,
                performance_threshold_met=True,
            )
            assert transition.to_level == level

        # Verify final state
        final_level = engine.get_current_level(system_id)
        assert final_level == AutonomyLevel.FULL

        # Verify report
        report = engine.generate_report(system_id)
        assert report is not None
        assert report.progressions == 5

    def test_progression_and_regression_cycle(self, tmp_path):
        """Test progression followed by regression."""
        store_path = tmp_path / "cycle.jsonl"
        store = AutonomyLadderStore(storage_path=store_path)
        engine = create_autonomy_ladder_engine(store=store)

        system_id = "cycle_test"

        # Progress to PARTIAL
        engine.request_transition(
            system_id=system_id,
            target_level=AutonomyLevel.PARTIAL,
            transition_reason="Initial progression",
            evidence_provided=[],
            transitioned_by="system",
            authorized_by="operator",
            safety_gate_passed=True,
            performance_threshold_met=True,
            allow_level_skip=True,
        )

        # Regress to ASSISTED
        engine.request_transition(
            system_id=system_id,
            target_level=AutonomyLevel.ASSISTED,
            transition_reason="Safety concerns",
            evidence_provided=["incident_report"],
            transitioned_by="system",
        )

        # Verify final state
        final_level = engine.get_current_level(system_id)
        assert final_level == AutonomyLevel.ASSISTED

        # Verify report shows both progression and regression
        report = engine.generate_report(system_id)
        assert report.progressions == 1
        assert report.regressions == 1
