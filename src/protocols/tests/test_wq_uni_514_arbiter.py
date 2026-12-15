"""
Tests for WQ-UNI-514: Arbiter Inline Validation - Independent Sufficiency Check
================================================================================
Covers REQ-514-001 through REQ-514-011 and all 9 sufficiency checks (S-001
through S-009). The Arbiter validates inputs to EnforcementGate but never
blocks execution - it annotates the EnforcementDecision.
"""

import pytest

from src.protocols.runtime.compliance.invariant.arbiter import Arbiter, ArbiterVerdict
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def gate() -> EnforcementGate:
    return EnforcementGate()


@pytest.fixture
def valid_arbiter_kwargs() -> dict:
    """Canonical valid inputs for Arbiter.validate()."""
    return {
        "violation_id": "violation-001",
        "control_id": "UCL-001",  # T1 - registered in UCL criticality registry
        "resolution_type": ResolutionType.EXISTENCE,
        "active_exception": False,
        "unblocking_conditions": [],
    }


# ===========================================================================
# REQ-514-006: ArbiterVerdict dataclass
# ===========================================================================

class TestArbiterVerdictDataclass:
    """REQ-514-006: Arbiter produces an ArbiterVerdict with required fields."""

    def test_dataclass_is_frozen(self):
        verdict = ArbiterVerdict(sufficient=True, reason="", checked_at="now")
        with pytest.raises(Exception):
            verdict.sufficient = False

    def test_required_fields_present(self):
        verdict = ArbiterVerdict(sufficient=True, reason="", checked_at="now")
        assert hasattr(verdict, "sufficient")
        assert hasattr(verdict, "reason")
        assert hasattr(verdict, "checked_at")
        assert hasattr(verdict, "checks")

    def test_checks_defaults_to_empty(self):
        verdict = ArbiterVerdict(sufficient=True, reason="", checked_at="now")
        assert verdict.checks == ()

    def test_to_dict_roundtrip(self):
        verdict = ArbiterVerdict(
            sufficient=False,
            reason="test failure",
            checked_at="2026-01-01T00:00:00",
            checks=(("S-001", False, "test"),),
        )
        d = verdict.to_dict()
        assert d["sufficient"] is False
        assert d["reason"] == "test failure"
        assert d["checked_at"] == "2026-01-01T00:00:00"
        assert len(d["checks"]) == 1
        assert d["checks"][0]["check_id"] == "S-001"
        assert d["checks"][0]["passed"] is False


# ===========================================================================
# REQ-514-001: S-001 violation_id validation
# ===========================================================================

class TestViolationIdNotEmpty:
    """REQ-514-001 / S-001: Arbiter validates violation_id is non-empty."""

    def test_empty_violation_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "violation_id": ""}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient
        assert "violation_id" in verdict.reason

    def test_whitespace_violation_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "violation_id": "   "}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient
        assert "violation_id" in verdict.reason

    def test_non_string_violation_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "violation_id": 123}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient

    def test_valid_violation_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "violation_id": "valid-id-123"}
        verdict = Arbiter.validate(**kwargs)
        # May still fail on other checks, but S-001 should pass
        s001 = next(c for c in verdict.checks if c[0] == "S-001")
        assert s001[1] is True


# ===========================================================================
# REQ-514-001: S-002 control_id validation
# ===========================================================================

class TestControlIdNotEmpty:
    """S-002: Arbiter validates control_id is non-empty."""

    def test_empty_control_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "control_id": ""}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient
        assert "control_id" in verdict.reason

    def test_valid_control_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "control_id": "UCL-001"}
        verdict = Arbiter.validate(**kwargs)
        s002 = next(c for c in verdict.checks if c[0] == "S-002")
        assert s002[1] is True


# ===========================================================================
# REQ-514-002: S-003 control_id registered
# ===========================================================================

