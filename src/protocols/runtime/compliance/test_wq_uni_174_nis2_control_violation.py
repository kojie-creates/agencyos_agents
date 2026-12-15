"""
WQ-UNI-174 — NIS2 Alignment Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when nis2_compliance_assertable=False
2. Clean path (compliance assertable) does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.nis2_alignment_engine import (
    NIS2AlignmentEngine,
    CriticalInfrastructureClassification,
    CriticalInfrastructureClass,
    ResilienceRequirement,
)
from src.protocols.runtime.compliance.compliance_schema import ComplianceLevel
from src.protocols.runtime.compliance.jurisdiction_compliance import JurisdictionComplianceState
from src.protocols.runtime.availability.sla import SLATier, SystemStatus


class TestNIS2AlignmentControlViolationIntegration:
    """Test ControlViolationWriter integration in NIS2AlignmentEngine."""

    def test_violation_path_emits_record(self):
        """NON_COMPLIANT jurisdiction conflict emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = NIS2AlignmentEngine(control_writer=mock_writer)

        # Create classification (ESSENTIAL system)
        classification = CriticalInfrastructureClassification(
            system_id="test-system-001",
            infrastructure_class=CriticalInfrastructureClass.ESSENTIAL,
            classification_basis="Energy sector - Annex I",
            classified_at="2026-04-15T00:00:00Z",
        )

        # Create resilience requirements (all mandatory validated)
        resilience_requirements = [
            ResilienceRequirement(
                requirement_id="nis2_risk_management",
                name="Risk Management Measures",
                mandatory=True,
                validated=True,
                evidence_ref="EVD-001",
                validated_at="2026-04-15T00:00:00Z",
            ),
        ]

        # Create jurisdiction states with divergent compliance levels (conflict)
        jurisdiction_states = [
            JurisdictionComplianceState(
                framework_id="NIS2",
                rule_id="incident-reporting",
                jurisdiction="EU-DE",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
            JurisdictionComplianceState(
                framework_id="NIS2",
                rule_id="incident-reporting",
                jurisdiction="EU-FR",
                compliance_level=ComplianceLevel.NON_COMPLIANT,
                effective_date="2026-04-15",
            ),
        ]

        # Create system status (FULL tier - available)
        system_status = SystemStatus(
            tier=SLATier.FULL,
            active_degraded_modes=frozenset(),
        )

        # Act
        report = engine.evaluate(
            classification=classification,
            resilience_requirements=resilience_requirements,
            jurisdiction_states=jurisdiction_states,
            system_status=system_status,
            applicable_framework_ids=["NIS2"],
        )

        # Assert
        assert report.nis2_compliance_assertable is False  # NON_COMPLIANT conflict
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-014"
        assert record.violation_type == "nis2_alignment_violation"
        assert record.blocked is False

    def test_clean_path_no_emit(self):
        """Compliance assertable (no NON_COMPLIANT conflicts) does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = NIS2AlignmentEngine(control_writer=mock_writer)

        classification = CriticalInfrastructureClassification(
            system_id="test-system-001",
            infrastructure_class=CriticalInfrastructureClass.ESSENTIAL,
            classification_basis="Energy sector - Annex I",
            classified_at="2026-04-15T00:00:00Z",
        )

        resilience_requirements = [
            ResilienceRequirement(
                requirement_id="nis2_risk_management",
                name="Risk Management Measures",
                mandatory=True,
                validated=True,
                evidence_ref="EVD-001",
                validated_at="2026-04-15T00:00:00Z",
            ),
        ]

        # Create jurisdiction states with same compliance level (no conflict)
        jurisdiction_states = [
            JurisdictionComplianceState(
                framework_id="NIS2",
                rule_id="incident-reporting",
                jurisdiction="EU-DE",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
            JurisdictionComplianceState(
                framework_id="NIS2",
                rule_id="incident-reporting",
                jurisdiction="EU-FR",
                compliance_level=ComplianceLevel.FULL,
                effective_date="2026-04-15",
            ),
        ]

        system_status = SystemStatus(
            tier=SLATier.FULL,
            active_degraded_modes=frozenset(),
        )

        # Act
        report = engine.evaluate(
            classification=classification,
            resilience_requirements=resilience_requirements,
            jurisdiction_states=jurisdiction_states,
            system_status=system_status,
            applicable_framework_ids=["NIS2"],
        )

        # Assert
        assert report.nis2_compliance_assertable is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = NIS2AlignmentEngine(control_writer=None)

        classification = CriticalInfrastructureClassification(
            system_id="test-system-001",
            infrastructure_class=CriticalInfrastructureClass.ESSENTIAL,
            classification_basis="Energy sector - Annex I",
            classified_at="2026-04-15T00:00:00Z",
        )

        resilience_requirements = [
            ResilienceRequirement(
                requirement_id="nis2_risk_management",
                name="Risk Management Measures",
                mandatory=True,
                validated=False,  # Not validated
                evidence_ref=None,
                validated_at=None,
            ),
        ]

        jurisdiction_states = []
        system_status = SystemStatus(
            tier=SLATier.FULL,
            active_degraded_modes=frozenset(),
        )

        # Act + Assert: Should raise NIS2ResilienceValidationError (not crash)
        from src.protocols.runtime.compliance.nis2_alignment_engine import NIS2ResilienceValidationError
        with pytest.raises(NIS2ResilienceValidationError):
            engine.evaluate(
                classification=classification,
                resilience_requirements=resilience_requirements,
                jurisdiction_states=jurisdiction_states,
                system_status=system_status,
                applicable_framework_ids=["NIS2"],
            )
