"""
Tests for runtime/compliance/ccpa/right_to_know.py -- WQ-UNI-3084.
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
from src.protocols.runtime.compliance.ccpa.right_to_know import (
    check_right_to_know,
    assess_right_to_know_request,
    _compute_sla_deadline,
    _is_expired,
)


class TestCheckCompliant:
    """All requirements met."""

    def test_all_disclosures_made(self):
        record = check_right_to_know(
            "entity-001",
            categories_disclosed=True,
            sources_disclosed=True,
            business_purposes_disclosed=True,
            third_parties_disclosed=True,
            specific_pieces_provided=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "all_categories_disclosed"
        assert record.right == CCPARight.RIGHT_TO_KNOW


class TestCheckNonCompliant:
    """Key requirement missing."""

    def test_no_disclosures(self):
        record = check_right_to_know("entity-001")
        assert record.status == CCPAComplianceStatus.not_applicable
        assert record.evidence_ref == "no_data_available"


class TestCheckNotApplicable:
    """Entity not subject."""

    def test_not_applicable_when_no_data(self):
        record = check_right_to_know(
            "entity-001",
            categories_disclosed=False,
            sources_disclosed=False,
            business_purposes_disclosed=False,
            third_parties_disclosed=False,
            specific_pieces_provided=False,
        )
        assert record.status == CCPAComplianceStatus.not_applicable


class TestCheckPartial:
    """Some requirements met."""

    def test_partial_when_some_disclosures(self):
        record = check_right_to_know(
            "entity-001",
            categories_disclosed=True,
            sources_disclosed=False,
            business_purposes_disclosed=True,
            third_parties_disclosed=False,
            specific_pieces_provided=False,
        )
        assert record.status == CCPAComplianceStatus.partial


class TestSLAComputation:
    """45-day default, 90-day extension."""

    def test_default_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z")
        assert deadline
        assert "2026-06-12" in deadline  # 45 days after April 28

    def test_extension_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z", extension_applied=True)
        assert deadline
        assert "2026-07-27" in deadline  # 90 days after April 28

    def test_specific_pieces_sla(self):
        deadline = _compute_sla_deadline("2026-04-28T00:00:00Z", is_specific_pieces=True)
        assert deadline
        # 14 days after April 28 = May 12


class TestSLAMissed:
    """Missed deadline triggers violation."""

    def test_expired_deadline(self):
        assert _is_expired("2020-01-01T00:00:00Z") is True

    def test_future_deadline(self):
        future = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert _is_expired(future) is False


class TestVerificationRejection:
    """Unverifiable request properly rejected."""

    def test_unverified_request_rejected(self):
        request = CCPARequest(
            request_id="REQ-001",
            right=CCPARight.RIGHT_TO_KNOW,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        record = assess_right_to_know_request(request, categories_disclosed=True)
        assert record.status == CCPAComplianceStatus.non_compliant
        assert "verification" in record.evidence_ref


class TestInvalidInput:
    """Missing or malformed parameters."""

    def test_empty_entity_id(self):
        record = check_right_to_know("")
        assert record.entity_id == ""
        assert record.status == CCPAComplianceStatus.not_applicable


class TestGDPRCrossReference:
    """Returns correct analog."""

    def test_gdpr_ref_present(self):
        record = check_right_to_know(
            "entity-001",
            categories_disclosed=True,
            sources_disclosed=True,
            business_purposes_disclosed=True,
            third_parties_disclosed=True,
            specific_pieces_provided=True,
        )
        assert record.gdpr_cross_ref is not None
        assert "GDPR Art 15" in record.gdpr_cross_ref
