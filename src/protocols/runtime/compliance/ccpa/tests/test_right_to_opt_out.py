"""
Tests for runtime/compliance/ccpa/right_to_opt_out.py -- WQ-UNI-3084.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    CCPAOptOutSignal,
    CCPARequest,
)
from src.protocols.runtime.compliance.ccpa.right_to_opt_out import (
    check_right_to_opt_out,
    assess_opt_out_signal,
    assess_opt_out_request,
)


class TestCheckCompliant:
    """All requirements met."""

    def test_all_opt_out_requirements_met(self):
        record = check_right_to_opt_out(
            "entity-001",
            sale_in_progress=True,
            opt_out_mechanism_provided=True,
            gpc_signal_honored=True,
            opt_out_button_displayed=True,
        )
        assert record.status == CCPAComplianceStatus.compliant
        assert record.evidence_ref == "opt_out_requirements_met"


class TestCheckNonCompliant:
    """Key requirement missing."""

    def test_no_opt_out_mechanism(self):
        record = check_right_to_opt_out(
            "entity-001",
            sale_in_progress=True,
            opt_out_mechanism_provided=False,
            gpc_signal_honored=False,
            opt_out_button_displayed=False,
        )
        assert record.status == CCPAComplianceStatus.non_compliant
        assert record.evidence_ref == "no_opt_out_mechanism"

    def test_gpc_not_honored(self):
        record = check_right_to_opt_out(
            "entity-001",
            sale_in_progress=True,
            opt_out_mechanism_provided=True,
            gpc_signal_honored=False,
            opt_out_button_displayed=True,
        )
        assert record.status == CCPAComplianceStatus.non_compliant
        assert record.evidence_ref == "gpc_signal_not_honored"


class TestCheckNotApplicable:
    """Entity not subject."""

    def test_no_sale_in_progress(self):
        record = check_right_to_opt_out(
            "entity-001",
            sale_in_progress=False,
        )
        assert record.status == CCPAComplianceStatus.not_applicable
        assert record.evidence_ref == "no_sale_or_sharing"


class TestCheckPartial:
    """Some requirements met."""

    def test_missing_button(self):
        record = check_right_to_opt_out(
            "entity-001",
            sale_in_progress=True,
            opt_out_mechanism_provided=True,
            gpc_signal_honored=True,
            opt_out_button_displayed=False,
        )
        assert record.status == CCPAComplianceStatus.partial
        assert record.evidence_ref == "opt_out_button_not_displayed"


class TestOptOutSignalHonored:
    """GPC/browser/API signal honored."""

    def test_gpc_signal_honored(self):
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
            honored=True,
        )
        record = assess_opt_out_signal(signal)
        assert record.status == CCPAComplianceStatus.compliant
        assert "honored" in record.evidence_ref

    def test_gpc_signal_not_honored(self):
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
            honored=False,
        )
        record = assess_opt_out_signal(signal)
        assert record.status == CCPAComplianceStatus.non_compliant
        assert "not_honored" in record.evidence_ref

    def test_api_request_signal(self):
        signal = CCPAOptOutSignal(
            signal_type="api_request",
            consumer_id="consumer-002",
            received_at="2026-04-28T00:00:00Z",
            signal_source="API v2",
            honored=True,
        )
        record = assess_opt_out_signal(signal)
        assert record.status == CCPAComplianceStatus.compliant


class TestVerificationRejection:
    """Unverifiable request properly rejected."""

    def test_unverified_rejected(self):
        request = CCPARequest(
            request_id="REQ-O-001",
            right=CCPARight.RIGHT_TO_OPT_OUT,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        record = assess_opt_out_request(request, sale_in_progress=True)
        assert record.status == CCPAComplianceStatus.non_compliant
        assert "verification" in record.evidence_ref


class TestGDPRCrossReference:
    """Returns None -- no direct GDPR equivalent."""

    def test_gdpr_ref_none(self):
        record = check_right_to_opt_out(
            "entity-001",
            sale_in_progress=True,
            opt_out_mechanism_provided=True,
            gpc_signal_honored=True,
            opt_out_button_displayed=True,
        )
        assert record.gdpr_cross_ref is None
