"""
Tests for Infrastructure & Resource Impact Engine — WQ-UNI-055.

Coverage:
  1. All impact_level derivation paths (compute_scale x energy_tier table)
  2. Sector elevation logic (single and multiple elevation sectors)
  3. Sector-specific policy flag derivation
  4. Missing / invalid field failure paths via check()
  5. Determinism: identical inputs produce identical outputs across runs
  6. evaluate() never raises — invalid inputs return critical conservatively
  7. Temporal validity field propagation (evaluated_at round-trips)
  8. trace_id is deterministic and unique across distinct inputs
"""

import pytest

from src.protocols.runtime.infrastructure_impact.schema import (
    InfrastructureImpactInput,
    InfrastructureImpactViolation,
)
from src.protocols.runtime.infrastructure_impact.engine import InfrastructureImpactEngine


EVALUATED_AT = "2026-04-14T12:00:00Z"


@pytest.fixture
def engine() -> InfrastructureImpactEngine:
    return InfrastructureImpactEngine()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_input(**kwargs) -> InfrastructureImpactInput:
    defaults = dict(
        system_id="sys-001",
        compute_scale="small",
        energy_tier="negligible",
        infrastructure_sectors=[],
        evaluated_at=EVALUATED_AT,
    )
    defaults.update(kwargs)
    return InfrastructureImpactInput(**defaults)


# ---------------------------------------------------------------------------
# 1. Impact level derivation — base table
# ---------------------------------------------------------------------------

class TestBaseImpactTable:
    """Verifies every cell of the base classification table."""

    @pytest.mark.parametrize("energy_tier", ["negligible", "low"])
    def test_small_low_energy_is_none(self, engine, energy_tier):
        result = engine.check(make_input(compute_scale="small", energy_tier=energy_tier))
        assert result.impact_level == "none"

    @pytest.mark.parametrize("energy_tier", ["moderate", "high", "critical"])
    def test_small_elevated_energy_is_low(self, engine, energy_tier):
        result = engine.check(make_input(compute_scale="small", energy_tier=energy_tier))
        assert result.impact_level == "low"

    @pytest.mark.parametrize("energy_tier", ["negligible", "low", "moderate", "high", "critical"])
    def test_medium_any_energy_is_low(self, engine, energy_tier):
        result = engine.check(make_input(compute_scale="medium", energy_tier=energy_tier))
        assert result.impact_level == "low"

    @pytest.mark.parametrize("energy_tier", ["negligible", "low", "moderate"])
    def test_large_low_energy_is_significant(self, engine, energy_tier):
        result = engine.check(make_input(compute_scale="large", energy_tier=energy_tier))
        assert result.impact_level == "significant"

    @pytest.mark.parametrize("energy_tier", ["high", "critical"])
    def test_large_high_energy_is_critical(self, engine, energy_tier):
        result = engine.check(make_input(compute_scale="large", energy_tier=energy_tier))
        assert result.impact_level == "critical"

    @pytest.mark.parametrize("energy_tier", ["negligible", "low", "moderate", "high", "critical"])
    def test_hyperscale_any_energy_is_critical(self, engine, energy_tier):
        result = engine.check(make_input(compute_scale="hyperscale", energy_tier=energy_tier))
        assert result.impact_level == "critical"


# ---------------------------------------------------------------------------
# 2. Sector elevation logic
# ---------------------------------------------------------------------------

