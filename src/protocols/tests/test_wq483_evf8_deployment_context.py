"""
Tests for WQ-UNI-483: EVF-8 deployment context classification criterion.

Coverage:
REQ-483-001: DeploymentContract extended with SovereigntyMode enum + validation
REQ-483-002: CBOMOutput carries deployment_context field
REQ-483-003: EVF-8 criterion evaluates deployment context vs infrastructure mode
REQ-483-004: EVF-8 consults Pillar 5 topology registry (via pre-resolved field)
REQ-483-005: sovereignty_mode exposed in audit trail (CriterionTrace.reasoning)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.deployment.contract import (
    DeploymentContract,
    DeploymentMode,
    SovereigntyMode,
)
from src.protocols.runtime.deployment.classification_engine import (
    CriterionTrace,
    DeployabilityClassificationEngine,
)
from src.protocols.runtime.deployment.preflight_gate import CBOMOutput


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cbom(**overrides) -> CBOMOutput:
    defaults = dict(
        cbom_ref="test-cbom-483",
        all_inputs_validated=True,
        incentive_inversion_detected=False,
        inversion_mitigated=False,
        deployment_context=None,
        topology_supports_sovereignty=False,
    )
    defaults.update(overrides)
    return CBOMOutput(**defaults)


# ===========================================================================
# REQ-483-001: SovereigntyMode enum + DeploymentContract validation
# ===========================================================================

class TestSovereigntyModeEnum:
    def test_enum_values(self):
        assert SovereigntyMode.indigenous_sovereign.value == "indigenous_sovereign"
        assert SovereigntyMode.general_purpose.value == "general_purpose"
        assert SovereigntyMode.mixed.value == "mixed"

    def test_default_is_general_purpose(self):
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
        )
        assert c.sovereignty_mode == SovereigntyMode.general_purpose


class TestDeploymentContractSovereigntyValidation:
    def test_general_purpose_valid_no_extra_fields(self):
        """GENERAL_PURPOSE permits all — no sovereignty fields needed."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.general_purpose,
        )
        assert c.is_valid_for_mode() is True

    def test_indigenous_sovereign_requires_authority_id(self):
        """INDIGENOUS_SOVEREIGN requires indigenous_authority_id."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.indigenous_sovereign,
            cross_region_movement_allowed=False,
            permitted_regions=("NZ",),
            indigenous_authority_id=None,
        )
        assert c.is_valid_for_mode() is False

    def test_indigenous_sovereign_requires_constrained_regions(self):
        """INDIGENOUS_SOVEREIGN requires non-empty permitted_regions."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.indigenous_sovereign,
            cross_region_movement_allowed=False,
            permitted_regions=(),
            indigenous_authority_id="ida-nz-001",
        )
        assert c.is_valid_for_mode() is False

    def test_indigenous_sovereign_requires_no_cross_region(self):
        """INDIGENOUS_SOVEREIGN requires cross_region_movement_allowed=False."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.indigenous_sovereign,
            cross_region_movement_allowed=True,
            permitted_regions=("NZ",),
            indigenous_authority_id="ida-nz-001",
        )
        assert c.is_valid_for_mode() is False

    def test_indigenous_sovereign_valid(self):
        """INDIGENOUS_SOVEREIGN valid when all constraints satisfied."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.indigenous_sovereign,
            cross_region_movement_allowed=False,
            permitted_regions=("NZ",),
            indigenous_authority_id="ida-nz-001",
        )
        assert c.is_valid_for_mode() is True

    def test_mixed_requires_authority_id(self):
        """MIXED requires indigenous_authority_id."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.mixed,
            indigenous_authority_id=None,
        )
        assert c.is_valid_for_mode() is False

    def test_mixed_valid(self):
        """MIXED valid when authority_id present."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.mixed,
            indigenous_authority_id="ida-nz-001",
        )
        assert c.is_valid_for_mode() is True

    def test_to_dict_includes_sovereignty_fields(self):
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
            sovereignty_mode=SovereigntyMode.indigenous_sovereign,
            indigenous_authority_id="ida-nz-001",
            data_classification_level="oku",
        )
        d = c.to_dict()
        assert d["sovereignty_mode"] == "indigenous_sovereign"
        assert d["indigenous_authority_id"] == "ida-nz-001"
        assert d["data_classification_level"] == "oku"

    def test_existing_single_org_still_valid(self):
        """Existing contract patterns still work — no regression."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.single_org,
            org_isolation=False,
            data_separation=False,
            environment_scoped=True,
        )
        assert c.is_valid_for_mode() is True

    def test_existing_multi_org_still_valid(self):
        """Existing multi_org patterns still work — no regression."""
        c = DeploymentContract(
            deployment_mode=DeploymentMode.multi_org,
            org_isolation=True,
            data_separation=True,
            environment_scoped=True,
        )
        assert c.is_valid_for_mode() is True


# ===========================================================================
# REQ-483-002: CBOMOutput carries deployment_context field
# ===========================================================================

class TestCBOMOutputDeploymentContext:
    def test_default_context_is_none(self):
        """deployment_context defaults to None (unclassified)."""
        cbom = _cbom()
        assert cbom.deployment_context is None

    def test_can_set_indigenous_sovereign(self):
        cbom = _cbom(deployment_context="indigenous_sovereign")
        assert cbom.deployment_context == "indigenous_sovereign"

    def test_can_set_general_purpose(self):
        cbom = _cbom(deployment_context="general_purpose")
        assert cbom.deployment_context == "general_purpose"

    def test_can_set_mixed(self):
        cbom = _cbom(deployment_context="mixed")
        assert cbom.deployment_context == "mixed"

    def test_topology_supports_defaults_false(self):
        cbom = _cbom()
        assert cbom.topology_supports_sovereignty is False

    def test_frozen_dataclass(self):
        """Confirm CBOMOutput remains frozen (immutable)."""
        cbom = _cbom(deployment_context="general_purpose")
        with pytest.raises(Exception):
            cbom.deployment_context = "mixed"  # type: ignore[misc]


# ===========================================================================
# REQ-483-003 / REQ-483-004: EVF-8 criterion evaluation
# ===========================================================================

class TestEVF8Criterion:
    def test_evf8_present_in_criteria_list(self):
        """EVF-8 is listed in _EVF_CRITERIA."""
        from src.protocols.runtime.deployment.classification_engine import _EVF_CRITERIA
        ids = [cid for cid, _ in _EVF_CRITERIA]
        assert "EVF-8" in ids
        assert len(ids) == 8

    def test_general_purpose_passes(self):
        """GENERAL_PURPOSE permits all topologies."""
        cbom = _cbom(deployment_context="general_purpose")
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "PASS"

    def test_indigenous_sovereign_with_support_passes(self):
        """INDIGENOUS_SOVEREIGN + topology support = PASS."""
        cbom = _cbom(
            deployment_context="indigenous_sovereign",
            topology_supports_sovereignty=True,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "PASS"

    def test_indigenous_sovereign_without_support_constrained(self):
        """INDIGENOUS_SOVEREIGN without topology support = CONSTRAINED."""
        cbom = _cbom(
            deployment_context="indigenous_sovereign",
            topology_supports_sovereignty=False,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "CONSTRAINED"
        assert result.tier == "CONSTRAINED"

    def test_mixed_with_support_passes(self):
        """MIXED + topology support = PASS."""
        cbom = _cbom(
            deployment_context="mixed",
            topology_supports_sovereignty=True,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "PASS"

    def test_mixed_without_support_constrained(self):
        """MIXED without topology support = CONSTRAINED (stricter threshold)."""
        cbom = _cbom(
            deployment_context="mixed",
            topology_supports_sovereignty=False,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "CONSTRAINED"

    def test_unclassified_fails(self):
        """None/deployment_context not set = FAIL (fail-closed)."""
        cbom = _cbom(deployment_context=None)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "FAIL"
        assert result.tier == "NON_DEPLOYABLE"

    def test_unknown_mode_fails(self):
        """Unrecognised sovereignty mode = FAIL (fail-closed)."""
        cbom = _cbom(deployment_context="unknown_mode")
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert evf8.outcome == "FAIL"

    def test_general_purpose_tier_deployable(self):
        """GENERAL_PURPOSE results in overall DEPLOYABLE."""
        cbom = _cbom(deployment_context="general_purpose")
        result = DeployabilityClassificationEngine.evaluate(cbom)
        assert result.tier == "DEPLOYABLE"


# ===========================================================================
# REQ-483-005: sovereignty_mode in audit trail (CriterionTrace.reasoning)
# ===========================================================================

class TestEVF8AuditTrail:
    def test_reasoning_contains_sovereignty_mode(self):
        """EVF-8 CriterionTrace.reasoning includes sovereignty_mode."""
        cbom = _cbom(
            deployment_context="indigenous_sovereign",
            topology_supports_sovereignty=False,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert "sovereignty_mode=indigenous_sovereign" in evf8.reasoning

    def test_reasoning_contains_topology_support_status(self):
        """EVF-8 reasoning includes topology_supports_sovereignty status."""
        cbom = _cbom(
            deployment_context="mixed",
            topology_supports_sovereignty=False,
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert "topology_supports_sovereignty=False" in evf8.reasoning

    def test_reasoning_contains_deployment_context(self):
        """EVF-8 reasoning includes deployment_context value."""
        cbom = _cbom(
            deployment_context="general_purpose",
        )
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert "general_purpose" in evf8.reasoning

    def test_fail_reasoning_explains_unclassified(self):
        """FAIL reasoning for unclassified context explains why."""
        cbom = _cbom(deployment_context=None)
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf8 = [t for t in result.criterion_traces if t.criterion_id == "EVF-8"][0]
        assert "unclassified" in evf8.reasoning.lower()


# ===========================================================================
# Fast-path traces include EVF-8
# ===========================================================================

class TestEVF8FastPath:
    def test_null_input_includes_evf8(self):
        """Null input fast-path includes EVF-8 criterion trace."""
        result = DeployabilityClassificationEngine.evaluate(None)
        evf_ids = [t.criterion_id for t in result.criterion_traces]
        assert "EVF-8" in evf_ids
        assert len(evf_ids) == 8

    def test_empty_ref_includes_evf8(self):
        """Empty cbom_ref fast-path includes EVF-8."""
        cbom = _cbom(cbom_ref="")
        result = DeployabilityClassificationEngine.evaluate(cbom)
        evf_ids = [t.criterion_id for t in result.criterion_traces]
        assert "EVF-8" in evf_ids
        assert len(evf_ids) == 8
