# WQ-UNI-3208
"""
Tests for SOC2Mapper — WQ-UNI-3208 Phase 1.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.soc2.mapper import SOC2Mapper
from src.protocols.runtime.compliance.frameworks.soc2.controls import SOC_2_CONTROLS
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class TestSOC2Mapper:
    """Test suite for SOC2Mapper."""

    def setup_method(self) -> None:
        self.mapper = SOC2Mapper()

    # --- map_control ---

    def test_map_control_cc61_returns_mapping(self) -> None:
        result = self.mapper.map_control("CC6.1")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.SOC_2
        assert result.clause_ref == "CC6.1"
        assert result.internal_control_id == "access_control"
        assert result.art32_relevance is True
        assert result.status == ComplianceStatus.compliant

    def test_map_control_cc91_resilience(self) -> None:
        result = self.mapper.map_control("CC9.1")
        assert result.internal_control_id == "resilience"
        assert result.art32_relevance is True

    def test_map_control_unknown_raises_key_error(self) -> None:
        with pytest.raises(KeyError):
            self.mapper.map_control("CC99.99")

    # --- generate_report ---

    def test_generate_report_returns_report(self) -> None:
        result = self.mapper.generate_report()
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.SOC_2
        assert len(result.mappings) == len(SOC_2_CONTROLS)

    def test_generate_report_covers_all_cc_families(self) -> None:
        result = self.mapper.generate_report()
        prefixes = {m.clause_ref.split(".")[0] for m in result.mappings}
        for fam in ("CC1", "CC2", "CC3", "CC4", "CC5", "CC6", "CC7", "CC8", "CC9"):
            assert fam in prefixes, f"Missing CC family: {fam}"

    def test_generate_report_timestamp_is_iso8601(self) -> None:
        result = self.mapper.generate_report()
        assert "T" in result.generated_at
        assert result.generated_at.endswith("+00:00") or "Z" in result.generated_at

    # --- get_art32_mappings ---

    def test_get_art32_mappings_only_returns_relevant(self) -> None:
        result = self.mapper.get_art32_mappings()
        assert isinstance(result, tuple)
        assert len(result) > 0
        for mapping in result:
            assert mapping.art32_relevance is True

    def test_get_art32_mappings_excludes_non_art32(self) -> None:
        result = self.mapper.get_art32_mappings()
        clause_refs = {m.clause_ref for m in result}
        # CC1.1 / CC1.4 / CC5.2 / CC8.1 are not Art 32 relevant
        assert "CC1.1" not in clause_refs
        assert "CC8.1" not in clause_refs

    # --- internal_control_id reuse ---

    def test_internal_control_ids_reuse_existing_vocab(self) -> None:
        """All SOC 2 internal_control_ids must come from existing vocabulary."""
        existing = {
            "access_control", "breach_notification", "change_management",
            "cryptographic_controls", "encryption_at_rest", "encryption_in_transit",
            "incident_management", "incident_response", "logging_monitoring",
            "network_security", "pseudonymisation", "regulatory_compliance",
            "resilience", "secure_development", "security_testing",
            "supply_chain", "vulnerability_management",
        }
        for ctrl_id, _, _ in SOC_2_CONTROLS.values():
            assert ctrl_id in existing, f"Unknown internal_control_id: {ctrl_id}"
