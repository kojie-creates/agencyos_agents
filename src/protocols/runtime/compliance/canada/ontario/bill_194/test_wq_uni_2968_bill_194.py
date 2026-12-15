"""
WQ-UNI-2968 — Ontario Bill 194 Compliance Surface Test Suite.

Test groups:
  1. pending_proclamation sentinel — all three flagged modules return compliant=True
  2. pia_fippa — delegate called; violation when PIA required but not started
  3. cybersecurity_program — compliant when documented, violation when not
  4. breach_notification_ipc — compliant when notified, violation when not
  5. ai_accountability_disclosure — sentinel path + delegate path (flag=False override)
  6. commissioner_oversight — audit readiness pass/fail + order compliance pass/fail
  7. childrens_data_governance — sentinel path + age-tiering when flag=False
  8. ai_prohibition_roadmap — stub always returns sentinel
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.canada.ontario.bill_194.schema import OntarioApplicabilityContext
from src.protocols.runtime.compliance.canada.ontario.bill_194.pia_fippa import (
    FIPPAPrivacyImpactAssessment,
    ComplianceResult as PIAComplianceResult,
)
from src.protocols.runtime.compliance.canada.ontario.bill_194.cybersecurity_program import (
    OntarioCybersecurityProgram,
    ComplianceResult as CyberComplianceResult,
)
from src.protocols.runtime.compliance.canada.ontario.bill_194.breach_notification_ipc import (
    IPCBreachNotification,
    ComplianceResult as BreachComplianceResult,
)
from src.protocols.runtime.compliance.canada.ontario.bill_194.ai_accountability_disclosure import (
    OntarioAIAccountabilityDisclosure,
    ComplianceResult as AIDisclosureComplianceResult,
)
from src.protocols.runtime.compliance.canada.ontario.bill_194.commissioner_oversight import (
    IPCOversightSurface,
    IPCOrderRecord,
    AuditReadinessRecord,
    ComplianceResult as OversightComplianceResult,
)
from src.protocols.runtime.compliance.canada.ontario.bill_194.childrens_data_governance import (
    ChildrensDataGovernanceEngine,
    ComplianceResult as ChildrenComplianceResult,
)
from src.protocols.runtime.compliance.canada.ontario.bill_194.ai_prohibition_roadmap import (
    AIProhibitionRoadmap,
    ComplianceResult as RoadmapComplianceResult,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def context() -> OntarioApplicabilityContext:
    return OntarioApplicabilityContext(institution_type="fippa_institution")


@pytest.fixture
def mock_writer():
    writer = MagicMock()
    writer.write = MagicMock()
    return writer


# ---------------------------------------------------------------------------
# Group 1: pending_proclamation sentinel
# ---------------------------------------------------------------------------

class TestPendingProclamationSentinel:
    """All three flagged modules return compliant=True with reason prefixed 'pending_proclamation:'."""

    def test_ai_accountability_disclosure_sentinel(self, context):
        """ai_accountability_disclosure — PENDING_PROCLAMATION=True returns sentinel."""
        import runtime.compliance.canada.ontario.bill_194.ai_accountability_disclosure as mod
        assert mod.PENDING_PROCLAMATION is True

        engine = OntarioAIAccountabilityDisclosure()
        result = engine.evaluate(
            system_id="sys_001",
            disclosure_published=False,
            context=context,
        )
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")

    def test_childrens_data_governance_sentinel(self, context):
        """childrens_data_governance — PENDING_PROCLAMATION=True returns sentinel."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        assert mod.PENDING_PROCLAMATION is True

        engine = ChildrensDataGovernanceEngine()
        result = engine.evaluate(
            dataset_id="ds_001",
            data_subject_age_group="under_13",
            purpose_documented=False,
            consent_obtained=False,
            retention_within_limit=False,
            context=context,
        )
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")

    def test_ai_prohibition_roadmap_sentinel(self, context):
        """ai_prohibition_roadmap — PENDING_PROCLAMATION=True returns sentinel."""
        import runtime.compliance.canada.ontario.bill_194.ai_prohibition_roadmap as mod
        assert mod.PENDING_PROCLAMATION is True

        engine = AIProhibitionRoadmap()
        result = engine.evaluate()
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")


# ---------------------------------------------------------------------------
# Group 2: pia_fippa
# ---------------------------------------------------------------------------

