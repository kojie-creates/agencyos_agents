# WQ-UNI-351
"""
Tests for FrameworkCatalog — WQ-UNI-351 Phase 1.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.catalog import FrameworkCatalog
from src.protocols.runtime.compliance.frameworks.gdpr.mapper import GDPRMapper
from src.protocols.runtime.compliance.frameworks.iso_27001.mapper import ISO27001Mapper
from src.protocols.runtime.compliance.frameworks.pci_dss.mapper import PCIDSSMapper
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class TestFrameworkCatalog:
    """Test suite for FrameworkCatalog."""

    def setup_method(self) -> None:
        self.catalog = FrameworkCatalog()

    # --- Phase 1 framework queries ---

    def test_map_control_iso27001(self) -> None:
        """map_control delegates to ISO27001Mapper for ISO_27001."""
        result = self.catalog.map_control(ComplianceFramework.ISO_27001, "A.9.1.1")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.ISO_27001
        assert result.clause_ref == "A.9.1.1"

    def test_map_control_pci_dss(self) -> None:
        """map_control delegates to PCIDSSMapper for PCI_DSS."""
        result = self.catalog.map_control(ComplianceFramework.PCI_DSS, "Req 7")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.PCI_DSS
        assert result.clause_ref == "Req 7"

    def test_map_control_eu_gdpr(self) -> None:
        """map_control delegates to GDPRMapper for EU_GDPR."""
        result = self.catalog.map_control(ComplianceFramework.EU_GDPR, "Art 32(1)(a)")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.EU_GDPR
        assert result.clause_ref == "Art 32(1)(a)"

    # --- generate_report ---

    def test_generate_report_iso27001(self) -> None:
        """generate_report works for ISO_27001."""
        result = self.catalog.generate_report(ComplianceFramework.ISO_27001)
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.ISO_27001
        assert len(result.mappings) > 0

    def test_generate_report_pci_dss(self) -> None:
        """generate_report works for PCI_DSS."""
        result = self.catalog.generate_report(ComplianceFramework.PCI_DSS)
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.PCI_DSS
        assert len(result.mappings) > 0

    def test_generate_report_eu_gdpr(self) -> None:
        """generate_report works for EU_GDPR."""
        result = self.catalog.generate_report(ComplianceFramework.EU_GDPR)
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.EU_GDPR
        assert len(result.mappings) > 0

    # --- get_art32_mappings ---

    def test_get_art32_mappings_iso27001(self) -> None:
        """get_art32_mappings works for ISO_27001."""
        result = self.catalog.get_art32_mappings(ComplianceFramework.ISO_27001)
        assert isinstance(result, tuple)
        assert all(m.art32_relevance for m in result)

    def test_get_art32_mappings_pci_dss(self) -> None:
        """get_art32_mappings works for PCI_DSS."""
        result = self.catalog.get_art32_mappings(ComplianceFramework.PCI_DSS)
        assert isinstance(result, tuple)
        assert all(m.art32_relevance for m in result)

    def test_get_art32_mappings_eu_gdpr(self) -> None:
        """get_art32_mappings works for EU_GDPR."""
        result = self.catalog.get_art32_mappings(ComplianceFramework.EU_GDPR)
        assert isinstance(result, tuple)
        assert all(m.art32_relevance for m in result)

    # --- CCPA Phase 1 (WQ-UNI-3084) ---

    def test_map_control_ccpa(self) -> None:
        """map_control works for CCPA."""
        result = self.catalog.map_control(ComplianceFramework.CCPA, "1798.100")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.CCPA
        assert result.clause_ref == "1798.100"

    def test_generate_report_ccpa(self) -> None:
        """generate_report works for CCPA."""
        result = self.catalog.generate_report(ComplianceFramework.CCPA)
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.CCPA
        assert len(result.mappings) > 0

    def test_get_art32_mappings_ccpa(self) -> None:
        """get_art32_mappings returns empty for CCPA (no art32_relevant controls)."""
        result = self.catalog.get_art32_mappings(ComplianceFramework.CCPA)
        assert isinstance(result, tuple)
        assert len(result) == 0

    # --- SOC 2 Phase 1 (WQ-UNI-3208) ---

    def test_map_control_soc2(self) -> None:
        """map_control works for SOC_2 (WQ-UNI-3208)."""
        result = self.catalog.map_control(ComplianceFramework.SOC_2, "CC6.1")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.SOC_2
        assert result.clause_ref == "CC6.1"

    def test_map_control_soc2_does_not_raise_not_implemented(self) -> None:
        """SOC_2 must not raise NotImplementedError after Phase 1 promotion."""
        # AC2 — explicit not-Phase-2 assertion
        try:
            self.catalog.map_control(ComplianceFramework.SOC_2, "CC6.1")
        except NotImplementedError:
            pytest.fail("SOC_2 must be Phase 1, not deferred")

    def test_generate_report_soc2(self) -> None:
        """generate_report works for SOC_2."""
        result = self.catalog.generate_report(ComplianceFramework.SOC_2)
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.SOC_2
        assert len(result.mappings) > 0

    def test_get_art32_mappings_soc2(self) -> None:
        """get_art32_mappings works for SOC_2."""
        result = self.catalog.get_art32_mappings(ComplianceFramework.SOC_2)
        assert isinstance(result, tuple)
        assert all(m.art32_relevance for m in result)

    def test_list_implemented_controls_soc2(self) -> None:
        """list_implemented_controls returns CC clauses for SOC_2."""
        result = self.catalog.list_implemented_controls(ComplianceFramework.SOC_2)
        assert "CC6.1" in result

    # --- Phase 2 stub raises NotImplementedError ---

    def test_map_control_phase2_raises_not_implemented(self) -> None:
        """map_control raises NotImplementedError for Phase 2 frameworks."""
        for phase2 in [
            ComplianceFramework.HIPAA,
            ComplianceFramework.FEDRAMP,
            ComplianceFramework.NIST_CSF,
            ComplianceFramework.CMMC,
            ComplianceFramework.SOC_3,
            ComplianceFramework.CSA_STAR,
            ComplianceFramework.NERC_CIP,
            ComplianceFramework.NYDFS,
        ]:
            with pytest.raises(NotImplementedError, match="deferred to Phase 2"):
                self.catalog.map_control(phase2, "dummy")

    def test_generate_report_phase2_raises_not_implemented(self) -> None:
        """generate_report raises NotImplementedError for Phase 2 frameworks."""
        for phase2 in [
            ComplianceFramework.HIPAA,
            ComplianceFramework.FEDRAMP,
            ComplianceFramework.NIST_CSF,
            ComplianceFramework.CMMC,
            ComplianceFramework.SOC_3,
            ComplianceFramework.CSA_STAR,
            ComplianceFramework.NERC_CIP,
            ComplianceFramework.NYDFS,
        ]:
            with pytest.raises(NotImplementedError, match="deferred to Phase 2"):
                self.catalog.generate_report(phase2)

    def test_get_art32_mappings_phase2_raises_not_implemented(self) -> None:
        """get_art32_mappings raises NotImplementedError for Phase 2 frameworks."""
        for phase2 in [
            ComplianceFramework.HIPAA,
            ComplianceFramework.FEDRAMP,
            ComplianceFramework.NIST_CSF,
            ComplianceFramework.CMMC,
            ComplianceFramework.SOC_3,
            ComplianceFramework.CSA_STAR,
            ComplianceFramework.NERC_CIP,
            ComplianceFramework.NYDFS,
        ]:
            with pytest.raises(NotImplementedError, match="deferred to Phase 2"):
                self.catalog.get_art32_mappings(phase2)

    # --- Phase 1 / Phase 2 getters ---

    def test_get_phase1_frameworks(self) -> None:
        """get_phase1_frameworks returns (ISO_27001, PCI_DSS, EU_GDPR, CCPA, SOC_2)."""
        result = self.catalog.get_phase1_frameworks()
        assert isinstance(result, tuple)
        assert len(result) == 5
        assert ComplianceFramework.ISO_27001 in result
        assert ComplianceFramework.PCI_DSS in result
        assert ComplianceFramework.EU_GDPR in result
        assert ComplianceFramework.CCPA in result
        assert ComplianceFramework.SOC_2 in result

    def test_get_phase2_frameworks(self) -> None:
        """get_phase2_frameworks returns 8 deferred frameworks per the enum."""
        result = self.catalog.get_phase2_frameworks()
        assert isinstance(result, tuple)
        assert len(result) == 8
        for fw in [
            ComplianceFramework.HIPAA,
            ComplianceFramework.FEDRAMP,
            ComplianceFramework.NIST_CSF,
            ComplianceFramework.CMMC,
            ComplianceFramework.SOC_3,
            ComplianceFramework.CSA_STAR,
            ComplianceFramework.NERC_CIP,
            ComplianceFramework.NYDFS,
        ]:
            assert fw in result

    def test_phase2_count_is_8(self) -> None:
        """get_phase2_frameworks returns exactly 8 frameworks as specified in the enum."""
        result = self.catalog.get_phase2_frameworks()
        assert len(result) == 8

    # --- list_implemented_controls ---

    def test_list_implemented_controls_iso27001(self) -> None:
        """list_implemented_controls returns control_ids for ISO_27001."""
        result = self.catalog.list_implemented_controls(ComplianceFramework.ISO_27001)
        assert isinstance(result, list)
        assert len(result) > 0
        assert "A.9.1.1" in result

    def test_list_implemented_controls_pci_dss(self) -> None:
        """list_implemented_controls returns requirement refs for PCI_DSS."""
        result = self.catalog.list_implemented_controls(ComplianceFramework.PCI_DSS)
        assert isinstance(result, list)
        assert len(result) > 0
        assert "Req 7" in result

    def test_list_implemented_controls_eu_gdpr(self) -> None:
        """list_implemented_controls returns article refs for EU_GDPR."""
        result = self.catalog.list_implemented_controls(ComplianceFramework.EU_GDPR)
        assert isinstance(result, list)
        assert len(result) > 0
        assert "Art 32(1)(a)" in result

    def test_list_implemented_controls_phase2_raises(self) -> None:
        """list_implemented_controls raises NotImplementedError for Phase 2."""
        with pytest.raises(NotImplementedError):
            self.catalog.list_implemented_controls(ComplianceFramework.HIPAA)
