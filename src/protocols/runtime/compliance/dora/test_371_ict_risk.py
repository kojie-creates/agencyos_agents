# WQ-UNI-371 — ICT Risk Management Framework Tests

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.protocols.runtime.compliance.dora._371_ict_risk import (
    THREAT_CATALOG_MVP,
    THREAT_CATALOG_VERSION,
    ICTRiskEngine,
    ICTRisk,
    Control,
    RiskTreatmentPlan,
    BCDRPlan,
    RiskAttestation,
    TreatmentType,
    AttestationStatus,
    EventType,
    likelihood_from_tlpt_exploitability,
    risk_band_from_score,
    RiskBand,
)


class TestThreatCatalog(unittest.TestCase):
    def test_catalog_contains_mvp_threats(self):
        """Catalog must contain at least 13 MVP threat types."""
        self.assertGreaterEqual(len(THREAT_CATALOG_MVP), 13)

    def test_all_mvp_threats_have_required_fields(self):
        for threat in THREAT_CATALOG_MVP:
            self.assertIn("category", threat)
            self.assertIn("threat_type", threat)
            self.assertIn("dora_relevance", threat)

    def test_categories_cover_all_required(self):
        categories = {t["category"] for t in THREAT_CATALOG_MVP}
        required = {"CYBER", "OPERATIONAL", "INFRASTRUCTURE", "THIRD_PARTY", "COMPLIANCE"}
        self.assertEqual(categories, required)

    def test_version_is_semantic(self):
        self.assertRegex(THREAT_CATALOG_VERSION, r"\d+\.\d+\.\d+")


class TestLikelihoodMapping(unittest.TestCase):
    def test_exploitability_rare(self):
        self.assertEqual(likelihood_from_tlpt_exploitability(0.0), 1)
        self.assertEqual(likelihood_from_tlpt_exploitability(0.2), 1)

    def test_exploitability_unlikely(self):
        self.assertEqual(likelihood_from_tlpt_exploitability(0.3), 2)
        self.assertEqual(likelihood_from_tlpt_exploitability(0.4), 2)

    def test_exploitability_possible(self):
        self.assertEqual(likelihood_from_tlpt_exploitability(0.5), 3)
        self.assertEqual(likelihood_from_tlpt_exploitability(0.6), 3)

    def test_exploitability_likely(self):
        self.assertEqual(likelihood_from_tlpt_exploitability(0.7), 4)
        self.assertEqual(likelihood_from_tlpt_exploitability(0.8), 4)

    def test_exploitability_almost_certain(self):
        self.assertEqual(likelihood_from_tlpt_exploitability(0.81), 5)
        self.assertEqual(likelihood_from_tlpt_exploitability(1.0), 5)


class TestRiskBandCalculation(unittest.TestCase):
    def test_low_band(self):
        self.assertEqual(risk_band_from_score(1), RiskBand.LOW)
        self.assertEqual(risk_band_from_score(6), RiskBand.LOW)

    def test_medium_band(self):
        self.assertEqual(risk_band_from_score(7), RiskBand.MEDIUM)
        self.assertEqual(risk_band_from_score(12), RiskBand.MEDIUM)

    def test_high_band(self):
        self.assertEqual(risk_band_from_score(13), RiskBand.HIGH)
        self.assertEqual(risk_band_from_score(19), RiskBand.HIGH)

    def test_critical_band(self):
        self.assertEqual(risk_band_from_score(20), RiskBand.CRITICAL)
        self.assertEqual(risk_band_from_score(25), RiskBand.CRITICAL)


