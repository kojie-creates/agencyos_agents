"""
WQ-UNI-161 — Enforcement Gate Wiring Tests
==========================================
Validates that EnforcementGate.evaluate() is called after rule evaluation and
before dispatch_cleared = True in HostRouter.route().

Success criteria tested:
  1. EnforcementGate.evaluate() called after rule evaluation, before dispatch_cleared
  2. BLOCKED_HARD / BLOCKED_WITH_PATH / BLOCKED_EXCEPTION halt dispatch
  3. EXCEPTION_ACTIVE and ALLOWED permit dispatch
  4. ControlViolationWriter records blocked=True when enforcement blocks
  5. Blocked executions emit GATE_EVALUATION trace event with enforcement decision
  6. Existing admissibility gate behaviour is unchanged
  7. Unmapped rule_id → fail-closed BLOCKED_HARD (UnmappedRuleError path)
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch, call
from datetime import datetime, timezone

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    EnforcementDecision,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.exception_registry import ExceptionRegistry
from src.protocols.runtime.compliance.invariant.violation_control_map import (
    UnmappedRuleError,
    ViolationControlEntry,
    VIOLATION_CONTROL_MAP,
    get_mapping,
)
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)
from src.protocols.runtime.compliance.invariant.shadow_mode import ShadowMode, ShadowModeConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_decision(
    enforcement_state: EnforcementState,
    tier: ViolationTier = ViolationTier.T1,
) -> EnforcementDecision:
    """Build a synthetic EnforcementDecision for test mocking."""
    return EnforcementDecision(
        decision_id="test-decision-id",
        enforcement_state=enforcement_state,
        violation_id="violation-GOV-R001-turn1",
        control_id="UCL-012",
        tier=tier,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=(),
        exception_eligible=False,
        authority_required=None,
        temporal_context=datetime.now(timezone.utc).isoformat(),
    )


def _make_router(
    enforcement_gate=None,
    exception_registry=None,
    violation_writer=None,
):
    """Construct a HostRouter with mocked dependencies."""
    from pathlib import Path
    from src.protocols.runtime.router.host_router import HostRouter

    runtime_root = Path(__file__).resolve().parents[1] / "runtime"
    return HostRouter(
        runtime_root=str(runtime_root),
        enforcement_gate=enforcement_gate,
        exception_registry=exception_registry,
        violation_writer=violation_writer,
    )


# ---------------------------------------------------------------------------
# ViolationControlMap tests
# ---------------------------------------------------------------------------

class TestViolationControlMap:
    def test_all_gov_rules_mapped(self):
        """All six GOV-R rules in the registry must be mapped."""
        from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES
        for rule_id in GAP_TAXONOMY_RULES:
            entry = get_mapping(rule_id)
            assert entry.control_id.startswith("UCL-"), (
                f"Rule {rule_id} maps to unexpected control_id: {entry.control_id}"
            )
            assert isinstance(entry.resolution_type, ResolutionType), (
                f"Rule {rule_id} resolution_type is not a ResolutionType"
            )

    def test_unmapped_rule_raises_unmapped_rule_error(self):
        """Unmapped rule_id must raise UnmappedRuleError."""
        with pytest.raises(UnmappedRuleError):
            get_mapping("GOV-R999")

    def test_unmapped_rule_error_is_subclass_of_key_error(self):
        """UnmappedRuleError must be a KeyError subclass for except KeyError catches."""
        with pytest.raises(KeyError):
            get_mapping("GOV-NONEXISTENT")

    def test_gov_r001_maps_to_ucl_012_existence(self):
        entry = get_mapping("GOV-R001")
        assert entry.control_id == "UCL-012"
        assert entry.resolution_type is ResolutionType.EXISTENCE

    def test_gov_r002_maps_to_ucl_013_authority(self):
        entry = get_mapping("GOV-R002")
        assert entry.control_id == "UCL-013"
        assert entry.resolution_type is ResolutionType.AUTHORITY

    def test_gov_r003_maps_to_ucl_012_validity(self):
        entry = get_mapping("GOV-R003")
        assert entry.control_id == "UCL-012"
        assert entry.resolution_type is ResolutionType.VALIDITY

    def test_gov_r006_maps_to_ucl_013_authority(self):
        entry = get_mapping("GOV-R006")
        assert entry.control_id == "UCL-013"
        assert entry.resolution_type is ResolutionType.AUTHORITY

    def test_control_ids_are_registered_in_ucl_registry(self):
        """All mapped control IDs must be registered in the UCL criticality registry."""
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import get_tier
        for rule_id, entry in VIOLATION_CONTROL_MAP.items():
            tier = get_tier(entry.control_id)
            assert tier is not None, (
                f"Rule {rule_id} maps to '{entry.control_id}' which is not in UCL registry"
            )


# ---------------------------------------------------------------------------
# _apply_enforcement_gate unit tests
# ---------------------------------------------------------------------------

class TestApplyEnforcementGate:
    """Unit tests for the _apply_enforcement_gate helper on HostRouter."""

    def _build_router_with_gate(self, gate_mock, registry_mock=None):
        """Build a router with a mocked enforcement gate."""
        if registry_mock is None:
            registry_mock = MagicMock(spec=ExceptionRegistry)
            registry_mock.get_active_exception.return_value = None
        return _make_router(
            enforcement_gate=gate_mock,
            exception_registry=registry_mock,
        )

    def test_returns_none_when_no_failures(self):
        """_apply_enforcement_gate with empty failed list returns None (no block)."""
        gate = MagicMock(spec=EnforcementGate)
        router = self._build_router_with_gate(gate)
        result = router._apply_enforcement_gate(
            failed_rule_ids=[],
            turn_number=1,
            mediation_summary={},
        )
        assert result is None
        gate.evaluate.assert_not_called()

    def test_blocked_hard_returns_route_result(self):
        """BLOCKED_HARD state must return a non-None RouteResult (blocking)."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.BLOCKED_HARD, ViolationTier.T1
        )
        router = self._build_router_with_gate(gate)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is not None
        assert result.payload["status"] == "blocked"
        assert result.payload["blocked_stage"] == "enforcement_gate"
        assert result.payload["enforcement_state"] == "blocked_hard"
        assert result.payload["token_issued"] is False
        assert result.payload["execution_path_entered"] is False

    def test_blocked_with_path_returns_route_result(self):
        """BLOCKED_WITH_PATH state must return a blocking RouteResult."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.BLOCKED_WITH_PATH, ViolationTier.T2
        )
        router = self._build_router_with_gate(gate)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R003"],
            turn_number=2,
            mediation_summary={},
        )
        assert result is not None
        assert result.payload["enforcement_state"] == "blocked_with_path"

    def test_blocked_exception_returns_route_result(self):
        """BLOCKED_EXCEPTION state must return a blocking RouteResult."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.BLOCKED_EXCEPTION, ViolationTier.T2
        )
        router = self._build_router_with_gate(gate)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R002"],
            turn_number=3,
            mediation_summary={},
        )
        assert result is not None
        assert result.payload["enforcement_state"] == "blocked_exception"

    def test_allowed_returns_none(self):
        """ALLOWED state must return None (no block — dispatch proceeds)."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.ALLOWED, ViolationTier.T3
        )
        router = self._build_router_with_gate(gate)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R005"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is None

    def test_exception_active_returns_none(self):
        """EXCEPTION_ACTIVE state must return None (dispatch proceeds)."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.EXCEPTION_ACTIVE, ViolationTier.T2
        )
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = MagicMock()  # non-None
        router = self._build_router_with_gate(gate, registry)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R003"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is None

    def test_exception_registry_queried(self):
        """ExceptionRegistry.get_active_exception must be called for each failed rule."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.ALLOWED)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None
        router = self._build_router_with_gate(gate, registry)
        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001", "GOV-R002"],
            turn_number=5,
            mediation_summary={},
        )
        assert registry.get_active_exception.call_count == 2

    def test_enforcement_gate_evaluate_called_with_correct_args(self):
        """EnforcementGate.evaluate() must receive control_id and resolution_type from map."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.ALLOWED)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None
        router = self._build_router_with_gate(gate, registry)
        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )
        gate.evaluate.assert_called_once()
        call_kwargs = gate.evaluate.call_args.kwargs
        assert call_kwargs["control_id"] == "UCL-012"
        assert call_kwargs["resolution_type"] is ResolutionType.EXISTENCE
        assert call_kwargs["active_exception"] is False

    def test_unmapped_rule_blocks_fail_closed(self):
        """Unmapped rule_id must produce a blocking RouteResult without calling the gate."""
        gate = MagicMock(spec=EnforcementGate)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None
        router = self._build_router_with_gate(gate, registry)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R999"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is not None
        assert result.payload["status"] == "blocked"
        assert result.payload["reason"] == "unmapped_rule_fail_closed"
        gate.evaluate.assert_not_called()

    def test_first_blocking_violation_stops_evaluation(self):
        """Once a blocking decision is reached, remaining rules must not be evaluated."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.BLOCKED_HARD)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None
        router = self._build_router_with_gate(gate, registry)
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001", "GOV-R002", "GOV-R003"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is not None
        # Gate should only be called once (first rule blocked, loop exits)
        assert gate.evaluate.call_count == 1


# ---------------------------------------------------------------------------
# ControlViolationWriter integration tests
# ---------------------------------------------------------------------------

class TestControlViolationWriterIntegration:
    def test_violation_writer_called_with_blocked_true(self, monkeypatch):
        """When enforcement blocks, ControlViolationWriter must receive blocked=True."""
        # WQ-UNI-161 fix: ensure ENFORCE mode so the code enters the ENFORCE
        # branch (lines 2090+) rather than SHADOW mode (lines 2036-2088) which
        # would continue without calling writer.write() with blocked=True.
        monkeypatch.setenv("OBEXGATE_MODE", "enforce")
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.BLOCKED_HARD, ViolationTier.T1
        )
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None
        writer = MagicMock(spec=ControlViolationWriter)
        writer.write.return_value = "event-id-123"

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
            violation_writer=writer,
        )
        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )
        writer.write.assert_called_once()
        write_call = writer.write.call_args
        violation = write_call.kwargs.get("violation") or write_call.args[0]
        assert violation.blocked is True
        assert violation.control_id == "UCL-012"
        assert violation.rule_id == "GOV-R001"

    def test_violation_writer_not_called_when_allowed(self):
        """When enforcement allows, ControlViolationWriter must NOT be called."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.ALLOWED)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None
        writer = MagicMock(spec=ControlViolationWriter)

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
            violation_writer=writer,
        )
        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R005"],
            turn_number=1,
            mediation_summary={},
        )
        writer.write.assert_not_called()

    def test_no_writer_does_not_raise(self):
        """When violation_writer is None, blocking must still work without raising."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.BLOCKED_HARD)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
            violation_writer=None,
        )
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is not None  # Still blocks
        assert result.payload["status"] == "blocked"


# ---------------------------------------------------------------------------
# GATE_EVALUATION trace event tests
# ---------------------------------------------------------------------------

class TestGateEvaluationTraceEvent:
    def test_gate_evaluation_trace_emitted_on_block(self):
        """Blocked enforcement must attempt to emit a GATE_EVALUATION trace event."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(
            EnforcementState.BLOCKED_HARD, ViolationTier.T1
        )
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
        )

        trace_emitter = MagicMock()
        router._trace_emitter = trace_emitter

        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )

        # Trace emitter must have been called
        trace_emitter.emit.assert_called_once()
        emit_call = trace_emitter.emit.call_args
        assert emit_call.kwargs.get("event_type") == "gate_evaluation"
        assert emit_call.kwargs.get("verdict") == "block"
        output_state = emit_call.kwargs.get("output_state", {})
        assert output_state.get("enforcement_state") == "blocked_hard"

    def test_gate_evaluation_trace_not_emitted_on_allow(self):
        """Allowed enforcement must NOT emit a GATE_EVALUATION trace event."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.ALLOWED)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
        )

        trace_emitter = MagicMock()
        router._trace_emitter = trace_emitter

        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R005"],
            turn_number=1,
            mediation_summary={},
        )

        trace_emitter.emit.assert_not_called()

    def test_trace_emit_failure_does_not_propagate(self):
        """Trace emit failure must be swallowed — blocking decision must still return."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.BLOCKED_HARD)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
        )

        trace_emitter = MagicMock()
        trace_emitter.emit.side_effect = RuntimeError("trace system unavailable")
        router._trace_emitter = trace_emitter

        # Must not raise — trace failure is swallowed
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )
        assert result is not None
        assert result.payload["status"] == "blocked"