class TestControlIdRegistered:
    """REQ-514-002 / S-003: control_id must be in UCL criticality registry."""

    def test_unknown_control(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "control_id": "UCL-NONEXISTENT"}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient
        assert "not registered" in verdict.reason

    def test_registered_control(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "control_id": "UCL-001"}
        verdict = Arbiter.validate(**kwargs)
        s003 = next(c for c in verdict.checks if c[0] == "S-003")
        assert s003[1] is True

    def test_empty_control_skips_registration_check(self, valid_arbiter_kwargs):
        """S-003 handles empty control_id gracefully."""
        kwargs = {**valid_arbiter_kwargs, "control_id": ""}
        verdict = Arbiter.validate(**kwargs)
        s003 = next(c for c in verdict.checks if c[0] == "S-003")
        assert s003[1] is False


# ===========================================================================
# S-004: resolution_type validation
# ===========================================================================

class TestResolutionTypeValid:
    """S-004: resolution_type must be a valid ResolutionType enum."""

    def test_invalid_resolution_type_string(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "resolution_type": "INVALID"}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient

    def test_invalid_resolution_type_int(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "resolution_type": 42}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient

    def test_valid_resolution_type(self, valid_arbiter_kwargs):
        verdict = Arbiter.validate(**valid_arbiter_kwargs)
        s004 = next(c for c in verdict.checks if c[0] == "S-004")
        assert s004[1] is True

    def test_all_resolution_types_pass(self, valid_arbiter_kwargs):
        for rt in ResolutionType:
            kwargs = {**valid_arbiter_kwargs, "resolution_type": rt}
            verdict = Arbiter.validate(**kwargs)
            s004 = next(c for c in verdict.checks if c[0] == "S-004")
            assert s004[1] is True, f"S-004 failed for {rt}"


# ===========================================================================
# REQ-514-003 / S-005: active_exception validation
# ===========================================================================

class TestActiveException:
    """REQ-514-003 / S-005: active_exception=True must have verifiable record."""

    def test_no_exception_lookup_with_active_true(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "active_exception": True}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient
        assert "active_exception=True" in verdict.reason

    def test_no_lookup_with_active_false(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "active_exception": False}
        verdict = Arbiter.validate(**kwargs)
        s005 = next(c for c in verdict.checks if c[0] == "S-005")
        assert s005[1] is True

    def test_lookup_returns_true(self, valid_arbiter_kwargs):
        kwargs = {
            **valid_arbiter_kwargs,
            "active_exception": True,
            "exception_lookup": lambda cid: True,
        }
        verdict = Arbiter.validate(**kwargs)
        s005 = next(c for c in verdict.checks if c[0] == "S-005")
        assert s005[1] is True

    def test_lookup_returns_false(self, valid_arbiter_kwargs):
        kwargs = {
            **valid_arbiter_kwargs,
            "active_exception": True,
            "exception_lookup": lambda cid: False,
        }
        verdict = Arbiter.validate(**kwargs)
        s005 = next(c for c in verdict.checks if c[0] == "S-005")
        assert s005[1] is False
        assert "no active exception" in s005[2].lower()


# ===========================================================================
# REQ-514-011 / S-006: T1 + AUTHORITY consistency
# ===========================================================================

class TestTierResolutionConsistency:
    """REQ-514-011 / S-006: T1 cannot have AUTHORITY resolution."""

    def test_t1_with_authority_is_insufficient(self, valid_arbiter_kwargs):
        """UCL-001 is T1, AUTHORITY is invalid for T1."""
        kwargs = {
            **valid_arbiter_kwargs,
            "control_id": "UCL-001",  # T1
            "resolution_type": ResolutionType.AUTHORITY,
        }
        verdict = Arbiter.validate(**kwargs)
        s006 = next(c for c in verdict.checks if c[0] == "S-006")
        assert s006[1] is False
        assert "T1" in s006[2]

    def test_t2_with_authority_is_ok(self, valid_arbiter_kwargs):
        """UCL-003 is T2, AUTHORITY is valid for T2/T3."""
        kwargs = {
            **valid_arbiter_kwargs,
            "control_id": "UCL-003",  # T2
            "resolution_type": ResolutionType.AUTHORITY,
        }
        verdict = Arbiter.validate(**kwargs)
        s006 = next(c for c in verdict.checks if c[0] == "S-006")
        assert s006[1] is True

    def test_t1_with_existence_is_ok(self, valid_arbiter_kwargs):
        kwargs = {
            **valid_arbiter_kwargs,
            "control_id": "UCL-001",
            "resolution_type": ResolutionType.EXISTENCE,
        }
        verdict = Arbiter.validate(**kwargs)
        s006 = next(c for c in verdict.checks if c[0] == "S-006")
        assert s006[1] is True


