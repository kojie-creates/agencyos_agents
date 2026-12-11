# WQ-UNI-173
"""
WQ-UNI-173 — Tests for new violation type entries in compliance_violation_mapper.py.

Covers:
  - privacy_governance_violation maps to UCL-014 / EXISTENCE.
  - security_training_violation maps to UCL-017 / EXISTENCE.
  - get_compliance_mapping() resolves both correctly.
  - No regression: all pre-existing violation types still resolve correctly.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
    COMPLIANCE_VIOLATION_MAP,
    ComplianceViolationEntry,
    UnmappedViolationTypeError,
    get_compliance_mapping,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType


# ---------------------------------------------------------------------------
# Tests: new entries
# ---------------------------------------------------------------------------

class TestPrivacyGovernanceViolationMapping:
    def test_mapping_exists(self):
        assert "privacy_governance_violation" in COMPLIANCE_VIOLATION_MAP

    def test_control_id(self):
        entry = get_compliance_mapping("privacy_governance_violation")
        assert entry.control_id == "UCL-014"

    def test_resolution_type(self):
        entry = get_compliance_mapping("privacy_governance_violation")
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_returns_compliance_violation_entry(self):
        entry = get_compliance_mapping("privacy_governance_violation")
        assert isinstance(entry, ComplianceViolationEntry)


class TestSecurityTrainingViolationMapping:
    def test_mapping_exists(self):
        assert "security_training_violation" in COMPLIANCE_VIOLATION_MAP

    def test_control_id(self):
        entry = get_compliance_mapping("security_training_violation")
        assert entry.control_id == "UCL-017"

    def test_resolution_type(self):
        entry = get_compliance_mapping("security_training_violation")
        assert entry.resolution_type == ResolutionType.EXISTENCE

    def test_returns_compliance_violation_entry(self):
        entry = get_compliance_mapping("security_training_violation")
        assert isinstance(entry, ComplianceViolationEntry)


# ---------------------------------------------------------------------------
# Tests: no regression on pre-existing entries
# ---------------------------------------------------------------------------

EXISTING_MAPPINGS = [
    ("vendor_risk_escalation", "UCL-009", ResolutionType.EXISTENCE),
    ("hipaa_audit_violation", "UCL-014", ResolutionType.EXISTENCE),
    ("eu_ai_act_high_risk_violation", "UCL-013", ResolutionType.STRUCTURAL),
    ("cra_vulnerability_violation", "UCL-011", ResolutionType.EXISTENCE),
    ("sod_conflict_violation", "UCL-016", ResolutionType.AUTHORITY),
    ("attestation_integrity_violation", "UCL-006", ResolutionType.EXISTENCE),
    ("framework_registration_violation", "UCL-015", ResolutionType.EXISTENCE),
]


class TestNoRegressionExistingMappings:
    @pytest.mark.parametrize("violation_type,expected_control,expected_resolution", EXISTING_MAPPINGS)
    def test_existing_mapping_unchanged(
        self,
        violation_type: str,
        expected_control: str,
        expected_resolution: ResolutionType,
    ):
        entry = get_compliance_mapping(violation_type)
        assert entry.control_id == expected_control
        assert entry.resolution_type == expected_resolution


# ---------------------------------------------------------------------------
# Tests: fail-closed behaviour
# ---------------------------------------------------------------------------

class TestUnmappedViolationType:
    def test_unknown_type_raises_unmapped_error(self):
        with pytest.raises(UnmappedViolationTypeError):
            get_compliance_mapping("totally_unknown_violation_type_xyz")

    def test_error_message_contains_known_types(self):
        with pytest.raises(UnmappedViolationTypeError) as exc_info:
            get_compliance_mapping("totally_unknown_violation_type_xyz")
        msg = str(exc_info.value)
        assert "privacy_governance_violation" in msg
        assert "security_training_violation" in msg
