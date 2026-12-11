# WQ-UNI-351
"""
Tests for PCI DSS Mapper — WQ-UNI-351 Phase 1.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.pci_dss.mapper import PCIDSSMapper
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class TestPCIDSSMapper:
    """Test suite for PCIDSSMapper."""

    def setup_method(self) -> None:
        self.mapper = PCIDSSMapper()

    # --- map_control tests ---

    def test_map_control_returns_mapping(self) -> None:
        """map_control returns a FrameworkControlMapping for a known requirement."""
        result = self.mapper.map_control("Req 7")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.PCI_DSS
        assert result.clause_ref == "Req 7"
        assert result.internal_control_id == "access_control"
        assert result.art32_relevance is True
        assert result.status == ComplianceStatus.compliant

    def test_map_control_req3(self) -> None:
        """map_control returns correct mapping for Req 3."""
        result = self.mapper.map_control("Req 3")
        assert result.internal_control_id == "encryption_at_rest"
        assert result.art32_relevance is True

    def test_map_control_req4(self) -> None:
        """map_control returns correct mapping for Req 4."""
        result = self.mapper.map_control("Req 4")
        assert result.internal_control_id == "encryption_in_transit"
        assert result.art32_relevance is True

    def test_map_control_req6(self) -> None:
        """map_control returns correct mapping for Req 6."""
        result = self.mapper.map_control("Req 6")
        assert result.internal_control_id == "vulnerability_management"
        assert result.art32_relevance is True

    def test_map_control_req10(self) -> None:
        """map_control returns correct mapping for Req 10."""
        result = self.mapper.map_control("Req 10")
        assert result.internal_control_id == "logging_monitoring"
        assert result.art32_relevance is True

    def test_map_control_req12_10(self) -> None:
        """map_control returns correct mapping for Req 12.10."""
        result = self.mapper.map_control("Req 12.10")
        assert result.internal_control_id == "incident_response"
        assert result.art32_relevance is True

    def test_map_control_raises_key_error_for_unknown_requirement(self) -> None:
        """map_control raises KeyError for an unknown requirement reference."""
        with pytest.raises(KeyError):
            self.mapper.map_control("Req 99")

    def test_map_control_raises_key_error_for_invalid_format(self) -> None:
        """map_control raises KeyError for malformed requirement references."""
        with pytest.raises(KeyError):
            self.mapper.map_control("invalid")

    # --- generate_report tests ---

    def test_generate_report_returns_report(self) -> None:
        """generate_report returns a FrameworkControlReport."""
        result = self.mapper.generate_report()
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.PCI_DSS
        assert len(result.mappings) > 0

    def test_generate_report_all_key_requirements_present(self) -> None:
        """generate_report contains key PCI DSS requirements."""
        result = self.mapper.generate_report()
        clause_refs = {m.clause_ref for m in result.mappings}
        assert "Req 3" in clause_refs
        assert "Req 4" in clause_refs
        assert "Req 6" in clause_refs
        assert "Req 7" in clause_refs
        assert "Req 10" in clause_refs
        assert "Req 12.10" in clause_refs

    def test_generate_report_timestamp_is_iso8601_utc(self) -> None:
        """generate_report.generated_at is an ISO8601 UTC timestamp."""
        result = self.mapper.generate_report()
        assert result.generated_at.endswith("+00:00") or "Z" in result.generated_at
        assert "T" in result.generated_at

    # --- get_art32_mappings tests ---

    def test_get_art32_mappings_returns_tuple(self) -> None:
        """get_art32_mappings returns a tuple of FrameworkControlMapping."""
        result = self.mapper.get_art32_mappings()
        assert isinstance(result, tuple)
        for mapping in result:
            assert isinstance(mapping, FrameworkControlMapping)
            assert mapping.art32_relevance is True

    def test_get_art32_mappings_all_art32_relevant(self) -> None:
        """All returned mappings have art32_relevance=True."""
        result = self.mapper.get_art32_mappings()
        assert all(m.art32_relevance for m in result)

    def test_get_art32_mappings_includes_key_controls(self) -> None:
        """Art32 mappings include key PCI DSS controls."""
        result = self.mapper.get_art32_mappings()
        art32_ids = {m.internal_control_id for m in result}
        assert "access_control" in art32_ids
        assert "encryption_at_rest" in art32_ids
        assert "encryption_in_transit" in art32_ids
        assert "vulnerability_management" in art32_ids
        assert "logging_monitoring" in art32_ids
        assert "incident_response" in art32_ids

    # --- minimum 6 PCI DSS requirements (per spec) ---

    def test_minimum_six_requirements_mapped(self) -> None:
        """At least 6 PCI DSS requirements are in the catalogue."""
        result = self.mapper.generate_report()
        assert len(result.mappings) >= 6

    def test_map_control_req3_req4_req6_req7_req10_req12_10(self) -> None:
        """All 6 key PCI DSS requirements are mappable."""
        key_reqs = [
            "Req 3",        # encryption_at_rest
            "Req 4",        # encryption_in_transit
            "Req 6",        # vulnerability_management
            "Req 7",        # access_control
            "Req 10",       # logging_monitoring
            "Req 12.10",    # incident_response
        ]
        for req in key_reqs:
            result = self.mapper.map_control(req)
            assert result.clause_ref == req
