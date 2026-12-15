"""
WQ-UNI-175 — ART-14 Human Oversight Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when human oversight not obtained
2. Compliant path does NOT emit
3. Missing control_writer (None) does not crash
4. Oversight mode mismatch detection

WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §7
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art14_human_oversight import (
    ART14HumanOversightEngine,
)


class TestART14HumanOversightControlViolationIntegration:
    """Test ControlViolationWriter integration in ART14HumanOversightEngine."""

    def test_violation_path_emits_record(self):
        """Human oversight not obtained emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART14HumanOversightEngine(control_writer=mock_writer)

        # Act: Verify oversight with oversight_was_obtained=False
        result = engine.verify_oversight_obtained(
            decision_id="test-decision-001",
            oversight_mode="human_in_the_loop",
            oversight_was_obtained=False,
            gap_description="Human confirmation step was skipped",
            blocked=True,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-022"
        assert record.violation_type == "eu_ai_act_art14_human_oversight_violation"
        assert record.blocked is True

    def test_oversight_obtained_no_emit(self):
        """Oversight was obtained does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART14HumanOversightEngine(control_writer=mock_writer)

        # Act
        result = engine.verify_oversight_obtained(
            decision_id="test-decision-001",
            oversight_mode="human_in_the_loop",
            oversight_was_obtained=True,
            gap_description="",
            blocked=False,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART14HumanOversightEngine(control_writer=None)

        # Act + Assert: Should not raise
        result = engine.verify_oversight_obtained(
            decision_id="test-decision-001",
            oversight_mode="human_on_the_loop",
            oversight_was_obtained=False,
            gap_description="Human review step was bypassed",
            blocked=False,
            actor_id="test-actor-001",
        )
        assert result is False

    def test_oversight_mode_mismatch_emits_violation(self):
        """Required mode differs from applied mode emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART14HumanOversightEngine(control_writer=mock_writer)

        # Act: Required human_in_the_loop but human_on_the_loop was applied
        result = engine.assess_oversight_mode(
            decision_id="test-decision-002",
            required_mode="human_in_the_loop",
            applied_mode="human_on_the_loop",
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-022"
        assert record.violation_type == "eu_ai_act_art14_human_oversight_violation"

    def test_oversight_mode_match_no_emit(self):
        """Required mode matches applied mode does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART14HumanOversightEngine(control_writer=mock_writer)

        # Act
        result = engine.assess_oversight_mode(
            decision_id="test-decision-002",
            required_mode="human_in_the_loop",
            applied_mode="human_in_the_loop",
            actor_id="test-actor-001",
        )

        # Assert
        assert result is True
        mock_writer.write.assert_not_called()