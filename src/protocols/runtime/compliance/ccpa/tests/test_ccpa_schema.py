"""
Tests for runtime/compliance/ccpa/schema.py -- WQ-UNI-3084.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    SensitivePICategory,
    CCPARequest,
    CCPAComplianceRecord,
    CCPAOptOutSignal,
    CCPAAssessmentResult,
    CCPA_FAILURE_TYPES,
    GDPR_CROSS_REFERENCE_MAP,
    get_gdpr_cross_reference,
)


class TestEnumValues:
    """All enum values are expected strings."""

    def test_ccpa_right_values(self):
        assert CCPARight.RIGHT_TO_KNOW.value == "right_to_know"
        assert CCPARight.RIGHT_TO_DELETE.value == "right_to_delete"
        assert CCPARight.RIGHT_TO_OPT_OUT.value == "right_to_opt_out"
        assert CCPARight.RIGHT_TO_CORRECT.value == "right_to_correct"
        assert CCPARight.RIGHT_TO_LIMIT_USE.value == "right_to_limit_use"
        assert CCPARight.RIGHT_TO_NON_DISCRIMINATION.value == "right_to_non_discrimination"
        assert len(CCPARight) == 6

    def test_compliance_status_values(self):
        assert CCPAComplianceStatus.compliant.value == "compliant"
        assert CCPAComplianceStatus.non_compliant.value == "non_compliant"
        assert CCPAComplianceStatus.partial.value == "partial"
        assert CCPAComplianceStatus.not_applicable.value == "not_applicable"
        assert len(CCPAComplianceStatus) == 4

    def test_verification_method_values(self):
        assert CCPAVerificationMethod.ACCOUNT_VERIFIED.value == "account_verified"
        assert CCPAVerificationMethod.TWO_FACTOR_AUTH.value == "two_factor_auth"
        assert CCPAVerificationMethod.DOCUMENT_VERIFICATION.value == "document_verification"
        assert CCPAVerificationMethod.COMMERCIAL_RELATIONSHIP.value == "commercial_relationship"
        assert CCPAVerificationMethod.NOT_VERIFIED.value == "not_verified"
        assert len(CCPAVerificationMethod) == 5

    def test_sensitive_pi_category_values(self):
        assert SensitivePICategory.SSN.value == "ssn"
        assert SensitivePICategory.DRIVERS_LICENSE.value == "drivers_license"
        assert SensitivePICategory.FINANCIAL_ACCOUNT.value == "financial_account"
        assert SensitivePICategory.GEOLOCATION.value == "geolocation"
        assert SensitivePICategory.RACE_ETHNICITY.value == "race_ethnicity"
        assert SensitivePICategory.HEALTH.value == "health"
        assert SensitivePICategory.SEX_LIFE.value == "sex_life"
        assert SensitivePICategory.GENETIC_DATA.value == "genetic_data"
        assert SensitivePICategory.BIOMETRIC_DATA.value == "biometric_data"
        assert len(SensitivePICategory) == 9


class TestFrozenDataclass:
    """Cannot modify after construction."""

    def test_ccpa_request_frozen(self):
        request = CCPARequest(
            request_id="REQ-001",
            right=CCPARight.RIGHT_TO_KNOW,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.ACCOUNT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        with pytest.raises(Exception):
            request.request_id = "modified"  # type: ignore

    def test_ccpa_compliance_record_frozen(self):
        record = CCPAComplianceRecord(
            entity_id="entity-001",
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="ev-001",
            assessed_at="2026-04-28T00:00:00Z",
        )
        with pytest.raises(Exception):
            record.entity_id = "modified"  # type: ignore

    def test_opt_out_signal_frozen(self):
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
        )
        with pytest.raises(Exception):
            signal.consumer_id = "modified"  # type: ignore

    def test_assessment_result_frozen(self):
        result = CCPAAssessmentResult(
            entity_id="entity-001",
            rights=(),
            overall_status="compliant",
            assessed_at="2026-04-28T00:00:00Z",
            gdpr_overlap_summary={},
        )
        with pytest.raises(Exception):
            result.entity_id = "modified"  # type: ignore


class TestCCPARequestValidation:
    """Valid request construction."""

    def test_valid_request_minimal(self):
        request = CCPARequest(
            request_id="REQ-001",
            right=CCPARight.RIGHT_TO_KNOW,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.ACCOUNT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        assert request.request_id == "REQ-001"
        assert request.right == CCPARight.RIGHT_TO_KNOW
        assert request.status == "received"
        assert request.extension_applied is False
        assert request.denial_reason is None

    def test_request_with_extension(self):
        request = CCPARequest(
            request_id="REQ-002",
            right=CCPARight.RIGHT_TO_DELETE,
            consumer_id="consumer-002",
            verification_method=CCPAVerificationMethod.TWO_FACTOR_AUTH,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-07-27T00:00:00Z",
            extension_applied=True,
            status="verified",
        )
        assert request.extension_applied is True
        assert request.status == "verified"

    def test_request_denial(self):
        request = CCPARequest(
            request_id="REQ-003",
            right=CCPARight.RIGHT_TO_DELETE,
            consumer_id="consumer-003",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
            status="denied",
            denial_reason="unverifiable_request",
        )
        assert request.status == "denied"
        assert request.denial_reason == "unverifiable_request"


class TestCCPAComplianceRecord:
    """GDPR cross-reference field populated."""

    def test_record_with_gdpr_ref(self):
        record = CCPAComplianceRecord(
            entity_id="entity-001",
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="ev-001",
            assessed_at="2026-04-28T00:00:00Z",
            gdpr_cross_ref="GDPR Art 15 (Right of Access)",
        )
        assert record.gdpr_cross_ref == "GDPR Art 15 (Right of Access)"

    def test_record_without_gdpr_ref(self):
        record = CCPAComplianceRecord(
            entity_id="entity-001",
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="ev-002",
            assessed_at="2026-04-28T00:00:00Z",
        )
        assert record.gdpr_cross_ref is None

    def test_record_with_sensitive_categories(self):
        record = CCPAComplianceRecord(
            entity_id="entity-001",
            right=CCPARight.RIGHT_TO_LIMIT_USE,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="ev-003",
            assessed_at="2026-04-28T00:00:00Z",
            sensitive_categories=(SensitivePICategory.SSN, SensitivePICategory.GEOLOCATION),
        )
        assert SensitivePICategory.SSN in record.sensitive_categories
        assert len(record.sensitive_categories) == 2


class TestFailureTypes:
    """All 8 failure types present."""

    def test_failure_types_complete(self):
        expected = {
            "CCPA_RIGHT_TO_KNOW_VIOLATION",
            "CCPA_RIGHT_TO_DELETE_VIOLATION",
            "CCPA_RIGHT_TO_OPT_OUT_VIOLATION",
            "CCPA_RIGHT_TO_CORRECT_VIOLATION",
            "CCPA_RIGHT_TO_LIMIT_USE_VIOLATION",
            "CCPA_RIGHT_TO_NON_DISCRIMINATION_VIOLATION",
            "CCPA_VERIFICATION_FAILURE",
            "CCPA_SLA_MISSED",
        }
        assert set(CCPA_FAILURE_TYPES) == expected
        assert len(CCPA_FAILURE_TYPES) == 8


class TestOptOutSignal:
    """Default signal honor behavior."""

    def test_default_honored_false(self):
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
        )
        assert signal.honored is False
        assert signal.opt_out_date is None

    def test_honored_signal(self):
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
            honored=True,
            opt_out_date="2026-04-28",
        )
        assert signal.honored is True
        assert signal.opt_out_date == "2026-04-28"

    def test_browser_signal(self):
        signal = CCPAOptOutSignal(
            signal_type="browser_setting",
            consumer_id="consumer-002",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Chrome/120",
            honored=True,
        )
        assert signal.signal_type == "browser_setting"


class TestAssessmentResult:
    """Correct overall_status derivation."""

    def test_compliant_result(self):
        record = CCPAComplianceRecord(
            entity_id="entity-001",
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="ev-001",
            assessed_at="2026-04-28T00:00:00Z",
        )
        result = CCPAAssessmentResult(
            entity_id="entity-001",
            rights=(record,),
            overall_status="compliant",
            assessed_at="2026-04-28T00:00:00Z",
            gdpr_overlap_summary={},
        )
        assert result.overall_status == "compliant"

    def test_non_compliant_result(self):
        records = (
            CCPAComplianceRecord(
                entity_id="entity-001",
                right=CCPARight.RIGHT_TO_KNOW,
                status=CCPAComplianceStatus.compliant,
                evidence_ref="ev-001",
                assessed_at="2026-04-28T00:00:00Z",
            ),
            CCPAComplianceRecord(
                entity_id="entity-001",
                right=CCPARight.RIGHT_TO_DELETE,
                status=CCPAComplianceStatus.non_compliant,
                evidence_ref="ev-002",
                assessed_at="2026-04-28T00:00:00Z",
            ),
        )
        result = CCPAAssessmentResult(
            entity_id="entity-001",
            rights=records,
            overall_status="non_compliant",
            assessed_at="2026-04-28T00:00:00Z",
            gdpr_overlap_summary={},
        )
        assert result.overall_status == "non_compliant"

    def test_partial_result(self):
        records = (
            CCPAComplianceRecord(
                entity_id="entity-001",
                right=CCPARight.RIGHT_TO_KNOW,
                status=CCPAComplianceStatus.compliant,
                evidence_ref="ev-001",
                assessed_at="2026-04-28T00:00:00Z",
            ),
            CCPAComplianceRecord(
                entity_id="entity-001",
                right=CCPARight.RIGHT_TO_DELETE,
                status=CCPAComplianceStatus.partial,
                evidence_ref="ev-002",
                assessed_at="2026-04-28T00:00:00Z",
            ),
        )
        result = CCPAAssessmentResult(
            entity_id="entity-001",
            rights=records,
            overall_status="partial",
            assessed_at="2026-04-28T00:00:00Z",
            gdpr_overlap_summary={},
        )
        assert result.overall_status == "partial"

    def test_gdpr_overlap_summary(self):
        result = CCPAAssessmentResult(
            entity_id="entity-001",
            rights=(),
            overall_status="compliant",
            assessed_at="2026-04-28T00:00:00Z",
            gdpr_overlap_summary={
                "right_to_know": "GDPR Art 15 (Right of Access)",
                "right_to_delete": "GDPR Art 17 (Right to Erasure)",
            },
        )
        assert "right_to_know" in result.gdpr_overlap_summary
        assert "GDPR Art 15" in result.gdpr_overlap_summary["right_to_know"]


class TestGDPRCrossReference:
    """GDPR cross-reference static map."""

    def test_all_rights_have_entry(self):
        for right in CCPARight:
            # Opt-out has no direct equivalent, verified at None
            if right == CCPARight.RIGHT_TO_OPT_OUT:
                assert GDPR_CROSS_REFERENCE_MAP[right] is None
            else:
                assert GDPR_CROSS_REFERENCE_MAP.get(right) is not None

    def test_get_gdpr_cross_reference_function(self):
        ref = get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW)
        assert ref == "GDPR Art 15 (Right of Access)"

        ref = get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT)
        assert ref is None

        ref = get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT)
        assert ref == "GDPR Art 16 (Right to Rectification)"

    def test_map_size(self):
        assert len(GDPR_CROSS_REFERENCE_MAP) == 6
