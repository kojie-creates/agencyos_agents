# WQ-UNI-351
"""
Tests for PCI DSS Art 32 Coverage — WQ-UNI-351 Phase 1.

Verifies that GDPR Art 32 (Security of processing) is properly covered
by PCI DSS controls.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.pci_dss.mapper import PCIDSSMapper


class TestPCIDSSArt32Coverage:
    """Test suite for PCI DSS Art 32 coverage."""

    def setup_method(self) -> None:
        self.mapper = PCIDSSMapper()

    def test_access_control_maps_to_art32(self) -> None:
        """PCI DSS Req 7 (access_control) is Art 32 relevant."""
        result = self.mapper.map_control("Req 7")
        assert result.art32_relevance is True
        assert result.internal_control_id == "access_control"

    def test_encryption_at_rest_maps_to_art32(self) -> None:
        """PCI DSS Req 3 (encryption_at_rest) is Art 32 relevant."""
        result = self.mapper.map_control("Req 3")
        assert result.art32_relevance is True
        assert result.internal_control_id == "encryption_at_rest"

    def test_encryption_in_transit_maps_to_art32(self) -> None:
        """PCI DSS Req 4 (encryption_in_transit) is Art 32 relevant."""
        result = self.mapper.map_control("Req 4")
        assert result.art32_relevance is True
        assert result.internal_control_id == "encryption_in_transit"

    def test_vulnerability_management_maps_to_art32(self) -> None:
        """PCI DSS Req 6 (vulnerability_management) is Art 32 relevant."""
        result = self.mapper.map_control("Req 6")
        assert result.art32_relevance is True
        assert result.internal_control_id == "vulnerability_management"

    def test_logging_monitoring_maps_to_art32(self) -> None:
        """PCI DSS Req 10 (logging_monitoring) is Art 32 relevant."""
        result = self.mapper.map_control("Req 10")
        assert result.art32_relevance is True
        assert result.internal_control_id == "logging_monitoring"

    def test_incident_response_maps_to_art32(self) -> None:
        """PCI DSS Req 12.10 (incident_response) is Art 32 relevant."""
        result = self.mapper.map_control("Req 12.10")
        assert result.art32_relevance is True
        assert result.internal_control_id == "incident_response"

    def test_resilience_maps_to_art32(self) -> None:
        """PCI DSS Req 12.10.4 (resilience) is Art 32 relevant."""
        result = self.mapper.map_control("Req 12.10.4")
        assert result.art32_relevance is True
        assert result.internal_control_id == "resilience"

    def test_pseudonymisation_maps_to_art32(self) -> None:
        """PCI DSS Req 3.3 (pseudonymisation) is Art 32 relevant."""
        result = self.mapper.map_control("Req 3.3")
        assert result.art32_relevance is True
        assert result.internal_control_id == "pseudonymisation"

    def test_get_art32_mappings_returns_non_empty(self) -> None:
        """get_art32_mappings returns at least one mapping."""
        result = self.mapper.get_art32_mappings()
        assert len(result) > 0

    def test_all_art32_controls_are_relevant(self) -> None:
        """Every control returned by get_art32_mappings has art32_relevance=True."""
        result = self.mapper.get_art32_mappings()
        assert all(m.art32_relevance for m in result)
