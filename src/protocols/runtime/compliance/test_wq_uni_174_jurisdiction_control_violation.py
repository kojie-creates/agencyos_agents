"""
WQ-UNI-174 — Jurisdiction Conflict Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Conflict path emits ControlViolationRecord
2. No-conflict path (None return) does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.jurisdiction_conflict_engine import (
    JurisdictionConflictEngine,
    JurisdictionConflict,
)
from src.protocols.runtime.compliance.compliance_schema import ComplianceLevel
from src.protocols.runtime.compliance.jurisdiction_compliance import JurisdictionComplianceState


class TestJurisdictionConflictControlViolationIntegration:
    """Test ControlViolationWriter integration in JurisdictionConflictEngine."""

    def test_conflict_path_emits_record(self):
        """Divergent compliance levels emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = JurisdictionConflictEngine(control_writer=mock_writer)

        # Create states with divergent compliance levels
        states = [
            JurisdictionComplianceState(
                framework_id="GOV-R001",
                rule_id="RULE-001",
                jurisdiction="US-CA",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
            JurisdictionComplianceState(
                framework_id="GOV-R001",
                rule_id="RULE-001",
                jurisdiction="EU-DE",
                compliance_level=ComplianceLevel.NON_COMPLIANT,
                effective_date="2026-04-15",
            ),
        ]

        # Act
        conflict = engine.evaluate(states)

        # Assert
        assert conflict is not None
        assert isinstance(conflict, JurisdictionConflict)
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-012"
        assert record.violation_type == "jurisdiction_conflict_violation"
        assert record.blocked is False

    def test_no_conflict_path_no_emit(self):
        """All jurisdictions agree (no conflict) does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = JurisdictionConflictEngine(control_writer=mock_writer)

        # Create states with same compliance level
        states = [
            JurisdictionComplianceState(
                framework_id="GOV-R001",
                rule_id="RULE-001",
                jurisdiction="US-CA",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
            JurisdictionComplianceState(
                framework_id="GOV-R001",
                rule_id="RULE-001",
                jurisdiction="EU-DE",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
        ]

        # Act
        result = engine.evaluate(states)

        # Assert
        assert result is None  # No conflict
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash."""
        # Arrange
        engine = JurisdictionConflictEngine(control_writer=None)

        # Need at least 2 jurisdictions with different levels to get a conflict
        states = [
            JurisdictionComplianceState(
                framework_id="GOV-R001",
                rule_id="RULE-001",
                jurisdiction="US-CA",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
            JurisdictionComplianceState(
                framework_id="GOV-R001",
                rule_id="RULE-001",
                jurisdiction="EU-DE",
                compliance_level=ComplianceLevel.NON_COMPLIANT,
                effective_date="2026-04-15",
            ),
        ]

        # Act + Assert: Should not raise
        conflict = engine.evaluate(states)

        assert conflict is not None
        assert isinstance(conflict, JurisdictionConflict)
