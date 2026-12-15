"""
Tests for DeployabilityClassificationEngine — WQ-UNI-038.

Covers:
  - DEPLOYABLE path: all criteria pass
  - CONSTRAINED path: mitigated inversion
  - NON_DEPLOYABLE path: unvalidated inputs
  - NON_DEPLOYABLE path: unmitigated inversion
  - NON_DEPLOYABLE path: null cbom_output
  - NON_DEPLOYABLE path: empty cbom_ref
  - Criterion traces: seven entries, correct IDs, non-empty reasoning
  - Temporal context: evaluated_at and temporal_context always present
  - Blocking conditions populated for NON_DEPLOYABLE only
  - Constraints_applied populated for CONSTRAINED only
  - cbom_ref propagated correctly
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.deployment.classification_engine import (
    DeployabilityClassificationEngine,
    DeployabilityClassification,
    CriterionTrace,
)
from src.protocols.runtime.deployment.preflight_gate import CBOMOutput


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_cbom(
    cbom_ref: str = "test-cbom-001",
    all_inputs_validated: bool = True,
    incentive_inversion_detected: bool = False,
    inversion_mitigated: bool = False,
    deployment_context: str | None = "general_purpose",
    topology_supports_sovereignty: bool = True,
) -> CBOMOutput:
    return CBOMOutput(
        cbom_ref=cbom_ref,
        all_inputs_validated=all_inputs_validated,
        incentive_inversion_detected=incentive_inversion_detected,
        inversion_mitigated=inversion_mitigated,
        deployment_context=deployment_context,
        topology_supports_sovereignty=topology_supports_sovereignty,
    )


_EXPECTED_CRITERION_IDS = ("EVF-1", "EVF-2", "EVF-3", "EVF-4", "EVF-5", "EVF-6", "EVF-7", "EVF-8")


def _assert_common_invariants(result: DeployabilityClassification, expected_cbom_ref: str) -> None:
    """Invariants that must hold on every classification result."""
    # Eight criterion traces in order
    assert len(result.criterion_traces) == 8
    for i, trace in enumerate(result.criterion_traces):
        assert trace.criterion_id == _EXPECTED_CRITERION_IDS[i], (
            f"Expected criterion_id {_EXPECTED_CRITERION_IDS[i]}, got {trace.criterion_id}"
        )
        assert trace.criterion_description, f"{trace.criterion_id}: criterion_description must not be empty"
        assert trace.reasoning, f"{trace.criterion_id}: reasoning must not be empty"
        assert trace.outcome in ("PASS", "CONSTRAINED", "FAIL"), (
            f"{trace.criterion_id}: unknown outcome '{trace.outcome}'"
        )

    # Temporal validity context always present
    assert result.evaluated_at, "evaluated_at must not be empty"
    assert result.temporal_context, "temporal_context must not be empty"
    # evaluated_at must be parseable as ISO-8601 UTC
    dt = datetime.fromisoformat(result.evaluated_at)
    assert dt.tzinfo is not None, "evaluated_at must include timezone info"

    # cbom_ref propagated
    assert result.cbom_ref == expected_cbom_ref

    # Tier is one of the three valid values
    assert result.tier in ("DEPLOYABLE", "CONSTRAINED", "NON_DEPLOYABLE")


# ---------------------------------------------------------------------------
# DEPLOYABLE path
# ---------------------------------------------------------------------------

class TestDeployablePath:
    def test_deployable_tier(self):
        cbom = _make_cbom()
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.tier == "DEPLOYABLE"

    def test_deployable_no_blocking_conditions(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        assert result.blocking_conditions == ()

    def test_deployable_no_constraints_applied(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        assert result.constraints_applied == ()

    def test_deployable_all_criteria_pass(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        for trace in result.criterion_traces:
            assert trace.outcome == "PASS", f"{trace.criterion_id} should PASS on clean CBOMOutput"

    def test_deployable_invariants(self):
        cbom = _make_cbom(cbom_ref="cbom-deploy-01")
        result = DeployabilityClassificationEngine.evaluate(cbom)
        _assert_common_invariants(result, "cbom-deploy-01")

    def test_deployable_cbom_ref_propagated(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom(cbom_ref="ref-xyz"))
        assert result.cbom_ref == "ref-xyz"

    def test_deployable_is_frozen(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        with pytest.raises((AttributeError, TypeError)):
            result.tier = "CONSTRAINED"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# CONSTRAINED path
# ---------------------------------------------------------------------------

class TestConstrainedPath:
    def test_constrained_tier_on_mitigated_inversion(self):
        cbom = _make_cbom(
            incentive_inversion_detected=True,
            inversion_mitigated=True,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.tier == "CONSTRAINED"

    def test_constrained_no_blocking_conditions(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=True)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.blocking_conditions == ()

    def test_constrained_constraints_applied_populated(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=True)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert len(result.constraints_applied) > 0

    def test_constrained_evf7_outcome_is_constrained(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=True)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf7 = next(t for t in result.criterion_traces if t.criterion_id == "EVF-7")
        assert evf7.outcome == "CONSTRAINED"

    def test_constrained_evf7_reasoning_mentions_mitigation(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=True)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf7 = next(t for t in result.criterion_traces if t.criterion_id == "EVF-7")
        assert "mitigated" in evf7.reasoning.lower() or "mitigation" in evf7.reasoning.lower()

    def test_constrained_invariants(self):
        cbom = _make_cbom(
            cbom_ref="cbom-constrained-01",
            incentive_inversion_detected=True,
            inversion_mitigated=True,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        _assert_common_invariants(result, "cbom-constrained-01")

    def test_constrained_other_criteria_pass(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=True)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        for trace in result.criterion_traces:
            if trace.criterion_id != "EVF-7":
                assert trace.outcome == "PASS", (
                    f"{trace.criterion_id} should PASS when only EVF-7 is CONSTRAINED"
                )


# ---------------------------------------------------------------------------
# NON_DEPLOYABLE paths
# ---------------------------------------------------------------------------

class TestNonDeployableUnvalidatedInputs:
    def test_non_deployable_tier(self):
        cbom = _make_cbom(all_inputs_validated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.tier == "NON_DEPLOYABLE"

    def test_blocking_conditions_populated(self):
        cbom = _make_cbom(all_inputs_validated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert len(result.blocking_conditions) > 0

    def test_constraints_applied_empty(self):
        cbom = _make_cbom(all_inputs_validated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.constraints_applied == ()

    def test_evf7_outcome_is_fail(self):
        cbom = _make_cbom(all_inputs_validated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf7 = next(t for t in result.criterion_traces if t.criterion_id == "EVF-7")
        assert evf7.outcome == "FAIL"

    def test_evf7_reasoning_mentions_unvalidated(self):
        cbom = _make_cbom(all_inputs_validated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf7 = next(t for t in result.criterion_traces if t.criterion_id == "EVF-7")
        assert "all_inputs_validated" in evf7.reasoning or "unverifiable" in evf7.reasoning

    def test_invariants(self):
        cbom = _make_cbom(cbom_ref="cbom-invalid-01", all_inputs_validated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        _assert_common_invariants(result, "cbom-invalid-01")


class TestNonDeployableUnmitigatedInversion:
    def test_non_deployable_tier(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.tier == "NON_DEPLOYABLE"

    def test_blocking_conditions_populated(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert len(result.blocking_conditions) > 0

    def test_evf7_outcome_is_fail(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf7 = next(t for t in result.criterion_traces if t.criterion_id == "EVF-7")
        assert evf7.outcome == "FAIL"

    def test_evf7_reasoning_mentions_inversion(self):
        cbom = _make_cbom(incentive_inversion_detected=True, inversion_mitigated=False)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf7 = next(t for t in result.criterion_traces if t.criterion_id == "EVF-7")
        assert "inversion" in evf7.reasoning.lower()

    def test_invariants(self):
        cbom = _make_cbom(
            cbom_ref="cbom-inversion-01",
            incentive_inversion_detected=True,
            inversion_mitigated=False,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        _assert_common_invariants(result, "cbom-inversion-01")


class TestNonDeployableNullInput:
    def test_none_produces_non_deployable(self):
        result = DeployabilityClassificationEngine.evaluate(None)
        assert result.tier == "NON_DEPLOYABLE"

    def test_none_blocking_conditions_populated(self):
        result = DeployabilityClassificationEngine.evaluate(None)
        assert len(result.blocking_conditions) > 0

    def test_none_cbom_ref_empty(self):
        result = DeployabilityClassificationEngine.evaluate(None)
        assert result.cbom_ref == ""

    def test_none_all_criteria_fail(self):
        result = DeployabilityClassificationEngine.evaluate(None)
        for trace in result.criterion_traces:
            assert trace.outcome == "FAIL", (
                f"{trace.criterion_id} should FAIL on null input"
            )

    def test_none_eight_traces_present(self):
        result = DeployabilityClassificationEngine.evaluate(None)
        assert len(result.criterion_traces) == 8

    def test_none_temporal_context_present(self):
        result = DeployabilityClassificationEngine.evaluate(None)
        assert result.evaluated_at
        assert result.temporal_context


class TestNonDeployableEmptyCbomRef:
    @pytest.mark.parametrize("bad_ref", ["", "   ", "\t"])
    def test_empty_ref_produces_non_deployable(self, bad_ref: str):
        cbom = _make_cbom(cbom_ref=bad_ref)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.tier == "NON_DEPLOYABLE"

    @pytest.mark.parametrize("bad_ref", ["", "   "])
    def test_empty_ref_blocking_conditions_populated(self, bad_ref: str):
        cbom = _make_cbom(cbom_ref=bad_ref)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert len(result.blocking_conditions) > 0

    @pytest.mark.parametrize("bad_ref", ["", "   "])
    def test_empty_ref_cbom_ref_is_empty_string(self, bad_ref: str):
        cbom = _make_cbom(cbom_ref=bad_ref)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.cbom_ref == ""

    @pytest.mark.parametrize("bad_ref", ["", "   "])
    def test_empty_ref_all_criteria_fail(self, bad_ref: str):
        cbom = _make_cbom(cbom_ref=bad_ref)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        for trace in result.criterion_traces:
            assert trace.outcome == "FAIL"


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_identical_cbom_produces_identical_tier(self):
        cbom = _make_cbom(cbom_ref="det-001")
        r1 = DeployabilityClassificationEngine.evaluate(cbom)
        r2 = DeployabilityClassificationEngine.evaluate(cbom)
        assert r1.tier == r2.tier

    def test_identical_cbom_produces_identical_traces(self):
        cbom = _make_cbom(cbom_ref="det-002")
        r1 = DeployabilityClassificationEngine.evaluate(cbom)
        r2 = DeployabilityClassificationEngine.evaluate(cbom)
        for t1, t2 in zip(r1.criterion_traces, r2.criterion_traces):
            assert t1.criterion_id == t2.criterion_id
            assert t1.outcome == t2.outcome
            assert t1.reasoning == t2.reasoning

    def test_identical_cbom_produces_identical_blocking(self):
        cbom = _make_cbom(all_inputs_validated=False)
        r1 = DeployabilityClassificationEngine.evaluate(cbom)
        r2 = DeployabilityClassificationEngine.evaluate(cbom)
        assert r1.blocking_conditions == r2.blocking_conditions


# ---------------------------------------------------------------------------
# CriterionTrace structural tests
# ---------------------------------------------------------------------------

class TestCriterionTraceStructure:
    def test_all_eight_ids_present_on_deployable(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        ids = [t.criterion_id for t in result.criterion_traces]
        assert ids == list(_EXPECTED_CRITERION_IDS)

    def test_criterion_trace_is_frozen(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        trace = result.criterion_traces[0]
        with pytest.raises((AttributeError, TypeError)):
            trace.outcome = "FAIL"  # type: ignore[misc]

    def test_all_descriptions_non_empty(self):
        result = DeployabilityClassificationEngine.evaluate(_make_cbom())
        for trace in result.criterion_traces:
            assert trace.criterion_description.strip(), (
                f"{trace.criterion_id} criterion_description must not be blank"
            )
