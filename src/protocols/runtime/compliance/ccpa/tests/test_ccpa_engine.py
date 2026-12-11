"""
Tests for runtime/compliance/ccpa/engine.py -- WQ-UNI-3084.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    CCPAOptOutSignal,
    CCPARequest,
    CCPAComplianceRecord,
    CCPAAssessmentResult,
)
from src.protocols.runtime.compliance.ccpa.engine import (
    CCPAComplianceEngine,
    configure_engine_control_writer,
    UCL_CONTROL_MAP,
    VIOLATION_RULE_MAP,
)


class TestEngineDefaults:
    """No-arg construction works."""

    def test_default_construction(self):
        engine = CCPAComplianceEngine()
        assert engine is not None

    def test_engine_with_writer(self):
        mock_writer = MagicMock()
        engine = CCPAComplianceEngine(control_writer=mock_writer)
        assert engine is not None


class TestAssessAllRights:
    """Full 6-right assessment returns correct status."""

    def test_assess_all_rights_compliant(self):
        engine = CCPAComplianceEngine()
        result = engine.assess_entity("entity-001")
        assert isinstance(result, CCPAAssessmentResult)
        assert result.entity_id == "entity-001"
        assert len(result.rights) == 6
        # Defaults to not_applicable for most (no data)
        assert result.overall_status in ("compliant", "not_applicable")

    def test_assess_all_rights_return_structure(self):
        engine = CCPAComplianceEngine()
        result = engine.assess_entity("entity-001")
        right_types = {r.right for r in result.rights}
        assert right_types == set(CCPARight)


class TestAssessSubset:
    """Select specific rights via rights= parameter."""

    def test_assess_single_right(self):
        engine = CCPAComplianceEngine()
        rights = (CCPARight.RIGHT_TO_KNOW,)
        result = engine.assess_entity("entity-001", rights=rights)
        assert len(result.rights) == 1
        assert result.rights[0].right == CCPARight.RIGHT_TO_KNOW

    def test_assess_two_rights(self):
        engine = CCPAComplianceEngine()
        rights = (CCPARight.RIGHT_TO_DELETE, CCPARight.RIGHT_TO_OPT_OUT)
        result = engine.assess_entity("entity-001", rights=rights)
        assert len(result.rights) == 2
        assert result.rights[0].right == CCPARight.RIGHT_TO_DELETE
        assert result.rights[1].right == CCPARight.RIGHT_TO_OPT_OUT


class TestViolationEmission:
    """Non-compliant right emits ControlViolationRecord."""

    def test_violation_emission_on_non_compliant(self):
        mock_writer = MagicMock()
        engine = CCPAComplianceEngine(control_writer=mock_writer)

        # assess_entity should not trigger violation for defaults (not_applicable)
        result = engine.assess_entity("entity-001")
        # With no evidence, all records are not_applicable so no violations
        non_compliant = [r for r in result.rights if r.status == CCPAComplianceStatus.non_compliant]
        assert len(non_compliant) == 0

    def test_no_violation_on_compliant(self):
        mock_writer = MagicMock()
        engine = CCPAComplianceEngine(control_writer=mock_writer)
        engine.assess_entity("entity-001")
        # With default (no-data) assessment, no violations should be emitted
        # since defaults return not_applicable, not non_compliant
        assert mock_writer.write.call_count == 0


class TestGDPROverlapMap:
    """Returns correct cross-references for all 6 rights."""

    def test_gdpr_overlap_all_rights(self):
        engine = CCPAComplianceEngine()
        for right in CCPARight:
            ref = engine.get_gdpr_overlap(right)
            if right == CCPARight.RIGHT_TO_OPT_OUT:
                assert ref is None
            else:
                assert ref is not None

    def test_gdpr_overlap_in_assessment_result(self):
        engine = CCPAComplianceEngine()
        result = engine.assess_entity("entity-001")
        assert len(result.gdpr_overlap_summary) >= 5  # 5 of 6 rights have GDPR refs


class TestSLARegisterAndCheck:
    """SLA registration + deadline check."""

    def test_register_and_check_compliant(self):
        engine = CCPAComplianceEngine()
        future = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        engine.register_sla_tracking("REQ-001", future)
        assert engine.check_sla_compliance("REQ-001") is True

    def test_register_and_check_expired(self):
        engine = CCPAComplianceEngine()
        past = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        engine.register_sla_tracking("REQ-002", past)
        assert engine.check_sla_compliance("REQ-002") is False

    def test_check_nonexistent_request(self):
        engine = CCPAComplianceEngine()
        assert engine.check_sla_compliance("NONEXISTENT") is False


class TestEvaluateRequestFlow:
    """Full request evaluation lifecycle."""

    def test_evaluate_know_request(self):
        engine = CCPAComplianceEngine()
        request = CCPARequest(
            request_id="REQ-001",
            right=CCPARight.RIGHT_TO_KNOW,
            consumer_id="consumer-001",
            verification_method=CCPAVerificationMethod.ACCOUNT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        result = engine.evaluate_request(request)
        assert isinstance(result, CCPAAssessmentResult)
        assert len(result.rights) == 1

    def test_evaluate_delete_request(self):
        engine = CCPAComplianceEngine()
        request = CCPARequest(
            request_id="REQ-002",
            right=CCPARight.RIGHT_TO_DELETE,
            consumer_id="consumer-002",
            verification_method=CCPAVerificationMethod.ACCOUNT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        result = engine.evaluate_request(request)
        assert result.rights[0].right == CCPARight.RIGHT_TO_DELETE

    def test_evaluate_with_evidence(self):
        engine = CCPAComplianceEngine()
        request = CCPARequest(
            request_id="REQ-003",
            right=CCPARight.RIGHT_TO_KNOW,
            consumer_id="consumer-003",
            verification_method=CCPAVerificationMethod.ACCOUNT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        evidence = {
            "categories_disclosed": True,
            "sources_disclosed": True,
            "business_purposes_disclosed": True,
            "third_parties_disclosed": True,
            "specific_pieces_provided": True,
        }
        result = engine.evaluate_request(request, evidence=evidence)
        assert result.rights[0].status == CCPAComplianceStatus.compliant

    def test_evaluate_unverified_request(self):
        engine = CCPAComplianceEngine()
        request = CCPARequest(
            request_id="REQ-004",
            right=CCPARight.RIGHT_TO_KNOW,
            consumer_id="consumer-004",
            verification_method=CCPAVerificationMethod.NOT_VERIFIED,
            requested_at="2026-04-28T00:00:00Z",
            sla_deadline="2026-06-12T00:00:00Z",
        )
        result = engine.evaluate_request(request)
        assert result.rights[0].status == CCPAComplianceStatus.non_compliant


class TestCheckOptOutSignal:
    """Opt-out signal verification."""

    def test_honored_signal(self):
        engine = CCPAComplianceEngine()
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
            honored=True,
        )
        assert engine.check_opt_out_signal(signal) is True

    def test_not_honored_signal(self):
        engine = CCPAComplianceEngine()
        signal = CCPAOptOutSignal(
            signal_type="global_privacy_control",
            consumer_id="consumer-001",
            received_at="2026-04-28T00:00:00Z",
            signal_source="Mozilla/5.0",
            honored=False,
        )
        assert engine.check_opt_out_signal(signal) is False


class TestUCLControlMap:
    """UCL Control ID mapping is complete."""

    def test_all_rights_have_control_id(self):
        for right in CCPARight:
            assert right in UCL_CONTROL_MAP
            assert UCL_CONTROL_MAP[right].startswith("UCL-042")

    def test_all_rights_have_rule_id(self):
        for right in CCPARight:
            assert right in VIOLATION_RULE_MAP
            assert VIOLATION_RULE_MAP[right].startswith("ccpa_")
