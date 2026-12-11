"""
WQ-UNI-175 — ART-15 Accuracy, Robustness & Cybersecurity Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when overall_compliant=False
2. Compliant report does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import (
    ART15Engine,
    ART15Control,
    ControlDomain,
)


class TestART15ControlViolationIntegration:
    """Test ControlViolationWriter integration in ART15Engine."""

    def test_violation_path_emits_record(self):
        """Non-compliant report emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART15Engine(control_writer=mock_writer)

        # Act: Generate report without assessing any controls (all non-compliant)
        report = engine.generate_report(system_id="test-system-001")

        # Assert
        assert report.overall_compliant is False
        assert len(report.non_compliant_controls()) > 0
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-018"
        assert record.violation_type == "art15_accuracy_violation"
        assert record.blocked is False

    def test_compliant_report_no_emit(self):
        """Compliant report does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART15Engine(control_writer=mock_writer)

        # Assess all controls to make them compliant
        # We need to assess quantitative controls with values that pass thresholds
        controls_to_assess = [
            ("ACC-001", 0.90),  # >= 0.85 threshold
            ("ACC-003", 0.05),  # <= 0.10 threshold (lower_is_better=True)
            ("ROB-001", 0.95),  # >= 0.90 threshold
            ("ROB-002", 0.75),  # >= 0.70 threshold
            ("CYB-002", 0.98),  # >= 0.95 threshold
            ("RES-001", 0.85),  # >= 0.80 threshold
            ("BIA-001", 0.03),  # <= 0.05 threshold (lower_is_better=True)
            ("BIA-002", 0.02),  # <= 0.05 threshold (lower_is_better=True)
        ]

        for control_id, value in controls_to_assess:
            engine.assess_control(control_id, value)

        # For qualitative controls, we need to register them as compliant
        qualitative_controls = [
            ART15Control(
                control_id="ACC-002",
                domain=ControlDomain.ACCURACY,
                requirement="Accuracy metrics declared",
                measured_value=None,
                threshold=None,
                compliant=True,
                article_ref="ART-15(1)",
            ),
            ART15Control(
                control_id="ROB-003",
                domain=ControlDomain.ROBUSTNESS,
                requirement="Input validation controls present",
                measured_value=None,
                threshold=None,
                compliant=True,
                article_ref="ART-15(2)",
            ),
            ART15Control(
                control_id="CYB-001",
                domain=ControlDomain.CYBERSECURITY,
                requirement="Authentication controls present",
                measured_value=None,
                threshold=None,
                compliant=True,
                article_ref="ART-15(3)",
            ),
            ART15Control(
                control_id="CYB-003",
                domain=ControlDomain.CYBERSECURITY,
                requirement="Penetration testing performed",
                measured_value=None,
                threshold=None,
                compliant=True,
                article_ref="ART-15(3)",
            ),
            ART15Control(
                control_id="RES-002",
                domain=ControlDomain.RESILIENCE,
                requirement="Fallback mechanisms defined",
                measured_value=None,
                threshold=None,
                compliant=True,
                article_ref="ART-15(4)",
            ),
            ART15Control(
                control_id="BIA-003",
                domain=ControlDomain.BIAS_MONITORING,
                requirement="Post-deployment monitoring reports produced",
                measured_value=None,
                threshold=None,
                compliant=True,
                article_ref="ART-15(1)",
            ),
        ]

        for ctrl in qualitative_controls:
            engine.register_control(ctrl)

        # Act
        report = engine.generate_report(system_id="test-system-001")

        # Assert
        assert report.overall_compliant is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART15Engine(control_writer=None)

        # Act + Assert: Should not raise
        report = engine.generate_report(system_id="test-system-001")
        assert report.overall_compliant is False
