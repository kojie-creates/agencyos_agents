"""
WQ-UNI-3182 — ART-4 AI Literacy Engine ControlViolationWriter Integration Tests.

Tests verify:
1. All literacy criteria met + all staff trained → passed=True
2. Missing criteria → passed=False, emits violation via mock ControlViolationWriter
3. Missing control_writer (None) does not crash
4. Empty criteria list → appropriate handling

WQ-UNI-3182 design reference: team/handoffs/WQ-UNI-3182_architect_design.md
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art4_ai_literacy import (
    ART4AILiteracyEngine,
    ART4AILiteracyInput,
    ART4AILiteracyAssessment,
)


class TestART4AILiteracyControlViolationIntegration:
    """Test ControlViolationWriter integration in ART4AILiteracyEngine."""

    def test_all_criteria_met_passes(self):
        """All literacy criteria met and all staff trained → passed=True, no emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART4AILiteracyEngine(control_writer=mock_writer)
        input_data = ART4AILiteracyInput(
            system_id="test-system-001",
            staff_role="operator",
            literacy_criteria=(
                "understands_model_limitations",
                "can_interpret_outputs",
                "knows_fallback_procedure",
            ),
            literacy_assessments=(True, True, True),
            all_staff_trained=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is True
        assert assessment.literacy_verified is True
        assert assessment.missing_criteria == ()
        mock_writer.write.assert_not_called()

    def test_missing_criteria_emits_violation(self):
        """Missing literacy criteria → passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART4AILiteracyEngine(control_writer=mock_writer)
        input_data = ART4AILiteracyInput(
            system_id="test-system-002",
            staff_role="operator",
            literacy_criteria=(
                "understands_model_limitations",
                "can_interpret_outputs",
                "knows_fallback_procedure",
            ),
            literacy_assessments=(True, False, True),
            all_staff_trained=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.literacy_verified is False
        assert "can_interpret_outputs" in assessment.missing_criteria
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-023"
        assert record.violation_type == "eu_ai_act_art4_ai_literacy_violation"
        assert record.blocked is False

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        engine = ART4AILiteracyEngine(control_writer=None)
        input_data = ART4AILiteracyInput(
            system_id="test-system-003",
            staff_role="operator",
            literacy_criteria=(
                "understands_model_limitations",
                "can_interpret_outputs",
            ),
            literacy_assessments=(True, False),
            all_staff_trained=False,
        )

        # Act + Assert: Should not raise
        assessment = engine.check(input_data)
        assert assessment.passed is False
        assert "can_interpret_outputs" in assessment.missing_criteria

    def test_empty_criteria_list(self):
        """Empty criteria list → handled without error."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART4AILiteracyEngine(control_writer=mock_writer)
        input_data = ART4AILiteracyInput(
            system_id="test-system-004",
            staff_role="operator",
            literacy_criteria=(),
            literacy_assessments=(),
            all_staff_trained=True,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is True
        assert assessment.literacy_verified is True
        assert assessment.missing_criteria == ()
        mock_writer.write.assert_not_called()

    def test_empty_criteria_not_all_trained(self):
        """Empty criteria list but not all staff trained → passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART4AILiteracyEngine(control_writer=mock_writer)
        input_data = ART4AILiteracyInput(
            system_id="test-system-005",
            staff_role="operator",
            literacy_criteria=(),
            literacy_assessments=(),
            all_staff_trained=False,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.literacy_verified is True
        assert assessment.missing_criteria == ()
        assert "not_all_staff_trained" in assessment.gap_description
        mock_writer.write.assert_called_once()
