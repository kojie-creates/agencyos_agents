"""
WQ-UNI-3084 -- Tests for CCPA real mapper (replaces Phase 2 stub tests).

Verifies CCPAMapper now returns real results instead of NotImplementedError.
"""

import pytest

from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    FrameworkControlMapping,
    FrameworkControlReport,
)
from src.protocols.runtime.compliance.frameworks.ccpa import CCPAMapper
from src.protocols.runtime.compliance.frameworks.ccpa.controls import CCPA_CONTROLS


class TestCCPAMapper:
    """Test suite for CCPAMapper (replaces Phase 2 stub)."""

    def setup_method(self) -> None:
        self.mapper = CCPAMapper()

    def test_map_control_returns_mapping(self) -> None:
        result = self.mapper.map_control("1798.100")
        assert isinstance(result, FrameworkControlMapping)
        assert result.framework == ComplianceFramework.CCPA
        assert result.clause_ref == "1798.100"

    def test_map_control_unknown_clause_raises(self) -> None:
        with pytest.raises(KeyError, match="CCPA clause not found"):
            self.mapper.map_control("nonexistent.clause")

    def test_generate_report_returns_report(self) -> None:
        result = self.mapper.generate_report()
        assert isinstance(result, FrameworkControlReport)
        assert result.framework == ComplianceFramework.CCPA
        assert len(result.mappings) > 0

    def test_get_art32_mappings_returns_empty(self) -> None:
        result = self.mapper.get_art32_mappings()
        assert isinstance(result, tuple)
        assert len(result) == 0  # No CCPA controls are art32_relevant


class TestCCPAControls:
    """Test suite for CCPA controls (now populated)."""

    def test_controls_dict_is_populated(self) -> None:
        assert len(CCPA_CONTROLS) > 0
        assert "1798.100" in CCPA_CONTROLS
        assert "1798.105" in CCPA_CONTROLS
        assert "1798.120" in CCPA_CONTROLS
        assert "1798.106" in CCPA_CONTROLS
        assert "1798.121" in CCPA_CONTROLS
        assert "1798.125" in CCPA_CONTROLS

    def test_controls_have_required_keys(self) -> None:
        for clause_ref, control in CCPA_CONTROLS.items():
            assert "internal_control_id" in control
            assert "title" in control
            assert "description" in control
            assert "status" in control

    def test_all_rights_mapped(self) -> None:
        assert len(CCPA_CONTROLS) >= 7  # 6 consumer rights + 2 for right to know
