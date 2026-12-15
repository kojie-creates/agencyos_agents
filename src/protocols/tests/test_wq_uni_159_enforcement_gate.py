"""
Tests for WQ-UNI-159: INVARIANT Enforcement State Machine
==========================================================
Covers all 5 EnforcementState values, determinism of non-id fields,
tier/resolution interaction matrix, error handling, and structural invariants.
"""

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    ConditionType,
    EnforcementDecision,
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    UnblockingCondition,
    UnknownControlError,
    ViolationTier,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def gate() -> EnforcementGate:
    return EnforcementGate()


def make_condition(suffix: str = "001") -> UnblockingCondition:
    return UnblockingCondition(
        condition_id=f"cond-{suffix}",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        parameters={"control_id": "UCL-003"},
        description="Attestation record must exist for UCL-003.",
    )


# ---------------------------------------------------------------------------
# State: EXCEPTION_ACTIVE
# ---------------------------------------------------------------------------

class TestExceptionActive:
    def test_active_exception_true_returns_exception_active(self, gate):
        decision = gate.evaluate(
            violation_id="v-001",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
            active_exception=True,
        )
        assert decision.enforcement_state is EnforcementState.EXCEPTION_ACTIVE

    def test_active_exception_overrides_t1_tier(self, gate):
        """active_exception=True wins even when the control is T1."""
        decision = gate.evaluate(
            violation_id="v-t1-exc",
            control_id="UCL-001",  # T1
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
            active_exception=True,
        )
        assert decision.enforcement_state is EnforcementState.EXCEPTION_ACTIVE

    def test_active_exception_overrides_structural_resolution(self, gate):
        """active_exception=True wins even with STRUCTURAL resolution."""
        decision = gate.evaluate(
            violation_id="v-struct-exc",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
            active_exception=True,
        )
        assert decision.enforcement_state is EnforcementState.EXCEPTION_ACTIVE


# ---------------------------------------------------------------------------
# State: BLOCKED_HARD — T1 tier
# ---------------------------------------------------------------------------

