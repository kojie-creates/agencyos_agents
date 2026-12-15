"""
WQ-UNI-3181 — ART-29 FRIA Engine ControlViolationWriter Integration Tests.

Tests verify:
1. All FRIA checks pass (risk assessed, mitigations defined, stakeholders
   consulted, evidence with enforceable constraints) -> passed=True
2. Risk not assessed -> passed=False, emits violation
3. No mitigation measures -> passed=False, emits violation
4. No stakeholder consultation -> passed=False, emits violation
5. Evidence record has "not_enforceable" constraint ->
   constraint_feasibility_confirmed=False, emits violation
6. No evidence record provided -> constraint_feasibility_confirmed=False
   (no evidence to confirm), emits violation
7. No control_writer -> no crash
8. Multiple failures -> gap_description lists all gaps

WQ-UNI-3181 design reference: team/handoffs/WQ-UNI-3181_architect_design.md
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
    ART29FRIAEngine,
    ART29FRIAInput,
    ART29FRIAAssessment,
    FRIAConstraintRecord,
)

# Import InfrastructureEvidenceRecord for tests that need it
from src.protocols.runtime.evf.infra_evidence_record import (
    InfrastructureEvidenceRecord,
    ConstraintFeasibility,
    EnvironmentProfile,
    ExecutionTopology,
    EnforcementSurface,
    IdentityAccess,
    DataFlow,
    LoggingTraceability,
    HumanOversightInfra,
    FailSafeControls,
    ChangeDriftDetection,
    EvidenceBinding,
    InfraRiskScore,
    Reviewer,
)


def _make_minimal_evidence_record(
    constraint_feasibility_list: list | None = None,
) -> InfrastructureEvidenceRecord:
    """Build a minimal InfrastructureEvidenceRecord for testing."""
    if constraint_feasibility_list is None:
        constraint_feasibility_list = []

    return InfrastructureEvidenceRecord(
        schema_version="EVF-INFRA-1.0",
        identity=Reviewer().as_dict(),
        environment_profile=EnvironmentProfile(
            hosting_model="on_prem",
            cloud_regions=["us-east-1"],
            production_environment_separated=True,
            deployment_model="single_tenant",
            ai_execution_location="internal_model_endpoint",
        ),
        execution_topology=ExecutionTopology(
            execution_pattern="real_time_api",
            decision_entry_points=[],
            downstream_systems=[],
        ),
        enforcement_surface=EnforcementSurface(
            intercept_points=[],
            central_enforcement_layer_present=True,
            enforcement_layer_type="centralized",
            direct_model_access_possible=False,
            bypass_paths=[],
        ),
        identity_access=IdentityAccess(
            iam_model="role_based",
            privileged_access_controlled=True,
            service_accounts_inventory_available=True,
            api_key_rotation_policy_present=True,
            break_glass_access_present=False,
            break_glass_logged=False,
            least_privilege_evidence_refs=[],
        ),
        data_flow=DataFlow(
            data_categories_processed=["general"],
            special_category_or_sensitive_data=False,
            personal_data_processed=False,
            cross_border_transfer=False,
            storage_locations=["us-east-1"],
            third_party_processors=[],
            data_retention_defined=True,
            deletion_or_correction_supported=True,
        ),
        logging_traceability=LoggingTraceability(
            request_logging_present=True,
            decision_logging_present=True,
            constraint_logging_present=True,
            human_override_logging_present=True,
            audit_log_immutability="tamper_evident",
            trace_correlation_id_present=True,
            logs_link_input_decision_output=True,
            retention_period_days=365,
            log_access_restricted=True,
        ),
        human_oversight_infra=HumanOversightInfra(
            human_review_gate_exists=True,
            gate_location="pre_execution",
            reviewer_identity_captured=True,
            override_supported=False,
            override_reason_required=False,
            system_can_execute_without_review=False,
        ),
        fail_safe_controls=FailSafeControls(
            kill_switch_available=True,
            kill_switch_scope="system_wide",
            pause_execution_supported=True,
            rollback_supported=True,
            incident_escalation_path_defined=True,
            mean_time_to_disable_estimate="minutes",
        ),
        change_drift_detection=ChangeDriftDetection(
            ci_cd_pipeline_present=True,
            model_versioning_present=True,
            config_change_logging_present=True,
            behaviour_monitoring_present=True,
            deployment_approval_required=True,
            fria_reassessment_trigger_supported=True,
        ),
        evidence_bindings=[],
        constraint_feasibility=constraint_feasibility_list,
        infra_risk_score=InfraRiskScore(
            score_0_to_100=85,
            rating="strong",
            full_review_required=False,
            full_review_reasons=[],
            admission_effect="supports_pass",
        ),
    )


class TestART29FRIAControlViolationIntegration:
    """Test ControlViolationWriter integration in ART29FRIAEngine."""

    def test_all_checks_pass(self):
        """
        All FRIA obligations met with enforceable constraints -> passed=True,
        no violation emitted.
        """
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        constraint_feasibility = [
            ConstraintFeasibility(
                constraint_id="cf-001",
                linked_fria_risk_refs=["risk-001"],
                required_control="block_execution",
                enforceability="enforceable",
                enforcement_location_refs=["gateway-01"],
                evidence_refs=["ev-001"],
                severity_if_unmet="high",
                gap_description=None,
                required_remediation=None,
            ),
        ]
        evidence = _make_minimal_evidence_record(
            constraint_feasibility_list=constraint_feasibility
        )

        input_data = ART29FRIAInput(
            system_id="test-system-001",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=evidence,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is True
        assert assessment.risk_to_rights_assessed is True
        assert assessment.mitigation_measures_defined is True
        assert assessment.stakeholder_consultation_done is True
        assert assessment.constraint_feasibility_confirmed is True
        assert len(assessment.constraint_records) == 1
        assert assessment.constraint_records[0].enforceability == "enforceable"
        assert assessment.gap_description == ""
        mock_writer.write.assert_not_called()

    def test_risk_not_assessed_emits_violation(self):
        """Risk not assessed -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        input_data = ART29FRIAInput(
            system_id="test-system-002",
            risk_to_rights_assessed=False,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=_make_minimal_evidence_record(),
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.risk_to_rights_assessed is False
        assert "risk_to_rights_not_assessed" in assessment.gap_description
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-027"
        assert record.violation_type == "eu_ai_act_art29_fria_violation"
        assert record.blocked is False

    def test_no_mitigation_measures_emits_violation(self):
        """No mitigation measures defined -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        input_data = ART29FRIAInput(
            system_id="test-system-003",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=True,
            evidence_record=_make_minimal_evidence_record(),
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.mitigation_measures_defined is False
        assert "mitigation_measures_not_defined" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_no_stakeholder_consultation_emits_violation(self):
        """No stakeholder consultation -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        input_data = ART29FRIAInput(
            system_id="test-system-004",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=False,
            evidence_record=_make_minimal_evidence_record(),
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.stakeholder_consultation_done is False
        assert "stakeholder_consultation_not_done" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_not_enforceable_constraint(self):
        """
        Evidence record has "not_enforceable" constraint ->
        constraint_feasibility_confirmed=False, emits violation.
        """
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        constraint_feasibility = [
            ConstraintFeasibility(
                constraint_id="cf-002",
                linked_fria_risk_refs=["risk-002"],
                required_control="require_human_review",
                enforceability="not_enforceable",
                enforcement_location_refs=[],
                evidence_refs=["ev-002"],
                severity_if_unmet="critical",
                gap_description="No human review gate available in deployment topology",
                required_remediation="Implement pre-execution human review gate",
            ),
        ]
        evidence = _make_minimal_evidence_record(
            constraint_feasibility_list=constraint_feasibility
        )

        input_data = ART29FRIAInput(
            system_id="test-system-005",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=evidence,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.constraint_feasibility_confirmed is False
        assert len(assessment.constraint_records) == 1
        assert assessment.constraint_records[0].enforceability == "not_enforceable"
        assert assessment.constraint_records[0].gap_description == (
            "No human review gate available in deployment topology"
        )
        assert assessment.constraint_records[0].required_remediation == (
            "Implement pre-execution human review gate"
        )
        assert "constraint_feasibility_not_confirmed" in assessment.gap_description
        assert "constraint_cf-002" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_no_evidence_record_provided(self):
        """
        No evidence record provided -> constraint_feasibility_confirmed=False,
        no evidence to confirm enforceability, emits violation.
        """
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        input_data = ART29FRIAInput(
            system_id="test-system-006",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=None,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert assessment.constraint_feasibility_confirmed is False
        assert assessment.constraint_records == ()
        assert "no_evidence_record_provided" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        engine = ART29FRIAEngine(control_writer=None)

        input_data = ART29FRIAInput(
            system_id="test-system-007",
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            evidence_record=_make_minimal_evidence_record(),
        )

        # Act + Assert: Should not raise
        assessment = engine.check(input_data)
        assert assessment.passed is False
        assert assessment.risk_to_rights_assessed is False
        assert assessment.mitigation_measures_defined is False
        assert assessment.stakeholder_consultation_done is False

    def test_multiple_failures_all_gaps_listed(self):
        """
        Multiple failures -> gap_description lists all gaps.
        When risk not assessed, no mitigations, no stakeholder consultation,
        and no evidence record, gap_description contains all reasons.
        """
        # Arrange
        mock_writer = MagicMock()
        engine = ART29FRIAEngine(control_writer=mock_writer)

        input_data = ART29FRIAInput(
            system_id="test-system-008",
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            evidence_record=None,
        )

        # Act
        assessment = engine.check(input_data)

        # Assert
        assert assessment.passed is False
        assert "risk_to_rights_not_assessed" in assessment.gap_description
        assert "mitigation_measures_not_defined" in assessment.gap_description
        assert "stakeholder_consultation_not_done" in assessment.gap_description
        assert "no_evidence_record_provided" in assessment.gap_description
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-027"
        assert record.violation_type == "eu_ai_act_art29_fria_violation"
