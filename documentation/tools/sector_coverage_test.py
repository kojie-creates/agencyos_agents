"""
Tests for Sector Coverage Engine — WQ-UNI-045.

Run with: pytest tools/sector_coverage_test.py -v
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Generator
import pytest

from tools.sector_coverage_engine import SectorCoverageEngine


# --------------------------------------------------------------------------- #
# Shared fixtures
# --------------------------------------------------------------------------- #

_SAMPLE_MAPPING = """
sectors:
  consumer_facing:
    retail:
      control_ids:
        - "CTRL-001"
        - "CTRL-002"
    finance:
      control_ids:
        - "CTRL-001"
        - "CTRL-003"
    platform:
      control_ids:
        - "CTRL-001"
        - "CTRL-004"
  labor_intensive:
    manufacturing:
      control_ids:
        - "CTRL-002"
        - "CTRL-005"
    logistics:
      control_ids:
        - "CTRL-002"
        - "CTRL-006"
    agriculture:
      control_ids:
        - "CTRL-003"
        - "CTRL-005"
  regulated:
    healthcare:
      control_ids:
        - "CTRL-001"
        - "CTRL-004"
        - "CTRL-007"
    energy:
      control_ids:
        - "CTRL-002"
        - "CTRL-006"
        - "CTRL-007"
    transport:
      control_ids:
        - "CTRL-003"
        - "CTRL-005"
        - "CTRL-007"
