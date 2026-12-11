"""
WQ-UNI-3184 — ART-28 Deployer Obligations Engine ControlViolationWriter Integration Tests.

Tests verify:
1. All obligations met -> passed=True, no violation emitted
2. Usage boundary violated -> passed=False, emits violation
3. No monitoring -> passed=False
4. No human oversight -> passed=False
5. No log preservation -> passed=False
6. Multiple failures -> all gaps reported in assessment
7. Missing control_writer (None) does not crash

WQ-UNI-3184 design reference: team/handoffs/WQ-UNI-3184_architect_design.md
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art28_deployer_obligations import (
    ART28DeployerObligationsEngine,
    ART28DeployerObligationsInput,
    ART28DeployerObligationsAssessment,
)


class TestART28DeployerObligationsControlViolationIntegration:
    """Test ControlViolationWriter integration in ART28DeployerObligationsEngine."""

    def test_all_obligations_met_passes(self):
        """All obligations satisfied returns passed=True and no violation emitted."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART28DeployerObligationsEngine(control_writer=mock_writer)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=True,
            monitoring_active=True,
            human_oversight_configured=True,
            log_preservation_active=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is True
        assert assessment.usage_boundary_compliance is True
        assert assessment.monitoring_active is True
        assert assessment.human_oversight_configured is True
        assert assessment.log_preservation_active is True
        assert assessment.gap_description == "no gaps detected"
        mock_writer.write.assert_not_called()

    def test_usage_boundary_violation_emits(self):
        """Usage boundary not compliant emits violation and returns passed=False."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART28DeployerObligationsEngine(control_writer=mock_writer)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=False,
            monitoring_active=True,
            human_oversight_configured=True,
            log_preservation_active=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.usage_boundary_compliance is False
        assert "deployer_usage_boundary_violation" in assessment.gap_description
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-025"
        assert record.violation_type == "eu_ai_act_art28_deployer_obligations_violation"

    def test_no_monitoring_returns_false(self):
        """Monitoring inactive returns passed=False and emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART28DeployerObligationsEngine(control_writer=mock_writer)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=True,
            monitoring_active=False,
            human_oversight_configured=True,
            log_preservation_active=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.monitoring_active is False
        assert "deployer_monitoring_inactive" in assessment.gap_description
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-025"

    def test_no_human_oversight_returns_false(self):
        """Human oversight not configured returns passed=False and emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART28DeployerObligationsEngine(control_writer=mock_writer)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=True,
            monitoring_active=True,
            human_oversight_configured=False,
            log_preservation_active=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.human_oversight_configured is False
        assert "deployer_human_oversight_missing" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_no_log_preservation_returns_false(self):
        """Log preservation inactive returns passed=False and emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART28DeployerObligationsEngine(control_writer=mock_writer)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=True,
            monitoring_active=True,
            human_oversight_configured=True,
            log_preservation_active=False,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.log_preservation_active is False
        assert "deployer_log_preservation_inactive" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_multiple_failures_reports_all_gaps(self):
        """Multiple obligation failures report all gaps in description."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART28DeployerObligationsEngine(control_writer=mock_writer)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=False,
            monitoring_active=True,
            human_oversight_configured=False,
            log_preservation_active=False,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.usage_boundary_compliance is False
        assert assessment.monitoring_active is True
        assert assessment.human_oversight_configured is False
        assert assessment.log_preservation_active is False
        # Should contain all three gaps
        assert "deployer_usage_boundary_violation" in assessment.gap_description
        assert "deployer_human_oversight_missing" in assessment.gap_description
        assert "deployer_log_preservation_inactive" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART28DeployerObligationsEngine(control_writer=None)

        input_data = ART28DeployerObligationsInput(
            system_id="test-system-001",
            usage_boundary_compliant=False,
            monitoring_active=False,
            human_oversight_configured=False,
            log_preservation_active=False,
        )

        # Act + Assert: Should not raise
        assessment = engine.check(input_data)
        assert assessment.passed is False
        assert all((
            "deployer_usage_boundary_violation" in assessment.gap_description,
            "deployer_monitoring_inactive" in assessment.gap_description,
            "deployer_human_oversight_missing" in assessment.gap_description,
            "deployer_log_preservation_inactive" in assessment.gap_description,
        ))
