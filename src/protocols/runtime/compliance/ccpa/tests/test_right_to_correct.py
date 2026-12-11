"""
Tests for runtime/compliance/ccpa/right_to_correct.py -- WQ-UNI-3084.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    CCPARequest,
)
from src.protocols.runtime.compliance.ccpa.right_to_correct import (
    check_right_to_correct,
    assess_right_to_correct_request,
    _compute_sla_deadline,
    _is_expired,
)


class TestCheckCompliant:
    """All requirements met."""

    def test_correction_applied(self):
        record = check_right_to_correct(
            "entity-001",
            inaccuracy_identified=True,
            correction_applied=True,
            accuracy_evaluation_performed=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "correction_applied"


class TestCheckNotApplicable:
    """No inaccuracy identified."""

    def test_no_inaccuracy(self):
        record = check_right_to_correct(
            "entity-001",
            inaccuracy_identified=False,
        )
        assert record.status == CCPAComplianceStatus.not_applicable
        assert record.evidence_ref == "no_inaccuracy_identified"


class TestCheckNonCompliant:
    """Inaccuracy not corrected."""

    def test_inaccuracy_not_corrected(self):
        record = check_right_to_correct(
            "entity-001",
            inaccuracy_identified=True,
            correction_applied=False,
            accuracy_evaluation_performed=False,
        )
        assert record.status == CCPAComplianceStatus.non_compliant
        assert record.evidence_ref == "inaccuracy_not_corrected"


class TestCheckPartial:
    """Evaluated but not corrected."""

    def test_evaluated_not_corrected(self):
        record = check_right_to_correct(
            "entity-001",
            inaccuracy_identified=True,
            correction_applied=False,
            accuracy_evaluation_performed=True,
        )
        assert record.status == CCPAComplianceStatus.partial
        assert record.evidence_ref == "evaluated_not_corrected"


class TestSLAComputation:
    """10 business days default (14 calendar)."""

    def test_default_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z")
        assert "2026-05-12" in deadline  # 14 days after April 28

    def test_extension_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z", extension_applied=True)
        assert "2026-06-12" in deadline  # 45 days after April 28


class TestSLAMissed:
    """Missed deadline."""

    def test_expired(self):
        assert _is_expired("2020-01-01T00:00:00Z") is True

    def test_not_expired(self):
        future = (datetime.now(timezone.utc) + timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert _is_expired(future) is False


class TestVerificationRejection:
    """Unverifiable request rejected."""

    def test_unverified_rejected(self):
        request = CCPARequest(
            request_id="REQ-C-001",
            right=CCPARight.RIGHT_TO_CORRECT,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-05-12T00:00:00Z",
        )
        record = assess_right_to_correct_request(request, inaccuracy_identified=True)
        assert record.status == CCPAComplianceStatus.non_compliant
        assert "verification" in record.evidence_ref


class TestGDPRCrossReference:
    """Returns correct analog."""

    def test_gdpr_ref_present(self):
        record = check_right_to_correct(
            "entity-001",
            inaccuracy_identified=True,
            correction_applied=True,
        )
        assert record.gdpr_cross_ref is not None
        assert "GDPR Art 16" in record.gdpr_cross_ref