# ---------------------------------------------------------------------------
# Dispatch clearance gate tests (dispatch_cleared must NOT be set on block)
# ---------------------------------------------------------------------------

class TestDispatchClearanceNotSetOnBlock:
    def test_dispatch_cleared_false_when_blocked(self):
        """When enforcement blocks, app_state.dispatch_cleared must NOT be set to True."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.BLOCKED_HARD)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
        )
        # Confirm initial state
        assert router.app_state.dispatch_cleared is False

        # Simulate what the router does at the call site
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R001"],
            turn_number=1,
            mediation_summary={},
        )

        # Gate returned a block — dispatch_cleared must still be False
        # (the caller is responsible for not setting it, but the helper
        #  must not set it either)
        assert router.app_state.dispatch_cleared is False
        assert result is not None

    def test_dispatch_cleared_not_mutated_by_helper(self):
        """_apply_enforcement_gate must never mutate app_state.dispatch_cleared."""
        gate = MagicMock(spec=EnforcementGate)
        gate.evaluate.return_value = _make_decision(EnforcementState.ALLOWED)
        registry = MagicMock(spec=ExceptionRegistry)
        registry.get_active_exception.return_value = None

        router = _make_router(
            enforcement_gate=gate,
            exception_registry=registry,
        )
        initial_cleared = router.app_state.dispatch_cleared

        router._apply_enforcement_gate(
            failed_rule_ids=["GOV-R005"],
            turn_number=1,
            mediation_summary={},
        )

        # Allowed: helper returns None and must NOT touch dispatch_cleared
        assert router.app_state.dispatch_cleared == initial_cleared


# ---------------------------------------------------------------------------
# Constructor injection tests
# ---------------------------------------------------------------------------

class TestConstructorInjection:
    def test_custom_enforcement_gate_is_used(self):
        """Injected EnforcementGate instance must be used, not a new default."""
        custom_gate = MagicMock(spec=EnforcementGate)
        router = _make_router(enforcement_gate=custom_gate)
        assert router._enforcement_gate is custom_gate

    def test_default_enforcement_gate_created_when_not_injected(self):
        """When enforcement_gate is not injected, a default EnforcementGate is created."""
        router = _make_router()
        assert isinstance(router._enforcement_gate, EnforcementGate)

    def test_custom_exception_registry_is_used(self):
        """Injected ExceptionRegistry must be used."""
        custom_registry = MagicMock(spec=ExceptionRegistry)
        router = _make_router(exception_registry=custom_registry)
        assert router._exception_registry is custom_registry

    def test_custom_violation_writer_is_used(self):
        """Injected ControlViolationWriter must be used."""
        custom_writer = MagicMock(spec=ControlViolationWriter)
        router = _make_router(violation_writer=custom_writer)
        assert router._violation_writer is custom_writer

    def test_none_violation_writer_stored_as_none(self):
        """When violation_writer is not injected, _violation_writer must be None."""
        router = _make_router()
        assert router._violation_writer is None


# ---------------------------------------------------------------------------
# Admissibility gate unchanged tests (success criterion 6)
# ---------------------------------------------------------------------------

class TestAdmissibilityGateUnchanged:
    def test_admissibility_gate_instance_is_present(self):
        """AdmissibilityGate must still be instantiated on the router."""
        from src.protocols.runtime.admissibility.admissibility_gate import AdmissibilityGate
        router = _make_router()
        assert isinstance(router._admissibility_gate, AdmissibilityGate)

    def test_admissibility_closure_guard_instance_is_present(self):
        """AdmissibilityClosureGuard must still be instantiated on the router."""
        from src.protocols.runtime.admissibility.admissibility_closure import AdmissibilityClosureGuard
        router = _make_router()
        assert isinstance(router._closure_guard, AdmissibilityClosureGuard)