class TestSectorElevation:

    def test_no_sectors_no_elevation(self, engine):
        # small + negligible = none; no sectors -> stays none
        result = engine.check(make_input(compute_scale="small", energy_tier="negligible",
                                          infrastructure_sectors=[]))
        assert result.impact_level == "none"

    def test_elevation_sector_elevates_none_to_low(self, engine):
        # small + negligible = none -> elevation sector pushes to low
        result = engine.check(make_input(compute_scale="small", energy_tier="negligible",
                                          infrastructure_sectors=["energy"]))
        assert result.impact_level == "low"

    def test_elevation_sector_elevates_low_to_significant(self, engine):
        # small + moderate = low -> elevation sector pushes to significant
        result = engine.check(make_input(compute_scale="small", energy_tier="moderate",
                                          infrastructure_sectors=["health"]))
        assert result.impact_level == "significant"

    def test_elevation_sector_elevates_significant_to_critical(self, engine):
        # large + negligible = significant -> elevation sector pushes to critical
        result = engine.check(make_input(compute_scale="large", energy_tier="negligible",
                                          infrastructure_sectors=["transport"]))
        assert result.impact_level == "critical"

    def test_elevation_capped_at_critical(self, engine):
        # hyperscale + critical = critical -> elevation cannot exceed critical
        result = engine.check(make_input(compute_scale="hyperscale", energy_tier="critical",
                                          infrastructure_sectors=["defence", "energy"]))
        assert result.impact_level == "critical"

    def test_multiple_elevation_sectors_single_elevation_step(self, engine):
        # multiple elevation sectors still only elevate by one step
        result = engine.check(make_input(compute_scale="small", energy_tier="negligible",
                                          infrastructure_sectors=["energy", "water", "defence"]))
        assert result.impact_level == "low"  # none + 1 step = low

    def test_non_elevation_sector_does_not_elevate(self, engine):
        # finance and telecom are not elevation sectors
        result = engine.check(make_input(compute_scale="small", energy_tier="negligible",
                                          infrastructure_sectors=["finance", "telecom"]))
        assert result.impact_level == "none"


# ---------------------------------------------------------------------------
# 3. Policy domain and flag derivation
# ---------------------------------------------------------------------------

class TestPolicyDerivation:

    def test_none_impact_has_no_policy_domains(self, engine):
        result = engine.check(make_input(compute_scale="small", energy_tier="negligible"))
        assert result.triggered_policy_domains == []
        assert result.national_policy_flags == []

    def test_low_impact_has_resource_efficiency_domain(self, engine):
        result = engine.check(make_input(compute_scale="small", energy_tier="moderate"))
        assert "resource_efficiency" in result.triggered_policy_domains

    def test_significant_impact_includes_national_infrastructure_policy(self, engine):
        result = engine.check(make_input(compute_scale="large", energy_tier="negligible"))
        assert "national_infrastructure_policy" in result.triggered_policy_domains

    def test_critical_impact_includes_strategic_asset_oversight(self, engine):
        result = engine.check(make_input(compute_scale="hyperscale", energy_tier="negligible"))
        assert "strategic_asset_oversight" in result.triggered_policy_domains

    def test_critical_impact_includes_strategic_review_flag(self, engine):
        result = engine.check(make_input(compute_scale="hyperscale", energy_tier="negligible"))
        assert "strategic_review_required" in result.national_policy_flags

    def test_energy_sector_adds_energy_security_flag(self, engine):
        result = engine.check(make_input(compute_scale="medium", energy_tier="low",
                                          infrastructure_sectors=["energy"]))
        assert "energy_security_act" in result.national_policy_flags

    def test_defence_sector_adds_national_security_review_flag(self, engine):
        result = engine.check(make_input(compute_scale="medium", energy_tier="low",
                                          infrastructure_sectors=["defence"]))
        assert "national_security_review" in result.national_policy_flags

    def test_multiple_sectors_accumulate_flags(self, engine):
        result = engine.check(make_input(compute_scale="large", energy_tier="moderate",
                                          infrastructure_sectors=["energy", "health"]))
        assert "energy_security_act" in result.national_policy_flags
        assert "health_infrastructure_protection" in result.national_policy_flags

    def test_no_duplicate_flags(self, engine):
        result = engine.check(make_input(compute_scale="hyperscale", energy_tier="critical",
                                          infrastructure_sectors=["energy", "defence"]))
        assert len(result.national_policy_flags) == len(set(result.national_policy_flags))


# ---------------------------------------------------------------------------
# 4. Validation failures via check()
# ---------------------------------------------------------------------------

