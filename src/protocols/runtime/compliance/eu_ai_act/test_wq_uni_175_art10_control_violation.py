"""
WQ-UNI-175 — ART-10 Data Governance Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when check_compliance() returns False
2. Compliant path does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art10_data_governance import (
    ART10DataGovernanceEngine,
    DatasetType,
    DataGovernancePractice,
    GovernanceStatus,
)


class TestART10DataGovernanceControlViolationIntegration:
    """Test ControlViolationWriter integration in ART10DataGovernanceEngine."""

    def test_violation_path_emits_record(self):
        """Non-compliant controls emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART10DataGovernanceEngine(control_writer=mock_writer)

        # Create practices that result in non_compliant status
        practices = [
            DataGovernancePractice(
                practice_id="PRACT-001",
                description="Test practice",
                implemented=False,  # Not implemented → non_compliant
                evidence_ref="EVD-001",
            ),
        ]

        # Act: Assess dataset and check compliance
        controls = engine.assess_dataset(
            dataset_type=DatasetType.training,
            practices=practices,
        )
        is_compliant = engine.check_compliance(controls)

        # Assert
        assert is_compliant is False
        assert any(c.status == GovernanceStatus.non_compliant for c in controls)
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-011"
        assert record.violation_type == "art10_governance_violation"
        assert record.blocked is False

    def test_compliant_path_no_emit(self):
        """Compliant controls does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART10DataGovernanceEngine(control_writer=mock_writer)

        # Create practices that result in compliant status
        practices = [
            DataGovernancePractice(
                practice_id="PRACT-001",
                description="data_quality_criteria practice",
                implemented=True,
                evidence_ref="EVD-001",
            ),
        ]

        # Act
        controls = engine.assess_dataset(
            dataset_type=DatasetType.training,
            practices=practices,
        )
        is_compliant = engine.check_compliance(controls)

        # Assert
        assert is_compliant is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART10DataGovernanceEngine(control_writer=None)

        practices = [
            DataGovernancePractice(
                practice_id="PRACT-001",
                description="Test practice",
                implemented=False,
                evidence_ref="EVD-001",
            ),
        ]

        # Act + Assert: Should not raise
        controls = engine.assess_dataset(
            dataset_type=DatasetType.training,
            practices=practices,
        )
        is_compliant = engine.check_compliance(controls)

        assert is_compliant is False
