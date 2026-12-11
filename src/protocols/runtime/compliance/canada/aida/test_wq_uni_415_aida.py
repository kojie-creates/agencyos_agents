"""
WQ-UNI-415 — AIDA Accuracy and Transparency Engine ControlViolationWriter Wiring Tests.

Tests verify UCL-025 control violation wiring for:
  - AIDAAccuracyObligationEngine: bias_detected=True emits violation; compliant does not
  - AIDATransparencyObligationsEngine: disclosure_required=True emits violation; compliant does not

Tests cover:
1. Violation path emits ControlViolationRecord when non-compliant condition is met
2. Compliant path does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.canada.aida.accuracy_obligation import (
    AIDAAccuracyObligationEngine,
)
from src.protocols.runtime.compliance.canada.aida.transparency_obligations import (
    AIDATransparencyObligationsEngine,
)


class TestAIDAAccuracyObligationControlViolationIntegration:
    """Test ControlViolationWriter integration in AIDAAccuracyObligationEngine."""

    def test_violation_path_emits_record(self):
        """bias_detected=True emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = AIDAAccuracyObligationEngine(control_writer=mock_writer)

        # system_context with bias keywords to trigger bias_detected via heuristic
        system_context = {
            "use_case": "hiring decision system",
            "description": "biased screening algorithm",
            "tier": "high_impact",
        }

        # Act
        result = engine.assess_bias(
            system_id="test-system-001",
            system_context=system_context,
        )

        # Assert: bias_detected=True should trigger violation
        assert result.bias_detected is True
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-025"
        assert record.violation_type == "aida_accuracy_violation"
        assert record.blocked is False
        assert record.actor_id == "test-system-001"

    def test_compliant_no_emit(self):
        """bias_detected=False does NOT emit ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()
        engine = AIDAAccuracyObligationEngine(control_writer=mock_writer)

        # system_context WITHOUT bias keywords — should pass keyword check
        system_context = {
            "use_case": "weather forecasting",
            "description": "numerical weather prediction model",
            "tier": "standard",
        }

        # Act
        result = engine.assess_bias(
            system_id="test-system-002",
            system_context=system_context,
        )

        # Assert: no bias detected, compliant path must NOT emit
        assert result.bias_detected is False
        assert result.status.value == "compliant"
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = AIDAAccuracyObligationEngine(control_writer=None)

        # system_context with bias keywords
        system_context = {
            "use_case": "loan approval system",
            "description": "biased credit scoring with racial disparity",
            "tier": "high_impact",
        }

        # Act + Assert: Should not raise even with bias detected
        result = engine.assess_bias(
            system_id="test-system-003",
            system_context=system_context,
        )
        assert result.bias_detected is True


class TestAIDATransparencyObligationsControlViolationIntegration:
    """Test ControlViolationWriter integration in AIDATransparencyObligationsEngine."""

    def test_violation_path_emits_record(self):
        """disclosure_required=True emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = AIDATransparencyObligationsEngine(control_writer=mock_writer)

        # system_context that triggers transparency disclosure (AI + decision + person)
        system_context = {
            "use_case": "automated decision for person",
            "description": "AI system approves or denies consumer applications",
            "decision_type": "application decision",
        }

        # Act
        result = engine.evaluate_disclosure_requirement(
            system_id="test-system-001",
            system_context=system_context,
        )

        # Assert: disclosure_required=True should trigger violation
        assert result.disclosure_required is True
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-025"
        assert record.violation_type == "aida_transparency_violation"
        assert record.blocked is False
        assert record.actor_id == "test-system-001"

    def test_compliant_no_emit(self):
        """disclosure_required=False does NOT emit ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()
        engine = AIDATransparencyObligationsEngine(control_writer=mock_writer)

        # system_context that does NOT trigger disclosure requirements
        system_context = {
            "use_case": "scientific data analysis",
            "description": "ML model for climate pattern analysis",
            "decision_type": "research analysis",
        }

        # Act
        result = engine.evaluate_disclosure_requirement(
            system_id="test-system-002",
            system_context=system_context,
        )

        # Assert: no disclosure required, compliant path must NOT emit
        assert result.disclosure_required is False
        assert result.status.value == "not_required"
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = AIDATransparencyObligationsEngine(control_writer=None)

        # system_context that triggers disclosure
        system_context = {
            "use_case": "automated decision for person",
            "description": "ML system determines consumer eligibility",
            "decision_type": "eligibility decision",
        }

        # Act + Assert: Should not raise even with disclosure_required
        result = engine.evaluate_disclosure_requirement(
            system_id="test-system-003",
            system_context=system_context,
        )
        assert result.disclosure_required is True