class TestPIAFippa:
    """FIPPAPrivacyImpactAssessment tests."""

    def test_pia_not_started_returns_violation(self, context):
        """evaluate() returns violation when PIA required but not started."""
        engine = FIPPAPrivacyImpactAssessment()
        result = engine.evaluate(
            processing_activity_id="act_001",
            context=context,
        )
        assert result.compliant is False
        assert "act_001" in result.reason

    def test_pia_started_returns_compliant(self, context):
        """evaluate() returns compliant after start_assessment() is called."""
        engine = FIPPAPrivacyImpactAssessment()
        workflow_id = engine.start_assessment(
            processing_activity_id="act_002",
            context=context,
        )
        assert workflow_id is not None
        result = engine.evaluate(
            processing_activity_id="act_002",
            context=context,
        )
        assert result.compliant is True

    def test_start_assessment_returns_workflow_id(self, context):
        """start_assessment() returns a non-empty workflow_id string."""
        engine = FIPPAPrivacyImpactAssessment()
        workflow_id = engine.start_assessment(
            processing_activity_id="act_003",
            context=context,
        )
        assert isinstance(workflow_id, str)
        assert len(workflow_id) > 0

    def test_advance_delegates_to_engine(self, context):
        """advance() delegates to DPIAWorkflowEngine.advance()."""
        engine = FIPPAPrivacyImpactAssessment()
        workflow_id = engine.start_assessment(
            processing_activity_id="act_004",
            context=context,
        )
        from src.protocols.runtime.compliance.gdpr.art35.stages import Stage1Input
        # advance() should raise or return a StageResult — just verify it delegates
        stage_input = Stage1Input(
            processing_activity_id="act_004",
            data_categories=["personal_data"],
            processing_operations=["collection", "storage"],
            purpose="AI processing of personal information",
            retention_period="5 years",
        )
        result = engine.advance(workflow_id, stage_input)
        assert result is not None

    def test_pia_violation_emits_to_writer(self, context, mock_writer):
        """evaluate() calls control_writer.write() on violation."""
        engine = FIPPAPrivacyImpactAssessment(control_writer=mock_writer)
        engine.evaluate(processing_activity_id="act_005", context=context)
        mock_writer.write.assert_called_once()

    def test_pending_proclamation_false_by_default(self):
        """PENDING_PROCLAMATION is False for pia_fippa."""
        import runtime.compliance.canada.ontario.bill_194.pia_fippa as mod
        assert mod.PENDING_PROCLAMATION is False


# ---------------------------------------------------------------------------
# Group 3: cybersecurity_program
# ---------------------------------------------------------------------------

class TestCybersecurityProgram:
    """OntarioCybersecurityProgram tests."""

    def test_documented_program_returns_compliant(self, context):
        """evaluate() returns compliant when program_documented=True."""
        engine = OntarioCybersecurityProgram()
        result = engine.evaluate(
            institution_id="inst_001",
            program_documented=True,
            context=context,
        )
        assert result.compliant is True

    def test_undocumented_program_returns_violation(self, context):
        """evaluate() returns violation when program_documented=False."""
        engine = OntarioCybersecurityProgram()
        result = engine.evaluate(
            institution_id="inst_002",
            program_documented=False,
            context=context,
        )
        assert result.compliant is False
        assert "inst_002" in result.reason

    def test_violation_emits_to_writer(self, context, mock_writer):
        """evaluate() calls control_writer.write() on violation."""
        engine = OntarioCybersecurityProgram(control_writer=mock_writer)
        engine.evaluate(institution_id="inst_003", program_documented=False, context=context)
        mock_writer.write.assert_called_once()

    def test_pending_proclamation_false(self):
        """PENDING_PROCLAMATION is False for cybersecurity_program."""
        import runtime.compliance.canada.ontario.bill_194.cybersecurity_program as mod
        assert mod.PENDING_PROCLAMATION is False


# ---------------------------------------------------------------------------
# Group 4: breach_notification_ipc
# ---------------------------------------------------------------------------

