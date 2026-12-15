"""
Tests for FrameworkBridge — WQ-UNI-008
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.multi_framework.framework_bridge import (
    FrameworkBridge,
    NormalizedControl,
    KNOWN_FRAMEWORKS,
)

VALID_TEMPORAL = {
    "valid_from": "2020-01-01T00:00:00+00:00",
    "valid_until": "2099-12-31T00:00:00+00:00",
}


class TestUclNormalizesToCommonSchema:
    """test_ucl_normalizes_to_common_schema"""

    def test_ucl_enabled_normalizes_to_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "ucl",
            {"control_state": "enabled", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.framework == "ucl"
        assert result.required_state == "compliant"
        assert result.status == "ok"
        assert result.control_id == "UCL-001"

    def test_ucl_disabled_normalizes_to_non_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "ucl",
            {"control_state": "disabled", **VALID_TEMPORAL},
            "UCL-002",
        )
        assert result is not None
        assert result.required_state == "non_compliant"

    def test_ucl_required_normalizes_to_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "ucl",
            {"control_state": "required", **VALID_TEMPORAL},
            "UCL-003",
        )
        assert result is not None
        assert result.required_state == "compliant"

    def test_ucl_missing_control_state_returns_unverifiable(self):
        bridge = FrameworkBridge()
        result = bridge.normalize("ucl", {**VALID_TEMPORAL}, "UCL-004")
        assert result is not None
        assert result.required_state == "unverifiable"
        assert result.status == "unverifiable"

    def test_ucl_case_insensitive_framework_name(self):
        bridge = FrameworkBridge()
        result = bridge.normalize("UCL", {"control_state": "enabled", **VALID_TEMPORAL}, "UCL-001")
        assert result is not None
        assert result.framework == "ucl"
        assert result.required_state == "compliant"


class TestIso27001NormalizesToCommonSchema:
    """test_iso27001_normalizes_to_common_schema"""

    def test_iso27001_implemented_normalizes_to_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "iso27001",
            {"control_status": "implemented", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.framework == "iso27001"
        assert result.required_state == "compliant"
        assert result.status == "ok"

    def test_iso27001_not_implemented_normalizes_to_non_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "iso27001",
            {"control_status": "not_implemented", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.required_state == "non_compliant"

    def test_iso27001_partial_normalizes_to_partial(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "iso27001",
            {"control_status": "partial", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.required_state == "partial"

    def test_iso27001_missing_control_status_returns_unverifiable(self):
        bridge = FrameworkBridge()
        result = bridge.normalize("iso27001", {**VALID_TEMPORAL}, "UCL-001")
        assert result is not None
        assert result.status == "unverifiable"

    def test_iso27001_not_applicable_returns_unverifiable(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "iso27001",
            {"control_status": "not_applicable", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.required_state == "unverifiable"


class TestSoc2NormalizesToCommonSchema:
    """test_soc2_normalizes_to_common_schema"""

    def test_soc2_effective_normalizes_to_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "soc2",
            {"control_effective": "effective", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.framework == "soc2"
        assert result.required_state == "compliant"
        assert result.status == "ok"

    def test_soc2_ineffective_normalizes_to_non_compliant(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "soc2",
            {"control_effective": "ineffective", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.required_state == "non_compliant"

    def test_soc2_not_tested_normalizes_to_unverifiable(self):
        bridge = FrameworkBridge()
        result = bridge.normalize(
            "soc2",
            {"control_effective": "not_tested", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is not None
        assert result.required_state == "unverifiable"
        assert result.status == "unverifiable"

    def test_soc2_missing_control_effective_returns_unverifiable(self):
        bridge = FrameworkBridge()
        result = bridge.normalize("soc2", {**VALID_TEMPORAL}, "UCL-001")
        assert result is not None
        assert result.status == "unverifiable"


class TestUnknownFrameworkEmitsUnverifiable:
    """test_unknown_framework_emits_unverifiable"""

    @pytest.mark.parametrize("unknown_fw", [
        "gdpr",
        "hipaa",
        "pci_dss",
        "ccpa",
        "nist",
        "",
        "unknown_framework_xyz",
    ])
    def test_unknown_framework_emits_unverifiable(self, unknown_fw: str):
        """
        Any framework name not in KNOWN_FRAMEWORKS must cause normalize()
        to return None — the caller must treat this as UNVERIFIABLE.
        """
        bridge = FrameworkBridge()
        result = bridge.normalize(
            unknown_fw,
            {"control_state": "enabled", **VALID_TEMPORAL},
            "UCL-001",
        )
        assert result is None, (
            f"Expected None for unknown framework '{unknown_fw}', got {result}"
        )

    def test_known_frameworks_constant_contains_expected_values(self):
        """KNOWN_FRAMEWORKS must contain exactly ucl, iso27001, soc2."""
        assert "ucl" in KNOWN_FRAMEWORKS
        assert "iso27001" in KNOWN_FRAMEWORKS
        assert "soc2" in KNOWN_FRAMEWORKS
        assert len(KNOWN_FRAMEWORKS) == 3
