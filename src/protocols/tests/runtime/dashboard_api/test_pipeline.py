"""Tests for DashboardPipeline — MOCK-BR-003.

Covers all 6 public methods, caching, drift detection, and graceful
degradation when ManifestEngine.generate() fails.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.ai_cbom.coverage_mapper import CoverageMapper
from src.protocols.runtime.compliance.control_inventory import (
    ControlEntry,
    ControlInventoryStore,
    ControlStatus,
)
from src.protocols.runtime.compliance.evidence_manifest.frameworks import (
    FRAMEWORK_REGISTRY,
    FrameworkRequirement,
)
from src.protocols.runtime.compliance.evidence_manifest.manifest import (
    EvidenceManifest,
    ManifestEngine,
    RequirementEvidence,
)
from src.protocols.runtime.dashboard_api.pipeline import DashboardPipeline


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store(tmp_path: Path) -> ControlInventoryStore:
    """ControlInventoryStore with a mix of active and excluded controls."""
    s = ControlInventoryStore(data_path=tmp_path / "test_dashboard_store.json")
    now = datetime.now(timezone.utc).isoformat()
    s.add_control(ControlEntry(
        control_id="CTRL-001", name="Access Control",
        framework_refs=["SOC2_TSC", "HIPAA"],
        last_updated=now, version="1.0.0", status=ControlStatus.active,
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-002", name="Logging",
        framework_refs=["SOC2_TSC"],
        last_updated=now, version="1.0.0", status=ControlStatus.active,
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-003", name="Retention",
        framework_refs=["LGPD"],
        last_updated=now, version="1.0.0", status=ControlStatus.needs_review,
        excluded=True, exclusion_rationale="Pending review",
    ))
    return s


@pytest.fixture
def empty_store(tmp_path: Path) -> ControlInventoryStore:
    """ControlInventoryStore with no controls."""
    return ControlInventoryStore(data_path=tmp_path / "test_dashboard_empty.json")


@pytest.fixture
def mapper(store: ControlInventoryStore) -> CoverageMapper:
    """CoverageMapper backed by the sample store."""
    return CoverageMapper(store=store)


@pytest.fixture
def manifest_engine() -> ManifestEngine:
    """ManifestEngine with preloaded artifacts for deterministic output.

    Two artifacts matching SOC2_TSC requirements (CC1.1, CC6.1).
    """
    return ManifestEngine(artifacts=[
        {
            "path": "/audit/log1",
            "sha256": "abc",
            "timestamp": "2026-05-01T00:00:00Z",
            "owner": "audit",
            "kind": "audit_log",
            "source": "collector",
        },
        {
            "path": "/audit/log2",
            "sha256": "def",
            "timestamp": "2026-05-01T00:00:00Z",
            "owner": "audit",
            "kind": "policy_document",
            "source": "collector",
        },
    ])


@pytest.fixture
def pipeline(store: ControlInventoryStore, mapper: CoverageMapper,
             manifest_engine: ManifestEngine) -> DashboardPipeline:
    """DashboardPipeline with real (non-mocked) dependencies."""
    return DashboardPipeline(
        store=store,
        mapper=mapper,
        manifest_engine=manifest_engine,
        cache_ttl_seconds=300,
    )


@pytest.fixture
def empty_pipeline(
    empty_store: ControlInventoryStore,
    manifest_engine: ManifestEngine,
) -> DashboardPipeline:
    """Pipeline backed by an empty store."""
    mapper = CoverageMapper(store=empty_store)
    return DashboardPipeline(
        store=empty_store,
        mapper=mapper,
        manifest_engine=manifest_engine,
    )


# ===========================================================================
# get_overview tests
# ===========================================================================

class TestGetOverview:
    def test_returns_required_keys(self, pipeline: DashboardPipeline):
        """get_overview() returns all required keys."""
        result = pipeline.get_overview()
        assert "total_controls" in result
        assert "gap_count" in result
        assert "coverage_pct" in result
        assert "attestation_status" in result
        assert "last_updated" in result

    def test_total_controls_count(self, pipeline: DashboardPipeline):
        """total_controls matches store list count."""
        result = pipeline.get_overview()
        assert result["total_controls"] == 3

    def test_coverage_pct_is_float(self, pipeline: DashboardPipeline):
        """coverage_pct is a float between 0 and 100."""
        result = pipeline.get_overview()
        assert isinstance(result["coverage_pct"], float)
        assert 0.0 <= result["coverage_pct"] <= 100.0

    def test_attestation_status_none_with_gaps(self, pipeline: DashboardPipeline):
        """attestation_status is 'none' when gaps exist."""
        result = pipeline.get_overview()
        # Empty store has no active controls for several frameworks = gaps
        assert result["attestation_status"] == "none"

    def test_empty_store(self, empty_pipeline: DashboardPipeline):
        """Empty store returns zero counts and 'none' status."""
        result = empty_pipeline.get_overview()
        assert result["total_controls"] == 0
        assert result["gap_count"] > 0
        assert result["attestation_status"] == "none"
        assert result["coverage_pct"] == 0.0

    def test_last_updated_is_iso8601(self, pipeline: DashboardPipeline):
        """last_updated is a valid ISO8601 string."""
        result = pipeline.get_overview()
        dt = datetime.fromisoformat(result["last_updated"])
        assert dt.tzinfo is not None


# ===========================================================================
# get_coverage tests
# ===========================================================================

class TestGetCoverage:
    def test_returns_dict(self, pipeline: DashboardPipeline):
        """get_coverage() returns a dict keyed by framework_id."""
        result = pipeline.get_coverage()
        assert isinstance(result, dict)
        assert len(result) >= 5  # At least 5 frameworks

    def test_framework_has_required_fields(self, pipeline: DashboardPipeline):
        """Each framework entry has required fields."""
        result = pipeline.get_coverage()
        for fw_data in result.values():
            assert "total_requirements" in fw_data
            assert "total_controls" in fw_data
            assert "controls" in fw_data
            assert "coverage_pct" in fw_data

    def test_soc2_has_two_controls(self, pipeline: DashboardPipeline):
        """SOC2_TSC has CTRL-001 and CTRL-002."""
        result = pipeline.get_coverage()
        soc2 = result.get("SOC2_TSC", {})
        assert soc2.get("total_controls") == 2
        assert "CTRL-001" in soc2.get("controls", [])
        assert "CTRL-002" in soc2.get("controls", [])

    def test_excluded_not_counted(self, pipeline: DashboardPipeline):
        """Excluded controls are not counted in coverage."""
        result = pipeline.get_coverage()
        lgpd = result.get("LGPD", {})
        # CTRL-003 is excluded, so LGPD should have 0 active controls
        assert lgpd.get("total_controls") == 0


# ===========================================================================
# get_coverage_detail tests
# ===========================================================================

class TestGetCoverageDetail:
    def test_returns_framework_data(self, pipeline: DashboardPipeline):
        """get_coverage_detail() returns data for a valid framework."""
        result = pipeline.get_coverage_detail("SOC2_TSC")
        assert result["framework_id"] == "SOC2_TSC"
        assert "total_requirements" in result
        assert "total_controls" in result
        assert "controls" in result
        assert "coverage_pct" in result
        assert "requirements" in result

    def test_unknown_framework_raises(self, pipeline: DashboardPipeline):
        """get_coverage_detail() raises ValueError for unknown framework."""
        with pytest.raises(ValueError, match="Unknown framework"):
            pipeline.get_coverage_detail("FAKE_FRAMEWORK")

    def test_requirements_list(self, pipeline: DashboardPipeline):
        """Requirements list contains req_id, title, status, artifact_count."""
        result = pipeline.get_coverage_detail("SOC2_TSC")
        for req in result["requirements"]:
            assert "req_id" in req
            assert "title" in req
            assert "status" in req
            assert "artifact_count" in req

    def test_framework_with_no_controls(self, empty_pipeline: DashboardPipeline):
        """Framework with no controls returns 0 total_controls."""
        result = empty_pipeline.get_coverage_detail("SOC2_TSC")
        assert result["total_controls"] == 0
        assert result["coverage_pct"] == 0.0


# ===========================================================================
# get_gaps tests
# ===========================================================================

class TestGetGaps:
    def test_returns_list(self, pipeline: DashboardPipeline):
        """get_gaps() returns a list of gap dicts."""
        result = pipeline.get_gaps()
        assert isinstance(result, list)

    def test_gap_has_required_fields(self, pipeline: DashboardPipeline):
        """Each gap entry has required fields."""
        result = pipeline.get_gaps()
        if result:
            gap = result[0]
            assert "framework_id" in gap
            assert "requirement_ids" in gap
            assert "total_requirements" in gap
            assert "gap_type" in gap
            assert "framework_name" in gap

    def test_framework_name_is_readable(self, pipeline: DashboardPipeline):
        """framework_name is human-readable."""
        result = pipeline.get_gaps()
        for gap in result:
            assert "_" not in gap["framework_name"]  # SOC2_TSC -> SOC 2 TSC

    def test_empty_store_all_gaps(self, empty_pipeline: DashboardPipeline):
        """Empty store has gaps for all frameworks."""
        result = empty_pipeline.get_gaps()
        assert len(result) >= 5  # All frameworks have no controls


# ===========================================================================
# get_alerts tests
# ===========================================================================

class TestGetAlerts:
    def test_first_call_returns_empty(self, pipeline: DashboardPipeline):
        """First get_alerts() call returns empty list (no baseline)."""
        alerts = pipeline.get_alerts()
        assert alerts == []

    def test_second_call_no_changes(self, pipeline: DashboardPipeline):
        """Second call with no coverage changes returns empty list."""
        pipeline.get_alerts()  # Establish baseline
        alerts = pipeline.get_alerts()  # Same state
        assert alerts == []

    def test_new_gap_detected(self, pipeline: DashboardPipeline):
        """New gap detected when state worsens."""
        pipeline.get_alerts()  # Establish baseline

        # Simulate new gap by mutating internal state
        # The pipeline stores a snapshot internally; we modify mapper
        from unittest.mock import PropertyMock
        original_gaps = pipeline._mapper.get_gap_analysis()

        # Add a fake gap to simulate new gap detection
        # We need to inject state change - use last_gap_snapshot to a different state
        # Instead, let's verify the mechanism: clear snapshot + force diff
        pipeline._last_gap_snapshot = []  # No gaps before

        alerts = pipeline.get_alerts()
        # Should detect new gaps since baseline had none
        assert len(alerts) > 0
        new_gaps = [a for a in alerts if a["type"] == "new_gap"]
        assert len(new_gaps) > 0

    def test_resolved_gap_detected(self, pipeline: DashboardPipeline):
        """Resolved gap detected when state improves."""
        # Create snapshot with extra gap not in current state
        pipeline._last_gap_snapshot = [
            {
                "framework_id": "EXTRA_FW",
                "requirement_ids": ["R1"],
                "total_requirements": 1,
                "gap_type": "no_active_controls",
            }
        ]
        alerts = pipeline.get_alerts()
        resolved = [a for a in alerts if a["type"] == "gap_resolved"]
        assert len(resolved) >= 1
        assert resolved[0]["framework_id"] == "EXTRA_FW"
        assert resolved[0]["severity"] == "info"

    def test_alert_structure(self, pipeline: DashboardPipeline):
        """Each alert has required fields."""
        pipeline._last_gap_snapshot = []
        alerts = pipeline.get_alerts()
        for alert in alerts:
            assert "alert_id" in alert
            assert "type" in alert
            assert "framework_id" in alert
            assert "message" in alert
            assert "severity" in alert
            assert "detected_at" in alert


# ===========================================================================
# get_evidence_summary tests
# ===========================================================================

class TestGetEvidenceSummary:
    def test_returns_required_keys(self, pipeline: DashboardPipeline):
        """get_evidence_summary() returns all required keys."""
        result = pipeline.get_evidence_summary()
        assert "total_requirements" in result
        assert "satisfied" in result
        assert "missing" in result
        assert "stale" in result
        assert "per_framework" in result

    def test_counts_are_integers(self, pipeline: DashboardPipeline):
        """Count fields are integers."""
        result = pipeline.get_evidence_summary()
        assert isinstance(result["total_requirements"], int)
        assert isinstance(result["satisfied"], int)
        assert isinstance(result["missing"], int)
        assert isinstance(result["stale"], int)

    def test_per_framework_breakdown(self, pipeline: DashboardPipeline):
        """per_framework list has entries for each framework."""
        result = pipeline.get_evidence_summary()
        assert len(result["per_framework"]) >= 5
        for fw in result["per_framework"]:
            assert "framework_id" in fw
            assert "framework_name" in fw
            assert "total" in fw
            assert "satisfied" in fw
            assert "missing" in fw
            assert "stale" in fw

    def test_counts_add_up(self, pipeline: DashboardPipeline):
        """Aggregated counts match sum of per-framework values."""
        result = pipeline.get_evidence_summary()
        sum_satisfied = sum(fw["satisfied"] for fw in result["per_framework"]
                           if "error" not in fw)
        sum_missing = sum(fw["missing"] for fw in result["per_framework"]
                         if "error" not in fw)
        sum_stale = sum(fw["stale"] for fw in result["per_framework"]
                       if "error" not in fw)
        sum_total = sum(fw["total"] for fw in result["per_framework"]
                       if "error" not in fw)
        assert result["satisfied"] == sum_satisfied
        assert result["missing"] == sum_missing
        assert result["stale"] == sum_stale
        assert result["total_requirements"] == sum_total

    def test_graceful_degradation(self, pipeline: DashboardPipeline):
        """Failing framework is skipped with error flag."""
        # Patch manifest_engine.supported_frameworks to include a framework
        # that will fail on generate()
        pipeline._manifest_engine = _FailingManifestEngine()
        result = pipeline.get_evidence_summary()
        # Should still have per_framework entries with error flag
        errored = [fw for fw in result["per_framework"]
                  if fw.get("error") == "manifest_generation_failed"]
        assert len(errored) > 0


class _FailingManifestEngine:
    """Mock ManifestEngine that raises on every generation."""

    def supported_frameworks(self):
        return ["SOC2_TSC", "BROKEN_FW"]

    def generate(self, framework_id):
        if framework_id == "BROKEN_FW":
            raise ValueError("Unknown framework 'BROKEN_FW'")
        return EvidenceManifest(
            framework_id=framework_id,
            generated_at="now",
            requirements=[
                RequirementEvidence(
                    req_id="CC1.1", title="Control", status="satisfied",
                ),
            ],
        )


# ===========================================================================
# Caching tests
# ===========================================================================

class TestCaching:
    def test_cache_returns_same_object(self, pipeline: DashboardPipeline):
        """Second call returns cached result (same dict)."""
        first = pipeline.get_overview()
        second = pipeline.get_overview()
        assert first is second  # Same object reference

    def test_invalidate_clears_cache(self, pipeline: DashboardPipeline):
        """invalidate_cache() forces next call to compute fresh result."""
        first = pipeline.get_overview()
        pipeline.invalidate_cache()
        second = pipeline.get_overview()
        assert first is not second  # Different object

    def test_cache_per_key(self, pipeline: DashboardPipeline):
        """Cache entries are keyed by method name."""
        overview = pipeline.get_overview()
        coverage = pipeline.get_coverage()
        assert overview is not coverage
        # Second call should return cached version of each
        assert pipeline.get_overview() is overview
        assert pipeline.get_coverage() is coverage

    def test_cache_ttl_expiry(self, pipeline: DashboardPipeline):
        """Cache entry expires after TTL."""
        import time
        # Use short TTL
        fast_pipeline = DashboardPipeline(
            store=pipeline._store,
            mapper=pipeline._mapper,
            manifest_engine=pipeline._manifest_engine,
            cache_ttl_seconds=0.001,
        )
        first = fast_pipeline.get_overview()
        import time as t
        t.sleep(0.01)
        second = fast_pipeline.get_overview()
        assert first is not second  # Expired


# ===========================================================================
# Module-level singleton tests
# ===========================================================================

class TestPipelineSingleton:
    def test_get_pipeline_returns_instance(self):
        """get_pipeline() returns a DashboardPipeline instance."""
        from src.protocols.runtime.dashboard_api.pipeline import get_pipeline, _pipeline
        # Reset singleton for test isolation
        import runtime.dashboard_api.pipeline as pkg
        pkg._pipeline = None
        instance = get_pipeline()
        assert isinstance(instance, DashboardPipeline)

    def test_configure_pipeline_sets_instance(self):
        """configure_pipeline() sets the module-level pipeline."""
        from src.protocols.runtime.dashboard_api.pipeline import (
            DashboardPipeline,
            configure_pipeline,
            get_pipeline,
        )
        from pathlib import Path
        import tempfile
        tmp = Path(tempfile.gettempdir()) / "test_singleton.json"
        store = ControlInventoryStore(data_path=tmp)
        mapper = CoverageMapper(store=store)
        engine = ManifestEngine()
        custom = DashboardPipeline(
            store=store, mapper=mapper, manifest_engine=engine,
        )
        configure_pipeline(custom)
        assert get_pipeline() is custom
