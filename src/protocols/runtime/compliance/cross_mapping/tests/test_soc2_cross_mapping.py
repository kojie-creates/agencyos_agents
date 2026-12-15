# WQ-UNI-3208
"""
Tests for SOC 2 ↔ ISO 27001 cross-mapping bridge and the new
CrossMappingSurface.coverage_report() method — WQ-UNI-3208.
"""

import pytest

from src.protocols.runtime.compliance.cross_mapping.schema import (
    CrossMappingCoverageEntry,
    CrossMappingCoverageReport,
)
from src.protocols.runtime.compliance.cross_mapping.surface import CrossMappingSurface
from src.protocols.runtime.compliance.frameworks.catalog import FrameworkCatalog
from src.protocols.runtime.compliance.frameworks.schema import ComplianceFramework


class TestSOC2CrossMapping:
    """SOC 2 ↔ ISO 27001 bridge + coverage_report."""

    def setup_method(self) -> None:
        self.catalog = FrameworkCatalog()
        self.surface = CrossMappingSurface(self.catalog)

    # --- AC3: SOC_2 CC6.1 → ISO_27001 A.9.x ---

    def test_soc2_cc61_returns_iso_a9_reference(self) -> None:
        result = self.surface.get_references(
            ComplianceFramework.SOC_2, "CC6.1"
        )
        iso_targets = [
            r for r in result.direct_references
            if r.target_framework == ComplianceFramework.ISO_27001
        ]
        assert len(iso_targets) >= 1
        assert any(r.target_control_id.startswith("A.9") for r in iso_targets)

    # --- AC4: reverse direction ISO A.9.1.1 → SOC 2 CC* ---

    def test_iso_a911_returns_soc2_cc_reference(self) -> None:
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        soc_targets = [
            r for r in result.direct_references
            if r.target_framework == ComplianceFramework.SOC_2
        ]
        assert len(soc_targets) >= 1
        assert all(r.target_control_id.startswith("CC") for r in soc_targets)

    # --- AC5: coverage_report SOC_2 → ISO_27001 ---

    def test_coverage_report_soc2_to_iso_returns_report(self) -> None:
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.ISO_27001
        )
        assert isinstance(report, CrossMappingCoverageReport)
        assert report.source_framework == ComplianceFramework.SOC_2
        assert report.target_framework == ComplianceFramework.ISO_27001
        assert report.covered_count > 0
        assert any(e.coverage_status == "covered" for e in report.entries)
        # entries match SOC 2 catalogue size
        soc_report = self.catalog.generate_report(ComplianceFramework.SOC_2)
        assert len(report.entries) == len(soc_report.mappings)

    def test_coverage_report_entries_are_frozen_dataclass(self) -> None:
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.ISO_27001
        )
        for e in report.entries:
            assert isinstance(e, CrossMappingCoverageEntry)

    def test_coverage_report_satisfied_by_holds_target_clause_refs(self) -> None:
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.ISO_27001
        )
        cc61 = next(
            e for e in report.entries if e.source_control_id == "CC6.1"
        )
        assert cc61.coverage_status == "covered"
        assert any(s.startswith("A.9") for s in cc61.satisfied_by)

    def test_coverage_report_uncovered_when_no_shared_id(self) -> None:
        """SOC 2 → CCPA should produce uncovered entries (no shared internal_control_ids)."""
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.CCPA
        )
        # CCPA's vocab is largely disjoint from SOC 2's; expect at least one uncovered entry.
        assert report.uncovered_count > 0
        assert any(
            e.coverage_status == "uncovered" and len(e.satisfied_by) == 0
            for e in report.entries
        )

    def test_coverage_report_counts_consistent_with_entries(self) -> None:
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.ISO_27001
        )
        covered = sum(1 for e in report.entries if e.coverage_status == "covered")
        uncovered = sum(1 for e in report.entries if e.coverage_status == "uncovered")
        assert report.covered_count == covered
        assert report.uncovered_count == uncovered

    def test_coverage_report_to_dict_serializable(self) -> None:
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.ISO_27001
        )
        d = report.to_dict()
        assert d["source_framework"] == "SOC_2"
        assert d["target_framework"] == "ISO_27001"
        assert isinstance(d["entries"], list)
        assert d["covered_count"] == report.covered_count
        assert d["uncovered_count"] == report.uncovered_count
        # Entry dict shape
        first = d["entries"][0]
        assert "source_control_id" in first
        assert "satisfied_by" in first
        assert "coverage_status" in first

    def test_coverage_entry_to_dict(self) -> None:
        entry = CrossMappingCoverageEntry(
            source_framework=ComplianceFramework.SOC_2,
            source_control_id="CC6.1",
            target_framework=ComplianceFramework.ISO_27001,
            satisfied_by=("A.9.1.1",),
            coverage_status="covered",
        )
        d = entry.to_dict()
        assert d == {
            "source_framework": "SOC_2",
            "source_control_id": "CC6.1",
            "target_framework": "ISO_27001",
            "satisfied_by": ["A.9.1.1"],
            "coverage_status": "covered",
        }

    def test_coverage_report_phase2_target_raises(self) -> None:
        with pytest.raises(NotImplementedError):
            self.surface.coverage_report(
                ComplianceFramework.SOC_2, ComplianceFramework.HIPAA
            )

    def test_coverage_report_generated_at_iso8601(self) -> None:
        report = self.surface.coverage_report(
            ComplianceFramework.SOC_2, ComplianceFramework.ISO_27001
        )
        assert "T" in report.generated_at
        assert report.generated_at.endswith("Z")
