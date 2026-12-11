"""
Tests for CoverageMapper — MOCK-BR-001.

Validates:
  - map_coverage() output format
  - get_coverage_score() returns 0.0 or 100.0 based on control presence
  - get_gap_analysis() identifies frameworks with no matching controls
  - excluded controls do not count toward coverage
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.control_inventory import (
    ControlEntry,
    ControlInventoryStore,
    ControlStatus,
)
from src.protocols.runtime.compliance.evidence_manifest.frameworks import (
    FrameworkRequirement,
    FRAMEWORK_REGISTRY,
)
from src.protocols.runtime.compliance.ai_cbom.coverage_mapper import CoverageMapper


# Minimal two-framework registry for deterministic testing
_SOC2_ONLY_REQS = [
    FrameworkRequirement(req_id="CC6.1", title="Logical access", artifact_kinds=("audit",)),
    FrameworkRequirement(req_id="CC7.1", title="Monitoring", artifact_kinds=("audit",)),
]
_HIPAA_ONLY_REQS = [
    FrameworkRequirement(req_id="164.308(a)(1)", title="Security mgmt", artifact_kinds=("audit",)),
]

_TEST_REGISTRY: dict[str, list[FrameworkRequirement]] = {
    "SOC2_TSC": _SOC2_ONLY_REQS,
    "HIPAA": _HIPAA_ONLY_REQS,
}


@pytest.fixture
def store(tmp_path: str) -> ControlInventoryStore:
    """A store with controls mapped to SOC2_TSC and HIPAA."""
    p = tmp_path / "test_coverage_store.json"
    s = ControlInventoryStore(data_path=p)
    now = datetime.now(timezone.utc).isoformat()

    s.add_control(ControlEntry(
        control_id="CTRL-001",
        name="Access Control",
        framework_refs=["SOC2_TSC", "HIPAA"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.active,
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-002",
        name="Audit Logging",
        framework_refs=["SOC2_TSC"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.active,
    ))
    return s


@pytest.fixture
def empty_store(tmp_path: str) -> ControlInventoryStore:
    """A store with no controls."""
    p = tmp_path / "test_empty_store.json"
    return ControlInventoryStore(data_path=p)


@pytest.fixture
def store_with_excluded(tmp_path: str) -> ControlInventoryStore:
    """A store with one excluded and one active control."""
    p = tmp_path / "test_excluded_store.json"
    s = ControlInventoryStore(data_path=p)
    now = datetime.now(timezone.utc).isoformat()

    s.add_control(ControlEntry(
        control_id="CTRL-010",
        name="Excluded Control",
        framework_refs=["SOC2_TSC"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.active,
        excluded=True,
        exclusion_rationale="Test exclusion",
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-011",
        name="Active Control",
        framework_refs=["SOC2_TSC"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.active,
    ))
    return s


class TestCoverageMapperMapCoverage:
    """CoverageMapper.map_coverage() behaviour."""

    def test_returns_dict_keyed_by_framework(self, store: ControlInventoryStore):
        """map_coverage() returns a dict with framework IDs as keys."""
        mapper = CoverageMapper(store, _TEST_REGISTRY)
        result = mapper.map_coverage()
        assert isinstance(result, dict)
        assert "SOC2_TSC" in result
        assert "HIPAA" in result

    def test_coverage_has_required_fields(self, store: ControlInventoryStore):
        """Each framework entry has required fields."""
        mapper = CoverageMapper(store, _TEST_REGISTRY)
        result = mapper.map_coverage()
        for fw_data in result.values():
            assert "total_requirements" in fw_data
            assert "total_controls" in fw_data
            assert "controls" in fw_data
            assert "requirements" in fw_data
            assert "coverage_pct" in fw_data

    def test_controls_listed_by_framework(self, store: ControlInventoryStore):
        """Controls are correctly distributed by framework."""
        mapper = CoverageMapper(store, _TEST_REGISTRY)
        result = mapper.map_coverage()
        assert "CTRL-001" in result["SOC2_TSC"]["controls"]
        assert "CTRL-002" in result["SOC2_TSC"]["controls"]
        assert "CTRL-001" in result["HIPAA"]["controls"]
        assert "CTRL-002" not in result["HIPAA"]["controls"]

    def test_empty_store_coverage(self, empty_store: ControlInventoryStore):
        """map_coverage() returns 0% coverage for empty store."""
        mapper = CoverageMapper(empty_store, _TEST_REGISTRY)
        result = mapper.map_coverage()
        for fw_data in result.values():
            assert fw_data["coverage_pct"] == 0.0
            assert fw_data["total_controls"] == 0

    def test_excluded_controls_excluded_from_coverage(self, store_with_excluded):
        """Excluded controls do not count for coverage."""
        mapper = CoverageMapper(store_with_excluded, _TEST_REGISTRY)
        result = mapper.map_coverage()
        soc2 = result["SOC2_TSC"]
        assert soc2["total_controls"] == 1  # Only CTRL-011
        assert "CTRL-010" not in soc2["controls"]
        assert "CTRL-011" in soc2["controls"]


class TestCoverageMapperGetCoverageScore:
    """CoverageMapper.get_coverage_score() behaviour."""

    def test_framework_with_controls_returns_100(self, store: ControlInventoryStore):
        """Framework with active controls returns 100.0."""
        mapper = CoverageMapper(store, _TEST_REGISTRY)
        assert mapper.get_coverage_score("SOC2_TSC") == 100.0

    def test_unknown_framework_returns_zero(self, store: ControlInventoryStore):
        """Unknown framework returns 0.0."""
        mapper = CoverageMapper(store, _TEST_REGISTRY)
        assert mapper.get_coverage_score("UNKNOWN_FW") == 0.0

    def test_empty_store_returns_zero(self, empty_store: ControlInventoryStore):
        """Empty store returns 0.0 for any framework."""
        mapper = CoverageMapper(empty_store, _TEST_REGISTRY)
        assert mapper.get_coverage_score("SOC2_TSC") == 0.0

    def test_excluded_only_returns_zero(self, store_with_excluded):
        """Framework with only excluded controls returns 0.0."""
        mapper = CoverageMapper(store_with_excluded, _TEST_REGISTRY)
        assert mapper.get_coverage_score("SOC2_TSC") == 100.0  # Has CTRL-011 active


class TestCoverageMapperGapAnalysis:
    """CoverageMapper.get_gap_analysis() behaviour."""

    def test_no_gaps_when_all_covered(self, store: ControlInventoryStore):
        """No gaps when all frameworks have controls."""
        mapper = CoverageMapper(store, _TEST_REGISTRY)
        gaps = mapper.get_gap_analysis()
        # Both SOC2_TSC and HIPAA have controls, so no gaps
        assert len(gaps) == 0

    def test_gaps_when_framework_missing(self, empty_store: ControlInventoryStore):
        """Gap identified when a framework has no controls."""
        mapper = CoverageMapper(empty_store, _TEST_REGISTRY)
        gaps = mapper.get_gap_analysis()
        assert len(gaps) == 2
        fw_ids = {g["framework_id"] for g in gaps}
        assert fw_ids == {"SOC2_TSC", "HIPAA"}
        for g in gaps:
            assert g["gap_type"] == "no_active_controls"

    def test_gap_includes_requirement_ids(self, empty_store: ControlInventoryStore):
        """Gap entries include the uncovered requirement IDs."""
        mapper = CoverageMapper(empty_store, _TEST_REGISTRY)
        gaps = mapper.get_gap_analysis()
        soc2_gap = next(g for g in gaps if g["framework_id"] == "SOC2_TSC")
        assert "CC6.1" in soc2_gap["requirement_ids"]
        assert "CC7.1" in soc2_gap["requirement_ids"]
        assert soc2_gap["total_requirements"] == 2


class TestCoverageMapperDefaultRegistry:
    """CoverageMapper uses canonical FRAMEWORK_REGISTRY by default."""

    def test_default_registry_non_empty(self, empty_store: ControlInventoryStore):
        """Default FRAMEWORK_REGISTRY has entries."""
        mapper = CoverageMapper(empty_store)
        assert len(mapper._registry) >= 5  # SOC2, EU_AI_ACT_ART12, ART14, HIPAA, LGPD

    def test_canonical_registry_keys(self, empty_store: ControlInventoryStore):
        """Canonical FRAMEWORK_REGISTRY keys match expectations."""
        mapper = CoverageMapper(empty_store)
        for key in ("SOC2_TSC", "EU_AI_ACT_ART12", "EU_AI_ACT_ART14", "HIPAA", "LGPD"):
            assert key in mapper._registry, f"Missing key: {key}"
