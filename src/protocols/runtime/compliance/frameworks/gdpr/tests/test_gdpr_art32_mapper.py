# WQ-UNI-351
"""
Tests for GDPR Art 32 Mapper — WQ-UNI-351 Phase 1.

Verifies that GDPRMapper correctly maps EU GDPR Art 32 controls.
IMPORTANT: This is standalone EU GDPR, distinct from UK GDPR (WQ-UNI-225).
"""

import pytest

from src.protocols.runtime.compliance.frameworks.gdpr.mapper import GDPRMapper
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class TestGDPRMapper:
    """Test suite for GDPRMapper."""

    def setup_method(self) -> None:
        self.mapper = GDPRMapper()

    # --- map_control tests ---

    def test_map_control_returns_mapping(self) -> None:
        """map_control returns a FrameworkControlMapping for Art 32(1)(a)."""
        result = self.mapper.map_control("Art 32(1)(a)")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.EU_GDPR
        assert result.clause_ref == "Art 32(1)(a)"
        assert result.internal_control_id == "pseudonymisation"
        assert result.art32_relevance is True
        assert result.status == ComplianceStatus.compliant

    def test_map_control_art_32_1_b(self) -> None:
        """map_control returns correct mapping for Art 32(1)(b)."""
        result = self.mapper.map_control("Art 32(1)(b)")
        assert result.internal_control_id == "confidentiality_assurance"
        assert result.art32_relevance is True

    def test_map_control_art_32_1_c(self) -> None:
        """map_control returns correct mapping for Art 32(1)(c)."""
        result = self.mapper.map_control("Art 32(1)(c)")
        assert result.internal_control_id == "security_testing"
        assert result.art32_relevance is True

    def test_map_control_art_32_1_d(self) -> None:
        """map_control returns correct mapping for Art 32(1)(d)."""
        result = self.mapper.map_control("Art 32(1)(d)")
        assert result.internal_control_id == "breach_notification"
        assert result.art32_relevance is True

    def test_map_control_art33(self) -> None:
        """map_control returns correct mapping for Art 33."""
        result = self.mapper.map_control("Art 33")
        assert result.internal_control_id == "breach_notification"
        assert result.art32_relevance is True

    def test_map_control_art34(self) -> None:
        """map_control returns correct mapping for Art 34."""
        result = self.mapper.map_control("Art 34")
        assert result.internal_control_id == "breach_notification"
        assert result.art32_relevance is True

    def test_map_control_raises_key_error_for_unknown_article(self) -> None:
        """map_control raises KeyError for an unknown article reference."""
        with pytest.raises(KeyError):
            self.mapper.map_control("Art 99")

    def test_map_control_raises_key_error_for_non_art32_article(self) -> None:
        """map_control raises KeyError for non-Art 32 articles (this module covers Art 32 only)."""
        with pytest.raises(KeyError):
            self.mapper.map_control("Art 5")  # Art 5 is principles, not in catalogue

    # --- generate_report tests ---

    def test_generate_report_returns_report(self) -> None:
        """generate_report returns a FrameworkControlReport."""
        result = self.mapper.generate_report()
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.EU_GDPR
        assert len(result.mappings) > 0

    def test_generate_report_all_art32_provisions_present(self) -> None:
        """generate_report contains all Art 32 sub-provisions."""
        result = self.mapper.generate_report()
        clause_refs = {m.clause_ref for m in result.mappings}
        assert "Art 32(1)(a)" in clause_refs
        assert "Art 32(1)(b)" in clause_refs
        assert "Art 32(1)(c)" in clause_refs
        assert "Art 32(1)(d)" in clause_refs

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
        """Art32 mappings include pseudonymisation, confidentiality, resilience, testing, breach."""
        result = self.mapper.get_art32_mappings()
        art32_ids = {m.internal_control_id for m in result}
        assert "pseudonymisation" in art32_ids
        assert "confidentiality_assurance" in art32_ids
        assert "resilience" in art32_ids
        assert "security_testing" in art32_ids
        assert "breach_notification" in art32_ids

    # --- minimum 4 Art 32 sub-provisions (per spec) ---

    def test_minimum_four_art32_provisions_mapped(self) -> None:
        """At least 4 GDPR Art 32 sub-provisions are in the catalogue."""
        result = self.mapper.generate_report()
        assert len(result.mappings) >= 4

    def test_map_control_all_art32_sub_provisions(self) -> None:
        """All 4 Art 32(1) sub-provisions are mappable."""
        key_articles = [
            "Art 32(1)(a)",  # pseudonymisation and encryption
            "Art 32(1)(b)",  # confidentiality, integrity, availability, resilience
            "Art 32(1)(c)",  # regular testing of security measures
            "Art 32(1)(d)",  # process for timely notification of breaches
        ]
        for article in key_articles:
            result = self.mapper.map_control(article)
            assert result.clause_ref == article
