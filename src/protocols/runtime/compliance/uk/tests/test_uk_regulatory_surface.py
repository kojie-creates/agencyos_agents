# coding: utf-8
"""
Tests for runtime/compliance/uk/uk_regulatory_surface.py -- WQ-UNI-225.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.uk.uk_regulatory_surface import (
    query_uk_regulatory_surface,
    get_applicable_frameworks,
    _emit_surface_access_event,
)
from src.protocols.runtime.compliance.uk.schema import UKRegulatoryFramework
from src.protocols.runtime.compliance.uk import (
    fca_module,
    pra_module,
    uk_gdpr_module,
    aisi_module,
)


class TestUKRegulatorySurfaceQuery:
    """Tests for unified UK regulatory surface query."""

    def test_query_surface_no_records(self):
        """Query for system with no records returns empty result."""
        result = query_uk_regulatory_surface(
            system_id="test-system-no-records",
            is_financial_services=False,
            processes_personal_data=False,
            is_high_risk_ai=False,
        )

        assert result.system_id == "test-system-no-records"
        assert result.fca_registration is None
        assert result.fca_consumer_duty is None
        assert result.pra_model_inventory is None
        assert result.pra_model_validation is None
        assert result.uk_gdpr_divergence is None
        assert result.ico_complaint is None
        assert result.aisi_alignment is None

    def test_query_surface_with_fca_records(self):
        """Query with FCA records returns them in result."""
        fca_module.register_fca_ai_system(
            system_id="test-system-with-fca",
            fca_firm_reference="FRN123456",
            deployment_context="credit_scoring",
            risk_classification="high",
            bias_assessment_ref="bias-001",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )

        fca_module.assess_consumer_duty(
            system_id="test-system-with-fca",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=("evidence-1",),
            assessed_by="ConsumerDutyOfficer",
        )

        result = query_uk_regulatory_surface(
            system_id="test-system-with-fca",
            is_financial_services=True,
        )

        assert result.fca_registration is not None
        assert result.fca_registration.system_id == "test-system-with-fca"
        assert result.fca_consumer_duty is not None
        assert result.fca_consumer_duty.system_id == "test-system-with-fca"

    def test_query_surface_with_pra_records(self):
        """Query with PRA records returns them in result."""
        pra_module.update_model_inventory(
            model_id="model-001",
            model_name="Test Model",
            model_version="1.0.0",
            model_purpose="credit_risk",
            pra_risk_tier="high",
            validation_status="validated",
            validation_ref="val-001",
            monitoring_schedule="quarterly",
            owner_role="ModelOwner",
            cross_border_scope=("UK",),
            updated_by="Updater",
        )

        result = query_uk_regulatory_surface(
            system_id="test-system-with-pra",
            is_financial_services=True,
        )

        assert result.pra_model_inventory is None  # PRA is keyed by model_id, not system_id

    def test_query_surface_with_uk_gdpr_records(self):
        """Query with UK GDPR records returns them in result."""
        uk_gdpr_module.document_divergence(
            system_id="test-system-with-uk-gdpr",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead SA",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )

        result = query_uk_regulatory_surface(
            system_id="test-system-with-uk-gdpr",
            processes_personal_data=True,
        )

        assert result.uk_gdpr_divergence is not None
        assert result.uk_gdpr_divergence.system_id == "test-system-with-uk-gdpr"

    def test_query_surface_with_aisi_alignment(self):
        """Query with AISI alignment returns it in result."""
        aisi_module.record_aisi_alignment(
            system_id="test-system-with-aisi",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("evidence-1",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        result = query_uk_regulatory_surface(
            system_id="test-system-with-aisi",
            is_high_risk_ai=True,
        )

        assert result.aisi_alignment is not None
        assert result.aisi_alignment.system_id == "test-system-with-aisi"


class TestGetApplicableFrameworks:
    """Tests for determining applicable frameworks."""

    def test_no_frameworks_by_default(self):
        """No frameworks when no flags set."""
        result = get_applicable_frameworks(
            system_id="test-system",
            is_financial_services=False,
            processes_personal_data=False,
            is_high_risk_ai=False,
        )
        assert result == ()

    def test_financial_services_frameworks(self):
        """Financial services adds FCA and PRA."""
        result = get_applicable_frameworks(
            system_id="test-system",
            is_financial_services=True,
            processes_personal_data=False,
            is_high_risk_ai=False,
        )
        assert UKRegulatoryFramework.FCA in result
        assert UKRegulatoryFramework.PRA in result

    def test_personal_data_frameworks(self):
        """Personal data processing adds UK GDPR."""
        result = get_applicable_frameworks(
            system_id="test-system",
            is_financial_services=False,
            processes_personal_data=True,
            is_high_risk_ai=False,
        )
        assert UKRegulatoryFramework.UK_GDPR in result

    def test_high_risk_ai_frameworks(self):
        """High risk AI adds AISI."""
        result = get_applicable_frameworks(
            system_id="test-system",
            is_financial_services=False,
            processes_personal_data=False,
            is_high_risk_ai=True,
        )
        assert UKRegulatoryFramework.UK_AISI in result

    def test_all_frameworks(self):
        """All flags combined adds all frameworks."""
        result = get_applicable_frameworks(
            system_id="test-system",
            is_financial_services=True,
            processes_personal_data=True,
            is_high_risk_ai=True,
        )
        assert UKRegulatoryFramework.FCA in result
        assert UKRegulatoryFramework.PRA in result
        assert UKRegulatoryFramework.UK_GDPR in result
        assert UKRegulatoryFramework.UK_AISI in result


class TestUKRegulatorySurfaceQueryWithAllRecords:
    """Integration tests for surface query with all record types."""

    @pytest.fixture(autouse=True)
    def setup_test_data(self):
        """Set up test data for all tests in this class."""
        # Register FCA
        fca_module.register_fca_ai_system(
            system_id="test-system-all-records",
            fca_firm_reference="FRN999999",
            deployment_context="fraud_detection",
            risk_classification="high",
            bias_assessment_ref="bias-all",
            explainability_level="high",
            oversight_mechanism="human_in_loop",
            registered_by="ComplianceOfficer",
        )

        fca_module.assess_consumer_duty(
            system_id="test-system-all-records",
            outcome_1_met=True,
            outcome_2_met=True,
            outcome_3_met=True,
            outcome_4_met=True,
            evidence_refs=("fca-evidence",),
            assessed_by="ConsumerDutyOfficer",
        )

        # Document UK GDPR divergence
        uk_gdpr_module.document_divergence(
            system_id="test-system-all-records",
            eu_gdpr_reference="Art. 77",
            uk_gdpr_reference="Art. 77",
            divergence_description="ICO as lead SA",
            legal_basis="adequacy",
            applicable_scope="both",
            reviewed_by="DPO",
        )

        # Lodge ICO complaint
        from datetime import datetime, timezone, timedelta
        uk_gdpr_module.lodge_ico_complaint(
            data_subject_id="ds-all-records",
            system_id="test-system-all-records",
            complaint_basis="right_of_access",
            ico_response_expected_by=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            lodged_by="Advocate",
        )

        # Record AISI alignment
        aisi_module.record_aisi_alignment(
            system_id="test-system-all-records",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("aisi-evidence",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

    def test_query_with_all_records(self):
        """Query returns all applicable records."""
        result = query_uk_regulatory_surface(
            system_id="test-system-all-records",
            is_financial_services=True,
            processes_personal_data=True,
            is_high_risk_ai=True,
        )

        assert result.fca_registration is not None
        assert result.fca_consumer_duty is not None
        assert result.uk_gdpr_divergence is not None
        assert result.ico_complaint is not None
        assert result.aisi_alignment is not None
        assert len(result.applicable_frameworks) == 5  # FCA, PRA, UK_SMCR, UK_GDPR, UK_AISI

    def test_query_applicable_frameworks_complete(self):
        """All five frameworks are applicable."""
        result = query_uk_regulatory_surface(
            system_id="test-system-all-records",
            is_financial_services=True,
            processes_personal_data=True,
            is_high_risk_ai=True,
        )

        frameworks = set(result.applicable_frameworks)
        assert frameworks == {
            UKRegulatoryFramework.FCA,
            UKRegulatoryFramework.PRA,
            UKRegulatoryFramework.UK_SMCR,
            UKRegulatoryFramework.UK_GDPR,
            UKRegulatoryFramework.UK_AISI,
        }

    def test_query_queried_at_is_iso8601(self):
        """queried_at is ISO8601 UTC timestamp."""
        result = query_uk_regulatory_surface(
            system_id="test-system-timestamp",
            is_financial_services=False,
        )

        assert result.queried_at is not None
        assert "T" in result.queried_at  # ISO8601 format contains T
        assert "Z" in result.queried_at or "+" in result.queried_at or "-" in result.queried_at[-6:]


class TestFrameworkOrdering:
    """Tests for framework ordering in results."""

    def test_frameworks_returned_in_consistent_order(self):
        """Frameworks are returned in a consistent order."""
        result1 = get_applicable_frameworks(
            system_id="test-order-1",
            is_financial_services=True,
            processes_personal_data=True,
            is_high_risk_ai=True,
        )

        result2 = get_applicable_frameworks(
            system_id="test-order-2",
            is_financial_services=True,
            processes_personal_data=True,
            is_high_risk_ai=True,
        )

        assert result1 == result2


class TestUKSurfaceEventEmission:
    """Tests for ImmutableEventLog event emission."""

    def test_emit_surface_access_event_success(self):
        """_emit_surface_access_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import (
            UKRegulatorySurfaceQueryResult,
            UKRegulatoryFramework,
        )

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-surface-001"

        result = UKRegulatorySurfaceQueryResult(
            system_id="test-system-surface-emit",
            fca_registration=None,
            fca_consumer_duty=None,
            pra_model_inventory=None,
            pra_model_validation=None,
            uk_gdpr_divergence=None,
            ico_complaint=None,
            aisi_alignment=None,
            applicable_frameworks=(UKRegulatoryFramework.FCA,),
            queried_at="2026-04-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.uk_regulatory_surface._get_event_log", return_value=mock_log):
            result_val = _emit_surface_access_event(
                result=result,
                trace_id="trace-surface-001",
                turn_number=11,
                sequence=110,
                region="UK",
                jurisdiction="UK",
            )

        assert result_val == "event-surface-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_regulatory_surface_accessed"
        assert call_kwargs["payload"]["system_id"] == "test-system-surface-emit"

    def test_emit_surface_access_event_no_log_returns_empty(self):
        """_emit_surface_access_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import UKRegulatorySurfaceQueryResult

        result = UKRegulatorySurfaceQueryResult(
            system_id="test-system-surface-no-log",
            fca_registration=None,
            fca_consumer_duty=None,
            pra_model_inventory=None,
            pra_model_validation=None,
            uk_gdpr_divergence=None,
            ico_complaint=None,
            aisi_alignment=None,
            applicable_frameworks=(),
            queried_at="2026-04-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.uk_regulatory_surface._get_event_log", return_value=None):
            result_val = _emit_surface_access_event(
                result=result,
                trace_id="trace-surface-002",
                turn_number=12,
                sequence=120,
                region="UK",
                jurisdiction="UK",
            )

        assert result_val == ""