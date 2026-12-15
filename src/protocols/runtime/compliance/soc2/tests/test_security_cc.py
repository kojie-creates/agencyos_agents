"""
Tests for runtime/compliance/soc2/security_cc.py — WQ-UNI-450.

Coverage target: 100%
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, call

from src.protocols.runtime.compliance.soc2.security_cc import (
    ComplianceResult,
    SecurityCCReport,
    SOC2SecurityCCEngine,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def engine_no_writer():
    return SOC2SecurityCCEngine(control_writer=None)


@pytest.fixture()
def mock_writer():
    return MagicMock()


@pytest.fixture()
def engine_with_writer(mock_writer):
    return SOC2SecurityCCEngine(control_writer=mock_writer)


# ---------------------------------------------------------------------------
# ComplianceResult
# ---------------------------------------------------------------------------

class TestComplianceResult:
    def test_compliant_defaults_reason_empty(self):
        r = ComplianceResult(compliant=True)
        assert r.compliant is True
        assert r.reason == ""

    def test_non_compliant_with_reason(self):
        r = ComplianceResult(compliant=False, reason="some failure")
        assert r.compliant is False
        assert r.reason == "some failure"

    def test_frozen(self):
        r = ComplianceResult(compliant=True)
        with pytest.raises((AttributeError, TypeError)):
            r.compliant = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# SecurityCCReport
# ---------------------------------------------------------------------------

def _compliant():
    return ComplianceResult(compliant=True)


def _fail(reason="fail"):
    return ComplianceResult(compliant=False, reason=reason)


class TestSecurityCCReport:
    def _all_pass_report(self):
        return SecurityCCReport(
            entity_id="e1",
            assessed_at="2026-04-23T00:00:00+00:00",
            cc1=_compliant(),
            cc2=_compliant(),
            cc3=_compliant(),
            cc4=_compliant(),
            cc5=_compliant(),
            cc6=_compliant(),
            cc7=_compliant(),
            cc8=_compliant(),
            cc9=_compliant(),
        )

    def test_overall_compliant_when_all_pass(self):
        assert self._all_pass_report().overall_compliant is True

    def test_overall_not_compliant_when_any_fail(self):
        r = SecurityCCReport(
            entity_id="e1",
            assessed_at="2026-04-23T00:00:00+00:00",
            cc1=_compliant(),
            cc2=_fail("cc2 failed"),
            cc3=_compliant(),
            cc4=_compliant(),
            cc5=_compliant(),
            cc6=_compliant(),
            cc7=_compliant(),
            cc8=_compliant(),
            cc9=_compliant(),
        )
        assert r.overall_compliant is False

    def test_violations_empty_when_all_pass(self):
        assert self._all_pass_report().violations == {}

    def test_violations_includes_failing_criteria(self):
        r = SecurityCCReport(
            entity_id="e1",
            assessed_at="2026-04-23T00:00:00+00:00",
            cc1=_fail("cc1 bad"),
            cc2=_compliant(),
            cc3=_fail("cc3 bad"),
            cc4=_compliant(),
            cc5=_compliant(),
            cc6=_compliant(),
            cc7=_compliant(),
            cc8=_compliant(),
            cc9=_compliant(),
        )
        assert r.violations == {"CC1": "cc1 bad", "CC3": "cc3 bad"}

    def test_frozen(self):
        report = self._all_pass_report()
        with pytest.raises((AttributeError, TypeError)):
            report.entity_id = "other"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Helpers: _emit_violation path
# ---------------------------------------------------------------------------

class TestEmitViolationPath:
    """Directly exercise _emit_violation branches."""

    def test_no_writer_emit_is_noop(self, engine_no_writer):
        # Should not raise; coverage on early return branch
        engine_no_writer._emit_violation("e1", "r1", "vtype", "reason")

    def test_writer_called_on_violation(self, engine_with_writer, mock_writer):
        engine_with_writer._emit_violation("e1", "r1", "vtype", "reason text")
        assert mock_writer.write.called

    def test_writer_write_called_with_expected_keys(self, engine_with_writer, mock_writer):
        engine_with_writer._emit_violation("e1", "rule-x", "vtype-x", "some reason")
        _, kwargs = mock_writer.write.call_args
        assert "violation" in kwargs
        assert "trace_id" in kwargs
        record = kwargs["violation"]
        assert record.control_id == "SOC2-SECURITY-CC"
        assert record.rule_id == "rule-x"
        assert record.actor_id == "e1"
        assert record.violation_type == "vtype-x"


# ---------------------------------------------------------------------------
# CC1 — Control Environment
# ---------------------------------------------------------------------------

class TestEvaluateCC1:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc1(
            entity_id="e1",
            governance_policies_documented=True,
            board_oversight_active=True,
            accountability_measures_defined=True,
        )
        assert r.compliant is True

    def test_fail_governance_not_documented(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc1(
            entity_id="e1",
            governance_policies_documented=False,
            board_oversight_active=True,
            accountability_measures_defined=True,
        )
        assert r.compliant is False
        assert "governance policies" in r.reason

    def test_fail_board_oversight_inactive(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc1(
            entity_id="e1",
            governance_policies_documented=True,
            board_oversight_active=False,
            accountability_measures_defined=True,
        )
        assert r.compliant is False
        assert "board oversight" in r.reason

    def test_fail_accountability_undefined(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc1(
            entity_id="e1",
            governance_policies_documented=True,
            board_oversight_active=True,
            accountability_measures_defined=False,
        )
        assert r.compliant is False
        assert "accountability" in r.reason

    def test_violation_emitted_on_fail(self, engine_with_writer, mock_writer):
        engine_with_writer.evaluate_cc1(
            entity_id="e1",
            governance_policies_documented=False,
            board_oversight_active=True,
            accountability_measures_defined=True,
        )
        assert mock_writer.write.called


# ---------------------------------------------------------------------------
# CC2 — Communication and Information
# ---------------------------------------------------------------------------

class TestEvaluateCC2:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc2(
            entity_id="e1",
            internal_communication_documented=True,
            external_communication_documented=True,
        )
        assert r.compliant is True

    def test_fail_internal_missing(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc2(
            entity_id="e1",
            internal_communication_documented=False,
            external_communication_documented=True,
        )
        assert r.compliant is False
        assert "internal communication" in r.reason

    def test_fail_external_missing(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc2(
            entity_id="e1",
            internal_communication_documented=True,
            external_communication_documented=False,
        )
        assert r.compliant is False
        assert "external communication" in r.reason

    def test_violation_emitted_on_fail(self, engine_with_writer, mock_writer):
        engine_with_writer.evaluate_cc2(
            entity_id="e1",
            internal_communication_documented=False,
            external_communication_documented=True,
        )
        assert mock_writer.write.called


# ---------------------------------------------------------------------------
# CC3 — Risk Assessment
# ---------------------------------------------------------------------------

class TestEvaluateCC3:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc3(
            entity_id="e1",
            objectives_specified=True,
            risk_identification_process=True,
            fraud_risk_considered=True,
            change_risk_analyzed=True,
        )
        assert r.compliant is True

    def test_fail_objectives_not_specified(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc3(
            entity_id="e1",
            objectives_specified=False,
            risk_identification_process=True,
            fraud_risk_considered=True,
            change_risk_analyzed=True,
        )
        assert r.compliant is False
        assert "objectives" in r.reason

    def test_fail_risk_id_missing(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc3(
            entity_id="e1",
            objectives_specified=True,
            risk_identification_process=False,
            fraud_risk_considered=True,
            change_risk_analyzed=True,
        )
        assert r.compliant is False
        assert "risk identification" in r.reason

    def test_fail_fraud_risk_not_considered(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc3(
            entity_id="e1",
            objectives_specified=True,
            risk_identification_process=True,
            fraud_risk_considered=False,
            change_risk_analyzed=True,
        )
        assert r.compliant is False
        assert "fraud risk" in r.reason

    def test_fail_change_risk_not_analyzed(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc3(
            entity_id="e1",
            objectives_specified=True,
            risk_identification_process=True,
            fraud_risk_considered=True,
            change_risk_analyzed=False,
        )
        assert r.compliant is False
        assert "change risk" in r.reason


# ---------------------------------------------------------------------------
# CC4 — Monitoring Activities
# ---------------------------------------------------------------------------

class TestEvaluateCC4:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc4(
            entity_id="e1",
            ongoing_monitoring_active=True,
            deficiency_communication_process=True,
        )
        assert r.compliant is True

    def test_fail_monitoring_inactive(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc4(
            entity_id="e1",
            ongoing_monitoring_active=False,
            deficiency_communication_process=True,
        )
        assert r.compliant is False
        assert "monitoring" in r.reason

    def test_fail_deficiency_comm_missing(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc4(
            entity_id="e1",
            ongoing_monitoring_active=True,
            deficiency_communication_process=False,
        )
        assert r.compliant is False
        assert "deficiency" in r.reason


# ---------------------------------------------------------------------------
# CC5 — Control Activities
# ---------------------------------------------------------------------------

class TestEvaluateCC5:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc5(
            entity_id="e1",
            technology_controls_deployed=True,
            policies_documented_and_deployed=True,
        )
        assert r.compliant is True

    def test_fail_tech_controls_not_deployed(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc5(
            entity_id="e1",
            technology_controls_deployed=False,
            policies_documented_and_deployed=True,
        )
        assert r.compliant is False
        assert "technology controls" in r.reason

    def test_fail_policies_not_deployed(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc5(
            entity_id="e1",
            technology_controls_deployed=True,
            policies_documented_and_deployed=False,
        )
        assert r.compliant is False
        assert "policies" in r.reason


# ---------------------------------------------------------------------------
# CC6 — Logical and Physical Access Controls
# ---------------------------------------------------------------------------

class TestEvaluateCC6:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc6(
            entity_id="e1",
            access_restrictions_enforced=True,
            authentication_controls_active=True,
            access_removal_process_defined=True,
            encryption_in_use=True,
        )
        assert r.compliant is True

    def test_fail_access_restrictions(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc6(
            entity_id="e1",
            access_restrictions_enforced=False,
            authentication_controls_active=True,
            access_removal_process_defined=True,
            encryption_in_use=True,
        )
        assert r.compliant is False
        assert "access restrictions" in r.reason

    def test_fail_authentication(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc6(
            entity_id="e1",
            access_restrictions_enforced=True,
            authentication_controls_active=False,
            access_removal_process_defined=True,
            encryption_in_use=True,
        )
        assert r.compliant is False
        assert "authentication" in r.reason

    def test_fail_access_removal(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc6(
            entity_id="e1",
            access_restrictions_enforced=True,
            authentication_controls_active=True,
            access_removal_process_defined=False,
            encryption_in_use=True,
        )
        assert r.compliant is False
        assert "access removal" in r.reason

    def test_fail_encryption_not_in_use(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc6(
            entity_id="e1",
            access_restrictions_enforced=True,
            authentication_controls_active=True,
            access_removal_process_defined=True,
            encryption_in_use=False,
        )
        assert r.compliant is False
        assert "encryption" in r.reason


# ---------------------------------------------------------------------------
# CC7 — System Operations
# ---------------------------------------------------------------------------

class TestEvaluateCC7:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc7(
            entity_id="e1",
            threat_detection_active=True,
            log_retention_compliant=True,
            incident_response_documented=True,
            recovery_procedures_defined=True,
        )
        assert r.compliant is True

    def test_fail_threat_detection(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc7(
            entity_id="e1",
            threat_detection_active=False,
            log_retention_compliant=True,
            incident_response_documented=True,
            recovery_procedures_defined=True,
        )
        assert r.compliant is False
        assert "threat detection" in r.reason

    def test_fail_log_retention(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc7(
            entity_id="e1",
            threat_detection_active=True,
            log_retention_compliant=False,
            incident_response_documented=True,
            recovery_procedures_defined=True,
        )
        assert r.compliant is False
        assert "log retention" in r.reason

    def test_fail_incident_response(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc7(
            entity_id="e1",
            threat_detection_active=True,
            log_retention_compliant=True,
            incident_response_documented=False,
            recovery_procedures_defined=True,
        )
        assert r.compliant is False
        assert "incident response" in r.reason

    def test_fail_recovery(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc7(
            entity_id="e1",
            threat_detection_active=True,
            log_retention_compliant=True,
            incident_response_documented=True,
            recovery_procedures_defined=False,
        )
        assert r.compliant is False
        assert "recovery" in r.reason


# ---------------------------------------------------------------------------
# CC8 — Change Management
# ---------------------------------------------------------------------------

class TestEvaluateCC8:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc8(
            entity_id="e1",
            change_authorization_required=True,
            testing_before_deployment=True,
            deployment_controls_active=True,
        )
        assert r.compliant is True

    def test_fail_change_auth(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc8(
            entity_id="e1",
            change_authorization_required=False,
            testing_before_deployment=True,
            deployment_controls_active=True,
        )
        assert r.compliant is False
        assert "change authorization" in r.reason

    def test_fail_testing(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc8(
            entity_id="e1",
            change_authorization_required=True,
            testing_before_deployment=False,
            deployment_controls_active=True,
        )
        assert r.compliant is False
        assert "testing" in r.reason

    def test_fail_deployment_controls(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc8(
            entity_id="e1",
            change_authorization_required=True,
            testing_before_deployment=True,
            deployment_controls_active=False,
        )
        assert r.compliant is False
        assert "deployment controls" in r.reason


# ---------------------------------------------------------------------------
# CC9 — Risk Mitigation
# ---------------------------------------------------------------------------

class TestEvaluateCC9:
    def test_all_pass(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc9(
            entity_id="e1",
            risk_mitigation_plan_documented=True,
            vendor_risk_assessed=True,
            business_disruption_risk_addressed=True,
        )
        assert r.compliant is True

    def test_fail_mitigation_plan_missing(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc9(
            entity_id="e1",
            risk_mitigation_plan_documented=False,
            vendor_risk_assessed=True,
            business_disruption_risk_addressed=True,
        )
        assert r.compliant is False
        assert "mitigation plan" in r.reason

    def test_fail_vendor_risk(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc9(
            entity_id="e1",
            risk_mitigation_plan_documented=True,
            vendor_risk_assessed=False,
            business_disruption_risk_addressed=True,
        )
        assert r.compliant is False
        assert "vendor" in r.reason

    def test_fail_disruption_risk(self, engine_no_writer):
        r = engine_no_writer.evaluate_cc9(
            entity_id="e1",
            risk_mitigation_plan_documented=True,
            vendor_risk_assessed=True,
            business_disruption_risk_addressed=False,
        )
        assert r.compliant is False
        assert "disruption" in r.reason


# ---------------------------------------------------------------------------
# evaluate_all — aggregate
# ---------------------------------------------------------------------------

def _all_pass_kwargs():
    return dict(
        cc1_kwargs=dict(
            governance_policies_documented=True,
            board_oversight_active=True,
            accountability_measures_defined=True,
        ),
        cc2_kwargs=dict(
            internal_communication_documented=True,
            external_communication_documented=True,
        ),
        cc3_kwargs=dict(
            objectives_specified=True,
            risk_identification_process=True,
            fraud_risk_considered=True,
            change_risk_analyzed=True,
        ),
        cc4_kwargs=dict(
            ongoing_monitoring_active=True,
            deficiency_communication_process=True,
        ),
        cc5_kwargs=dict(
            technology_controls_deployed=True,
            policies_documented_and_deployed=True,
        ),
        cc6_kwargs=dict(
            access_restrictions_enforced=True,
            authentication_controls_active=True,
            access_removal_process_defined=True,
            encryption_in_use=True,
        ),
        cc7_kwargs=dict(
            threat_detection_active=True,
            log_retention_compliant=True,
            incident_response_documented=True,
            recovery_procedures_defined=True,
        ),
        cc8_kwargs=dict(
            change_authorization_required=True,
            testing_before_deployment=True,
            deployment_controls_active=True,
        ),
        cc9_kwargs=dict(
            risk_mitigation_plan_documented=True,
            vendor_risk_assessed=True,
            business_disruption_risk_addressed=True,
        ),
    )


class TestEvaluateAll:
    def test_all_pass_returns_report(self, engine_no_writer):
        report = engine_no_writer.evaluate_all(entity_id="e1", **_all_pass_kwargs())
        assert isinstance(report, SecurityCCReport)
        assert report.entity_id == "e1"
        assert report.overall_compliant is True
        assert report.violations == {}

    def test_assessed_at_is_iso8601(self, engine_no_writer):
        report = engine_no_writer.evaluate_all(entity_id="e1", **_all_pass_kwargs())
        # Must parse without error and contain timezone info
        from datetime import datetime
        dt = datetime.fromisoformat(report.assessed_at)
        assert dt.tzinfo is not None

    def test_single_failure_propagates(self, engine_no_writer):
        kwargs = _all_pass_kwargs()
        kwargs["cc8_kwargs"]["change_authorization_required"] = False
        report = engine_no_writer.evaluate_all(entity_id="e1", **kwargs)
        assert report.overall_compliant is False
        assert "CC8" in report.violations

    def test_multiple_failures_propagate(self, engine_no_writer):
        kwargs = _all_pass_kwargs()
        kwargs["cc1_kwargs"]["governance_policies_documented"] = False
        kwargs["cc9_kwargs"]["vendor_risk_assessed"] = False
        report = engine_no_writer.evaluate_all(entity_id="e1", **kwargs)
        assert "CC1" in report.violations
        assert "CC9" in report.violations


# ---------------------------------------------------------------------------
# CONTROL_ID constant
# ---------------------------------------------------------------------------

class TestControlID:
    def test_control_id_value(self, engine_no_writer):
        assert engine_no_writer.CONTROL_ID == "SOC2-SECURITY-CC"