class TestBreachNotificationIPC:
    """IPCBreachNotification tests."""

    def test_no_breach_returns_compliant(self, context):
        """evaluate() returns compliant when breach_detected=False."""
        engine = IPCBreachNotification()
        result = engine.evaluate(
            incident_id="inc_001",
            breach_detected=False,
            ipc_notified=False,
            context=context,
        )
        assert result.compliant is True

    def test_breach_notified_returns_compliant(self, context):
        """evaluate() returns compliant when breach detected and IPC notified."""
        engine = IPCBreachNotification()
        result = engine.evaluate(
            incident_id="inc_002",
            breach_detected=True,
            ipc_notified=True,
            context=context,
        )
        assert result.compliant is True

    def test_breach_not_notified_returns_violation(self, context):
        """evaluate() returns violation when breach detected but IPC not notified."""
        engine = IPCBreachNotification()
        result = engine.evaluate(
            incident_id="inc_003",
            breach_detected=True,
            ipc_notified=False,
            context=context,
        )
        assert result.compliant is False
        assert "inc_003" in result.reason

    def test_violation_emits_to_writer(self, context, mock_writer):
        """evaluate() calls control_writer.write() on violation."""
        engine = IPCBreachNotification(control_writer=mock_writer)
        engine.evaluate(
            incident_id="inc_004",
            breach_detected=True,
            ipc_notified=False,
            context=context,
        )
        mock_writer.write.assert_called_once()

    def test_pending_proclamation_false(self):
        """PENDING_PROCLAMATION is False for breach_notification_ipc."""
        import runtime.compliance.canada.ontario.bill_194.breach_notification_ipc as mod
        assert mod.PENDING_PROCLAMATION is False

    def test_ipc_notification_window_is_none(self):
        """Ontario notification window is None (no fixed hours)."""
        import runtime.compliance.canada.ontario.bill_194.breach_notification_ipc as mod
        assert mod.IPC_NOTIFICATION_WINDOW_HOURS is None
        assert "unreasonable" in mod.IPC_NOTIFICATION_WINDOW


# ---------------------------------------------------------------------------
# Group 5: ai_accountability_disclosure
# ---------------------------------------------------------------------------

class TestAIAccountabilityDisclosure:
    """OntarioAIAccountabilityDisclosure tests."""

    def test_sentinel_when_pending_proclamation_true(self, context):
        """evaluate() returns sentinel when PENDING_PROCLAMATION=True."""
        engine = OntarioAIAccountabilityDisclosure()
        result = engine.evaluate(
            system_id="sys_001",
            disclosure_published=False,
            context=context,
        )
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")

    def test_delegate_path_when_flag_false_compliant(self, context):
        """With PENDING_PROCLAMATION=False, returns compliant when disclosure published."""
        import runtime.compliance.canada.ontario.bill_194.ai_accountability_disclosure as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = OntarioAIAccountabilityDisclosure()
            result = engine.evaluate(
                system_id="sys_002",
                disclosure_published=True,
                context=context,
            )
            assert result.compliant is True
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_delegate_path_when_flag_false_violation(self, context):
        """With PENDING_PROCLAMATION=False, returns violation when disclosure not published."""
        import runtime.compliance.canada.ontario.bill_194.ai_accountability_disclosure as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = OntarioAIAccountabilityDisclosure()
            result = engine.evaluate(
                system_id="sys_003",
                disclosure_published=False,
                context=context,
            )
            assert result.compliant is False
            assert "sys_003" in result.reason
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_violation_emits_to_writer_when_flag_false(self, context, mock_writer):
        """With PENDING_PROCLAMATION=False, violation calls control_writer.write()."""
        import runtime.compliance.canada.ontario.bill_194.ai_accountability_disclosure as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = OntarioAIAccountabilityDisclosure(control_writer=mock_writer)
            engine.evaluate(system_id="sys_004", disclosure_published=False, context=context)
            mock_writer.write.assert_called_once()
        finally:
            mod.PENDING_PROCLAMATION = original


# ---------------------------------------------------------------------------
# Group 6: commissioner_oversight
# ---------------------------------------------------------------------------