"""


@pytest.fixture
def tmp_mapping_file(tmp_path: Path) -> Generator[Path, None, None]:
    """Write sample mapping to a temp file and yield its path."""
    import yaml
    mapping_file = tmp_path / "sector_mapping.yaml"
    data = yaml.safe_load(_SAMPLE_MAPPING)
    with open(mapping_file, "w", encoding="utf-8") as fh:
        yaml.dump(data, fh)
    yield mapping_file


@pytest.fixture
def engine(tmp_mapping_file: Path) -> SectorCoverageEngine:
    """Create engine instance pointing at temp mapping file."""
    return SectorCoverageEngine(mapping_path=tmp_mapping_file)


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #

class TestValidateCoverage:
    def test_validate_coverage_full(self, engine: SectorCoverageEngine) -> None:
        """All sectors covered returns True."""
        # All 7 unique controls across all sectors
        all_controls = ["CTRL-001", "CTRL-002", "CTRL-003", "CTRL-004",
                        "CTRL-005", "CTRL-006", "CTRL-007"]
        is_valid, missing = engine.validate_coverage(all_controls)
        assert is_valid is True
        assert missing == []

    def test_validate_coverage_partial(self, engine: SectorCoverageEngine) -> None:
        """Partial coverage returns False with gap details."""
        # CTRL-001 and CTRL-002 cover: retail, finance, platform, manufacturing, logistics
        # NOT covered: agriculture (CTRL-003/CTRL-005), healthcare (CTRL-004/CTRL-007),
        # energy (CTRL-006/CTRL-007), transport (CTRL-003/CTRL-005/CTRL-007)
        partial_controls = ["CTRL-001", "CTRL-002"]
        is_valid, missing = engine.validate_coverage(partial_controls)

        assert is_valid is False
        # agriculture has no CTRL-001/CTRL-002
        agriculture_gaps = [m for m in missing if m["subcategory"] == "agriculture"]
        assert len(agriculture_gaps) == 1
        assert set(agriculture_gaps[0]["missing_controls"]) == {"CTRL-003", "CTRL-005"}

        # All uncovered sectors should be present (agriculture and transport)
        uncovered_subcats = {m["subcategory"] for m in missing}
        assert uncovered_subcats == {"agriculture", "transport"}

    def test_validate_coverage_empty(self, engine: SectorCoverageEngine) -> None:
        """No controls returns all sectors as missing."""
        is_valid, missing = engine.validate_coverage([])
        assert is_valid is False
        assert len(missing) == 9  # 9 total sectors
        for m in missing:
            assert "category" in m
            assert "subcategory" in m
            assert "missing_controls" in m


class TestFindGaps:
    def test_find_gaps(self, engine: SectorCoverageEngine) -> None:
        """Returns correct uncovered sectors."""
        partial_controls = ["CTRL-001", "CTRL-002"]
        report = engine.find_gaps(partial_controls)

        # Check structure
        assert "covered" in report
        assert "uncovered" in report
        assert "total_sectors" in report
        assert "covered_count" in report
        assert "coverage_pct" in report

        # Covered: retail, finance, platform, manufacturing, logistics, healthcare, energy
        covered_subcats = {c["subcategory"] for c in report["covered"]}
        assert covered_subcats == {"retail", "finance", "platform", "manufacturing", "logistics", "healthcare", "energy"}

        # Uncovered: agriculture, transport
        uncovered_subcats = {c["subcategory"] for c in report["uncovered"]}
        assert uncovered_subcats == {"agriculture", "transport"}

    def test_find_gaps_no_controls(self, engine: SectorCoverageEngine) -> None:
        """No controls yields all sectors uncovered."""
        report = engine.find_gaps([])
        assert report["total_sectors"] == 9
        assert report["covered_count"] == 0
        assert report["coverage_pct"] == 0.0
        assert len(report["uncovered"]) == 9
        assert len(report["covered"]) == 0

    def test_find_gaps_all_controls(self, engine: SectorCoverageEngine) -> None:
        """All controls yields full coverage."""
        all_controls = ["CTRL-001", "CTRL-002", "CTRL-003", "CTRL-004",
                        "CTRL-005", "CTRL-006", "CTRL-007"]
        report = engine.find_gaps(all_controls)
        assert report["total_sectors"] == 9
        assert report["covered_count"] == 9
        assert report["coverage_pct"] == 100.0
        assert len(report["covered"]) == 9
        assert len(report["uncovered"]) == 0


class TestGetSectorCoverage:
    def test_get_sector_coverage(self, engine: SectorCoverageEngine) -> None:
        """Returns correct per-sector breakdown."""
        partial_controls = ["CTRL-001", "CTRL-002"]
        summary = engine.get_sector_coverage(partial_controls)

        # retail: covered by CTRL-001, CTRL-002
        assert summary["consumer_facing/retail"]["covered"] is True
        assert set(summary["consumer_facing/retail"]["matched_controls"]) == {"CTRL-001", "CTRL-002"}

        # finance: covered by CTRL-001
        assert summary["consumer_facing/finance"]["covered"] is True
        assert set(summary["consumer_facing/finance"]["matched_controls"]) == {"CTRL-001"}

        # agriculture: NOT covered by CTRL-001, CTRL-002
        assert summary["labor_intensive/agriculture"]["covered"] is False
        assert summary["labor_intensive/agriculture"]["matched_controls"] == []

        # healthcare: covered by CTRL-001
        assert summary["regulated/healthcare"]["covered"] is True
        assert set(summary["regulated/healthcare"]["matched_controls"]) == {"CTRL-001"}

    def test_get_sector_coverage_all_controls(self, engine: SectorCoverageEngine) -> None:
        """All controls covers every sector."""
        all_controls = ["CTRL-001", "CTRL-002", "CTRL-003", "CTRL-004",
                        "CTRL-005", "CTRL-006", "CTRL-007"]
        summary = engine.get_sector_coverage(all_controls)
        for key, value in summary.items():
            assert value["covered"] is True, f"{key} should be covered"


class TestCoveragePercentage:
    def test_coverage_percentage(self, engine: SectorCoverageEngine) -> None:
        """coverage_pct computed correctly."""
        # 7 out of 9 sectors covered = 77.77...%
        partial_controls = ["CTRL-001", "CTRL-002"]
        report = engine.find_gaps(partial_controls)
        assert report["total_sectors"] == 9
        assert report["covered_count"] == 7
        # Allow for floating point imprecision
        assert 77.0 <= report["coverage_pct"] <= 78.0

    def test_coverage_percentage_zero(self, engine: SectorCoverageEngine) -> None:
        """Zero coverage returns 0.0."""
        report = engine.find_gaps([])
        assert report["coverage_pct"] == 0.0

    def test_coverage_percentage_full(self, engine: SectorCoverageEngine) -> None:
        """Full coverage returns 100.0."""
        all_controls = ["CTRL-001", "CTRL-002", "CTRL-003", "CTRL-004",
                        "CTRL-005", "CTRL-006", "CTRL-007"]
        report = engine.find_gaps(all_controls)
        assert report["coverage_pct"] == 100.0


class TestThreadSafety:
    def test_concurrent_access(self, engine: SectorCoverageEngine) -> None:
        """Multiple threads can access engine simultaneously."""
        errors: list[Exception] = []

        def worker(ctrl_ids: list[str]) -> None:
            try:
                for _ in range(100):
                    engine.validate_coverage(ctrl_ids)
                    engine.find_gaps(ctrl_ids)
                    engine.get_sector_coverage(ctrl_ids)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=worker, args=(["CTRL-001"],)),
            threading.Thread(target=worker, args=(["CTRL-002", "CTRL-003"],)),
            threading.Thread(target=worker, args=(["CTRL-001", "CTRL-002", "CTRL-003"],)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