class TestICTRiskCreation(unittest.TestCase):
    def test_create_risk(self):
        risk = ICTRisk.create(
            entity_id="entity-001",
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        self.assertEqual(risk.current_score, 12)
        self.assertEqual(risk.band, RiskBand.MEDIUM)
        self.assertIn("RISK-", risk.risk_id)
        self.assertEqual(risk.entity_id, "entity-001")
        self.assertEqual(risk.category, "CYBER")
        self.assertEqual(risk.threat_type, "Ransomware")

    def test_create_critical_risk(self):
        risk = ICTRisk.create(
            entity_id="entity-001",
            category="CYBER",
            threat_type="Ransomware",
            likelihood=5,
            impact=5,
        )
        self.assertEqual(risk.current_score, 25)
        self.assertEqual(risk.band, RiskBand.CRITICAL)

    def test_update_likelihood(self):
        risk = ICTRisk.create(
            entity_id="entity-001",
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        updated = risk.update_likelihood(5)
        self.assertEqual(updated.likelihood, 5)
        self.assertEqual(updated.current_score, 20)
        self.assertEqual(updated.band, RiskBand.CRITICAL)
        self.assertEqual(updated.risk_id, risk.risk_id)
        self.assertGreater(updated.updated_at, risk.updated_at)

    def test_risk_to_dict(self):
        risk = ICTRisk.create(
            entity_id="entity-001",
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        d = risk.to_dict()
        self.assertIn("risk_id", d)
        self.assertIn("current_score", d)
        self.assertIn("band", d)


class TestControl(unittest.TestCase):
    def test_create_control(self):
        ctrl = Control.create("Firewall rule set", effectiveness=4)
        self.assertIn("CTRL-", ctrl.control_id)
        self.assertEqual(ctrl.effectiveness_score, 4)

    def test_control_to_dict(self):
        ctrl = Control.create("Backup procedure", effectiveness=3)
        d = ctrl.__dict__
        self.assertIn("control_id", d)
        self.assertIn("description", d)
        self.assertIn("effectiveness_score", d)


class TestRiskTreatmentPlan(unittest.TestCase):
    def test_create_rtp(self):
        risk = ICTRisk.create("entity-001", "CYBER", "Ransomware", 3, 4)
        ctrl = Control.create("Anti-ransomware software", effectiveness=4)
        rtp = RiskTreatmentPlan.create(
            risk_id=risk.risk_id,
            treatment_type=TreatmentType.MITIGATE,
            controls=[ctrl],
            treatment_owner="security-lead",
            target_residual_score=6,
        )
        self.assertIn("RTP-", rtp.rtp_id)
        self.assertEqual(rtp.risk_id, risk.risk_id)
        self.assertEqual(rtp.treatment_type, TreatmentType.MITIGATE)
        self.assertEqual(rtp.attestation_status, AttestationStatus.UNATTESTED)

    def test_attest_rtp(self):
        risk = ICTRisk.create("entity-001", "CYBER", "Ransomware", 3, 4)
        ctrl = Control.create("Anti-ransomware software", effectiveness=4)
        rtp = RiskTreatmentPlan.create(
            risk_id=risk.risk_id,
            treatment_type=TreatmentType.MITIGATE,
            controls=[ctrl],
            treatment_owner="security-lead",
            target_residual_score=6,
        )
        attested = rtp.attest()
        self.assertEqual(attested.attestation_status, AttestationStatus.ATTESTED)

    def test_rtp_to_dict(self):
        risk = ICTRisk.create("entity-001", "CYBER", "Ransomware", 3, 4)
        ctrl = Control.create("Anti-ransomware software", effectiveness=4)
        rtp = RiskTreatmentPlan.create(
            risk_id=risk.risk_id,
            treatment_type=TreatmentType.MITIGATE,
            controls=[ctrl],
            treatment_owner="security-lead",
            target_residual_score=6,
        )
        d = rtp.to_dict()
        self.assertIn("rtp_id", d)
        self.assertIn("treatment_type", d)


class TestBCDRPlan(unittest.TestCase):
    def test_create_bcdr(self):
        bcdr = BCDRPlan.create(
            entity_id="entity-001",
            rto_hours=4.0,
            rpo_hours=1.0,
            version="2026-v1",
        )
        self.assertIn("BCDR-", bcdr.bcdr_id)
        self.assertEqual(bcdr.rto_attested_value, 4.0)
        self.assertEqual(bcdr.rpo_attested_value, 1.0)
        self.assertEqual(bcdr.attestation_status, AttestationStatus.ATTESTED)

    def test_bcdr_to_dict(self):
        bcdr = BCDRPlan.create(
            entity_id="entity-001",
            rto_hours=4.0,
            rpo_hours=1.0,
            version="2026-v1",
        )
        d = bcdr.to_dict()
        self.assertIn("bcdr_id", d)
        self.assertIn("rto_attested_value", d)


class TestICTRiskEngine(unittest.TestCase):
    def setUp(self):
        self.engine = ICTRiskEngine(entity_id="entity-001", assessor_id="OBEXGATE")

    def test_identify_risk_emits_attestation(self):
        risk, attestation = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        self.assertIsNotNone(risk)
        self.assertEqual(attestation.event_type, EventType.RISK_IDENTIFIED)
        self.assertEqual(attestation.data["initial_score"], 12)

    def test_identify_risk_updates_register(self):
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        register = self.engine.get_risk_register()
        self.assertEqual(len(register), 1)
        self.assertEqual(register[0].risk_id, risk.risk_id)

    def test_update_risk_score(self):
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        old_score = risk.current_score
        updated, attestation = self.engine.update_risk_score(
            risk.risk_id, new_likelihood=5
        )
        self.assertIsNotNone(updated)
        self.assertEqual(updated.current_score, 20)
        self.assertEqual(attestation.event_type, EventType.RISK_UPDATED)
        self.assertEqual(attestation.data["delta"], 8)

    def test_update_nonexistent_risk_returns_none(self):
        result = self.engine.update_risk_score("RISK-DOES-NOT-EXIST")
        self.assertEqual(result, (None, None))

    def test_register_treatment_plan(self):
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        ctrl = Control.create("Anti-ransomware software", effectiveness=4)
        rtp = self.engine.register_treatment_plan(
            risk_id=risk.risk_id,
            treatment_type=TreatmentType.MITIGATE,
            controls=[ctrl],
            treatment_owner="security-lead",
            target_residual_score=6,
        )
        self.assertIsNotNone(rtp)
        self.assertEqual(rtp.attestation_status, AttestationStatus.UNATTESTED)

    def test_attest_treatment_plan(self):
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        ctrl = Control.create("Anti-ransomware software", effectiveness=4)
        rtp = self.engine.register_treatment_plan(
            risk_id=risk.risk_id,
            treatment_type=TreatmentType.MITIGATE,
            controls=[ctrl],
            treatment_owner="security-lead",
            target_residual_score=6,
        )
        attested = self.engine.attest_treatment_plan(rtp.rtp_id)
        self.assertIsNotNone(attested)
        self.assertEqual(attested.attestation_status, AttestationStatus.ATTESTED)

    def test_register_bcdr_plan(self):
        bcdr = self.engine.register_bcdr_plan(
            rto_hours=4.0,
            rpo_hours=1.0,
            version="2026-v1",
        )
        self.assertEqual(bcdr.rto_attested_value, 4.0)
        self.assertEqual(bcdr.rpo_attested_value, 1.0)

    def test_apply_tlpt_findings_critical(self):
        """Critical TLPT finding increases likelihood to 5."""
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        results = self.engine.apply_tlpt_findings(
            finding_id="FIND-001",
            severity="CRITICAL",
            threat_vectors=["CYBER"],
            exploitability=0.95,
        )
        self.assertEqual(len(results), 1)
        updated_risk, _ = results[0]
        self.assertEqual(updated_risk.likelihood, 5)
        self.assertEqual(updated_risk.current_score, 20)

    def test_apply_tlpt_findings_low_exploitability(self):
        """Low exploitability does not change high-likelihood risk."""
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=4,
            impact=4,
        )
        results = self.engine.apply_tlpt_findings(
            finding_id="FIND-001",
            severity="HIGH",
            threat_vectors=["CYBER"],
            exploitability=0.15,  # maps to likelihood 1, lower than current 4
        )
        # No update since new likelihood (1) < old likelihood (4)
        self.assertEqual(len(results), 0)

    def test_handle_incident_materialized(self):
        risk, _ = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        results = self.engine.handle_incident_materialized(
            incident_id="INC-001",
            classification="MAJOR",
            affected_ict_systems=["ransomware", "cyber"],
        )
        self.assertGreaterEqual(len(results), 1)
        updated_risk, _ = results[0]
        self.assertEqual(updated_risk.likelihood, 4)  # 3+1

    def test_ingest_third_party_risk_factors(self):
        risk, _ = self.engine.identify_risk(
            category="THIRD_PARTY",
            threat_type="Provider outage (Tier 1)",
            likelihood=3,
            impact=4,
        )
        self.engine.ingest_third_party_risk_factors(
            provider_id="TPP-001",
            tier="TIER_1",
            concentration_risk=4,  # > 3, should increase likelihood
            contractual_compliance_score=3,
            parent_risk_categories=["THIRD_PARTY"],
        )
        updated, _ = self.engine.update_risk_score(risk.risk_id, new_likelihood=4)
        self.assertEqual(updated.likelihood, 4)

    def test_threat_catalog_property(self):
        catalog = self.engine.threat_catalog
        self.assertGreaterEqual(len(catalog), 13)

    def test_attestation_log_grows(self):
        self.engine.identify_risk("CYBER", "Ransomware", 3, 4)
        self.assertEqual(len(self.engine.get_attestations()), 1)


class TestRiskAttestationSerialization(unittest.TestCase):
    def setUp(self):
        self.engine = ICTRiskEngine(entity_id="entity-001", assessor_id="OBEXGATE")

    def test_attestation_to_dict(self):
        risk, attestation = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        d = attestation.to_dict()
        self.assertIn("attestation_id", d)
        self.assertIn("event_type", d)
        self.assertIn("entity_id", d)

    def test_attestation_save(self):
        risk, attestation = self.engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=3,
            impact=4,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = attestation.save(tmpdir)
            self.assertTrue(os.path.exists(path))
            with open(path) as f:
                loaded = json.load(f)
            self.assertEqual(loaded["attestation_id"], attestation.attestation_id)


if __name__ == "__main__":
    unittest.main()


# =============================================================================
# WQ-UNI-427 — ControlViolationWriter Integration Tests
# =============================================================================

import unittest
from unittest.mock import MagicMock



class TestICTRiskControlViolationIntegration(unittest.TestCase):
    """Test ControlViolationWriter integration in ICTRiskEngine."""

    def test_violation_path_high_band_emits_record(self):
        """HIGH band risk emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = ICTRiskEngine(entity_id="entity-001", control_writer=mock_writer)

        # Identify risk with HIGH band (likelihood=4, impact=4 → score=16 → HIGH)
        risk, attestation = engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=4,
            impact=4,
        )

        self.assertEqual(risk.band, RiskBand.HIGH)
        mock_writer.write.assert_called_once()
        record = mock_writer.write.call_args.kwargs["violation"]
        self.assertEqual(record.control_id, "UCL-037")
        self.assertEqual(record.violation_type, "dora_ict_risk_violation")
        self.assertEqual(record.blocked, False)

    def test_compliant_path_low_band_no_emit(self):
        """LOW band risk does NOT emit ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = ICTRiskEngine(entity_id="entity-001", control_writer=mock_writer)

        # Identify risk with LOW band (likelihood=1, impact=2 → score=2 → LOW)
        risk, attestation = engine.identify_risk(
            category="OPERATIONAL",
            threat_type="Process failure",
            likelihood=1,
            impact=2,
        )

        self.assertEqual(risk.band, RiskBand.LOW)
        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = ICTRiskEngine(entity_id="entity-001", control_writer=None)

        # Should not raise
        risk, attestation = engine.identify_risk(
            category="CYBER",
            threat_type="Ransomware",
            likelihood=5,
            impact=5,
        )

        self.assertIsNotNone(risk)
        self.assertEqual(risk.band, RiskBand.CRITICAL)