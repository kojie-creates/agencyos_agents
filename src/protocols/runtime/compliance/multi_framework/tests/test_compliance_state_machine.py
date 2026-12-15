"""
Tests for ComplianceStateMachine — WQ-UNI-008
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.multi_framework.compliance_state_machine import (
    ComplianceStateMachine,
    MultiFrameworkComplianceContext,
    StateMachineState,
    REQUIRED_FRAMEWORKS,
)


def _make_context(
    framework_states: dict,
    control_id: str = "UCL-001",
    jurisdiction: str = "EU",
    region: str = "EU",
    trace_id: str = "trace_abc123",
    turn_number: int = 1,
) -> MultiFrameworkComplianceContext:
    return MultiFrameworkComplianceContext(
        trace_id=trace_id,
        turn_number=turn_number,
        control_id=control_id,
        framework_states=framework_states,
        jurisdiction=jurisdiction,
        region=region,
    )


VALID_TEMPORAL = {
    "valid_from": "2020-01-01T00:00:00+00:00",
    "valid_until": "2099-12-31T00:00:00+00:00",
}

ALL_COMPLIANT_STATES = {
    "ucl": {"control_state": "enabled", **VALID_TEMPORAL},
    "iso27001": {"control_status": "implemented", **VALID_TEMPORAL},
    "soc2": {"control_effective": "effective", **VALID_TEMPORAL},
}


class TestStateMachineTransitionsIdleToViolation:
    """test_state_machine_transitions_idle_to_violation"""

    def test_state_machine_transitions_idle_to_violation(self):
        """
        When two frameworks conflict, the machine transitions from IDLE
        through EVALUATING to VIOLATION and emits a violation.
        """
        conflicting_states = {
            "ucl": {"control_state": "enabled", **VALID_TEMPORAL},
            "iso27001": {"control_status": "not_implemented", **VALID_TEMPORAL},
            "soc2": {"control_effective": "effective", **VALID_TEMPORAL},
        }
        machine = ComplianceStateMachine()
        context = _make_context(conflicting_states)
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.VIOLATION
        assert len(result.mismatches) > 0
        assert result.evaluated_at is not None


class TestAllFrameworksRequiredElseUnverifiable:
    """test_all_frameworks_required_else_unverifiable"""

    def test_all_frameworks_required_else_unverifiable(self):
        """
        When one or more required frameworks are missing, the machine
        must return UNVERIFIABLE — no partial evaluation permitted.
        """
        # Only ucl and iso27001 present — soc2 is missing.
        partial_states = {
            "ucl": {"control_state": "enabled", **VALID_TEMPORAL},
            "iso27001": {"control_status": "implemented", **VALID_TEMPORAL},
        }
        machine = ComplianceStateMachine()
        context = _make_context(partial_states)
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.UNVERIFIABLE
        assert "soc2" in result.reason

    def test_empty_framework_states_returns_unverifiable(self):
        """Empty framework_states dict → UNVERIFIABLE for all missing frameworks."""
        machine = ComplianceStateMachine()
        context = _make_context({})
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.UNVERIFIABLE


class TestSingleFrameworkPassesNoViolation:
    """test_single_framework_passes_no_violation"""

    def test_single_framework_present_returns_unverifiable(self):
        """
        A single framework present (without the other two required) is not
        sufficient — machine returns UNVERIFIABLE, not PASSED.
        This ensures no single-framework 'pass' is issued incorrectly.
        """
        single_state = {
            "ucl": {"control_state": "enabled", **VALID_TEMPORAL},
        }
        machine = ComplianceStateMachine()
        context = _make_context(single_state)
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.UNVERIFIABLE

    def test_all_frameworks_identical_state_passes(self):
        """
        When all three frameworks agree on the same required_state,
        the machine should return PASSED with no mismatches.
        """
        machine = ComplianceStateMachine()
        context = _make_context(ALL_COMPLIANT_STATES)
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.PASSED
        assert result.mismatches == []
        assert result.violation_ids == []


class TestTwoFrameworksInConflictEmitsViolation:
    """test_two_frameworks_in_conflict_emits_violation"""

    def test_two_frameworks_in_conflict_emits_violation(self):
        """
        When exactly two frameworks conflict (e.g. ucl=compliant, iso27001=non_compliant),
        the machine must emit a VIOLATION with a mismatch record.
        """
        conflicting = {
            "ucl": {"control_state": "enabled", **VALID_TEMPORAL},        # compliant
            "iso27001": {"control_status": "not_implemented", **VALID_TEMPORAL},  # non_compliant
            "soc2": {"control_effective": "effective", **VALID_TEMPORAL},  # compliant
        }
        writer_mock = MagicMock()
        machine = ComplianceStateMachine(violation_writer=writer_mock)
        context = _make_context(conflicting)
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.VIOLATION
        assert len(result.mismatches) > 0
        # Violation writer should have been called for each mismatch.
        assert writer_mock.write.call_count == len(result.mismatches)

    def test_conflict_emits_violation_ids(self):
        """
        Each mismatch in a VIOLATION result must have a corresponding violation_id.
        """
        conflicting = {
            "ucl": {"control_state": "disabled", **VALID_TEMPORAL},       # non_compliant
            "iso27001": {"control_status": "implemented", **VALID_TEMPORAL},  # compliant
            "soc2": {"control_effective": "effective", **VALID_TEMPORAL},  # compliant
        }
        machine = ComplianceStateMachine()
        context = _make_context(conflicting)
        result = machine.evaluate(context)

        assert result.final_state == StateMachineState.VIOLATION
        assert len(result.violation_ids) == len(result.mismatches)
        for vid in result.violation_ids:
            assert isinstance(vid, str)
            assert len(vid) > 0
