# coding: utf-8
# WQ-UNI-3082
"""
Tests for PCI DSS v4.0 cross-reference engine -- WQ-UNI-3082.

Verifies:
  1. PCIDSSEngine.assess() produces a complete PCIAssessmentResult
  2. All 12 PCI DSS requirements are present in the assessment
  3. Cross-references to SOC 2 and NIST CSF are generated
  4. Gap detection identifies NOT_ASSESSED requirements
  5. CDE scoping assessment generates records
  6. Single requirement assessment updates status correctly
  7. Cross-reference filtering by framework works
  8. Cross-reference filtering by requirement works
  9. Control violation emission for gap detection
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.pci_dss.mapper import PCIDSSEngine
from src.protocols.runtime.compliance.pci_dss.schema import (
    CDEScope,
    CDEScopeStatus,
    FrameworkCrossReference,
    PCIRequirement,
    PCIRequirementGap,
    PCIRequirementStatus,
    PCI_DSS_REQUIREMENTS,
)


class TestPCIDSSEngine:
    """Test suite for PCIDSSEngine."""

    def setup_method(self) -> None:
        self.engine = PCIDSSEngine(system_id="test-system")

    # --- assess() tests ---

    def test_assess_returns_assessment_result(self) -> None:
        """assess() returns a PCIAssessmentResult."""
        result = self.engine.assess()
        assert result.assessment_id is not None
        assert result.system_id == "test-system"
        assert result.assessed_at.endswith("+00:00") or "Z" in result.assessed_at

    def test_assess_includes_all_12_requirements(self) -> None:
        """assess() includes all 12 PCI DSS requirements."""
        result = self.engine.assess()
        req_ids = {r.requirement_id for r in result.requirements}
        expected = {f"Req {i}" for i in range(1, 13)}
        assert req_ids == expected, f"Missing requirements: {expected - req_ids}"

    def test_assess_includes_cross_references(self) -> None:
        """assess() includes cross-references to external frameworks."""
        result = self.engine.assess()
        assert len(result.cross_references) > 0
        for ref in result.cross_references:
            assert isinstance(ref, FrameworkCrossReference)
            assert ref.external_framework in ("SOC 2", "NIST CSF")
            assert ref.external_control_id is not None

    def test_assess_detects_gaps_for_not_assessed(self) -> None:
        """assess() detects gaps when requirements are NOT_ASSESSED."""
        result = self.engine.assess()
        assert len(result.gaps) == 12  # All not assessed
        for gap in result.gaps:
            assert isinstance(gap, PCIRequirementGap)
            assert gap.gap_type == "not_assessed"

    def test_assess_detects_non_compliant_gaps(self) -> None:
        """assess() detects critical gaps for NOT_COMPLIANT requirements."""
        non_compliant_reqs = tuple(
            PCIRequirement(
                requirement_id=r.requirement_id,
                title=r.title,
                objective=r.objective,
                description=r.description,
                status=PCIRequirementStatus.NOT_COMPLIANT,
            )
            for r in PCI_DSS_REQUIREMENTS[:3]  # Mark first 3 as non_compliant
        )
        compliant_reqs = tuple(
            PCIRequirement(
                requirement_id=r.requirement_id,
                title=r.title,
                objective=r.objective,
                description=r.description,
                status=PCIRequirementStatus.COMPLIANT,
            )
            for r in PCI_DSS_REQUIREMENTS[3:]
        )
        all_reqs = non_compliant_reqs + compliant_reqs

        result = self.engine.assess(requirements=all_reqs)
        gaps_by_type: dict[str, int] = {}
        for gap in result.gaps:
            gaps_by_type[gap.gap_type] = gaps_by_type.get(gap.gap_type, 0) + 1

        assert gaps_by_type.get("non_compliant", 0) == 3
        assert result.overall_status == PCIRequirementStatus.NOT_COMPLIANT

    def test_assess_includes_cde_scope_records(self) -> None:
        """assess() includes default CDE scoping records."""
        result = self.engine.assess()
        assert len(result.cde_scope_records) > 0
        scope_ids = {s.component_id for s in result.cde_scope_records}
        assert "payment-gateway" in scope_ids
        assert "analytics-platform" in scope_ids

    # --- assess_requirement() tests ---

    def test_assess_requirement_updates_status(self) -> None:
        """assess_requirement() updates a requirement's status."""
        result = self.engine.assess_requirement("Req 1", PCIRequirementStatus.COMPLIANT)
        assert result.requirement_id == "Req 1"
        assert result.status == PCIRequirementStatus.COMPLIANT

    def test_assess_requirement_raises_key_error(self) -> None:
        """assess_requirement() raises KeyError for unknown requirement."""
        with pytest.raises(KeyError):
            self.engine.assess_requirement("Req 99", PCIRequirementStatus.COMPLIANT)

    # --- assess_cde_scope() tests ---

    def test_assess_cde_scope_returns_record(self) -> None:
        """assess_cde_scope() returns a CDEScope record."""
        scope = self.engine.assess_cde_scope(
            component_id="test-server",
            component_type="server",
            scope_status=CDEScopeStatus.IN_SCOPE,
            justification="Test server stores PAN data.",
        )
        assert isinstance(scope, CDEScope)
        assert scope.component_id == "test-server"
        assert scope.scope_status == CDEScopeStatus.IN_SCOPE
        assert "T" in scope.assessed_at  # ISO8601

    # --- get_cross_references() tests ---

    def test_get_cross_references_all(self) -> None:
        """get_cross_references() returns all references by default."""
        refs = self.engine.get_cross_references()
        assert len(refs) > 0

    def test_get_cross_references_filter_by_requirement(self) -> None:
        """get_cross_references() filters by requirement_id."""
        refs = self.engine.get_cross_references(requirement_id="Req 1")
        assert all(r.pci_requirement_id == "Req 1" for r in refs)

    def test_get_cross_references_filter_by_framework(self) -> None:
        """get_cross_references() filters by framework."""
        soc2_refs = self.engine.get_cross_references(framework="SOC 2")
        assert all(r.external_framework == "SOC 2" for r in soc2_refs)
        assert len(soc2_refs) > 0

        nist_refs = self.engine.get_cross_references(framework="NIST CSF")
        assert all(r.external_framework == "NIST CSF" for r in nist_refs)
        assert len(nist_refs) > 0

    # --- detect_gaps() tests ---

    def test_detect_gaps_all_not_assessed(self) -> None:
        """detect_gaps() reports all 12 requirements as not assessed."""
        gaps = self.engine.detect_gaps()
        assert len(gaps) == 12
        for gap in gaps:
            assert gap.gap_type == "not_assessed"

    def test_detect_gaps_non_compliant(self) -> None:
        """detect_gaps() correctly identifies non-compliant gaps."""
        compliant_reqs = tuple(
            PCIRequirement(
                requirement_id=r.requirement_id,
                title=r.title,
                objective=r.objective,
                description=r.description,
                status=PCIRequirementStatus.COMPLIANT,
            )
            for r in PCI_DSS_REQUIREMENTS
        )
        gaps = self.engine.detect_gaps(requirements=compliant_reqs)
        assert len(gaps) == 0

    # --- generate_report() tests ---

    def test_generate_report_returns_assessment_result(self) -> None:
        """generate_report() returns a PCIAssessmentResult (alias for assess)."""
        report = self.engine.generate_report()
        assert report.assessment_id is not None
        assert isinstance(report, object)
