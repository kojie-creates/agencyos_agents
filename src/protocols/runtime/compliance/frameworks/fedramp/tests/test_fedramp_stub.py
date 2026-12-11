"""
Tests for FedRAMP mapper delegation (WQ-UNI-3083).

Verifies that FedRAMPMapper delegates to the real engine instead of
raising NotImplementedError.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.frameworks.fedramp import FedRAMPMapper
from src.protocols.runtime.compliance.frameworks.fedramp.controls import FEDRAMP_CONTROLS
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class TestFedRAMPMapper:
    """Test suite for FedRAMPMapper delegation."""

    def setup_method(self) -> None:
        self.mapper = FedRAMPMapper()

    def test_map_control_returns_mapping(self) -> None:
        """map_control returns a FrameworkControlMapping for known controls."""
        result = self.mapper.map_control("AC-1")
        assert isinstance(result, FrameworkControlMapping)
        assert result.clause_ref == "AC-1"
        assert result.description is not None
        assert result.framework == ComplianceFramework.FEDRAMP

    def test_map_control_unknown_raises(self) -> None:
        """map_control raises for unknown control_id."""
        with pytest.raises(KeyError):
            self.mapper.map_control("NONEXISTENT-99")

    def test_generate_report_returns_report(self) -> None:
        """generate_report returns a FrameworkControlReport."""
        report = self.mapper.generate_report()
        assert isinstance(report, FrameworkControlReport)
        assert report.framework == ComplianceFramework.FEDRAMP
        assert len(report.mappings) >= 20

    def test_get_art32_mappings_returns_tuple(self) -> None:
        """get_art32_mappings returns a tuple of relevant control IDs."""
        mappings = self.mapper.get_art32_mappings()
        assert isinstance(mappings, tuple)
        assert len(mappings) > 0
        assert "AC-1" in mappings
        assert "SI-2" in mappings


class TestFedRAMPControls:
    """Test suite for FedRAMP controls data."""

    def test_controls_dict_is_empty(self) -> None:
        """FEDRAMP_CONTROLS remains empty (controls live in fedramp/controls.py)."""
        assert FEDRAMP_CONTROLS == {}