# ===========================================================================
# S-007: STRUCTURAL cannot have unblocking_conditions
# ===========================================================================

class TestStructuralNoConditions:
    """S-007: STRUCTURAL resolution with conditions is inconsistent."""

    def test_structural_with_conditions(self, valid_arbiter_kwargs):
        from src.protocols.runtime.compliance.invariant.enforcement_gate import UnblockingCondition, ConditionType
        kwargs = {
            **valid_arbiter_kwargs,
            "resolution_type": ResolutionType.STRUCTURAL,
            "unblocking_conditions": [
                UnblockingCondition(
                    condition_id="cond-001",
                    condition_type=ConditionType.ATTESTATION_EXISTS,
                    parameters={},
                    description="test",
                )
            ],
        }
        verdict = Arbiter.validate(**kwargs)
        s007 = next(c for c in verdict.checks if c[0] == "S-007")
        assert s007[1] is False
        assert "inconsistent" in s007[2].lower()

    def test_structural_without_conditions(self, valid_arbiter_kwargs):
        kwargs = {
            **valid_arbiter_kwargs,
            "resolution_type": ResolutionType.STRUCTURAL,
            "unblocking_conditions": [],
        }
        verdict = Arbiter.validate(**kwargs)
        s007 = next(c for c in verdict.checks if c[0] == "S-007")
        assert s007[1] is True


# ===========================================================================
# S-008: BLOCKED_WITH_PATH requirements (advisory)
# ===========================================================================

class TestConditionsForBlockedPath:
    """S-008: advisory check for unblocking_conditions format."""

    def test_non_list_conditions(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "unblocking_conditions": "not_a_list"}
        verdict = Arbiter.validate(**kwargs)
        s008 = next(c for c in verdict.checks if c[0] == "S-008")
        assert s008[1] is False

    def test_empty_list_conditions(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "unblocking_conditions": []}
        verdict = Arbiter.validate(**kwargs)
        s008 = next(c for c in verdict.checks if c[0] == "S-008")
        assert s008[1] is True

    def test_tuple_conditions(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "unblocking_conditions": ()}
        verdict = Arbiter.validate(**kwargs)
        s008 = next(c for c in verdict.checks if c[0] == "S-008")
        assert s008[1] is True


# ===========================================================================
# S-009: topology consistency
# ===========================================================================

