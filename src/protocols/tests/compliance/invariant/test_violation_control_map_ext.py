"""
Tests for WQ-UNI-1000: GOV-R020 through GOV-R026 violation control map entries.

REQ-1000-001: GOV-R020 through GOV-R026 defined with correct UCL control IDs and ResolutionTypes.
REQ-1000-003: Existing GOV-R001-019 mappings remain unchanged; map version incremented.
REQ-1000-004: Each new entry has UnblockingConditionTemplate with expected ConditionType.
"""

import pytest

from src.protocols.runtime.compliance.invariant.violation_control_map import (
    VIOLATION_CONTROL_MAP,
    get_mapping,
    get_map_version,
    UnblockingConditionTemplate,
    UnmappedRuleError,
    ResolutionType,
)


class TestGOVRuleMappings:
    """REQ-1000-001: GOV-R020 through GOV-R026 entries."""

    def test_gov_r020_exists(self):
        """GOV-R020 maps to UCL-037 with EXISTENCE resolution."""
        entry = get_mapping("GOV-R020")
        assert entry.control_id == "UCL-037"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r021_exists(self):
        """GOV-R021 maps to UCL-038 with EXISTENCE resolution."""
        entry = get_mapping("GOV-R021")
        assert entry.control_id == "UCL-038"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r022_exists(self):
        """GOV-R022 maps to UCL-039 with EXISTENCE resolution."""
        entry = get_mapping("GOV-R022")
        assert entry.control_id == "UCL-039"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r023_exists(self):
        """GOV-R023 maps to UCL-043 with VALIDITY resolution."""
        entry = get_mapping("GOV-R023")
        assert entry.control_id == "UCL-043"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_gov_r024_exists(self):
        """GOV-R024 maps to UCL-044 with VALIDITY resolution."""
        entry = get_mapping("GOV-R024")
        assert entry.control_id == "UCL-044"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_gov_r025_exists(self):
        """GOV-R025 maps to UCL-045 with EXISTENCE resolution."""
        entry = get_mapping("GOV-R025")
        assert entry.control_id == "UCL-045"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r026_exists(self):
        """GOV-R026 maps to UCL-027 with VALIDITY resolution."""
        entry = get_mapping("GOV-R026")
        assert entry.control_id == "UCL-027"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_all_new_mappings_accessible(self):
        """All eight GOV-R020 through GOV-R026 return without UnmappedRuleError."""
        for rule_id in [f"GOV-R{str(i).zfill(3)}" for i in range(20, 27)]:
            entry = get_mapping(rule_id)
            assert entry is not None
            assert entry.control_id.startswith("UCL-")

    def test_unmapped_rule_still_raises(self):
        """An unmapped rule still raises UnmappedRuleError."""
        with pytest.raises(UnmappedRuleError):
            get_mapping("GOV-R999")


class TestExistingMappingsPreserved:
    """REQ-1000-003: Existing GOV-R001-019 mappings remain unchanged."""

    def test_gov_r001_unchanged(self):
        entry = get_mapping("GOV-R001")
        assert entry.control_id == "UCL-012"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r002_unchanged(self):
        entry = get_mapping("GOV-R002")
        assert entry.control_id == "UCL-013"
        assert entry.resolution_type == ResolutionType.AUTHORITY

    def test_gov_r003_unchanged(self):
        entry = get_mapping("GOV-R003")
        assert entry.control_id == "UCL-012"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_gov_r004_unchanged(self):
        entry = get_mapping("GOV-R004")
        assert entry.control_id == "UCL-011"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r005_unchanged(self):
        entry = get_mapping("GOV-R005")
        assert entry.control_id == "UCL-014"
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_gov_r006_unchanged(self):
        entry = get_mapping("GOV-R006")
        assert entry.control_id == "UCL-013"
        assert entry.resolution_type == ResolutionType.AUTHORITY

    def test_gov_r007_unchanged(self):
        entry = get_mapping("GOV-R007")
        assert entry.control_id == "UCL-015"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_gov_r008_unchanged(self):
        entry = get_mapping("GOV-R008")
        assert entry.control_id == "UCL-004"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_gov_r009_unchanged(self):
        entry = get_mapping("GOV-R009")
        assert entry.control_id == "UCL-016"
        assert entry.resolution_type == ResolutionType.AUTHORITY

    def test_gov_r010_unchanged(self):
        entry = get_mapping("GOV-R010")
        assert entry.control_id == "UCL-010"
        assert entry.resolution_type == ResolutionType.VALIDITY

    def test_gov_r011_unchanged(self):
        entry = get_mapping("GOV-R011")
        assert entry.control_id == "UCL-020"
        assert entry.resolution_type == ResolutionType.AUTHORITY

    def test_gov_r012_unchanged(self):
        entry = get_mapping("GOV-R012")
        assert entry.control_id == "UCL-021"
        assert entry.resolution_type == ResolutionType.AUTHORITY

    def test_gov_r013_through_r019_unchanged(self):
        """GOV-R013 through GOV-R019 all return pre-existing values."""
        expected = {
            "GOV-R013": ("UCL-030", ResolutionType.EXISTENCE),
            "GOV-R014": ("UCL-031", ResolutionType.STRUCTURAL),
            "GOV-R015": ("UCL-032", ResolutionType.EXISTENCE),
            "GOV-R016": ("UCL-033", ResolutionType.EXISTENCE),
            "GOV-R017": ("UCL-034", ResolutionType.EXISTENCE),
            "GOV-R018": ("UCL-035", ResolutionType.EXISTENCE),
            "GOV-R019": ("UCL-036", ResolutionType.VALIDITY),
        }
        for rule_id, (ctrl, rtype) in expected.items():
            entry = get_mapping(rule_id)
            assert entry.control_id == ctrl, f"{rule_id}: expected {ctrl}, got {entry.control_id}"
            assert entry.resolution_type == rtype, f"{rule_id}: expected {rtype}, got {entry.resolution_type}"

    def test_map_version_incremented(self):
        """_map_version is incremented (was 1, now 2 after adding 7 entries)."""
        version = get_map_version()
        assert version == 2, f"Expected map version 2, got {version}"


class TestUnblockingConditionTemplates:
    """REQ-1000-004: Each new entry has UnblockingConditionTemplate with expected ConditionType."""

    @pytest.mark.parametrize("gov_rule,expected_condition_type", [
        ("GOV-R020", "DATA_GOVERNANCE_COMPLIANT"),
        ("GOV-R021", "TECHNICAL_DOC_COMPLIANT"),
        ("GOV-R022", "LOGGING_COMPLIANT"),
        ("GOV-R023", "TRANSPARENCY_COMPLIANT"),
        ("GOV-R024", "TECHNICAL_ROBUSTNESS_COMPLIANT"),
        ("GOV-R025", "AI_LITERACY_COMPLIANT"),
    ])
    def test_new_entry_has_expected_condition_type(self, gov_rule, expected_condition_type):
        """Each GOV-R020-R025 entry has a template matching its expected ConditionType."""
        entry = get_mapping(gov_rule)
        assert len(entry.unblocking_condition_templates) > 0, (
            f"{gov_rule} should have at least one UnblockingConditionTemplate"
        )
        template = entry.unblocking_condition_templates[0]
        assert template.condition_type.name == expected_condition_type, (
            f"{gov_rule}: expected condition type {expected_condition_type}, "
            f"got {template.condition_type.name}"
        )

    def test_gov_r026_no_unblocking_conditions(self):
        """GOV-R026 (FRIA) has no unblocking condition template (T1 hard block)."""
        entry = get_mapping("GOV-R026")
        assert len(entry.unblocking_condition_templates) == 0
