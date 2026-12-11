"""
WQ-UNI-3183 — ART-20 Corrective Actions Engine ControlViolationWriter Integration Tests.

Tests verify:
1. All known issues have corrective actions -> passed=True
2. Known issue without corrective action -> passed=False, emits violation
3. Overdue action -> passed=False
4. No control_writer -> no crash
5. No known issues -> passes

WQ-UNI-3183 implementation.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art20_corrective_actions import (
    ART20CorrectiveActionsEngine,
    ART20CorrectiveActionsInput,
    CorrectiveActionRecord,
)


class TestART20CorrectiveActionsControlViolationIntegration:
    """Test ControlViolationWriter integration in ART20CorrectiveActionsEngine."""

    def test_all_issues_have_corrective_actions_passes(self):
        """All known issues have corrective actions -> passed=True, no violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART20CorrectiveActionsEngine(control_writer=mock_writer)
        action = CorrectiveActionRecord(
            action_id="act-001",
            system_id="sys-001",
            action_type="corrective",
            trigger="Data bias detected in training set",
            deadline="2026-06-01T00:00:00Z",
            status="in_progress",
            created_at="2026-05-01T00:00:00Z",
        )
        input_data = ART20CorrectiveActionsInput(
            system_id="sys-001",
            known_issues=("Data bias in training set",),
            corrective_actions=(action,),
        )

        # Act
        result = engine.check(input_data)

        # Assert
        assert result.passed is True
        assert result.actions_adequate is True
        assert result.overdue_actions_count == 0
        mock_writer.write.assert_not_called()

    def test_known_issue_without_corrective_action_fails(self):
        """Known issue without corrective action -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART20CorrectiveActionsEngine(control_writer=mock_writer)
        input_data = ART20CorrectiveActionsInput(
            system_id="sys-002",
            known_issues=("Unresolved compliance gap in model accuracy",),
            corrective_actions=(),
        )

        # Act
        result = engine.check(input_data)

        # Assert
        assert result.passed is False
        assert result.actions_adequate is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-024"
        assert record.violation_type == "eu_ai_act_art20_corrective_action_violation"
        assert record.blocked is True

    def test_overdue_action_fails(self):
        """Overdue corrective action -> passed=False."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART20CorrectiveActionsEngine(control_writer=mock_writer)
        action = CorrectiveActionRecord(
            action_id="act-002",
            system_id="sys-003",
            action_type="corrective",
            trigger="Data quality issue identified",
            deadline="2026-04-15T00:00:00Z",
            status="overdue",
            created_at="2026-04-01T00:00:00Z",
        )
        input_data = ART20CorrectiveActionsInput(
            system_id="sys-003",
            known_issues=("Data quality issue",),
            corrective_actions=(action,),
        )

        # Act
        result = engine.check(input_data)

        # Assert
        assert result.passed is False
        assert result.overdue_actions_count == 1
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-024"
        assert record.violation_type == "eu_ai_act_art20_corrective_action_violation"

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART20CorrectiveActionsEngine(control_writer=None)
        input_data = ART20CorrectiveActionsInput(
            system_id="sys-004",
            known_issues=("Unaddressed bias issue",),
            corrective_actions=(),
        )

        # Act + Assert: Should not raise
        result = engine.check(input_data)
        assert result.passed is False
        assert result.actions_adequate is False

    def test_no_known_issues_passes(self):
        """No known issues -> passes with no violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART20CorrectiveActionsEngine(control_writer=mock_writer)
        input_data = ART20CorrectiveActionsInput(
            system_id="sys-005",
            known_issues=(),
            corrective_actions=(),
        )

        # Act
        result = engine.check(input_data)

        # Assert
        assert result.passed is True
        assert result.actions_adequate is True
        assert result.open_actions_count == 0
        assert result.overdue_actions_count == 0
        mock_writer.write.assert_not_called()
