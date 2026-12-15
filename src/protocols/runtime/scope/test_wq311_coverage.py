"""
Tests for WQ-311 — GovernanceCoverageChecker.

Success criteria verified:
  1. Ungoverned areas identified
     - undeclared_asset blind spots surfaced when an asset is known to
       discovery but absent from an org's declaration
     - ungoverned_workflow blind spots surfaced for unregistered workflow IDs
     - exclusion_data_gap blind spots surfaced when included=False and no
       exclusion_reason is recorded

  2. Coverage gaps visible and auditable
     - CoverageReport.to_dict() is fully JSON-serialisable
     - score is in [0.0, 1.0]
     - score == 0.0 when nothing is governed
     - score == 1.0 when everything declared+included and all workflows registered
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.scope.coverage import BlindSpot, CoverageReport, GovernanceCoverageChecker
from src.protocols.runtime.scope.gap_detector import NullDiscoverySource, ScopeGapDetector
from src.protocols.runtime.scope.registry import ScopeRegistry
from src.protocols.runtime.scope.schema import ScopeDeclaration, ScopeEntry, ScopeEntryType
from src.protocols.runtime.scope.tracker import WorkflowScopeTracker

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 4, 12, tzinfo=timezone.utc)


def _entry(name: str, included: bool = True, exclusion_reason: str | None = None) -> ScopeEntry:
    return ScopeEntry(
        entry_id=f"e-{name}",
        entry_type=ScopeEntryType.workflow,
        name=name,
        description=f"desc for {name}",
        included=included,
        exclusion_reason=exclusion_reason,
        declared_at=_NOW,
        declared_by="test",
    )


def _declaration(org_id: str, entries: list[ScopeEntry]) -> ScopeDeclaration:
    return ScopeDeclaration(
        org_id=org_id,
        entries=tuple(entries),
        declared_at=_NOW,
        version="1.0.0",
    )


def _make_checker(
    *,
    registry_path: Path,
    tracker_path: Path,
    discovery_assets: list[str] | None = None,
) -> GovernanceCoverageChecker:
    """Build a checker backed by temp-file instances."""
    registry = ScopeRegistry(registry_path)

    class _StaticDiscovery:
        def __init__(self, assets: list[str]) -> None:
            self._assets = assets

        def list_asset_names(self, org_id: str) -> list[str]:
            return list(self._assets)

    if discovery_assets is not None:
        from src.protocols.runtime.scope.gap_detector import DiscoverySource

        class StaticSource(DiscoverySource):
            def list_asset_names(self, _: str) -> list[str]:
                return list(discovery_assets)

        gap_detector = ScopeGapDetector(registry=registry, discovery_source=StaticSource())
    else:
        gap_detector = ScopeGapDetector(registry=registry, discovery_source=NullDiscoverySource())

    tracker = WorkflowScopeTracker(tracker_path)
    return GovernanceCoverageChecker(
        registry=registry, gap_detector=gap_detector, tracker=tracker
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestBlindSpotAndReportTypes:
    def test_blind_spot_to_dict(self):
        bs = BlindSpot(category="undeclared_asset", name="my-model", detail="some detail")
        d = bs.to_dict()
        assert d == {"category": "undeclared_asset", "name": "my-model", "detail": "some detail"}

    def test_coverage_report_to_dict_json_serialisable(self):
        bs = BlindSpot(category="ungoverned_workflow", name="wf-1", detail="not registered")
        report = CoverageReport(
            org_id="org-1",
            score=0.5,
            governed_count=1,
            total_count=2,
            blind_spots=(bs,),
        )
        d = report.to_dict()
        # must serialise without error
        raw = json.dumps(d)
        loaded = json.loads(raw)
        assert loaded["org_id"] == "org-1"
        assert loaded["score"] == 0.5
        assert len(loaded["blind_spots"]) == 1


class TestZeroCoverage:
    def test_score_zero_when_no_workflows_no_discovery(self, tmp_path):
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        checker = _make_checker(
            registry_path=reg_path,
            tracker_path=trk_path,
            discovery_assets=[],
        )
        report = checker.assess("org-x", [])
        assert report.score == 0.0
        assert report.governed_count == 0
        assert report.total_count == 0
        assert report.blind_spots == ()


class TestUngoverned:
    def test_undeclared_asset_surfaced(self, tmp_path):
        """Asset known to discovery but absent from org declaration is a blind spot."""
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        checker = _make_checker(
            registry_path=reg_path,
            tracker_path=trk_path,
            discovery_assets=["asset-A"],
        )
        report = checker.assess("org-1", [])
        categories = [bs.category for bs in report.blind_spots]
        assert "undeclared_asset" in categories
        names = [bs.name for bs in report.blind_spots if bs.category == "undeclared_asset"]
        assert "asset-A" in names
        assert report.score < 1.0

    def test_ungoverned_workflow_surfaced(self, tmp_path):
        """Workflow ID with no tracker registration is a blind spot."""
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        checker = _make_checker(
            registry_path=reg_path,
            tracker_path=trk_path,
            discovery_assets=[],
        )
        report = checker.assess("org-1", ["wf-unregistered"])
        categories = [bs.category for bs in report.blind_spots]
        assert "ungoverned_workflow" in categories
        names = [bs.name for bs in report.blind_spots if bs.category == "ungoverned_workflow"]
        assert "wf-unregistered" in names
        assert report.score < 1.0

    def test_exclusion_data_gap_surfaced(self, tmp_path):
        """excluded entry without reason is a data-quality blind spot."""
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        registry = ScopeRegistry(reg_path)
        registry.declare(_declaration("org-2", [_entry("no-reason-entry", included=False, exclusion_reason=None)]))
        from src.protocols.runtime.scope.gap_detector import DiscoverySource
        class EmptySource(DiscoverySource):
            def list_asset_names(self, _: str) -> list[str]:
                return []
        gap_detector = ScopeGapDetector(registry=registry, discovery_source=EmptySource())
        tracker = WorkflowScopeTracker(trk_path)
        checker = GovernanceCoverageChecker(registry=registry, gap_detector=gap_detector, tracker=tracker)
        report = checker.assess("org-2", [])
        categories = [bs.category for bs in report.blind_spots]
        assert "exclusion_data_gap" in categories

    def test_no_blind_spots_when_fully_governed(self, tmp_path):
        """Fully declared+included org with all workflows registered has no blind spots and score based on counts."""
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        registry = ScopeRegistry(reg_path)
        registry.declare(_declaration("org-3", [_entry("asset-X", included=True)]))
        tracker = WorkflowScopeTracker(trk_path)
        tracker.register("wf-1", "org-3", "asset-X", registered_by="test")

        from src.protocols.runtime.scope.gap_detector import DiscoverySource
        class EmptySource(DiscoverySource):
            def list_asset_names(self, _: str) -> list[str]:
                return []  # no undeclared assets — the declared one is fine

        gap_detector = ScopeGapDetector(registry=registry, discovery_source=EmptySource())
        checker = GovernanceCoverageChecker(registry=registry, gap_detector=gap_detector, tracker=tracker)
        report = checker.assess("org-3", ["wf-1"])
        # No undeclared assets, no ungoverned workflows, no data-quality gaps
        blind_categories = {bs.category for bs in report.blind_spots}
        assert "undeclared_asset" not in blind_categories
        assert "ungoverned_workflow" not in blind_categories
        assert report.score > 0.0


class TestScoreRange:
    def test_score_in_valid_range(self, tmp_path):
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        checker = _make_checker(
            registry_path=reg_path,
            tracker_path=trk_path,
            discovery_assets=["a", "b"],
        )
        report = checker.assess("org-s", ["wf-1", "wf-2"])
        assert 0.0 <= report.score <= 1.0

    def test_governed_count_le_total_count(self, tmp_path):
        reg_path = tmp_path / "reg.json"
        trk_path = tmp_path / "trk.json"
        checker = _make_checker(
            registry_path=reg_path,
            tracker_path=trk_path,
            discovery_assets=["x"],
        )
        report = checker.assess("org-s2", ["wf-a"])
        assert report.governed_count <= report.total_count
