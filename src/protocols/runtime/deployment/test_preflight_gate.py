"""
Tests for runtime/deployment/preflight_gate.py — WQ-UNI-032.

Coverage targets (per Engineering plan and QA validation plan):
  - test_missing_cbom_is_non_deployable
  - test_unvalidated_inputs_is_non_deployable
  - test_unmitigated_inversion_is_non_deployable
  - test_mitigated_inversion_is_deployable
  - test_all_valid_is_deployable
  - test_determinism
  - test_verdict_has_temporal_context
  - test_blocking_conditions_non_empty_on_non_deployable
  - test_empty_cbom_ref_is_non_deployable
  - test_verdict_fields_match_interface_contract
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.deployment.preflight_gate import CBOMOutput, DeployabilityVerdict, PreFlightGate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _valid_cbom(**overrides) -> CBOMOutput:
    """Return a fully-valid CBOMOutput, with optional field overrides."""
    defaults = {
        "cbom_ref": "cbom-test-001",
        "all_inputs_validated": True,
        "incentive_inversion_detected": False,
        "inversion_mitigated": False,
    }
    defaults.update(overrides)
    return CBOMOutput(**defaults)


# ---------------------------------------------------------------------------
# Gate check 1: None input
# ---------------------------------------------------------------------------


def test_missing_cbom_is_non_deployable():
    verdict = PreFlightGate.evaluate(None)
    assert verdict.verdict == "NON_DEPLOYABLE"
    assert verdict.reason == "cbom_output_missing"
    assert len(verdict.blocking_conditions) > 0


def test_missing_cbom_has_empty_cbom_ref():
    verdict = PreFlightGate.evaluate(None)
    assert verdict.cbom_ref == ""


# ---------------------------------------------------------------------------
# Gate check 2: empty cbom_ref
# ---------------------------------------------------------------------------


def test_empty_cbom_ref_is_non_deployable():
    cbom = _valid_cbom(cbom_ref="")
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "NON_DEPLOYABLE"


def test_whitespace_only_cbom_ref_is_non_deployable():
    cbom = _valid_cbom(cbom_ref="   ")
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "NON_DEPLOYABLE"


# ---------------------------------------------------------------------------
# Gate check 3: unvalidated inputs
# ---------------------------------------------------------------------------


def test_unvalidated_inputs_is_non_deployable():
    cbom = _valid_cbom(all_inputs_validated=False)
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "NON_DEPLOYABLE"
    assert any("all_inputs_validated" in c for c in verdict.blocking_conditions)


# ---------------------------------------------------------------------------
# Gate check 4: incentive inversion
# ---------------------------------------------------------------------------


def test_unmitigated_inversion_is_non_deployable():
    cbom = _valid_cbom(incentive_inversion_detected=True, inversion_mitigated=False)
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "NON_DEPLOYABLE"
    assert any("incentive_inversion" in c for c in verdict.blocking_conditions)


def test_mitigated_inversion_is_deployable():
    cbom = _valid_cbom(incentive_inversion_detected=True, inversion_mitigated=True)
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "DEPLOYABLE"


def test_no_inversion_is_deployable():
    cbom = _valid_cbom(incentive_inversion_detected=False)
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "DEPLOYABLE"


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_all_valid_is_deployable():
    cbom = _valid_cbom()
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "DEPLOYABLE"
    assert verdict.reason == "all_conditions_satisfied"
    assert verdict.blocking_conditions == ()
    assert verdict.cbom_ref == "cbom-test-001"


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


def test_determinism_deployable():
    cbom = _valid_cbom()
    v1 = PreFlightGate.evaluate(cbom)
    v2 = PreFlightGate.evaluate(cbom)
    # Determinism: all fields except evaluated_at must be identical
    assert v1.verdict == v2.verdict
    assert v1.reason == v2.reason
    assert v1.blocking_conditions == v2.blocking_conditions
    assert v1.temporal_context == v2.temporal_context
    assert v1.cbom_ref == v2.cbom_ref


def test_determinism_non_deployable():
    cbom = _valid_cbom(all_inputs_validated=False)
    v1 = PreFlightGate.evaluate(cbom)
    v2 = PreFlightGate.evaluate(cbom)
    assert v1.verdict == v2.verdict
    assert v1.reason == v2.reason
    assert v1.blocking_conditions == v2.blocking_conditions


# ---------------------------------------------------------------------------
# Temporal context
# ---------------------------------------------------------------------------


def test_verdict_has_temporal_context():
    cbom = _valid_cbom()
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.temporal_context
    assert isinstance(verdict.temporal_context, str)
    assert len(verdict.temporal_context) > 0


def test_non_deployable_verdict_has_temporal_context():
    verdict = PreFlightGate.evaluate(None)
    assert verdict.temporal_context
    assert len(verdict.temporal_context) > 0


def test_evaluated_at_is_iso8601():
    """evaluated_at must be a non-empty string containing a UTC timestamp."""
    cbom = _valid_cbom()
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.evaluated_at
    # Must contain a date-like string and timezone marker
    assert "T" in verdict.evaluated_at
    assert "+" in verdict.evaluated_at or verdict.evaluated_at.endswith("Z") or "+00:00" in verdict.evaluated_at


# ---------------------------------------------------------------------------
# Blocking conditions contract
# ---------------------------------------------------------------------------


def test_blocking_conditions_non_empty_on_non_deployable_none_input():
    verdict = PreFlightGate.evaluate(None)
    assert len(verdict.blocking_conditions) > 0


def test_blocking_conditions_non_empty_on_unvalidated_inputs():
    cbom = _valid_cbom(all_inputs_validated=False)
    verdict = PreFlightGate.evaluate(cbom)
    assert len(verdict.blocking_conditions) > 0


def test_blocking_conditions_non_empty_on_unmitigated_inversion():
    cbom = _valid_cbom(incentive_inversion_detected=True, inversion_mitigated=False)
    verdict = PreFlightGate.evaluate(cbom)
    assert len(verdict.blocking_conditions) > 0


def test_blocking_conditions_empty_on_deployable():
    cbom = _valid_cbom()
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.blocking_conditions == ()


# ---------------------------------------------------------------------------
# Interface contract — field presence and types
# ---------------------------------------------------------------------------


def test_verdict_fields_match_interface_contract():
    cbom = _valid_cbom()
    verdict = PreFlightGate.evaluate(cbom)

    assert isinstance(verdict, DeployabilityVerdict)
    assert verdict.verdict in ("DEPLOYABLE", "NON_DEPLOYABLE")
    assert isinstance(verdict.reason, str)
    assert isinstance(verdict.blocking_conditions, tuple)
    assert isinstance(verdict.evaluated_at, str)
    assert isinstance(verdict.temporal_context, str)
    assert isinstance(verdict.cbom_ref, str)


def test_verdict_is_frozen():
    """DeployabilityVerdict must be immutable (frozen dataclass)."""
    cbom = _valid_cbom()
    verdict = PreFlightGate.evaluate(cbom)
    with pytest.raises((AttributeError, TypeError)):
        verdict.verdict = "DEPLOYABLE"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Multiple blocking conditions accumulate
# ---------------------------------------------------------------------------


def test_multiple_blocking_conditions_accumulate():
    """When both unvalidated inputs and unmitigated inversion are present,
    both conditions should appear in blocking_conditions."""
    cbom = _valid_cbom(
        all_inputs_validated=False,
        incentive_inversion_detected=True,
        inversion_mitigated=False,
    )
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.verdict == "NON_DEPLOYABLE"
    assert len(verdict.blocking_conditions) >= 2


def test_cbom_ref_propagated_to_verdict():
    cbom = _valid_cbom(cbom_ref="cbom-abc-999")
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.cbom_ref == "cbom-abc-999"


def test_cbom_ref_propagated_on_non_deployable():
    cbom = _valid_cbom(cbom_ref="cbom-fail-001", all_inputs_validated=False)
    verdict = PreFlightGate.evaluate(cbom)
    assert verdict.cbom_ref == "cbom-fail-001"
