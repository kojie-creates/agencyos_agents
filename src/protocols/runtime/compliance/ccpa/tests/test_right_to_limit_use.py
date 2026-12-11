"""
Tests for runtime/compliance/ccpa/right_to_limit_use.py -- WQ-UNI-3084.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    SensitivePICategory,
    CCPARequest,
)
from src.protocols.runtime.compliance.ccpa.right_to_limit_use import (
    check_right_to_limit_use,
    assess_sensitive_pi_use,
    assess_limit_use_request,
)


class TestCheckCompliant:
    """All requirements met."""

    def test_essential_use_only(self):
        record = check_right_to_limit_use(
            "entity-001",
            sensitive_categories_processed=(SensitivePICategory.SSN,),
            essential_use_only=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "essential_use_only"

    def test_opt_in_obtained(self):
        record = check_right_to_limit_use(
            "entity-001",
            sensitive_categories_processed=(SensitivePICategory.GEOLOCATION,),
            essential_use_only=False,
            opt_in_obtained_for_non_essential=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "opt_in_obtained"


class TestCheckNonCompliant:
    """Non-essential use without opt-in."""

    def test_non_essential_no_opt_in(self):
        record = check_right_to_limit_use(
            "entity-001",
            sensitive_categories_processed=(SensitivePICategory.HEALTH,),
            essential_use_only=False,
            opt_in_obtained_for_non_essential=False,
        )
        assert record.status == CCPAComplianceStatus.non_compliant
        assert record.evidence_ref == "non_essential_use_without_opt_in"


class TestCheckNotApplicable:
    """No sensitive PI processed."""

    def test_no_sensitive_pi(self):
        record = check_right_to_limit_use("entity-001")
        assert record.status == CCPAComplianceStatus.not_applicable
        assert record.evidence_ref == "no_sensitive_pi_processed"


class TestSensitivePiCategories:
    """Each category properly handled."""

    def test_all_categories_valid(self):
        for cat in SensitivePICategory:
            record = check_right_to_limit_use(
                "entity-001",
                sensitive_categories_processed=(cat,),
                essential_use_only=True,
            )
            assert record.status == CCPAComplianceStatus.compliant
            assert cat in record.sensitive_categories

    def test_multiple_categories(self):
        categories = (
            SensitivePICategory.SSN,
            SensitivePICategory.DRIVERS_LICENSE,
            SensitivePICategory.FINANCIAL_ACCOUNT,
        )
        record = check_right_to_limit_use(
            "entity-001",
            sensitive_categories_processed=categories,
            essential_use_only=True,
        )
        assert len(record.sensitive_categories) == 3


class TestInvalidInput:
    """Invalid category raises ValueError."""

    def test_invalid_category_raises(self):
        with pytest.raises(ValueError, match="Invalid SensitivePICategory"):
            check_right_to_limit_use(
                "entity-001",
                sensitive_categories_processed=("invalid_category",),  # type: ignore
            )


class TestAssessSensitivePiUse:
    """assess_sensitive_pi_use convenience function."""

    def test_convenience_function(self):
        record = assess_sensitive_pi_use(
            "entity-001",
            sensitive_categories_processed=(SensitivePICategory.SSN,),
            essential_use_only=True,
        )
        assert record.status == CCPAComplianceStatus.compliant


class TestVerificationRejection:
    """Unverifiable request rejected."""

    def test_unverified_rejected(self):
        request = CCPARequest(
            request_id="REQ-L-001",
            right=CCPARight.RIGHT_TO_LIMIT_USE,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        record = assess_limit_use_request(
            request,
            sensitive_categories_processed=(SensitivePICategory.SSN,),
        )
        assert record.status == CCPAComplianceStatus.non_compliant
        assert "verification" in record.evidence_ref


class TestGDPRCrossReference:
    """Returns correct analog."""

    def test_gdpr_ref_present(self):
        record = check_right_to_limit_use(
            "entity-001",
            sensitive_categories_processed=(SensitivePICategory.SSN,),
            essential_use_only=True,
        )
        assert record.gdpr_cross_ref is not None
        assert "GDPR Art 9" in record.gdpr_cross_ref
