"""
WQ-UNI-104 — ISO 42001 A.8.4 AI System Lifecycle Documentation.

Comprehensive test suite for runtime/lifecycle/.
Covers schema construction, engine behaviour with populated and empty
registries, gap detection, immutability, and propagation of model metadata.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.controls.registry import ControlRegistry
from src.protocols.runtime.controls.schema import Control, ControlType
from src.protocols.runtime.lifecycle.engine import LifecycleDocumentationEngine
from src.protocols.runtime.lifecycle.schema import (
    LifecycleDocumentationArtifact,
    LifecyclePhase,
    PhaseControlMapping,
)
from src.protocols.runtime.model_inventory.schema import ModelRecord, ModelStatus, RiskTier

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ISO_REF = "ISO-42001-A.8.4"
_GAP_ID = "GAP-014-003"


def _make_model(model_id: str = "test/model-v1") -> ModelRecord:
    return ModelRecord(
        model_id=model_id,
        name="Test Model",
        provider="test-provider",
        version="1.0.0",
        registered_at="2026-01-01T00:00:00Z",
        risk_tier=RiskTier.HIGH,
        frameworks=["ISO-42001"],
        status=ModelStatus.ACTIVE,
    )


def _make_control(control_id: str, refs: list[str]) -> Control:
    return Control(
        control_id=control_id,
        name=f"Control {control_id}",
        framework_refs=refs,
        control_type=ControlType.DIRECTIVE,
    )


def _registry_with_iso_controls(*control_ids: str) -> ControlRegistry:
    """Return a registry populated with controls referencing ISO-42001-A.8.4."""
    registry = ControlRegistry()
    for cid in control_ids:
        registry.register(_make_control(cid, [_ISO_REF]))
    return registry


def _empty_registry() -> ControlRegistry:
    return ControlRegistry()


# ---------------------------------------------------------------------------
# 1. LifecyclePhase enum completeness
# ---------------------------------------------------------------------------


class TestLifecyclePhaseEnum:
    def test_has_exactly_five_values(self):
        assert len(LifecyclePhase) == 5

    def test_design_member_exists(self):
        assert LifecyclePhase.DESIGN is not None

    def test_development_member_exists(self):
        assert LifecyclePhase.DEVELOPMENT is not None

    def test_deployment_member_exists(self):
        assert LifecyclePhase.DEPLOYMENT is not None

    def test_operation_member_exists(self):
        assert LifecyclePhase.OPERATION is not None

    def test_decommission_member_exists(self):
        assert LifecyclePhase.DECOMMISSION is not None

    def test_phase_values_are_strings(self):
        for phase in LifecyclePhase:
            assert isinstance(phase.value, str)


# ---------------------------------------------------------------------------
# 2. PhaseControlMapping schema construction
# ---------------------------------------------------------------------------


class TestPhaseControlMappingSchema:
    def test_construction_succeeds(self):
        mapping = PhaseControlMapping(
            phase=LifecyclePhase.OPERATION,
            ucl_control_ids=["ctrl-001"],
            iso_42001_refs=[_ISO_REF],
            coverage_status="covered",
        )
        assert mapping.phase == LifecyclePhase.OPERATION

    def test_ucl_control_ids_stored(self):
        mapping = PhaseControlMapping(
            phase=LifecyclePhase.DESIGN,
            ucl_control_ids=["ctrl-a", "ctrl-b"],
            iso_42001_refs=[_ISO_REF],
            coverage_status="gap",
        )
        assert mapping.ucl_control_ids == ["ctrl-a", "ctrl-b"]

    def test_iso_refs_stored(self):
        mapping = PhaseControlMapping(
            phase=LifecyclePhase.DEPLOYMENT,
            ucl_control_ids=[],
            iso_42001_refs=[_ISO_REF],
            coverage_status="covered",
        )
        assert _ISO_REF in mapping.iso_42001_refs

    def test_frozen_immutable(self):
        mapping = PhaseControlMapping(
            phase=LifecyclePhase.OPERATION,
            ucl_control_ids=[],
            iso_42001_refs=[_ISO_REF],
            coverage_status="covered",
        )
        with pytest.raises((dataclasses.FrozenInstanceError, AttributeError)):
            mapping.coverage_status = "gap"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 3. LifecycleDocumentationArtifact schema construction
# ---------------------------------------------------------------------------


class TestLifecycleDocumentationArtifactSchema:
    def _sample_mapping(self, phase: LifecyclePhase) -> PhaseControlMapping:
        return PhaseControlMapping(
            phase=phase,
            ucl_control_ids=[],
            iso_42001_refs=[_ISO_REF],
            coverage_status="covered",
        )

    def test_construction_succeeds(self):
        artifact = LifecycleDocumentationArtifact(
            model_id="m1",
            generated_at="2026-01-01T00:00:00Z",
            phase_mappings=[self._sample_mapping(LifecyclePhase.OPERATION)],
            gap_ids=[],
        )
        assert artifact.model_id == "m1"

    def test_frozen_immutable(self):
        artifact = LifecycleDocumentationArtifact(
            model_id="m1",
            generated_at="2026-01-01T00:00:00Z",
            phase_mappings=[],
            gap_ids=[],
        )
        with pytest.raises((dataclasses.FrozenInstanceError, AttributeError)):
            artifact.model_id = "changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 4. Engine — empty registry (all phases should be "gap")
# ---------------------------------------------------------------------------


class TestEngineEmptyRegistry:
    def setup_method(self):
        engine = LifecycleDocumentationEngine(_empty_registry())
        self.artifact = engine.document(_make_model())

    def test_all_phases_present(self):
        phases_found = {m.phase for m in self.artifact.phase_mappings}
        assert phases_found == set(LifecyclePhase)

    def test_exactly_five_mappings(self):
        assert len(self.artifact.phase_mappings) == 5

    def test_all_phases_marked_gap(self):
        for mapping in self.artifact.phase_mappings:
            assert mapping.coverage_status == "gap"

    def test_gap_014_003_in_gap_ids(self):
        assert _GAP_ID in self.artifact.gap_ids

    def test_model_id_propagated(self):
        assert self.artifact.model_id == "test/model-v1"

    def test_generated_at_is_iso8601(self):
        # Must parse without raising
        dt = datetime.strptime(self.artifact.generated_at, "%Y-%m-%dT%H:%M:%SZ")
        assert dt.year >= 2026


# ---------------------------------------------------------------------------
# 5. Engine — registry with ISO-42001-A.8.4 controls (OPERATION covered)
# ---------------------------------------------------------------------------


class TestEngineWithIsoControls:
    def setup_method(self):
        registry = _registry_with_iso_controls("ctrl-op-001", "ctrl-op-002")
        engine = LifecycleDocumentationEngine(registry)
        self.artifact = engine.document(_make_model("prod/model-v2"))

    def test_all_phases_present(self):
        phases_found = {m.phase for m in self.artifact.phase_mappings}
        assert phases_found == set(LifecyclePhase)

    def test_operation_phase_covered(self):
        op = next(
            m for m in self.artifact.phase_mappings
            if m.phase == LifecyclePhase.OPERATION
        )
        assert op.coverage_status == "covered"

    def test_operation_ucl_ids_populated(self):
        op = next(
            m for m in self.artifact.phase_mappings
            if m.phase == LifecyclePhase.OPERATION
        )
        assert "ctrl-op-001" in op.ucl_control_ids
        assert "ctrl-op-002" in op.ucl_control_ids

    def test_no_gap_ids_when_all_covered(self):
        # When controls cover all phases equally, GAP-014-003 should not appear
        # (design/development are also "covered" when registry is non-empty)
        assert _GAP_ID not in self.artifact.gap_ids

    def test_iso_refs_present_in_all_mappings(self):
        for mapping in self.artifact.phase_mappings:
            assert _ISO_REF in mapping.iso_42001_refs

    def test_model_id_propagated(self):
        assert self.artifact.model_id == "prod/model-v2"


# ---------------------------------------------------------------------------
# 6. Engine — controls present only for non-early phases (simulated via
#    assess_phase_coverage logic); early phases without coverage → GAP-014-003
#
#    Since list_by_framework returns all ISO-42001-A.8.4 controls regardless
#    of phase, "no controls for early phases" is modelled by an empty registry
#    or a registry where no controls carry the ISO-42001-A.8.4 ref.
# ---------------------------------------------------------------------------


class TestEngineGapDetection:
    def test_gap_014_003_absent_when_controls_exist(self):
        """If ANY ISO-42001-A.8.4 controls exist, all phases are 'covered'."""
        registry = _registry_with_iso_controls("ctrl-x")
        engine = LifecycleDocumentationEngine(registry)
        artifact = engine.document(_make_model())
        assert _GAP_ID not in artifact.gap_ids

    def test_gap_014_003_present_when_no_controls(self):
        engine = LifecycleDocumentationEngine(_empty_registry())
        artifact = engine.document(_make_model())
        assert _GAP_ID in artifact.gap_ids

    def test_design_phase_gap_when_empty_registry(self):
        engine = LifecycleDocumentationEngine(_empty_registry())
        artifact = engine.document(_make_model())
        design = next(
            m for m in artifact.phase_mappings if m.phase == LifecyclePhase.DESIGN
        )
        assert design.coverage_status == "gap"

    def test_development_phase_gap_when_empty_registry(self):
        engine = LifecycleDocumentationEngine(_empty_registry())
        artifact = engine.document(_make_model())
        dev = next(
            m for m in artifact.phase_mappings
            if m.phase == LifecyclePhase.DEVELOPMENT
        )
        assert dev.coverage_status == "gap"

    def test_registry_with_non_iso_control_does_not_cover(self):
        """Controls that do NOT reference ISO-42001-A.8.4 must not affect coverage."""
        registry = ControlRegistry()
        registry.register(
            _make_control("ctrl-unrelated", ["SOC2-CC6.1", "NIST-RMF"])
        )
        engine = LifecycleDocumentationEngine(registry)
        artifact = engine.document(_make_model())
        # No ISO-42001-A.8.4 controls → all phases gap
        for mapping in artifact.phase_mappings:
            assert mapping.coverage_status == "gap"
        assert _GAP_ID in artifact.gap_ids


# ---------------------------------------------------------------------------
# 7. assess_phase_coverage helper
# ---------------------------------------------------------------------------


class TestAssessPhaseCoverage:
    def _engine(self) -> LifecycleDocumentationEngine:
        return LifecycleDocumentationEngine(_empty_registry())

    def test_returns_covered_with_controls(self):
        engine = self._engine()
        controls = [_make_control("c1", [_ISO_REF])]
        assert engine.assess_phase_coverage(LifecyclePhase.OPERATION, controls) == "covered"

    def test_returns_gap_with_empty_controls(self):
        engine = self._engine()
        assert engine.assess_phase_coverage(LifecyclePhase.DESIGN, []) == "gap"

    def test_works_for_all_phases(self):
        engine = self._engine()
        controls = [_make_control("c1", [_ISO_REF])]
        for phase in LifecyclePhase:
            result = engine.assess_phase_coverage(phase, controls)
            assert result == "covered"

    def test_returns_gap_for_all_phases_when_empty(self):
        engine = self._engine()
        for phase in LifecyclePhase:
            result = engine.assess_phase_coverage(phase, [])
            assert result == "gap"


# ---------------------------------------------------------------------------
# 8. Constructor validation
# ---------------------------------------------------------------------------


class TestEngineConstructor:
    def test_none_registry_raises(self):
        with pytest.raises((ValueError, TypeError)):
            LifecycleDocumentationEngine(None)  # type: ignore[arg-type]