class TestCommissionerOversight:
    """IPCOversightSurface tests."""

    def test_audit_readiness_pass(self, context):
        """evaluate_audit_readiness() compliant when both flags True."""
        engine = IPCOversightSurface()
        result = engine.evaluate_audit_readiness(
            institution_id="inst_001",
            audit_log_available=True,
            records_accessible=True,
            context=context,
        )
        assert result.compliant is True

    def test_audit_readiness_fail_log_unavailable(self, context):
        """evaluate_audit_readiness() violation when audit_log_available=False."""
        engine = IPCOversightSurface()
        result = engine.evaluate_audit_readiness(
            institution_id="inst_002",
            audit_log_available=False,
            records_accessible=True,
            context=context,
        )
        assert result.compliant is False
        assert "inst_002" in result.reason

    def test_audit_readiness_fail_records_inaccessible(self, context):
        """evaluate_audit_readiness() violation when records_accessible=False."""
        engine = IPCOversightSurface()
        result = engine.evaluate_audit_readiness(
            institution_id="inst_003",
            audit_log_available=True,
            records_accessible=False,
            context=context,
        )
        assert result.compliant is False
        assert "inst_003" in result.reason

    def test_audit_readiness_fail_both(self, context):
        """evaluate_audit_readiness() violation when both flags False."""
        engine = IPCOversightSurface()
        result = engine.evaluate_audit_readiness(
            institution_id="inst_004",
            audit_log_available=False,
            records_accessible=False,
            context=context,
        )
        assert result.compliant is False

    def test_order_compliance_pass(self, context):
        """evaluate_order_compliance() compliant when order_complied=True."""
        engine = IPCOversightSurface()
        result = engine.evaluate_order_compliance(
            institution_id="inst_005",
            order_id="ord_001",
            order_complied=True,
            context=context,
        )
        assert result.compliant is True

    def test_order_compliance_fail(self, context):
        """evaluate_order_compliance() violation when order_complied=False."""
        engine = IPCOversightSurface()
        result = engine.evaluate_order_compliance(
            institution_id="inst_006",
            order_id="ord_002",
            order_complied=False,
            context=context,
        )
        assert result.compliant is False
        assert "inst_006" in result.reason
        assert "ord_002" in result.reason

    def test_audit_readiness_violation_emits_to_writer(self, context, mock_writer):
        """Audit readiness violation calls control_writer.write()."""
        engine = IPCOversightSurface(control_writer=mock_writer)
        engine.evaluate_audit_readiness(
            institution_id="inst_007",
            audit_log_available=False,
            records_accessible=True,
            context=context,
        )
        mock_writer.write.assert_called_once()

    def test_order_violation_emits_to_writer(self, context, mock_writer):
        """Order non-compliance violation calls control_writer.write()."""
        engine = IPCOversightSurface(control_writer=mock_writer)
        engine.evaluate_order_compliance(
            institution_id="inst_008",
            order_id="ord_003",
            order_complied=False,
            context=context,
        )
        mock_writer.write.assert_called_once()

    def test_ipc_order_record_dataclass(self):
        """IPCOrderRecord is a frozen dataclass with expected fields."""
        rec = IPCOrderRecord(
            order_id="ord_001",
            issued_at="2026-01-01T00:00:00+00:00",
            deadline="2026-02-01T00:00:00+00:00",
            subject_institution="inst_001",
        )
        assert rec.order_id == "ord_001"
        assert rec.subject_institution == "inst_001"

    def test_audit_readiness_record_dataclass(self):
        """AuditReadinessRecord is a frozen dataclass with expected fields."""
        rec = AuditReadinessRecord(
            institution_id="inst_001",
            audit_log_available=True,
            records_accessible=True,
        )
        assert rec.institution_id == "inst_001"
        assert rec.audit_log_available is True

    def test_pending_proclamation_false(self):
        """PENDING_PROCLAMATION is False for commissioner_oversight."""
        import runtime.compliance.canada.ontario.bill_194.commissioner_oversight as mod
        assert mod.PENDING_PROCLAMATION is False


# ---------------------------------------------------------------------------
# Group 7: childrens_data_governance
# ---------------------------------------------------------------------------