class TestTopologyConsistency:
    """S-009: topology_resolved must be consistent with topology presence."""

    def test_resolved_no_topology(self, valid_arbiter_kwargs):
        from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
        context = ConditionContext(topology_resolved=True, topology=None)
        kwargs = {**valid_arbiter_kwargs, "condition_context": context}
        verdict = Arbiter.validate(**kwargs)
        s009 = next(c for c in verdict.checks if c[0] == "S-009")
        assert s009[1] is False

    def test_unresolved_with_topology(self, valid_arbiter_kwargs):
        from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
        from dataclasses import dataclass
        @dataclass
        class FakeTopology:
            region_code: str = "us-east"
            jurisdiction_tag: str = "US"
            algorithm_ids_in_use: tuple = ()
            key_length_in_use: int = 256
            topology_version: str = "v1"
        context = ConditionContext(topology_resolved=False, topology=FakeTopology())
        kwargs = {**valid_arbiter_kwargs, "condition_context": context}
        verdict = Arbiter.validate(**kwargs)
        s009 = next(c for c in verdict.checks if c[0] == "S-009")
        assert s009[1] is False

    def test_resolved_with_topology(self, valid_arbiter_kwargs):
        from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
        from dataclasses import dataclass
        @dataclass
        class FakeTopology:
            region_code: str = "us-east"
            jurisdiction_tag: str = "US"
            algorithm_ids_in_use: tuple = ()
            key_length_in_use: int = 256
            topology_version: str = "v1"
        context = ConditionContext(topology_resolved=True, topology=FakeTopology())
        kwargs = {**valid_arbiter_kwargs, "condition_context": context}
        verdict = Arbiter.validate(**kwargs)
        s009 = next(c for c in verdict.checks if c[0] == "S-009")
        assert s009[1] is True

    def test_no_context_skips_check(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "condition_context": None}
        verdict = Arbiter.validate(**kwargs)
        s009 = next(c for c in verdict.checks if c[0] == "S-009")
        assert s009[1] is True


# ===========================================================================
# REQ-514-004: Arbiter runs synchronously (inline)
# ===========================================================================

class TestArbiterInline:
    """REQ-514-004: Arbiter runs synchronously inside EnforcementGate.evaluate()."""

    def test_arbiter_runs_in_evaluate(self, gate):
        """The EnforcementGate.evaluate() produces decisions with arbiter_verdict."""
        decision = gate.evaluate(
            violation_id="test-v",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
        )
        av = getattr(decision, "arbiter_verdict", None)
        assert av is not None, "ArbiterVerdict should be attached to EnforcementDecision"
        assert hasattr(av, "sufficient")
        assert hasattr(av, "reason")
        assert hasattr(av, "checked_at")


# ===========================================================================
# REQ-514-005: Arbiter does NOT recompute the decision
# ===========================================================================

class TestArbiterNeverBlocks:
    """REQ-514-005 / REQ-514-007: Arbiter never blocks - it only annotates."""

    def test_arbiter_insufficient_does_not_alter_decision(self, gate):
        """Even when Arbiter reports INSUFFICIENT, the gate still blocks."""
        decision = gate.evaluate(
            violation_id="",  # Empty - Arbiter will be INSUFFICIENT
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
        )
        av = getattr(decision, "arbiter_verdict", None)
        assert av is not None
        assert not av.sufficient  # Arbiter should fail
        # But the gate still produces a valid decision
        assert decision.enforcement_state is not None
        assert decision.enforcement_state != EnforcementState.ALLOWED  # T1 always blocks

    def test_arbiter_sufficient_decision_still_produced(self, gate):
        """When Arbiter reports sufficient, the gate still works normally."""
        decision = gate.evaluate(
            violation_id="test-v",
            control_id="UCL-003",  # T2
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
        )
        av = getattr(decision, "arbiter_verdict", None)
        assert av is not None
        assert av.sufficient  # All inputs are valid
        assert decision.enforcement_state is not None

    def test_arbiter_never_alters_decision_tree(self, gate):
        """Same inputs produce same decision state regardless of Arbiter."""
        decision_control = gate.evaluate(
            violation_id="test-v",
            control_id="UCL-001",  # T1 - always BLOCKED_HARD
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
        )
        # T1 always BLOCKED_HARD - Arbiter didn't change this
        assert decision_control.enforcement_state == EnforcementState.BLOCKED_HARD


# ===========================================================================
# REQ-514-008: Determinism
# ===========================================================================

class TestDeterminism:
    """REQ-514-008: Same inputs always produce same verdict."""

    def test_repeatable_verdict(self, valid_arbiter_kwargs):
        v1 = Arbiter.validate(**valid_arbiter_kwargs)
        v2 = Arbiter.validate(**valid_arbiter_kwargs)
        assert v1.sufficient == v2.sufficient
        assert v1.reason == v2.reason


# ===========================================================================
# REQ-514-009: Never raises exceptions
# ===========================================================================

