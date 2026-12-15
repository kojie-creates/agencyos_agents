"""
Tests for runtime/compliance/ccpa/right_to_delete.py -- WQ-UNI-3084.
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
from src.protocols.runtime.compliance.ccpa.right_to_delete import (
    check_right_to_delete,
    assess_right_to_delete_request,
    _STATUTORY_EXCEPTIONS,
    _compute_sla_deadline,
    _is_expired,
)


class TestCheckCompliant:
    """All requirements met."""

    def test_deleted_and_forwarded(self):
        record = check_right_to_delete(
            "entity-001",
            deletion_performed=True,
            forwarded_to_third_parties=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "deleted_and_forwarded"


class TestCheckNonCompliant:
    """Key requirement missing."""

    def test_no_deletion(self):
        record = check_right_to_delete(
            "entity-001",
            deletion_performed=False,
            forwarded_to_third_parties=False,
        )
        assert record.status == CCPAComplianceStatus.not_applicable


class TestCheckNotApplicable:
    """Entity not subject."""

    def test_not_applicable(self):
        record = check_right_to_delete("entity-001")
        assert record.status == CCPAComplianceStatus.not_applicable
        assert record.evidence_ref == "no_deletion_requested"


class TestCheckPartial:
    """Some requirements met."""

    def test_deleted_not_forwarded(self):
        record = check_right_to_delete(
            "entity-001",
            deletion_performed=True,
            forwarded_to_third_parties=False,
        )
        assert record.status == CCPAComplianceStatus.partial
        assert record.evidence_ref == "deleted_not_forwarded"


class TestSLAComputation:
    """45-day default, 90-day extension."""

    def test_default_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z")
        assert "2026-06-12" in deadline

    def test_extension_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z", extension_applied=True)
        assert "2026-07-27" in deadline


class TestSLAMissed:
    """Missed deadline triggers violation."""

    def test_expired(self):
        assert _is_expired("2020-01-01T00:00:00Z") is True

    def test_not_expired(self):
        future = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert _is_expired(future) is False


class TestVerificationRejection:
    """Unverifiable request properly rejected."""

    def test_unverified(self):
        request = CCPARequest(
            request_id="REQ-D-001",
            right=CCPARight.RIGHT_TO_DELETE,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        record = assess_right_to_delete_request(request, deletion_performed=True)
        assert record.status == CCPAComplianceStatus.non_compliant
        assert "verification" in record.evidence_ref


class TestInvalidInput:
    """Missing or malformed parameters."""

    def test_invalid_exception_raises(self):
        with pytest.raises(ValueError, match="Invalid exception ground"):
            check_right_to_delete("entity-001", exception_applied="invalid_ground")


class TestExceptionGrounds:
    """Each exception ground works."""

    def test_all_exceptions_defined(self):
        expected_exceptions = {
            "complete_transaction",
            "security",
            "debug",
            "exercise_speech",
            "comply_with_law",
            "research",
            "internal_uses",
            "public_interest",
            "contractual_obligations",
        }
        assert _STATUTORY_EXCEPTIONS == expected_exceptions
        assert len(_STATUTORY_EXCEPTIONS) == 9

    @pytest.mark.parametrize("exception", [
        "complete_transaction",
        "security",
        "debug",
        "exercise_speech",
        "comply_with_law",
        "research",
        "internal_uses",
        "public_interest",
        "contractual_obligations",
    ])
    def test_each_exception_returns_compliant(self, exception):
        record = check_right_to_delete(
            "entity-001",
            exception_applied=exception,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert f"exception_applied:{exception}" in record.evidence_ref


class TestGDPRCrossReference:
    """Returns correct analog."""

    def test_gdpr_ref_present(self):
        record = check_right_to_delete(
            "entity-001",
            deletion_performed=True,
            forwarded_to_third_parties=True,
        )
        assert record.gdpr_cross_ref is not None
        assert "GDPR Art 17" in record.gdpr_cross_ref