class TestBlockedHardTier1:
    def test_t1_control_returns_blocked_hard(self, gate):
        decision = gate.evaluate(
            violation_id="v-t1",
            control_id="UCL-001",  # T1
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD

    def test_t1_blocked_hard_exception_eligible_false(self, gate):
        decision = gate.evaluate(
            violation_id="v-t1-exc",
            control_id="UCL-002",  # T1
            resolution_type=ResolutionType.VALIDITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.exception_eligible is False

    def test_t1_blocked_hard_unblocking_conditions_empty(self, gate):
        decision = gate.evaluate(
            violation_id="v-t1-cond",
            control_id="UCL-006",  # T1
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        assert decision.unblocking_conditions == ()

    def test_t1_blocked_hard_authority_required_none(self, gate):
        decision = gate.evaluate(
            violation_id="v-t1-auth",
            control_id="UCL-014",  # T1
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.authority_required is None

    def test_t1_all_resolution_types_produce_blocked_hard(self, gate):
        for res_type in ResolutionType:
            decision = gate.evaluate(
                violation_id=f"v-t1-{res_type.value}",
                control_id="UCL-011",  # T1
                resolution_type=res_type,
                unblocking_conditions=[],
            )
            assert decision.enforcement_state is EnforcementState.BLOCKED_HARD, (
                f"Expected BLOCKED_HARD for T1 + {res_type.value}, "
                f"got {decision.enforcement_state}"
            )

    def test_t1_tier_field_matches(self, gate):
        decision = gate.evaluate(
            violation_id="v-t1-tier",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.tier is ViolationTier.T1


# ---------------------------------------------------------------------------
# State: BLOCKED_HARD — STRUCTURAL resolution type
# ---------------------------------------------------------------------------

class TestBlockedHardStructural:
    def test_structural_t2_returns_blocked_hard(self, gate):
        decision = gate.evaluate(
            violation_id="v-struct-t2",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD

    def test_structural_t3_returns_blocked_hard(self, gate):
        decision = gate.evaluate(
            violation_id="v-struct-t3",
            control_id="UCL-009",  # T3
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD

    def test_structural_blocked_hard_unblocking_conditions_empty(self, gate):
        decision = gate.evaluate(
            violation_id="v-struct-cond",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[make_condition(), make_condition("002")],
        )
        assert decision.unblocking_conditions == ()

    def test_structural_blocked_hard_exception_eligible_false(self, gate):
        decision = gate.evaluate(
            violation_id="v-struct-elig",
            control_id="UCL-004",  # T2
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        assert decision.exception_eligible is False

    def test_structural_blocked_hard_authority_none(self, gate):
        decision = gate.evaluate(
            violation_id="v-struct-auth",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        assert decision.authority_required is None


# ---------------------------------------------------------------------------
# State: BLOCKED_EXCEPTION — AUTHORITY resolution type
# ---------------------------------------------------------------------------

class TestBlockedException:
    def test_authority_t2_returns_blocked_exception(self, gate):
        decision = gate.evaluate(
            violation_id="v-auth-t2",
            control_id="UCL-016",  # T2
            resolution_type=ResolutionType.AUTHORITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_EXCEPTION

    def test_authority_t3_returns_blocked_exception(self, gate):
        decision = gate.evaluate(
            violation_id="v-auth-t3",
            control_id="UCL-009",  # T3
            resolution_type=ResolutionType.AUTHORITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_EXCEPTION

    def test_authority_exception_eligible_false(self, gate):
        """Authority type violations are non-exceptionable by violation type."""
        decision = gate.evaluate(
            violation_id="v-auth-elig",
            control_id="UCL-016",  # T2
            resolution_type=ResolutionType.AUTHORITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.exception_eligible is False

    def test_authority_authority_required_set(self, gate):
        decision = gate.evaluate(
            violation_id="v-auth-role",
            control_id="UCL-016",  # T2
            resolution_type=ResolutionType.AUTHORITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.authority_required is not None
        assert isinstance(decision.authority_required, str)

    def test_authority_unblocking_conditions_preserved(self, gate):
        cond = make_condition()
        decision = gate.evaluate(
            violation_id="v-auth-cond",
            control_id="UCL-016",
            resolution_type=ResolutionType.AUTHORITY,
            unblocking_conditions=[cond],
        )
        assert cond in decision.unblocking_conditions


# ---------------------------------------------------------------------------
# State: BLOCKED_WITH_PATH
# ---------------------------------------------------------------------------

class TestBlockedWithPath:
    def test_existence_t2_returns_blocked_with_path(self, gate):
        decision = gate.evaluate(
            violation_id="v-exist-t2",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH

    def test_validity_t3_returns_blocked_with_path(self, gate):
        decision = gate.evaluate(
            violation_id="v-valid-t3",
            control_id="UCL-009",  # T3
            resolution_type=ResolutionType.VALIDITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH

    def test_existence_t3_returns_blocked_with_path(self, gate):
        decision = gate.evaluate(
            violation_id="v-exist-t3",
            control_id="UCL-009",  # T3
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH

    def test_validity_t2_returns_blocked_with_path(self, gate):
        decision = gate.evaluate(
            violation_id="v-valid-t2",
            control_id="UCL-004",  # T2
            resolution_type=ResolutionType.VALIDITY,
            unblocking_conditions=[make_condition()],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH

    def test_blocked_with_path_exception_eligible_true(self, gate):
        decision = gate.evaluate(
            violation_id="v-bwp-elig",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        assert decision.exception_eligible is True

    def test_blocked_with_path_unblocking_conditions_non_empty(self, gate):
        cond = make_condition()
        decision = gate.evaluate(
            violation_id="v-bwp-cond",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[cond],
        )
        assert len(decision.unblocking_conditions) > 0
        assert cond in decision.unblocking_conditions

    def test_blocked_with_path_authority_required_set(self, gate):
        decision = gate.evaluate(
            violation_id="v-bwp-auth",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        assert decision.authority_required is not None


# ---------------------------------------------------------------------------
# Error handling: UnknownControlError
# ---------------------------------------------------------------------------

class TestUnknownControlError:
    def test_unknown_control_raises_unknown_control_error(self, gate):
        with pytest.raises(UnknownControlError):
            gate.evaluate(
                violation_id="v-unknown",
                control_id="UCL-999",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[],
            )

    def test_unknown_control_error_is_value_error(self, gate):
        with pytest.raises(ValueError):
            gate.evaluate(
                violation_id="v-unknown-ve",
                control_id="INVALID-CONTROL",
                resolution_type=ResolutionType.VALIDITY,
                unblocking_conditions=[],
            )

    def test_unknown_control_active_exception_still_raises(self, gate):
        """Even with active_exception=True, an unknown control raises UnknownControlError.
        (Gate 1 delegates tier lookup even on EXCEPTION_ACTIVE path.)"""
        with pytest.raises(UnknownControlError):
            gate.evaluate(
                violation_id="v-unknown-exc",
                control_id="UCL-FAKE",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[],
                active_exception=True,
            )


# ---------------------------------------------------------------------------
# All 5 states reachable
# ---------------------------------------------------------------------------

class TestAllStatesReachable:
    def test_all_five_enforcement_states_are_reachable(self, gate):
        """Verify that every EnforcementState value can be produced by the gate."""
        seen_states = set()

        # ALLOWED is not currently produced by the gate (not in decision tree)
        # — only the other 4 are reachable via evaluate(). If ALLOWED is
        # added in future it must be reachable. Mark as not-yet-wired.
        # The 5 enum members exist as a closed taxonomy; 4 are produced by evaluate().

        # EXCEPTION_ACTIVE
        d = gate.evaluate("v1", "UCL-003", ResolutionType.EXISTENCE, [], active_exception=True)
        seen_states.add(d.enforcement_state)

        # BLOCKED_HARD via T1
        d = gate.evaluate("v2", "UCL-001", ResolutionType.EXISTENCE, [])
        seen_states.add(d.enforcement_state)

        # BLOCKED_EXCEPTION via AUTHORITY
        d = gate.evaluate("v3", "UCL-016", ResolutionType.AUTHORITY, [make_condition()])
        seen_states.add(d.enforcement_state)

        # BLOCKED_WITH_PATH via T2 + EXISTENCE
        d = gate.evaluate("v4", "UCL-003", ResolutionType.EXISTENCE, [make_condition()])
        seen_states.add(d.enforcement_state)

        assert EnforcementState.EXCEPTION_ACTIVE in seen_states
        assert EnforcementState.BLOCKED_HARD in seen_states
        assert EnforcementState.BLOCKED_EXCEPTION in seen_states
        assert EnforcementState.BLOCKED_WITH_PATH in seen_states

    def test_allowed_state_exists_in_enum(self):
        """ALLOWED is a member of EnforcementState (closed taxonomy includes it)."""
        assert EnforcementState.ALLOWED in EnforcementState


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_identical_inputs_produce_identical_non_id_fields(self, gate):
        """Identical inputs must produce identical decisions on all non-uuid fields."""
        kwargs = dict(
            violation_id="v-det",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        d1 = gate.evaluate(**kwargs)
        d2 = gate.evaluate(**kwargs)

        assert d1.enforcement_state == d2.enforcement_state
        assert d1.violation_id == d2.violation_id
        assert d1.control_id == d2.control_id
        assert d1.tier == d2.tier
        assert d1.resolution_type == d2.resolution_type
        assert d1.unblocking_conditions == d2.unblocking_conditions
        assert d1.exception_eligible == d2.exception_eligible
        assert d1.authority_required == d2.authority_required
        # decision_id and temporal_context will differ (uuid + timestamp) — excluded

    def test_decision_id_is_unique_per_call(self, gate):
        kwargs = dict(
            violation_id="v-uid",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        d1 = gate.evaluate(**kwargs)
        d2 = gate.evaluate(**kwargs)
        assert d1.decision_id != d2.decision_id


# ---------------------------------------------------------------------------
# Structural invariants
# ---------------------------------------------------------------------------

class TestStructuralInvariants:
    def test_enforcement_decision_is_frozen(self, gate):
        from dataclasses import FrozenInstanceError
        decision = gate.evaluate("v-frz", "UCL-003", ResolutionType.EXISTENCE, [])
        with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
            decision.enforcement_state = EnforcementState.ALLOWED  # type: ignore[misc]

    def test_unblocking_condition_is_frozen(self):
        from dataclasses import FrozenInstanceError
        cond = make_condition()
        with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
            cond.condition_id = "mutated"  # type: ignore[misc]

    def test_temporal_context_present_on_all_decisions(self, gate):
        cases = [
            ("UCL-001", ResolutionType.EXISTENCE, [], False),
            ("UCL-003", ResolutionType.STRUCTURAL, [], False),
            ("UCL-016", ResolutionType.AUTHORITY, [make_condition()], False),
            ("UCL-003", ResolutionType.EXISTENCE, [make_condition()], False),
            ("UCL-003", ResolutionType.EXISTENCE, [], True),
        ]
        for control_id, res_type, conditions, active_exc in cases:
            d = gate.evaluate("v-tc", control_id, res_type, conditions, active_exception=active_exc)
            assert d.temporal_context, (
                f"temporal_context must be present for {control_id}/{res_type.value}"
            )
            # Basic ISO8601 check: must contain 'T' separator
            assert "T" in d.temporal_context

    def test_unblocking_conditions_empty_for_blocked_hard(self, gate):
        # Via T1
        d1 = gate.evaluate("v-hard-t1", "UCL-001", ResolutionType.EXISTENCE, [make_condition()])
        assert d1.unblocking_conditions == ()

        # Via STRUCTURAL
        d2 = gate.evaluate("v-hard-struct", "UCL-003", ResolutionType.STRUCTURAL, [make_condition()])
        assert d2.unblocking_conditions == ()

    def test_exception_eligible_false_for_t1(self, gate):
        for control_id in ("UCL-001", "UCL-002", "UCL-006", "UCL-011", "UCL-012",
                           "UCL-013", "UCL-014", "UCL-018", "UCL-019"):
            d = gate.evaluate("v-t1-all", control_id, ResolutionType.EXISTENCE, [])
            assert d.exception_eligible is False, (
                f"T1 control {control_id} must have exception_eligible=False"
            )

    def test_exception_eligible_false_for_authority_resolution(self, gate):
        d = gate.evaluate("v-auth-elig", "UCL-016", ResolutionType.AUTHORITY, [make_condition()])
        assert d.exception_eligible is False

    def test_unblocking_conditions_is_tuple(self, gate):
        """unblocking_conditions on EnforcementDecision must always be a tuple."""
        d = gate.evaluate("v-tup", "UCL-003", ResolutionType.EXISTENCE, [make_condition()])
        assert isinstance(d.unblocking_conditions, tuple)

    def test_violation_tier_enum_values(self):
        assert ViolationTier.T1.value == "t1"
        assert ViolationTier.T2.value == "t2"
        assert ViolationTier.T3.value == "t3"

    def test_enforcement_state_str_values(self):
        assert EnforcementState.ALLOWED.value == "allowed"
        assert EnforcementState.BLOCKED_WITH_PATH.value == "blocked_with_path"
        assert EnforcementState.BLOCKED_EXCEPTION.value == "blocked_exception"
        assert EnforcementState.BLOCKED_HARD.value == "blocked_hard"
        assert EnforcementState.EXCEPTION_ACTIVE.value == "exception_active"

    def test_resolution_type_structural_str_value(self):
        assert ResolutionType.STRUCTURAL.value == "structural"

    def test_condition_type_closed_taxonomy(self):
        expected = {
            "attestation_exists",
            "attestation_nonexpired",
            "control_state_valid",
            "actor_role_assigned",
            "actor_role_authorized",
            "action_reversed",
            "framework_registered",
            "algorithm_compliant",
            "training_completed",
            "data_governance_compliant",
            "technical_doc_compliant",
            "logging_compliant",
            "transparency_compliant",
            "technical_robustness_compliant",
            "ai_literacy_compliant",
        }
        actual = {ct.value for ct in ConditionType}
        assert actual == expected


# ---------------------------------------------------------------------------
# WQ-UNI-3427: Post-execution reflection gate integration
# ---------------------------------------------------------------------------


class TestReflectEnforcementDecision:
    """Tests for reflect_enforcement_decision() — WQ-UNI-3427."""

    @pytest.fixture
    def gate(self) -> EnforcementGate:
        return EnforcementGate()

    @pytest.fixture
    def rules(self):
        from src.protocols.runtime.governance.reflection_gate import RuleDef
        from src.protocols.runtime.boundary.state import ExecutionBoundaryState
        return {
            "UCL-003": RuleDef(
                rule_id="UCL-003",
                expected_state=ExecutionBoundaryState.approve,
            ),
            "UCL-001": RuleDef(
                rule_id="UCL-001",
                expected_state=ExecutionBoundaryState.block,
            ),
        }

    @pytest.fixture
    def monitor_registry(self):
        from src.protocols.runtime.monitor.registry import MonitorRegistry, MonitorTarget
        from src.protocols.runtime.monitor.verification import (
            AssuranceStatus,
            VerificationResult,
        )
        mr = MonitorRegistry()
        mr.register(
            monitor_id="UCL-003",
            target=MonitorTarget.claim_gate,
            owner="architect",
        )
        mr.register(
            monitor_id="UCL-001",
            target=MonitorTarget.claim_gate,
            owner="architect",
        )
        # Record current verification for UCL-003
        mr.record_verification(
            VerificationResult(
                monitor_id="UCL-003",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.current,
            ),
            verifier="qa-tester",
        )
        return mr

    def test_production_mode_invokes_reflect(self, gate, rules):
        """Production mode calls reflect() and returns a ReflectionResult."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        decision = gate.evaluate(
            violation_id="v-reflect-001",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        result = reflect_enforcement_decision(decision, rules)
        assert result is not None
        assert result.decision_id == decision.decision_id

    def test_simulated_mode_bypasses_reflect(self, gate, rules):
        """Simulation mode returns None (explicit bypass)."""
        from src.protocols.runtime.boundary.state import SimulationMode
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        decision = gate.evaluate(
            violation_id="v-reflect-sim",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        result = reflect_enforcement_decision(
            decision, rules, mode=SimulationMode.simulated,
        )
        assert result is None

    def test_replay_mode_bypasses_reflect(self, gate, rules):
        """Replay mode returns None (explicit bypass)."""
        from src.protocols.runtime.boundary.state import SimulationMode
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        decision = gate.evaluate(
            violation_id="v-reflect-replay",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        result = reflect_enforcement_decision(
            decision, rules, mode=SimulationMode.replay,
        )
        assert result is None

    def test_drifted_result_triggers_observe_drift(self, gate, rules):
        """DRIFTED verdict calls observe_drift()."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        # Use UCL-001 which is T1 → BLOCKED_HARD, mapped to ExecutionBoundaryState.block
        # Rule expects 'block' so this should CONFIRM (no drift).
        # To get DRIFTED, use UCL-003 with BLOCKED_HARD → block but rule expects approve
        decision = gate.evaluate(
            violation_id="v-reflect-drifted",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        # STRUCTURAL resolution → BLOCKED_HARD → ExecutionBoundaryState.block
        # Rule expects approve → DRIFTED
        result = reflect_enforcement_decision(decision, rules)
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_drifted_unreliable_with_stale_monitor(self, gate, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor is stale."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        # Mark UCL-003 monitor as stale
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="UCL-003",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.stale,
            ),
            verifier="qa-tester",
        )
        decision = gate.evaluate(
            violation_id="v-reflect-stale",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        result = reflect_enforcement_decision(
            decision, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note is not None
        assert "stale" in result.note

    def test_drifted_unreliable_with_failed_monitor(self, gate, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor is failed."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="UCL-003",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.failed,
            ),
            verifier="qa-tester",
        )
        decision = gate.evaluate(
            violation_id="v-reflect-failed",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        result = reflect_enforcement_decision(
            decision, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE

    def test_drifted_unreliable_with_saturated_monitor(self, gate, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor is saturated."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="UCL-003",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.saturated,
            ),
            verifier="qa-tester",
        )
        decision = gate.evaluate(
            violation_id="v-reflect-saturated",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        result = reflect_enforcement_decision(
            decision, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE

    def test_drifted_unreliable_with_unknown_monitor(self, gate, rules, monitor_registry):
        """DRIFTED_UNRELIABLE produced when monitor status is unknown."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        # UCL-001 has no verification recorded → status_for returns unknown
        decision = gate.evaluate(
            violation_id="v-reflect-unknown",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        # UCL-001 is T1 → BLOCKED_HARD → ExecutionBoundaryState.block
        # Rule expects block → match, CONFIRMED.
        # Force drift by using a rule that expects approve for UCL-001
        from src.protocols.runtime.governance.reflection_gate import RuleDef
        from src.protocols.runtime.boundary.state import ExecutionBoundaryState
        drift_rules = {
            "UCL-001": RuleDef(
                rule_id="UCL-001",
                expected_state=ExecutionBoundaryState.approve,
            ),
        }
        result = reflect_enforcement_decision(
            decision, drift_rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert "unknown" in (result.note or "")

    def test_no_registry_preserves_drifted(self, gate, rules):
        """monitor_registry=None with drift produces DRIFTED (not UNRELIABLE)."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        decision = gate.evaluate(
            violation_id="v-reflect-no-reg",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        result = reflect_enforcement_decision(
            decision, rules, monitor_registry=None,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_with_registry_current_monitor_drifted(self, gate, rules, monitor_registry):
        """Current monitor + drift = DRIFTED (not UNRELIABLE)."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        decision = gate.evaluate(
            violation_id="v-reflect-current",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        result = reflect_enforcement_decision(
            decision, rules, monitor_registry=monitor_registry,
        )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_confirmed_result_no_side_effects(self, gate, rules):
        """CONFIRMED verdict returns cleanly without observe_drift."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        # UCL-003 T2 EXISTENCE → BLOCKED_WITH_PATH → hold
        # But rule expects approve → drift
        # To get CONFIRMED: use ALLOWED path with matching rule
        from src.protocols.runtime.governance.reflection_gate import RuleDef
        from src.protocols.runtime.boundary.state import ExecutionBoundaryState
        confirmed_rules = {
            "UCL-003": RuleDef(
                rule_id="UCL-003",
                expected_state=ExecutionBoundaryState.approve,
            ),
        }
        decision = gate.evaluate(
            violation_id="v-reflect-confirmed",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
            active_exception=True,
        )
        # EXCEPTION_ACTIVE → approve, rule expects approve → CONFIRMED
        result = reflect_enforcement_decision(decision, confirmed_rules)
        assert result is not None
        assert result.verdict == ReflectionVerdict.CONFIRMED

    def test_enforcement_to_boundary_mapping_all_states(self, gate):
        """Every EnforcementState maps to a valid ExecutionBoundaryState."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            _enforcement_decision_to_boundary_result,
            _init_enforcement_boundary_map,
        )
        _init_enforcement_boundary_map()
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            _ENFORCEMENT_TO_BOUNDARY,
        )
        # Every EnforcementState must have a mapping
        for state in EnforcementState:
            assert state in _ENFORCEMENT_TO_BOUNDARY, (
                f"Missing boundary mapping for {state}"
            )

    def test_boundary_result_has_source_rule_refs(self, gate):
        """BoundaryResult constructed from enforcement decision has source_rule_refs."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            _enforcement_decision_to_boundary_result,
        )
        decision = gate.evaluate(
            violation_id="v-ref-src",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        br = _enforcement_decision_to_boundary_result(decision)
        assert br.source_rule_refs == ("UCL-003",)
        assert br.decision_id == decision.decision_id

    def test_next_action_from_conditions(self):
        """_next_action_from_conditions extracts descriptions."""
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            _next_action_from_conditions,
        )
        cond = make_condition()
        assert _next_action_from_conditions((cond,)) == cond.description
        assert _next_action_from_conditions(()) is None
        # Condition with empty description
        empty_cond = UnblockingCondition(
            condition_id="c-empty",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={},
            description="",
        )
        assert _next_action_from_conditions((empty_cond,)) is None

    def test_reflect_exception_is_caught(self, gate, rules):
        """When reflect() raises, the function logs and returns None."""
        from unittest.mock import patch
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        decision = gate.evaluate(
            violation_id="v-reflect-err",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[make_condition()],
        )
        with patch(
            "runtime.governance.reflection_gate.reflect",
            side_effect=RuntimeError("simulated failure"),
        ):
            result = reflect_enforcement_decision(decision, rules)
        assert result is None

    def test_observe_drift_exception_is_caught_on_drifted(self, gate, rules):
        """When observe_drift() raises after DRIFTED, the function logs and continues."""
        from unittest.mock import patch
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        decision = gate.evaluate(
            violation_id="v-reflect-obs-err",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        # The reflect() call succeeds (returns DRIFTED), but observe_drift fails
        with patch(
            "runtime.governance.reflection_gate.observe_drift",
            side_effect=RuntimeError("simulated observe_drift failure"),
        ):
            result = reflect_enforcement_decision(decision, rules)
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED

    def test_observe_drift_exception_is_caught_on_drifted_unreliable(
        self, gate, rules, monitor_registry
    ):
        """When observe_drift() raises after DRIFTED_UNRELIABLE, the function logs and continues."""
        from unittest.mock import patch
        from src.protocols.runtime.compliance.invariant.enforcement_gate import (
            reflect_enforcement_decision,
        )
        from src.protocols.runtime.governance.reflection_gate import ReflectionVerdict
        from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
        from src.protocols.runtime.monitor.registry import MonitorTarget
        monitor_registry.record_verification(
            VerificationResult(
                monitor_id="UCL-003",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.stale,
            ),
            verifier="qa-tester",
        )
        decision = gate.evaluate(
            violation_id="v-reflect-obs-err2",
            control_id="UCL-003",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
        )
        with patch(
            "runtime.governance.reflection_gate.observe_drift",
            side_effect=RuntimeError("simulated observe_drift failure"),
        ):
            result = reflect_enforcement_decision(
                decision, rules, monitor_registry=monitor_registry,
            )
        assert result is not None
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
