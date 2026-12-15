# WQ-UNI-351
"""
Tests for ISO 27001 Art 32 Coverage — WQ-UNI-351 Phase 1.

Verifies that GDPR Art 32 (Security of processing) is properly covered
by ISO 27001 Annex A controls.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.iso_27001.mapper import ISO27001Mapper


class TestISO27001Art32Coverage:
    """Test suite for ISO 27001 Art 32 coverage."""

    def setup_method(self) -> None:
        self.mapper = ISO27001Mapper()

    def test_access_control_maps_to_art32(self) -> None:
        """ISO 27001 A.9.1.1 (access_control) is Art 32 relevant."""
        result = self.mapper.map_control("A.9.1.1")
        assert result.art32_relevance is True
        assert result.internal_control_id == "access_control"

    def test_cryptographic_controls_maps_to_art32(self) -> None:
        """ISO 27001 A.10.1.1 (cryptographic_controls) is Art 32 relevant."""
        result = self.mapper.map_control("A.10.1.1")
        assert result.art32_relevance is True
        assert result.internal_control_id == "cryptographic_controls"

    def test_incident_management_maps_to_art32(self) -> None:
        """ISO 27001 A.16.1.1 (incident_management) is Art 32 relevant."""
        result = self.mapper.map_control("A.16.1.1")
        assert result.art32_relevance is True
        assert result.internal_control_id == "incident_management"

    def test_resilience_maps_to_art32(self) -> None:
        """ISO 27001 A.17.1.1 (resilience) is Art 32 relevant."""
        result = self.mapper.map_control("A.17.1.1")
        assert result.art32_relevance is True
        assert result.internal_control_id == "resilience"

    def test_change_management_not_art32(self) -> None:
        """ISO 27001 A.12.1.1 (change_management) is NOT Art 32 relevant."""
        result = self.mapper.map_control("A.12.1.1")
        assert result.art32_relevance is False
        assert result.internal_control_id == "change_management"

    def test_art32_controls_tuple_is_not_empty(self) -> None:
        """get_art32_mappings returns at least one mapping."""
        result = self.mapper.get_art32_mappings()
        assert len(result) > 0

    def test_all_art32_controls_are_relevant(self) -> None:
        """Every control returned by get_art32_mappings has art32_relevance=True."""
        result = self.mapper.get_art32_mappings()
        assert all(m.art32_relevance for m in result)

    def test_art32_controls_include_pseudonymisation_equivalent(self) -> None:
        """ISO 27001 has controls mapping to pseudonymisation (Art 32(1)(a))."""
        result = self.mapper.get_art32_mappings()
        # A.10.1.1 (cryptographic_controls) covers the encryption aspect of Art 32(1)(a)
        clause_refs = {m.clause_ref for m in result}
        assert "A.10.1.1" in clause_refs

    def test_art32_controls_include_security_testing(self) -> None:
        """ISO 27001 has controls mapping to security testing (Art 32(1)(c))."""
        result = self.mapper.get_art32_mappings()
        clause_refs = {m.clause_ref for m in result}
        # A.14.2.3 and A.18.1.3 both map to security_testing
        assert "A.14.2.3" in clause_refs or "A.18.1.3" in clause_refs

    def test_art32_controls_include_breach_notification(self) -> None:
        """ISO 27001 has controls mapping to breach notification (Art 32(1)(d))."""
        result = self.mapper.get_art32_mappings()
        clause_refs = {m.clause_ref for m in result}
        # A.16.1.6 maps to breach_notification
        assert "A.16.1.6" in clause_refs
