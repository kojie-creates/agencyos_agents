# coding: utf-8
"""
Integration tests for runtime/compliance/uk/ module -- WQ-UNI-225.

Tests cross-module interactions and end-to-end workflows.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.compliance.uk.schema import (
    UKRegulatoryFramework,
    UK_REGULATORY_FAILURE_TYPES,
    FCAAIRegistrationRecord,
    FCAConsumerDutyAssessment,
    PRAModelInventoryEntry,
    PRAModelValidationRecord,
    UKGDPRDivergenceRecord,
    ICOComplaintRecord,
    UKAISafetyInstituteAlignmentRecord,
    UKRegulatorySurfaceQueryResult,
)


class TestSchemaImports:
    """Tests that all schema types are importable."""

    def test_uk_regulatory_framework_enum(self):
        """UKRegulatoryFramework enum is importable."""
        assert hasattr(UKRegulatoryFramework, "FCA")
        assert hasattr(UKRegulatoryFramework, "PRA")
        assert hasattr(UKRegulatoryFramework, "UK_GDPR")
        assert hasattr(UKRegulatoryFramework, "UK_AISI")

    def test_failure_types_tuple(self):
        """UK_REGULATORY_FAILURE_TYPES contains all 15 failure modes."""
        assert len(UK_REGULATORY_FAILURE_TYPES) == 15
        assert "UK_REGULATORY_COMPLIANCE_FAILURE" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_FCA_REGISTRATION_MISSING" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_FCA_CONSUMER_DUTY_BREACH" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_PRA_MODEL_INVENTORY_INCOMPLETE" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_PRA_MODEL_VALIDATION_EXPIRED" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_GDPR_DIVERGENCE_UNDOCUMENTED" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_ICO_COMPLAINT_UNADDRESSED" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_AISI_ALIGNMENT_MISSING" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_CROSS_BORDER_TRANSFER_VIOLATION" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_DUAA_COMPLIANCE_VIOLATION" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_DESIGNATION_MISSING" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_DESIGNATION_INVALID" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_DESIGNATION_DATE_ERROR" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_HANDOVER_GAP" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_PRESCRIBED_RESPONSIBILITY_GAP" in UK_REGULATORY_FAILURE_TYPES


class TestModulePublicAPI:
    """Tests that all modules export their public APIs."""

    def test_fca_module_exports(self):
        """FCA module exports expected functions."""
        from src.protocols.runtime.compliance.uk import (
            register_fca_ai_system,
            assess_consumer_duty,
            get_fca_registration,
            get_fca_consumer_duty_assessment,
        )
        assert callable(register_fca_ai_system)
        assert callable(assess_consumer_duty)
        assert callable(get_fca_registration)
        assert callable(get_fca_consumer_duty_assessment)

    def test_pra_module_exports(self):
        """PRA module exports expected functions."""
        from src.protocols.runtime.compliance.uk import (
            update_model_inventory,
            record_model_validation,
            get_model_inventory_entry,
            get_model_validations,
            check_validation_expiry,
        )
        assert callable(update_model_inventory)
        assert callable(record_model_validation)
        assert callable(get_model_inventory_entry)
        assert callable(get_model_validations)
        assert callable(check_validation_expiry)

    def test_uk_gdpr_module_exports(self):
        """UK GDPR module exports expected functions."""
        from src.protocols.runtime.compliance.uk import (
            document_divergence,
            lodge_ico_complaint,
            record_ico_response,
            get_divergence_record,
            get_divergence_by_system,
            get_ico_complaint,
            get_ico_complaints_by_system,
        )
        assert callable(document_divergence)
        assert callable(lodge_ico_complaint)
        assert callable(record_ico_response)
        assert callable(get_divergence_record)
        assert callable(get_divergence_by_system)
        assert callable(get_ico_complaint)
        assert callable(get_ico_complaints_by_system)

    def test_aisi_module_exports(self):
        """AISI module exports expected functions."""
        from src.protocols.runtime.compliance.uk import (
            record_aisi_alignment,
            get_alignment_record,
        )
        assert callable(record_aisi_alignment)
        assert callable(get_alignment_record)

    def test_uk_regulatory_surface_exports(self):
        """UK regulatory surface exports expected functions."""
        from src.protocols.runtime.compliance.uk import (
            query_uk_regulatory_surface,
            get_applicable_frameworks,
        )
        assert callable(query_uk_regulatory_surface)
        assert callable(get_applicable_frameworks)


class TestModuleExceptionExports:
    """Tests that all module exceptions are exported."""

    def test_fca_exceptions(self):
        """FCA module exceptions are exported."""
        from src.protocols.runtime.compliance.uk import (
            FCAComplianceError,
            FCARegistrationMissing,
            FCAConsumerDutyBreach,
        )
        assert issubclass(FCARegistrationMissing, FCAComplianceError)
        assert issubclass(FCAConsumerDutyBreach, FCAComplianceError)

    def test_pra_exceptions(self):
        """PRA module exceptions are exported."""
        from src.protocols.runtime.compliance.uk import (
            PRAComplianceError,
            PRAModelInventoryIncomplete,
            PRAModelValidationExpired,
        )
        assert issubclass(PRAModelInventoryIncomplete, PRAComplianceError)
        assert issubclass(PRAModelValidationExpired, PRAComplianceError)

    def test_uk_gdpr_exceptions(self):
        """UK GDPR module exceptions are exported."""
        from src.protocols.runtime.compliance.uk import (
            UKGDPRComplianceError,
            UKGDPRDivergenceUndocumented,
            ICOComplaintUnaddressed,
            CrossBorderTransferViolation,
        )
        assert issubclass(UKGDPRDivergenceUndocumented, UKGDPRComplianceError)
        assert issubclass(ICOComplaintUnaddressed, UKGDPRComplianceError)
        assert issubclass(CrossBorderTransferViolation, UKGDPRComplianceError)

    def test_aisi_exceptions(self):
        """AISI module exceptions are exported."""
        from src.protocols.runtime.compliance.uk import (
            AISIComplianceError,
            AISIAlignmentMissing,
        )
        assert issubclass(AISIAlignmentMissing, AISIComplianceError)


class TestEndToEndWorkflows:
    """End-to-end workflow tests."""

    def test_fca_financial_services_workflow(self):
        """Complete FCA workflow for financial services AI system."""
        from src.protocols.runtime.compliance.uk import (
            register_fca_ai_system,
            assess_consumer_duty,
            get_fca_registration,
            get_fca_consumer_duty_assessment,
            FCAConsumerDutyBreach,
        )

        # Register AI system
        registration = register_fca_ai_system(
            system_id="fca-workflow-system",
            fca_firm_reference="FRN123456",
            deployment_context="credit_scoring",
            risk_classification="high",
            bias_assessment_ref="bias-workflow-001",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )
        assert registration.system_id == "fca-workflow-system"

        # Assess Consumer Duty
        assessment = assess_consumer_duty(
            system_id="fca-workflow-system",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=("workflow-evidence-1", "workflow-evidence-2"),
            assessed_by="ConsumerDutyOfficer",
        )
        assert assessment.system_id == "fca-workflow-system"

        # Verify records exist
        assert get_fca_registration("fca-workflow-system") is not None
        assert get_fca_consumer_duty_assessment("fca-workflow-system") is not None

    def test_pra_model_risk_workflow(self):
        """Complete PRA SS1/23 model risk workflow."""
        from src.protocols.runtime.compliance.uk import (
            update_model_inventory,
            record_model_validation,
            get_model_inventory_entry,
            get_model_validations,
            check_validation_expiry,
        )

        # Add to model inventory
        inventory = update_model_inventory(
            model_id="pra-workflow-model",
            model_name="Credit Risk Model v3",
            model_version="3.0.0",
            model_purpose="credit_risk",
            pra_risk_tier="high",
            validation_status="validated",
            validation_ref="val-workflow-001",
            monitoring_schedule="quarterly",
            owner_role="ModelRiskOfficer",
            cross_border_scope=("GB", "UK"),
            updated_by="ModelOwner",
        )
        assert inventory.model_id == "pra-workflow-model"

        # Record validation
        validation = record_model_validation(
            model_id="pra-workflow-model",
            validation_type="initial",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.92,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="ValidatorOfficer",
            next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
        )
        assert validation.model_id == "pra-workflow-model"

        # Verify records exist
        assert get_model_inventory_entry("pra-workflow-model") is not None
        validations = get_model_validations("pra-workflow-model")
        assert len(validations) == 1
        assert check_validation_expiry("pra-workflow-model") is False

    def test_uk_gdpr_compliance_workflow(self):
        """Complete UK GDPR compliance workflow."""
        from src.protocols.runtime.compliance.uk import (
            document_divergence,
            lodge_ico_complaint,
            record_ico_response,
            get_divergence_by_system,
            get_ico_complaints_by_system,
        )

        # Document divergence
        divergence = document_divergence(
            system_id="uk-gdpr-workflow-system",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead supervisory authority",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )
        assert divergence.system_id == "uk-gdpr-workflow-system"

        # Lodge complaint
        complaint = lodge_ico_complaint(
            data_subject_id="ds-workflow-001",
            system_id="uk-gdpr-workflow-system",
            complaint_basis="right_of_access",
            ico_response_expected_by=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            lodged_by="DataSubjectAdvocate",
        )
        assert complaint.system_id == "uk-gdpr-workflow-system"

        # Record response
        updated = record_ico_response(
            complaint_ref=complaint.complaint_ref,
            response_summary="ICO reviewed and dismissed complaint",
            updated_by="ICOOfficer",
        )
        assert updated.status == "response_received"

        # Verify records
        assert get_divergence_by_system("uk-gdpr-workflow-system") is not None
        complaints = get_ico_complaints_by_system("uk-gdpr-workflow-system")
        assert len(complaints) == 1

    def test_uk_regulatory_surface_integration(self):
        """Integrated query across all UK regulatory modules."""
        from src.protocols.runtime.compliance.uk import (
            register_fca_ai_system,
            assess_consumer_duty,
            document_divergence,
            record_aisi_alignment,
            query_uk_regulatory_surface,
            get_applicable_frameworks,
        )

        # Set up comprehensive record
        register_fca_ai_system(
            system_id="integration-system",
            fca_firm_reference="FRNINT001",
            deployment_context="fraud_detection",
            risk_classification="high",
            bias_assessment_ref="bias-int-001",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )

        assess_consumer_duty(
            system_id="integration-system",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=("int-evidence",),
            assessed_by="ConsumerDutyOfficer",
        )

        document_divergence(
            system_id="integration-system",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead SA",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )

        record_aisi_alignment(
            system_id="integration-system",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("int-aisi-evidence",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        # Query surface
        result = query_uk_regulatory_surface(
            system_id="integration-system",
            is_financial_services=True,
            processes_personal_data=True,
            is_high_risk_ai=True,
        )

        assert result.system_id == "integration-system"
        assert result.fca_registration is not None
        assert result.fca_consumer_duty is not None
        assert result.uk_gdpr_divergence is not None
        assert result.aisi_alignment is not None
        assert len(result.applicable_frameworks) == 5  # FCA, PRA, UK_SMCR, UK_GDPR, UK_AISI


class TestImmutableEventLogEventTypes:
    """Tests for ImmutableEventLog event type registration."""

    def test_uk_event_types_in_enum(self):
        """UK event types are registered in EventType enum."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        assert hasattr(EventType, "uk_fca_ai_registration_recorded")
        assert hasattr(EventType, "uk_fca_consumer_duty_assessed")
        assert hasattr(EventType, "uk_pra_model_inventory_updated")
        assert hasattr(EventType, "uk_pra_model_validation_recorded")
        assert hasattr(EventType, "uk_gdpr_divergence_documented")
        assert hasattr(EventType, "uk_ico_complaint_lodged")
        assert hasattr(EventType, "uk_ico_complaint_response_received")
        assert hasattr(EventType, "uk_aisi_alignment_recorded")
        assert hasattr(EventType, "uk_regulatory_surface_accessed")

    def test_uk_event_types_have_correct_values(self):
        """UK event types have correct string values."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        assert EventType.uk_fca_ai_registration_recorded.value == "uk_fca_ai_registration_recorded"
        assert EventType.uk_fca_consumer_duty_assessed.value == "uk_fca_consumer_duty_assessed"
        assert EventType.uk_pra_model_inventory_updated.value == "uk_pra_model_inventory_updated"
        assert EventType.uk_pra_model_validation_recorded.value == "uk_pra_model_validation_recorded"
        assert EventType.uk_gdpr_divergence_documented.value == "uk_gdpr_divergence_documented"
        assert EventType.uk_ico_complaint_lodged.value == "uk_ico_complaint_lodged"
        assert EventType.uk_ico_complaint_response_received.value == "uk_ico_complaint_response_received"
        assert EventType.uk_aisi_alignment_recorded.value == "uk_aisi_alignment_recorded"
        assert EventType.uk_regulatory_surface_accessed.value == "uk_regulatory_surface_accessed"

    def test_uk_event_types_category_is_action(self):
        """UK event types are categorized as 'action'."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        assert EventType.category("uk_fca_ai_registration_recorded") == "action"
        assert EventType.category("uk_fca_consumer_duty_assessed") == "action"
        assert EventType.category("uk_pra_model_inventory_updated") == "action"
        assert EventType.category("uk_pra_model_validation_recorded") == "action"
        assert EventType.category("uk_gdpr_divergence_documented") == "action"
        assert EventType.category("uk_ico_complaint_lodged") == "action"
        assert EventType.category("uk_ico_complaint_response_received") == "action"
        assert EventType.category("uk_aisi_alignment_recorded") == "action"
        assert EventType.category("uk_regulatory_surface_accessed") == "action"


class TestSchemaValidation:
    """Tests for schema __post_init__ validation."""

    def test_ico_complaint_record_invalid_status_raises(self):
        """ICOComplaintRecord raises ValueError for invalid status."""
        with pytest.raises(ValueError):
            ICOComplaintRecord(
                complaint_ref="ico-invalid-status",
                data_subject_id="ds-invalid-status",
                system_id="test-system-invalid-status",
                complaint_basis="right_of_access",
                lodged_at="2026-04-19T00:00:00Z",
                ico_response_expected_by="2026-07-19T00:00:00Z",
                status="invalid_status_value",
            )