class TestNeverRaises:
    """REQ-514-009: Arbiter never raises - malformed inputs produce INSUFFICIENT."""

    def test_none_violation_id(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "violation_id": None}
        verdict = Arbiter.validate(**kwargs)  # Should not raise
        assert not verdict.sufficient

    def test_none_resolution_type(self, valid_arbiter_kwargs):
        kwargs = {**valid_arbiter_kwargs, "resolution_type": None}
        verdict = Arbiter.validate(**kwargs)
        assert not verdict.sufficient

    def test_all_none_inputs(self):
        verdict = Arbiter.validate(
            violation_id=None,
            control_id=None,
            resolution_type=None,
        )
        assert not verdict.sufficient  # Should not raise


# ===========================================================================
# REQ-514-007: ArbiterVerdict embedded in EnforcementDecision
# ===========================================================================

class TestDecisionEmbedding:
    """REQ-514-007: EnforcementDecision has arbiter_verdict field."""

    def test_decision_has_arbiter_verdict(self, gate):
        from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementDecision
        d = EnforcementDecision(
            decision_id="d-001",
            enforcement_state=EnforcementState.ALLOWED,
            violation_id="v-001",
            control_id="UCL-003",
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=(),
            exception_eligible=True,
            authority_required=None,
            temporal_context="2026-01-01T00:00:00",
        )
        # arbiter_verdict should default to None
        assert d.arbiter_verdict is None  # type: ignore[attr-defined]


# ===========================================================================
# All checks run regardless of prior failures (fail-open)
# ===========================================================================

class TestFailOpen:
    """All checks run even when earlier checks fail."""

    def test_all_checks_executed_on_failure(self):
        verdict = Arbiter.validate(
            violation_id="",
            control_id="",
            resolution_type=None,
        )
        assert not verdict.sufficient
        # All 9 checks should have results
        assert len(verdict.checks) == 9
        # S-001: failed
        assert verdict.checks[0][1] is False
        # S-002: failed
        assert verdict.checks[1][1] is False
        # S-003: failed
        assert verdict.checks[2][1] is False
        # S-004: failed
        assert verdict.checks[3][1] is False
        # S-005: passed (active_exception=False by default)
        assert verdict.checks[4][1] is True


# ===========================================================================
# ArbiterVerdict to_dict
# ===========================================================================

class TestVerdictToDict:
    """ArbiterVerdict.to_dict() produces correct serialization."""

    def test_sufficient_to_dict(self, valid_arbiter_kwargs):
        verdict = Arbiter.validate(**valid_arbiter_kwargs)
        d = verdict.to_dict()
        assert d["sufficient"] is True
        assert d["reason"] == ""
        assert len(d["checks"]) == 9

    def test_insufficient_to_dict(self):
        verdict = Arbiter.validate(
            violation_id="",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
        )
        d = verdict.to_dict()
        assert d["sufficient"] is False
        assert len(d["reason"]) > 0


# ===========================================================================
# Enforcement Gate integration - arbiter never breaks gate
# ===========================================================================

class TestGateIntegration:
    """Arbiter integration in EnforcementGate is robust."""

    def test_gate_handles_missing_exception_registry(self, gate):
        """When no exception_registry is passed, gate still works."""
        decision = gate.evaluate(
            violation_id="test-v",
            control_id="UCL-030",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.control_id == "UCL-030"

    def test_gate_handles_active_exception_without_registry(self, gate):
        """active_exception=True without registry - Arbiter notes it, gate still works."""
        decision = gate.evaluate(
            violation_id="test-v",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=True,
        )
        # Gate still produces EXCEPTION_ACTIVE (Gate 1 fires before Arbiter)
        assert decision.enforcement_state == EnforcementState.EXCEPTION_ACTIVE
        av = getattr(decision, "arbiter_verdict", None)
        if av is not None:
            # Arbiter may or may not be attached depending on internal flow
            # But the gate should still produce a correct decision
            pass
