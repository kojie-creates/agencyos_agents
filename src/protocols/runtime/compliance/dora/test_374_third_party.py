# WQ-UNI-374 — DORA Third-Party Risk Management (ICT) Tests

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.protocols.runtime.compliance.dora._374_third_party import (
    TierClassification,
    ExitPlanStatus,
    MCPCheckStatus,
    DueDiligenceStatus,
    ProviderTierRecord,
    MCPCheck,
    MCPAttestation,
    DueDiligenceAttestation,
    SingleProviderDependency,
    CategoryConcentration,
    ConcentrationRiskAttestation,
    ExitPlanDetail,
    ThirdPartyIncident,
    ThirdPartyRiskEngine,
)


class TestProviderTierRecord(unittest.TestCase):
    def test_create_tier_1_record(self):
        record = ProviderTierRecord.create(
            provider_name="CloudServ EU",
            entity_id="entity-001",
            tier=TierClassification.TIER_1,
            rationale="Critical payment processing provider",
            evidence=["contract-001.pdf", "critical-services-assessment.pdf"],
            classified_by="Procurement Lead",
        )
        self.assertIn("TPP-", record.provider_id)
        self.assertEqual(record.tier_classification, TierClassification.TIER_1)
        self.assertEqual(record.attestation_status, "ATTESTED")
        self.assertEqual(len(record.classification_evidence), 2)

    def test_create_tier_2_record(self):
        record = ProviderTierRecord.create(
            provider_name="SmallTool Inc",
            entity_id="entity-001",
            tier=TierClassification.TIER_2,
            rationale="Non-critical office productivity tool",
            evidence=["contract-002.pdf"],
            classified_by="Procurement Lead",
        )
        self.assertEqual(record.tier_classification, TierClassification.TIER_2)

    def test_record_to_dict(self):
        record = ProviderTierRecord.create(
            provider_name="CloudServ EU",
            entity_id="entity-001",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        d = record.to_dict()
        self.assertIn("provider_id", d)
        self.assertIn("tier_classification", d)
        self.assertIn("classification_evidence", d)


class TestMCPAttestation(unittest.TestCase):
    def test_create_full_mcp_compliant(self):
        mcp = MCPAttestation.create(
            provider_id="TPP-001",
            contract_id="CONTRACT-001",
            audit_rights_present=True,
            audit_clause_ref="Section 12.3",
            security_requirements_present=True,
            security_clause_ref="Section 8.1",
            incident_notification_present=True,
            incident_clause_ref="Section 5.2",
            exit_plan_present=True,
            exit_plan_clause_ref="Section 15.1",
            subcontracting_restrictions_present=True,
            subcontracting_clause_ref="Section 3.7",
        )
        self.assertIn("MCP-", mcp.mcp_id)
        self.assertEqual(mcp.attestation_status, MCPCheckStatus.COMPLIANT)
        self.assertEqual(len(mcp.mcp_checks), 5)

    def test_create_partial_mcp(self):
        mcp = MCPAttestation.create(
            provider_id="TPP-001",
            contract_id="CONTRACT-001",
            audit_rights_present=True,
            audit_clause_ref="Section 12.3",
            security_requirements_present=True,
            security_clause_ref="Section 8.1",
            incident_notification_present=False,  # missing
            incident_clause_ref="N/A",
            exit_plan_present=True,
            exit_plan_clause_ref="Section 15.1",
            subcontracting_restrictions_present=False,
            subcontracting_clause_ref="N/A",
        )
        self.assertEqual(mcp.attestation_status, MCPCheckStatus.PARTIAL)

    def test_create_non_compliant_mcp(self):
        mcp = MCPAttestation.create(
            provider_id="TPP-001",
            contract_id="CONTRACT-001",
            audit_rights_present=False,
            audit_clause_ref="N/A",
            security_requirements_present=False,
            security_clause_ref="N/A",
            incident_notification_present=False,
            incident_clause_ref="N/A",
            exit_plan_present=False,
            exit_plan_clause_ref="N/A",
            subcontracting_restrictions_present=False,
            subcontracting_clause_ref="N/A",
        )
        self.assertEqual(mcp.attestation_status, MCPCheckStatus.NON_COMPLIANT)

    def test_mcp_to_dict(self):
        mcp = MCPAttestation.create(
            provider_id="TPP-001",
            contract_id="CONTRACT-001",
            audit_rights_present=True,
            audit_clause_ref="Section 12.3",
            security_requirements_present=True,
            security_clause_ref="Section 8.1",
            incident_notification_present=True,
            incident_clause_ref="Section 5.2",
            exit_plan_present=True,
            exit_plan_clause_ref="Section 15.1",
            subcontracting_restrictions_present=True,
            subcontracting_clause_ref="Section 3.7",
        )
        d = mcp.to_dict()
        self.assertIn("mcp_id", d)
        self.assertIn("mcp_checks", d)
        self.assertIn("attestation_status", d)


class TestDueDiligenceAttestation(unittest.TestCase):
    def test_create_due_diligence(self):
        dd = DueDiligenceAttestation.create(
            provider_id="TPP-001",
            initial_date="2025-04-20T00:00:00Z",
            last_review="2026-04-01T00:00:00Z",
            assessment_summary="Provider meets security requirements",
            monitoring_evidence=["audit-report-2025.pdf"],
        )
        self.assertIn("DD-", dd.dd_id)
        self.assertEqual(dd.attestation_status, DueDiligenceStatus.ATTESTED)

    def test_is_overdue(self):
        from datetime import datetime, timedelta, timezone as tz
        past = (datetime.now(tz.utc) - timedelta(days=400)).isoformat()
        dd = DueDiligenceAttestation.create(
            provider_id="TPP-001",
            initial_date="2024-04-20T00:00:00Z",
            last_review=past,
            assessment_summary="Old assessment",
            monitoring_evidence=[],
        )
        self.assertTrue(dd.is_overdue())

    def test_dd_to_dict(self):
        dd = DueDiligenceAttestation.create(
            provider_id="TPP-001",
            initial_date="2025-04-20T00:00:00Z",
            last_review="2026-04-01T00:00:00Z",
            assessment_summary="All good",
            monitoring_evidence=["report.pdf"],
        )
        d = dd.to_dict()
        self.assertIn("dd_id", d)
        self.assertIn("next_review_due", d)


class TestConcentrationRiskAttestation(unittest.TestCase):
    def test_create_concentration_risk(self):
        dep = SingleProviderDependency(
            provider_id="TPP-001",
            dependent_services=("core-banking", "payments"),
            concentration_score=4,
            risk_treatment="MITIGATE",
        )
        cat = CategoryConcentration(
            service_category="Cloud Infrastructure",
            provider_count=1,
            concentration_score=5,
        )
        conc = ConcentrationRiskAttestation.create(
            entity_id="entity-001",
            single_deps=[dep],
            category_concs=[cat],
        )
        self.assertIn("CONC-", conc.conc_id)
        self.assertEqual(conc.overall_concentration_risk_score, 4)  # average of 4 and 5 → round(4.5) = 4 (banker's rounding)
        self.assertTrue(conc.fed_to_371_risk_scoring)

    def test_concentration_to_dict(self):
        dep = SingleProviderDependency(
            provider_id="TPP-001",
            dependent_services=("payments",),
            concentration_score=3,
            risk_treatment="ACCEPT",
        )
        conc = ConcentrationRiskAttestation.create(
            entity_id="entity-001",
            single_deps=[dep],
            category_concs=[],
        )
        d = conc.to_dict()
        self.assertIn("single_provider_dependencies", d)
        self.assertIn("overall_concentration_risk_score", d)


class TestExitPlanDetail(unittest.TestCase):
    def test_create_exit_plan(self):
        ep = ExitPlanDetail.create(
            provider_id="TPP-001",
            exit_plan_exists=True,
            exit_plan_dated="2026-01-15T00:00:00Z",
            owner="Procurement Lead",
            services=["core-banking", "payments"],
            transition_days=90,
            data_transfer_req="GDPR-compliant migration required",
        )
        self.assertIn("EP-", ep.exit_plan_id)
        self.assertTrue(ep.exit_plan_exists)
        self.assertEqual(ep.transition_period_days, 90)
        self.assertEqual(ep.attestation_status, "IN_PROGRESS")

    def test_exit_plan_missing(self):
        ep = ExitPlanDetail.create(
            provider_id="TPP-002",
            exit_plan_exists=False,
            exit_plan_dated="N/A",
            owner="N/A",
            services=["admin-tool"],
            transition_days=0,
            data_transfer_req="N/A",
        )
        self.assertEqual(ep.attestation_status, "MISSING")

    def test_exit_plan_to_dict(self):
        ep = ExitPlanDetail.create(
            provider_id="TPP-001",
            exit_plan_exists=True,
            exit_plan_dated="2026-01-15T00:00:00Z",
            owner="CISO",
            services=["core-banking"],
            transition_days=90,
            data_transfer_req="Encrypted transfer",
        )
        d = ep.to_dict()
        self.assertIn("exit_plan_id", d)
        self.assertIn("transition_period_days", d)


class TestThirdPartyIncident(unittest.TestCase):
    def test_create_third_party_incident(self):
        tpi = ThirdPartyIncident.create(
            provider_id="TPP-001",
            reported_at="2026-04-20T08:00:00Z",
            notified_at="2026-04-20T09:30:00Z",
            impact_services=["core-banking", "payments"],
            ict_categories=["THIRD_PARTY", "OPERATIONAL"],
        )
        self.assertIn("TPI-", tpi.tpi_id)
        self.assertFalse(tpi.fed_to_incident_372)
        self.assertIsNone(tpi.incident_372_id)

    def test_propagate_to_372(self):
        tpi = ThirdPartyIncident.create(
            provider_id="TPP-001",
            reported_at="2026-04-20T08:00:00Z",
            notified_at="2026-04-20T09:30:00Z",
            impact_services=["core-banking"],
            ict_categories=["THIRD_PARTY"],
        )
        propagated = tpi.propagate_to_372("INC-001")
        self.assertTrue(propagated.fed_to_incident_372)
        self.assertEqual(propagated.incident_372_id, "INC-001")

    def test_tpi_to_dict(self):
        tpi = ThirdPartyIncident.create(
            provider_id="TPP-001",
            reported_at="2026-04-20T08:00:00Z",
            notified_at="2026-04-20T09:30:00Z",
            impact_services=["payments"],
            ict_categories=["THIRD_PARTY"],
        )
        d = tpi.to_dict()
        self.assertIn("tpi_id", d)
        self.assertIn("impact_on_entity_services", d)


class TestThirdPartyRiskEngine(unittest.TestCase):
    def setUp(self):
        self.engine = ThirdPartyRiskEngine(entity_id="entity-001")

    def test_register_provider_tier_1(self):
        record = self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical payment provider",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        self.assertIn("TPP-", record.provider_id)
        self.assertEqual(record.tier_classification, TierClassification.TIER_1)

    def test_register_provider_tier_2(self):
        record = self.engine.register_provider(
            provider_name="SmallTool Inc",
            tier=TierClassification.TIER_2,
            rationale="Non-critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        self.assertEqual(record.tier_classification, TierClassification.TIER_2)

    def test_attest_mcp(self):
        provider = self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        mcp = self.engine.attest_mcp(
            provider_id=provider.provider_id,
            contract_id="CONTRACT-001",
            audit_rights=True,
            audit_ref="Section 12.3",
            security_req=True,
            security_ref="Section 8.1",
            incident_notif=True,
            incident_ref="Section 5.2",
            exit_plan=True,
            exit_ref="Section 15.1",
            subcontracting=True,
            subcontracting_ref="Section 3.7",
        )
        self.assertIsNotNone(mcp)
        self.assertEqual(mcp.attestation_status, MCPCheckStatus.COMPLIANT)

    def test_attest_mcp_unknown_provider(self):
        mcp = self.engine.attest_mcp(
            provider_id="TPP-DOES-NOT-EXIST",
            contract_id="CONTRACT-001",
            audit_rights=True,
            audit_ref="Section 12.3",
            security_req=True,
            security_ref="Section 8.1",
            incident_notif=True,
            incident_ref="Section 5.2",
            exit_plan=True,
            exit_ref="Section 15.1",
            subcontracting=True,
            subcontracting_ref="Section 3.7",
        )
        self.assertIsNone(mcp)

    def test_register_due_diligence(self):
        provider = self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        dd = self.engine.register_due_diligence(
            provider_id=provider.provider_id,
            initial_date="2025-04-20T00:00:00Z",
            last_review="2026-04-01T00:00:00Z",
            assessment_summary="All requirements met",
            monitoring_evidence=["audit-report-2025.pdf"],
        )
        self.assertIsNotNone(dd)
        self.assertIn("DD-", dd.dd_id)

    def test_assess_concentration_risk(self):
        dep1 = SingleProviderDependency(
            provider_id="TPP-001",
            dependent_services=("core-banking", "payments"),
            concentration_score=4,
            risk_treatment="MITIGATE",
        )
        dep2 = SingleProviderDependency(
            provider_id="TPP-002",
            dependent_services=("api-gateway",),
            concentration_score=3,
            risk_treatment="ACCEPT",
        )
        cat = CategoryConcentration(
            service_category="Cloud Infrastructure",
            provider_count=1,
            concentration_score=5,
        )
        conc = self.engine.assess_concentration_risk(
            single_deps=[dep1, dep2],
            category_concs=[cat],
        )
        self.assertIsNotNone(conc)
        self.assertEqual(conc.overall_concentration_risk_score, 4)

    def test_register_exit_plan(self):
        provider = self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        ep = self.engine.register_exit_plan(
            provider_id=provider.provider_id,
            exit_plan_exists=True,
            exit_plan_dated="2026-01-15T00:00:00Z",
            owner="CISO",
            services=["core-banking", "payments"],
            transition_days=90,
            data_transfer_req="GDPR-compliant",
        )
        self.assertIsNotNone(ep)
        self.assertEqual(ep.attestation_status, "IN_PROGRESS")

    def test_record_third_party_incident(self):
        provider = self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        tpi = self.engine.record_third_party_incident(
            provider_id=provider.provider_id,
            reported_at="2026-04-20T08:00:00Z",
            notified_at="2026-04-20T09:30:00Z",
            impact_services=["core-banking"],
            ict_categories=["THIRD_PARTY", "OPERATIONAL"],
        )
        self.assertIn("TPI-", tpi.tpi_id)
        self.assertFalse(tpi.fed_to_incident_372)

    def test_get_tier_1_providers(self):
        self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        self.engine.register_provider(
            provider_name="SmallTool Inc",
            tier=TierClassification.TIER_2,
            rationale="Non-critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        tier1 = self.engine.get_tier_1_providers()
        self.assertEqual(len(tier1), 1)
        self.assertEqual(tier1[0].provider_name, "CloudServ EU")

    def test_generate_register_attestation(self):
        self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        self.engine.register_provider(
            provider_name="SmallTool Inc",
            tier=TierClassification.TIER_2,
            rationale="Non-critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        reg = self.engine.generate_register_attestation()
        self.assertEqual(reg["total_providers"], 2)
        self.assertEqual(reg["tier_1_count"], 1)
        self.assertEqual(reg["tier_2_count"], 1)
        self.assertEqual(reg["attestation_status"], "ATTESTED")

    def test_outbound_risk_factors_after_concentration(self):
        # Register provider first
        provider = self.engine.register_provider(
            provider_name="CloudServ EU",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )
        # Attest MCP to get compliance score
        self.engine.attest_mcp(
            provider_id=provider.provider_id,
            contract_id="CONTRACT-001",
            audit_rights=True, audit_ref="S12.3",
            security_req=True, security_ref="S8.1",
            incident_notif=True, incident_ref="S5.2",
            exit_plan=True, exit_ref="S15.1",
            subcontracting=True, subcontracting_ref="S3.7",
        )
        dep = SingleProviderDependency(
            provider_id=provider.provider_id,
            dependent_services=("core-banking",),
            concentration_score=4,
            risk_treatment="MITIGATE",
        )
        self.engine.assess_concentration_risk([dep], [])
        factors = self.engine.get_outbound_risk_factors()
        self.assertEqual(len(factors), 1)
        self.assertEqual(factors[0]["provider_id"], provider.provider_id)
        self.assertEqual(factors[0]["concentration_risk"], 4)
        self.assertEqual(factors[0]["contractual_compliance_score"], 5)  # MCP compliant = 5


if __name__ == "__main__":
    unittest.main()


# =============================================================================
# WQ-UNI-427 — ControlViolationWriter Integration Tests
# =============================================================================

import unittest
from unittest.mock import MagicMock



class TestThirdPartyControlViolationIntegration(unittest.TestCase):
    """Test ControlViolationWriter integration in ThirdPartyRiskEngine."""

    def test_violation_path_noncompliant_mcp_emits_record(self):
        """NON_COMPLIANT MCP attestation emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = ThirdPartyRiskEngine(entity_id="entity-001", control_writer=mock_writer)

        provider = engine.register_provider(
            provider_name="BadCloud Inc",
            tier=TierClassification.TIER_1,
            rationale="Critical ICT provider",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )

        mcp = engine.attest_mcp(
            provider_id=provider.provider_id,
            contract_id="CONTRACT-BAD",
            audit_rights=False,  # missing
            audit_ref="N/A",
            security_req=False,  # missing
            security_ref="N/A",
            incident_notif=False,  # missing
            incident_ref="N/A",
            exit_plan=False,  # missing
            exit_ref="N/A",
            subcontracting=False,
            subcontracting_ref="N/A",
        )

        self.assertEqual(mcp.attestation_status, MCPCheckStatus.NON_COMPLIANT)
        mock_writer.write.assert_called_once()
        record = mock_writer.write.call_args.kwargs["violation"]
        self.assertEqual(record.control_id, "UCL-037d")
        self.assertEqual(record.violation_type, "dora_third_party_violation")
        self.assertEqual(record.blocked, False)

    def test_compliant_path_compliant_mcp_no_emit(self):
        """COMPLIANT MCP attestation does NOT emit ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = ThirdPartyRiskEngine(entity_id="entity-001", control_writer=mock_writer)

        provider = engine.register_provider(
            provider_name="GoodCloud EU",
            tier=TierClassification.TIER_1,
            rationale="Critical ICT provider",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )

        mcp = engine.attest_mcp(
            provider_id=provider.provider_id,
            contract_id="CONTRACT-GOOD",
            audit_rights=True,
            audit_ref="Section 12.3",
            security_req=True,
            security_ref="Section 8.1",
            incident_notif=True,
            incident_ref="Section 5.2",
            exit_plan=True,
            exit_ref="Section 15.1",
            subcontracting=True,
            subcontracting_ref="Section 3.7",
        )

        self.assertEqual(mcp.attestation_status, MCPCheckStatus.COMPLIANT)
        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = ThirdPartyRiskEngine(entity_id="entity-001", control_writer=None)

        provider = engine.register_provider(
            provider_name="BadCloud Inc",
            tier=TierClassification.TIER_1,
            rationale="Critical",
            evidence=["contract.pdf"],
            classified_by="Procurement Lead",
        )

        # Should not raise
        mcp = engine.attest_mcp(
            provider_id=provider.provider_id,
            contract_id="CONTRACT-BAD",
            audit_rights=False,
            audit_ref="N/A",
            security_req=False,
            security_ref="N/A",
            incident_notif=False,
            incident_ref="N/A",
            exit_plan=False,
            exit_ref="N/A",
            subcontracting=False,
            subcontracting_ref="N/A",
        )

        self.assertIsNotNone(mcp)
        self.assertEqual(mcp.attestation_status, MCPCheckStatus.NON_COMPLIANT)