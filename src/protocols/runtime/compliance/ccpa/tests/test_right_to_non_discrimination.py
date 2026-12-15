"""
Tests for runtime/compliance/ccpa/right_to_non_discrimination.py -- WQ-UNI-3084.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAComplianceRecord,
)
from src.protocols.runtime.compliance.ccpa.right_to_non_discrimination import (
    check_non_discrimination,
    _PERMISSIBLE_EXCEPTIONS,
)


class TestCheckCompliant:
    """No discrimination detected."""

    def test_no_discrimination(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "no_discrimination"

    def test_exception_applied(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
            denial_of_goods=True,
            exception_applied="loyalty_program_bona_fide_price",
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert "exception_applied" in record.evidence_ref


class TestCheckNonCompliant:
    """Discrimination detected."""

    def test_denial_of_goods(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
            denial_of_goods=True,
        )
        assert record.status == CCPAComplianceStatus.non_compliant
        assert record.evidence_ref == "discrimination_detected"

    def test_price_difference(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
            price_difference=True,
        )
        assert record.status == CCPAComplianceStatus.non_compliant

    def test_quality_difference(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
            quality_difference=True,
        )
        assert record.status == CCPAComplianceStatus.non_compliant

    def test_suggested_different_quality(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
            suggested_different_quality=True,
        )
        assert record.status == CCPAComplianceStatus.non_compliant


class TestCheckNotApplicable:
    """No rights exercised."""

    def test_no_rights_exercised(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=False,
        )
        assert record.status == CCPAComplianceStatus.not_applicable
        assert record.evidence_ref == "no_rights_exercised"


class TestExceptionGrounds:
    """Each exception ground works."""

    def test_all_exceptions_defined(self):
        assert _PERMISSIBLE_EXCEPTIONS == {
            "loyalty_program_bona_fide_price",
            "financial_incentive_program",
        }
        assert len(_PERMISSIBLE_EXCEPTIONS) == 2

    @pytest.mark.parametrize("exception", [
        "loyalty_program_bona_fide_price",
        "financial_incentive_program",
    ])
    def test_each_exception_returns_compliant(self, exception):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
            denial_of_goods=True,
            exception_applied=exception,
        )
        assert record.status == CCPAComplianceStatus.compliant

    def test_invalid_exception_raises(self):
        with pytest.raises(ValueError, match="Invalid exception"):
            check_non_discrimination(
                "entity-001",
                rights_exercised=True,
                exception_applied="invalid_exception",
            )


class TestGDPRCrossReference:
    """Returns correct analog."""

    def test_gdpr_ref_present(self):
        record = check_non_discrimination(
            "entity-001",
            rights_exercised=True,
        )
        assert record.gdpr_cross_ref is not None
        assert "GDPR Art 22" in record.gdpr_cross_ref