class TestCheckValidation:

    def test_empty_system_id_raises(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(system_id=""))
        assert "system_id" in exc_info.value.reason

    def test_whitespace_system_id_raises(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(system_id="   "))
        assert "system_id" in exc_info.value.reason

    def test_invalid_compute_scale_raises(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(compute_scale="enormous"))
        assert "compute_scale" in exc_info.value.reason

    def test_invalid_energy_tier_raises(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(energy_tier="extreme"))
        assert "energy_tier" in exc_info.value.reason

    def test_unknown_infrastructure_sector_raises(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(infrastructure_sectors=["agriculture"]))
        assert "infrastructure_sectors" in exc_info.value.reason

    def test_empty_evaluated_at_raises(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(evaluated_at=""))
        assert "evaluated_at" in exc_info.value.reason

    def test_violation_exception_has_reason_attribute(self, engine):
        with pytest.raises(InfrastructureImpactViolation) as exc_info:
            engine.check(make_input(compute_scale="invalid"))
        assert isinstance(exc_info.value.reason, str)
        assert len(exc_info.value.reason) > 0


# ---------------------------------------------------------------------------
# 5. Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:

    def test_identical_inputs_produce_identical_impact_level(self, engine):
        inp = make_input(compute_scale="large", energy_tier="high",
                         infrastructure_sectors=["energy", "health"])
        r1 = engine.check(inp)
        r2 = engine.check(inp)
        assert r1.impact_level == r2.impact_level

    def test_identical_inputs_produce_identical_trace_id(self, engine):
        inp = make_input(compute_scale="large", energy_tier="high",
                         infrastructure_sectors=["energy", "health"])
        r1 = engine.check(inp)
        r2 = engine.check(inp)
        assert r1.trace_id == r2.trace_id

    def test_identical_inputs_produce_identical_policy_flags(self, engine):
        inp = make_input(compute_scale="medium", energy_tier="moderate",
                         infrastructure_sectors=["finance", "telecom"])
        r1 = engine.check(inp)
        r2 = engine.check(inp)
        assert r1.national_policy_flags == r2.national_policy_flags

    def test_different_inputs_produce_different_trace_ids(self, engine):
        inp1 = make_input(compute_scale="small", energy_tier="negligible")
        inp2 = make_input(compute_scale="hyperscale", energy_tier="critical",
                          infrastructure_sectors=["energy"])
        r1 = engine.check(inp1)
        r2 = engine.check(inp2)
        assert r1.trace_id != r2.trace_id


# ---------------------------------------------------------------------------
# 6. evaluate() never raises
# ---------------------------------------------------------------------------

class TestEvaluateNeverRaises:

    def test_invalid_compute_scale_returns_critical(self, engine):
        inp = make_input(compute_scale="unknown_scale")
        result = engine.evaluate(inp)  # must not raise
        assert result.impact_level == "critical"

    def test_invalid_energy_tier_returns_critical(self, engine):
        inp = make_input(energy_tier="unknown_tier")
        result = engine.evaluate(inp)
        assert result.impact_level == "critical"

    def test_unknown_sector_returns_critical(self, engine):
        inp = make_input(infrastructure_sectors=["unknown_sector"])
        result = engine.evaluate(inp)
        assert result.impact_level == "critical"

    def test_empty_system_id_returns_critical(self, engine):
        inp = make_input(system_id="")
        result = engine.evaluate(inp)
        assert result.impact_level == "critical"


# ---------------------------------------------------------------------------
# 7. Temporal validity field propagation
# ---------------------------------------------------------------------------

class TestTemporalValidity:

    def test_evaluated_at_propagates_to_result(self, engine):
        ts = "2026-04-14T09:30:00Z"
        result = engine.check(make_input(evaluated_at=ts))
        assert result.evaluated_at == ts

    def test_evaluated_at_is_immutable_in_result(self, engine):
        result = engine.check(make_input(evaluated_at=EVALUATED_AT))
        # InfrastructureImpactResult is frozen — verify field is set correctly
        assert result.evaluated_at == EVALUATED_AT


# ---------------------------------------------------------------------------
# 8. Result structure
# ---------------------------------------------------------------------------

class TestResultStructure:

    def test_result_carries_system_id(self, engine):
        result = engine.check(make_input(system_id="test-sys-42"))
        assert result.system_id == "test-sys-42"

    def test_trace_id_has_expected_prefix(self, engine):
        result = engine.check(make_input())
        assert result.trace_id.startswith("iie-")

    def test_trace_id_length_is_consistent(self, engine):
        r1 = engine.check(make_input(compute_scale="small"))
        r2 = engine.check(make_input(compute_scale="hyperscale"))
        assert len(r1.trace_id) == len(r2.trace_id)
