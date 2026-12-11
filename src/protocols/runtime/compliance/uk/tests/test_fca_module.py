# coding: utf-8
"""
Tests for runtime/compliance/uk/fca_module.py -- WQ-UNI-225.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.uk.fca_module import (
    register_fca_ai_system,
    assess_consumer_duty,
    get_fca_registration,
    get_fca_consumer_duty_assessment,
    FCARegistrationMissing,
    FCAConsumerDutyBreach,
    _emit_fca_registration_event,
    _emit_fca_consumer_duty_event,
    _emit_fca_violation,
    configure_fca_control_writer,
    evaluate_fca_compliance,
)


class TestFCAAIRegistration:
    """Tests for FCA AI system registration."""

    def test_register_fca_ai_system_valid(self):
        """Valid registration returns FCAAIRegistrationRecord."""
        record = register_fca_ai_system(
            system_id="test-system-001",
            fca_firm_reference="FRN123456",
            deployment_context="credit_scoring",
            risk_classification="high",
            bias_assessment_ref="bias-eval-001",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )

        assert record.registration_id.startswith("fca_reg_")
        assert record.system_id == "test-system-001"
        assert record.fca_firm_reference == "FRN123456"
        assert record.deployment_context == "credit_scoring"
        assert record.risk_classification == "high"
        assert record.explainability_level == "high"
        assert record.oversight_mechanism == "human_in_loop"

    def test_register_fca_ai_system_invalid_context(self):
        """Invalid deployment_context raises ValueError."""
        with pytest.raises(FCARegistrationMissing):
            register_fca_ai_system(
                system_id="test-system-001",
                fca_firm_reference="FRN123456",
                deployment_context="invalid_context",
                risk_classification="high",
                bias_assessment_ref="bias-eval-001",
                explainability_level="high",
                oversight_mechanism="human_in_loop",
                registered_by="ComplianceOfficer",
            )

    def test_register_fca_ai_system_invalid_risk(self):
        """Invalid risk_classification raises ValueError."""
        with pytest.raises(FCARegistrationMissing):
            register_fca_ai_system(
                system_id="test-system-001",
                fca_firm_reference="FRN123456",
                deployment_context="credit_scoring",
                risk_classification="invalid_risk",
                bias_assessment_ref="bias-eval-001",
                explainability_level="high",
                oversight_mechanism="human_in_loop",
                registered_by="ComplianceOfficer",
            )

    def test_register_fca_ai_system_invalid_explainability(self):
        """Invalid explainability_level raises ValueError."""
        with pytest.raises(FCARegistrationMissing):
            register_fca_ai_system(
                system_id="test-system-001",
                fca_firm_reference="FRN123456",
                deployment_context="credit_scoring",
                risk_classification="high",
                bias_assessment_ref="bias-eval-001",
                explainability_level="invalid",
                oversight_mechanism="human_in_loop",
                registered_by="ComplianceOfficer",
            )

    def test_register_fca_ai_system_invalid_oversight(self):
        """Invalid oversight_mechanism raises ValueError."""
        with pytest.raises(FCARegistrationMissing):
            register_fca_ai_system(
                system_id="test-system-001",
                fca_firm_reference="FRN123456",
                deployment_context="credit_scoring",
                risk_classification="high",
                bias_assessment_ref="bias-eval-001",
                explainability_level="high",
                oversight_mechanism="invalid_oversight",
                registered_by="ComplianceOfficer",
            )


class TestFCAConsumerDutyAssessment:
    """Tests for FCA Consumer Duty assessment."""

    def test_assess_consumer_duty_all_outcomes_met(self):
        """All outcomes met returns assessment without breach."""
        record = assess_consumer_duty(
            system_id="test-system-001",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=("evidence-1", "evidence-2"),
            assessed_by="ConsumerDutyOfficer",
        )

        assert record.assessment_id.startswith("fca_cd_")
        assert record.system_id == "test-system-001"
        assert record.outcome_1_met is True
        assert record.outcome_2_met is True
        assert record.outcome_3_met is True
        assert record.outcome_4_met is True
        assert record.evidence_refs == ("evidence-1", "evidence-2")

    def test_assess_consumer_duty_outcome_not_met_raises(self):
        """Any outcome not met raises FCAConsumerDutyBreach."""
        with pytest.raises(FCAConsumerDutyBreach):
            assess_consumer_duty(
                system_id="test-system-001",
                outcome_1_met=True,
                outcome_2_met=False,
                outcome_3_met=True,
                outcome_4_met=True,
                evidence_refs=("evidence-1",),
                assessed_by="ConsumerDutyOfficer",
            )

    def test_assess_consumer_duty_multiple_outcomes_not_met(self):
        """Multiple outcomes not met raises FCAConsumerDutyBreach."""
        with pytest.raises(FCAConsumerDutyBreach):
            assess_consumer_duty(
                system_id="test-system-001",
                outcome_1_met=False,
                outcome_2_met=False,
                outcome_3_met=False,
                outcome_4_met=False,
                evidence_refs=(),
                assessed_by="ConsumerDutyOfficer",
            )


class TestFCAQueryOperations:
    """Tests for FCA query operations."""

    def test_get_fca_registration_not_found(self):
        """Returns None for unregistered system."""
        result = get_fca_registration("nonexistent-system")
        assert result is None

    def test_get_fca_registration_found(self):
        """Returns registration record when found."""
        register_fca_ai_system(
            system_id="test-system-002",
            fca_firm_reference="FRN654321",
            deployment_context="fraud_detection",
            risk_classification="medium",
            bias_assessment_ref="bias-eval-002",
            explainability_level="medium",
            oversight_mechanism="human_in_command",
            registered_by="ComplianceOfficer",
        )

        result = get_fca_registration("test-system-002")
        assert result is not None
        assert result.system_id == "test-system-002"
        assert result.fca_firm_reference == "FRN654321"

    def test_get_fca_consumer_duty_not_found(self):
        """Returns None for unassessed system."""
        result = get_fca_consumer_duty_assessment("nonexistent-system")
        assert result is None


class TestFCADeploymentContexts:
    """Tests for all valid deployment contexts."""

    @pytest.mark.parametrize("context", [
        "credit_scoring",
        "claims_handling",
        "fraud_detection",
        "other",
    ])
    def test_valid_deployment_contexts(self, context):
        """All valid deployment contexts are accepted."""
        record = register_fca_ai_system(
            system_id="test-system-context",
            fca_firm_reference="FRN111111",
            deployment_context=context,
            risk_classification="low",
            bias_assessment_ref="bias-eval",
            explainability_level="low",
            oversight_mechanism="automated",
            registered_by="ComplianceOfficer",
        )
        assert record.deployment_context == context


class TestFCARiskClassifications:
    """Tests for all valid risk classifications."""

    @pytest.mark.parametrize("risk", ["low", "medium", "high"])
    def test_valid_risk_classifications(self, risk):
        """All valid risk classifications are accepted."""
        record = register_fca_ai_system(
            system_id="test-system-risk",
            fca_firm_reference="FRN222222",
            deployment_context="other",
            risk_classification=risk,
            bias_assessment_ref="bias-eval",
            explainability_level="low",
            oversight_mechanism="automated",
            registered_by="ComplianceOfficer",
        )
        assert record.risk_classification == risk


class TestFCAExplainabilityLevels:
    """Tests for all valid explainability levels."""

    @pytest.mark.parametrize("level", ["high", "medium", "low"])
    def test_valid_explainability_levels(self, level):
        """All valid explainability levels are accepted."""
        record = register_fca_ai_system(
            system_id="test-system-exp",
            fca_firm_reference="FRN333333",
            deployment_context="other",
            risk_classification="low",
            bias_assessment_ref="bias-eval",
            explainability_level=level,
            oversight_mechanism="automated",
            registered_by="ComplianceOfficer",
        )
        assert record.explainability_level == level


class TestFCAOversightMechanisms:
    """Tests for all valid oversight mechanisms."""

    @pytest.mark.parametrize("mechanism", [
        "human_in_loop",
        "human_in_command",
        "automated",
    ])
    def test_valid_oversight_mechanisms(self, mechanism):
        """All valid oversight mechanisms are accepted."""
        record = register_fca_ai_system(
            system_id="test-system-oversight",
            fca_firm_reference="FRN444444",
            deployment_context="other",
            risk_classification="low",
            bias_assessment_ref="bias-eval",
            explainability_level="low",
            oversight_mechanism=mechanism,
            registered_by="ComplianceOfficer",
        )
        assert record.oversight_mechanism == mechanism


class TestFCAEventEmission:
    """Tests for event emission to ImmutableEventLog."""

    def test_emit_registration_event_success(self):
        """_emit_fca_registration_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import FCAAIRegistrationRecord

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-id-123"

        record = FCAAIRegistrationRecord(
            registration_id="reg-001",
            system_id="test-system-emit",
            fca_firm_reference="FRN123456",
            deployment_context="credit_scoring",
            risk_classification="high",
            bias_assessment_ref="bias-001",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_at="2026-04-19T00:00:00Z",
            registered_by="ComplianceOfficer",
        )

        with patch("runtime.compliance.uk.fca_module._get_event_log", return_value=mock_log):
            result = _emit_fca_registration_event(
                record=record,
                trace_id="trace-001",
                turn_number=1,
                sequence=10,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-id-123"
        mock_log.append_event.assert_called_once()
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["trace_id"] == "trace-001"
        assert call_kwargs["turn_number"] == 1
        assert call_kwargs["sequence"] == 10
        assert call_kwargs["event_type"] == "uk_fca_ai_registration_recorded"
        assert call_kwargs["payload"]["system_id"] == "test-system-emit"
        assert call_kwargs["region"] == "UK"
        assert call_kwargs["jurisdiction"] == "UK"

    def test_emit_registration_event_no_log_returns_empty(self):
        """_emit_fca_registration_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import FCAAIRegistrationRecord

        record = FCAAIRegistrationRecord(
            registration_id="reg-002",
            system_id="test-system-no-log",
            fca_firm_reference="FRN654321",
            deployment_context="fraud_detection",
            risk_classification="medium",
            bias_assessment_ref="bias-002",
            explainability_level="medium",
            oversight_mechanism="human_in_command",
            registered_at="2026-04-19T00:00:00Z",
            registered_by="ComplianceOfficer",
        )

        with patch("runtime.compliance.uk.fca_module._get_event_log", return_value=None):
            result = _emit_fca_registration_event(
                record=record,
                trace_id="trace-002",
                turn_number=2,
                sequence=20,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""

    def test_emit_consumer_duty_event_success(self):
        """_emit_fca_consumer_duty_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import FCAConsumerDutyAssessment

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-id-456"

        record = FCAConsumerDutyAssessment(
            assessment_id="cd-001",
            system_id="test-system-cd-emit",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=False,
            outcome_4_met=True,
            evidence_refs=("evidence-1",),
            assessed_at="2026-04-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.fca_module._get_event_log", return_value=mock_log):
            result = _emit_fca_consumer_duty_event(
                record=record,
                trace_id="trace-003",
                turn_number=3,
                sequence=30,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-id-456"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_fca_consumer_duty_assessed"
        assert call_kwargs["payload"]["assessment_id"] == "cd-001"
        assert call_kwargs["payload"]["outcome_3_met"] is False

    def test_emit_consumer_duty_event_no_log_returns_empty(self):
        """_emit_fca_consumer_duty_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import FCAConsumerDutyAssessment

        record = FCAConsumerDutyAssessment(
            assessment_id="cd-002",
            system_id="test-system-cd-no-log",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=(),
            assessed_at="2026-04-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.fca_module._get_event_log", return_value=None):
            result = _emit_fca_consumer_duty_event(
                record=record,
                trace_id="trace-004",
                turn_number=4,
                sequence=40,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""


class TestFCAEventLogEdgeCases:
    """Tests for _get_event_log defensive paths."""

    def test_get_event_log_returns_none_when_no_runtime_state(self):
        """_get_event_log returns None when runtime_state directory does not exist."""
        import tempfile
        import os
        from src.protocols.runtime.compliance.uk.fca_module import _get_event_log

        # Temporarily override INNERLIGHT_ROOT to a non-existent path
        with patch.dict(os.environ, {"INNERLIGHT_ROOT": "/nonexistent/path/that/does/not/exist"}):
            with patch("pathlib.Path.exists", return_value=False):
                result = _get_event_log()
        assert result is None


# ---------------------------------------------------------------------------
# WQ-UNI-430: ControlViolationWriter wiring tests
# ---------------------------------------------------------------------------

class TestFCAControlViolationWriterWiring:
    """WQ-UNI-430: Tests for control_violation_writer wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_fca_violation is no-op when no writer configured."""
        _emit_fca_violation(
            system_id="test-system-fca",
            violation_type="uk_fca_violation",
            detected_at="2026-04-22T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_fca_violation writes violation record when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-fca-001"

        import runtime.compliance.uk.fca_module as mod
        with patch.object(mod, "_fca_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_fca_violation(
                    system_id="test-system-fca-cv",
                    violation_type="uk_fca_violation",
                    detected_at="2026-04-22T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040b"
        assert record.violation_type == "uk_fca_violation"
        assert record.actor_id == "test-system-fca-cv"
        assert record.rule_id == "uk-fca-ai-compliance-gap"

    def test_configure_control_writer(self):
        """configure_fca_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_fca_control_writer(mock_writer)
        import runtime.compliance.uk.fca_module as mod
        assert mod._fca_control_writer is mock_writer

    def test_evaluate_returns_false_on_missing_registration(self):
        """evaluate_fca_compliance() returns False when no FCA registration on file."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-fca-eval-001"

        import runtime.compliance.uk.fca_module as mod
        with patch.object(mod, "_fca_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = evaluate_fca_compliance(system_id="test-system-no-fca-registration")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040b"
        assert record.violation_type == "uk_fca_violation"

    def test_evaluate_returns_false_on_missing_consumer_duty(self):
        """evaluate_fca_compliance() returns False when no Consumer Duty assessment."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-fca-cd-001"

        # Pre-condition: FCA registration exists but no Consumer Duty assessment
        register_fca_ai_system(
            system_id="test-system-fca-no-cd",
            fca_firm_reference="FRN001",
            deployment_context="credit_scoring",
            risk_classification="high",
            bias_assessment_ref="bias-ref-001",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )

        import runtime.compliance.uk.fca_module as mod
        with patch.object(mod, "_fca_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = evaluate_fca_compliance(system_id="test-system-fca-no-cd")

        assert result is False
        mock_writer.write.assert_called_once()

    def test_evaluate_returns_true_when_compliant(self):
        """evaluate_fca_compliance() returns True when both registration and Consumer Duty exist."""
        mock_writer = MagicMock()

        # Pre-condition: both FCA registration and Consumer Duty assessment exist
        register_fca_ai_system(
            system_id="test-system-fca-compliant",
            fca_firm_reference="FRN002",
            deployment_context="credit_scoring",
            risk_classification="high",
            bias_assessment_ref="bias-ref-002",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )
        assess_consumer_duty(
            system_id="test-system-fca-compliant",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=("evidence-1",),
            assessed_by="ComplianceOfficer",
        )

        result = evaluate_fca_compliance(system_id="test-system-fca-compliant")

        assert result is True
        mock_writer.write.assert_not_called()