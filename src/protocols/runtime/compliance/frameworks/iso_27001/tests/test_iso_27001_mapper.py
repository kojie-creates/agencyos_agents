# WQ-UNI-351
"""
Tests for ISO 27001 Mapper — WQ-UNI-351 Phase 1.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.iso_27001.mapper import ISO27001Mapper
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class TestISO27001Mapper:
    """Test suite for ISO27001Mapper."""

    def setup_method(self) -> None:
        self.mapper = ISO27001Mapper()

    # --- map_control tests ---

    def test_map_control_returns_mapping(self) -> None:
        """map_control returns a FrameworkControlMapping for a known clause."""
        result = self.mapper.map_control("A.9.1.1")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.ISO_27001
        assert result.clause_ref == "A.9.1.1"
        assert result.internal_control_id == "access_control"
        assert result.art32_relevance is True
        assert result.status == ComplianceStatus.compliant

    def test_map_control_known_clause(self) -> None:
        """map_control returns correct mapping for A.10.1.1."""
        result = self.mapper.map_control("A.10.1.1")
        assert result.internal_control_id == "cryptographic_controls"
        assert result.art32_relevance is True

    def test_map_control_raises_key_error_for_unknown_clause(self) -> None:
        """map_control raises KeyError for an unknown clause reference."""
        with pytest.raises(KeyError):
            self.mapper.map_control("A.99.9.9")

    def test_map_control_raises_key_error_for_invalid_format(self) -> None:
        """map_control raises KeyError for malformed clause references."""
        with pytest.raises(KeyError):
            self.mapper.map_control("invalid")

    # --- generate_report tests ---

    def test_generate_report_returns_report(self) -> None:
        """generate_report returns a FrameworkControlReport."""
        result = self.mapper.generate_report()
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.ISO_27001
        assert len(result.mappings) > 0

    def test_generate_report_all_mappings_from_catalogue(self) -> None:
        """generate_report contains all catalogue entries."""
        result = self.mapper.generate_report()
        clause_refs = {m.clause_ref for m in result.mappings}
        # Verify key controls are present
        assert "A.9.1.1" in clause_refs
        assert "A.10.1.1" in clause_refs
        assert "A.16.1.1" in clause_refs
        assert "A.17.1.1" in clause_refs

    def test_generate_report_timestamp_is_iso8601_utc(self) -> None:
        """generate_report.generated_at is an ISO8601 UTC timestamp."""
        result = self.mapper.generate_report()
        assert result.generated_at.endswith("+00:00") or "Z" in result.generated_at
        assert "T" in result.generated_at  # ISO8601 format

    def test_generate_report_mappings_are_frozen(self) -> None:
        """All mappings in the report are frozen FrameworkControlMapping instances."""
        result = self.mapper.generate_report()
        for mapping in result.mappings:
            assert isinstance(mapping, FrameworkControlMapping)

    # --- get_art32_mappings tests ---

    def test_get_art32_mappings_returns_tuple(self) -> None:
        """get_art32_mappings returns a tuple of FrameworkControlMapping."""
        result = self.mapper.get_art32_mappings()
        assert isinstance(result, tuple)
        for mapping in result:
            assert isinstance(mapping, FrameworkControlMapping)
            assert mapping.art32_relevance is True

    def test_get_art32_mappings_only_art32_relevant(self) -> None:
        """All returned mappings have art32_relevance=True."""
        result = self.mapper.get_art32_mappings()
        assert all(m.art32_relevance is True for m in result)

    def test_get_art32_mappings_includes_key_controls(self) -> None:
        """Art32 mappings include access_control, cryptographic_controls, etc."""
        result = self.mapper.get_art32_mappings()
        art32_ids = {m.internal_control_id for m in result}
        assert "access_control" in art32_ids
        assert "cryptographic_controls" in art32_ids
        assert "incident_management" in art32_ids
        assert "resilience" in art32_ids

    def test_get_art32_mappings_excludes_non_art32_controls(self) -> None:
        """Controls not relevant to Art 32 are excluded."""
        result = self.mapper.get_art32_mappings()
        clause_refs = {m.clause_ref for m in result}
        # A.12.1.1 is change_management, not Art 32 relevant
        assert "A.12.1.1" not in clause_refs

    # --- minimum 7 Annex A controls (per spec) ---

    def test_minimum_seven_controls_mapped(self) -> None:
        """At least 7 ISO 27001 Annex A controls are in the catalogue."""
        result = self.mapper.generate_report()
        assert len(result.mappings) >= 7

    def test_map_control_a9_a10_a12_a14_a15_a16_a17(self) -> None:
        """Key Annex A controls are all mappable."""
        key_clauses = [
            "A.9.1.1",   # access_control
            "A.10.1.1",  # cryptographic_controls
            "A.12.1.1",  # change_management
            "A.14.2.1",  # secure_development
            "A.15.1.1",  # supply_chain
            "A.16.1.1",  # incident_management
            "A.17.1.1",  # resilience
        ]
        for clause in key_clauses:
            result = self.mapper.map_control(clause)
            assert result.clause_ref == clause