class TestChildrensDataGovernance:
    """ChildrensDataGovernanceEngine tests."""

    def test_sentinel_when_pending_proclamation_true(self, context):
        """evaluate() returns sentinel when PENDING_PROCLAMATION=True."""
        engine = ChildrensDataGovernanceEngine()
        result = engine.evaluate(
            dataset_id="ds_001",
            data_subject_age_group="under_13",
            purpose_documented=True,
            consent_obtained=True,
            retention_within_limit=True,
            context=context,
        )
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")

    def test_adult_data_not_in_scope_when_flag_false(self, context):
        """With PENDING_PROCLAMATION=False, adult data returns not_in_scope."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine()
            result = engine.evaluate(
                dataset_id="ds_002",
                data_subject_age_group="adult",
                purpose_documented=False,
                consent_obtained=False,
                retention_within_limit=False,
                context=context,
            )
            assert result.compliant is True
            assert "not_in_scope" in result.reason
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_under_13_compliant_when_flag_false(self, context):
        """With PENDING_PROCLAMATION=False, under_13 compliant when purpose + consent provided."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine()
            result = engine.evaluate(
                dataset_id="ds_003",
                data_subject_age_group="under_13",
                purpose_documented=True,
                consent_obtained=True,
                retention_within_limit=True,
                context=context,
            )
            assert result.compliant is True
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_under_13_violation_no_purpose_when_flag_false(self, context):
        """With PENDING_PROCLAMATION=False, under_13 violation when purpose not documented."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine()
            result = engine.evaluate(
                dataset_id="ds_004",
                data_subject_age_group="under_13",
                purpose_documented=False,
                consent_obtained=True,
                retention_within_limit=True,
                context=context,
            )
            assert result.compliant is False
            assert "purpose" in result.reason
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_under_13_violation_no_consent_when_flag_false(self, context):
        """With PENDING_PROCLAMATION=False, under_13 violation when consent not obtained."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine()
            result = engine.evaluate(
                dataset_id="ds_005",
                data_subject_age_group="under_13",
                purpose_documented=True,
                consent_obtained=False,
                retention_within_limit=True,
                context=context,
            )
            assert result.compliant is False
            assert "consent" in result.reason
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_13_to_17_compliant_when_flag_false(self, context):
        """With PENDING_PROCLAMATION=False, 13_to_17 compliant when purpose + consent provided."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine()
            result = engine.evaluate(
                dataset_id="ds_006",
                data_subject_age_group="13_to_17",
                purpose_documented=True,
                consent_obtained=True,
                retention_within_limit=True,
                context=context,
            )
            assert result.compliant is True
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_13_to_17_violation_when_flag_false(self, context):
        """With PENDING_PROCLAMATION=False, 13_to_17 violation when requirements unmet."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine()
            result = engine.evaluate(
                dataset_id="ds_007",
                data_subject_age_group="13_to_17",
                purpose_documented=False,
                consent_obtained=False,
                retention_within_limit=True,
                context=context,
            )
            assert result.compliant is False
        finally:
            mod.PENDING_PROCLAMATION = original

    def test_violation_emits_to_writer_when_flag_false(self, context, mock_writer):
        """With PENDING_PROCLAMATION=False, violation calls control_writer.write()."""
        import runtime.compliance.canada.ontario.bill_194.childrens_data_governance as mod
        original = mod.PENDING_PROCLAMATION
        try:
            mod.PENDING_PROCLAMATION = False
            engine = ChildrensDataGovernanceEngine(control_writer=mock_writer)
            engine.evaluate(
                dataset_id="ds_008",
                data_subject_age_group="under_13",
                purpose_documented=False,
                consent_obtained=False,
                retention_within_limit=True,
                context=context,
            )
            mock_writer.write.assert_called_once()
        finally:
            mod.PENDING_PROCLAMATION = original


# ---------------------------------------------------------------------------
# Group 8: ai_prohibition_roadmap
# ---------------------------------------------------------------------------

class TestAIProhibitionRoadmap:
    """AIProhibitionRoadmap tests — stub always returns sentinel."""

    def test_stub_no_args_returns_sentinel(self):
        """evaluate() with no args returns pending_proclamation sentinel."""
        engine = AIProhibitionRoadmap()
        result = engine.evaluate()
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")

    def test_stub_with_args_returns_sentinel(self, context):
        """evaluate() with arbitrary args returns pending_proclamation sentinel."""
        engine = AIProhibitionRoadmap()
        result = engine.evaluate("system_id", context=context, anything="extra")
        assert result.compliant is True
        assert result.reason.startswith("pending_proclamation:")

    def test_pending_proclamation_true(self):
        """PENDING_PROCLAMATION is True for ai_prohibition_roadmap."""
        import runtime.compliance.canada.ontario.bill_194.ai_prohibition_roadmap as mod
        assert mod.PENDING_PROCLAMATION is True


# ---------------------------------------------------------------------------
# Group 9: Package exports
# ---------------------------------------------------------------------------

class TestPackageExports:
    """Verify __init__.py exports exactly the specified symbols."""

    def test_init_exports(self):
        """bill_194 package exports the specified seven symbols."""
        import runtime.compliance.canada.ontario.bill_194 as pkg

        assert hasattr(pkg, "OntarioApplicabilityContext")
        assert hasattr(pkg, "FIPPAPrivacyImpactAssessment")
        assert hasattr(pkg, "OntarioCybersecurityProgram")
        assert hasattr(pkg, "IPCBreachNotification")
        assert hasattr(pkg, "OntarioAIAccountabilityDisclosure")
        assert hasattr(pkg, "IPCOversightSurface")
        assert hasattr(pkg, "ChildrensDataGovernanceEngine")

    def test_ai_prohibition_roadmap_not_in_init_exports(self):
        """AIProhibitionRoadmap is NOT exported from bill_194 __init__.py."""
        import runtime.compliance.canada.ontario.bill_194 as pkg
        assert not hasattr(pkg, "AIProhibitionRoadmap")

    def test_schema_fields(self):
        """OntarioApplicabilityContext has correct fields and defaults."""
        ctx = OntarioApplicabilityContext(institution_type="municipality")
        assert ctx.institution_type == "municipality"
        assert ctx.jurisdiction == "CA-ON"
        assert ctx.framework_id == "BILL_194"
