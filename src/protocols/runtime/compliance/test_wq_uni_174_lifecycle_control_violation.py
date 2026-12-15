"""
WQ-UNI-174 — Lifecycle Coverage Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when uncovered stages or bypass vulns exist
2. Clean path (all stages covered, no bypass vulns) does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.lifecycle_coverage_engine import (
    generate_lifecycle_coverage_report,
    LifecycleStage,
)


class TestLifecycleCoverageControlViolationIntegration:
    """Test ControlViolationWriter integration in LifecycleCoverageEngine."""

    def test_violation_path_emits_record(self):
        """Uncovered stages emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()

        # Create stage inputs that result in uncovered stages (0% coverage)
        stage_inputs = {
            "design": {"controls": [], "bypass_blocked": True},
            "training": {"controls": [], "bypass_blocked": True},
            "testing": {"controls": [], "bypass_blocked": True},
            "deployment": {"controls": [], "bypass_blocked": True},
            "operation": {"controls": [], "bypass_blocked": True},
            "monitoring": {"controls": [], "bypass_blocked": True},
            "decommission": {"controls": [], "bypass_blocked": True},
        }

        # Act
        report = generate_lifecycle_coverage_report(
            stage_inputs=stage_inputs,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=mock_writer,
        )

        # Assert
        assert len(report.uncovered_stages) == 7  # All stages uncovered
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-011"
        assert record.violation_type == "lifecycle_coverage_violation"
        assert record.blocked is False

    def test_bypass_vulnerability_emits_record(self):
        """Bypass vulnerabilities emits ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()

        # Create stage inputs with bypass vulnerabilities (bypass_blocked=False)
        stage_inputs = {
            "design": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": False},
            "training": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "testing": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "deployment": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "operation": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "monitoring": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "decommission": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
        }

        # Act
        report = generate_lifecycle_coverage_report(
            stage_inputs=stage_inputs,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=mock_writer,
        )

        # Assert
        assert len(report.bypass_vulnerabilities) == 1  # design has bypass vuln
        mock_writer.write.assert_called_once()

    def test_clean_path_no_emit(self):
        """All stages covered, no bypass vulns does NOT emit."""
        # Arrange
        mock_writer = MagicMock()

        # Create stage inputs with full coverage and no bypass vulnerabilities
        stage_inputs = {
            "design": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "training": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "testing": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "deployment": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "operation": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "monitoring": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
            "decommission": {"controls": [{"control_id": "CTRL-001", "required": True, "implemented": True}], "bypass_blocked": True},
        }

        # Act
        report = generate_lifecycle_coverage_report(
            stage_inputs=stage_inputs,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=mock_writer,
        )

        # Assert
        assert len(report.uncovered_stages) == 0
        assert len(report.bypass_vulnerabilities) == 0
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        stage_inputs = {
            "design": {"controls": [], "bypass_blocked": True},
            "training": {"controls": [], "bypass_blocked": True},
            "testing": {"controls": [], "bypass_blocked": True},
            "deployment": {"controls": [], "bypass_blocked": True},
            "operation": {"controls": [], "bypass_blocked": True},
            "monitoring": {"controls": [], "bypass_blocked": True},
            "decommission": {"controls": [], "bypass_blocked": True},
        }

        # Act + Assert: Should not raise
        report = generate_lifecycle_coverage_report(
            stage_inputs=stage_inputs,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=None,
        )

        assert len(report.uncovered_stages) == 7
