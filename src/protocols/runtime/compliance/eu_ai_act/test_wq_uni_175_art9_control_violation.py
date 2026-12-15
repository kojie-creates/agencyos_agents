"""
WQ-UNI-175 — ART-9 Data Governance Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when data governance gap detected
2. Compliant assessment does NOT emit
3. Missing control_writer (None) does not crash
4. Governance policy gap detection

WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §4
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art9_data_governance import (
    ART9DataGovernanceEngine,
)


class TestART9DataGovernanceControlViolationIntegration:
    """Test ControlViolationWriter integration in ART9DataGovernanceEngine."""

    def test_violation_path_emits_record(self):
        """Data governance gap emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART9DataGovernanceEngine(control_writer=mock_writer)

        # Act: Assess with a governance policy gap
        result = engine.assess_data_governance(
            system_id="test-system-001",
            governance_policy_gap="data_provenance_missing",
            data_quality_finding="Training data lacks provenance documentation",
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-019"
        assert record.violation_type == "eu_ai_act_art9_data_governance_violation"
        assert record.blocked is False

    def test_compliant_path_no_emit(self):
        """Compliant assessment does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART9DataGovernanceEngine(control_writer=mock_writer)

        # Act: Assess with no governance policy gap
        result = engine.assess_data_governance(
            system_id="test-system-001",
            governance_policy_gap="",
            data_quality_finding="",
            actor_id="test-actor-001",
        )

        # Assert
        assert result is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART9DataGovernanceEngine(control_writer=None)

        # Act + Assert: Should not raise
        result = engine.assess_data_governance(
            system_id="test-system-001",
            governance_policy_gap="data_provenance_missing",
            data_quality_finding="Training data lacks provenance documentation",
            actor_id="test-actor-001",
        )
        assert result is False

    def test_governance_policy_not_documented_emits_violation(self):
        """check_governance_policy with policy_exists=False emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART9DataGovernanceEngine(control_writer=mock_writer)

        # Act
        result = engine.check_governance_policy(
            system_id="test-system-001",
            policy_exists=False,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-019"
        assert record.violation_type == "eu_ai_act_art9_data_governance_violation"

    def test_governance_policy_exists_no_emit(self):
        """check_governance_policy with policy_exists=True does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART9DataGovernanceEngine(control_writer=mock_writer)

        # Act
        result = engine.check_governance_policy(
            system_id="test-system-001",
            policy_exists=True,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is True
        mock_writer.write.assert_not_called()