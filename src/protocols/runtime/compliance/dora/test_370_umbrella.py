# WQ-UNI-370 — DORA Umbrella Tests

import sys
import unittest

sys.path.insert(0, ".")

from src.protocols.runtime.compliance.dora._370_umbrella import (
    DORAComplianceCoordinator,
    DORACoordinationState,
)


class TestDORACoordinationState(unittest.TestCase):
    def test_state_creation(self):
        from src.protocols.runtime.compliance.dora._371_ict_risk import ICTRiskEngine
        from src.protocols.runtime.compliance.dora._372_incident import DORAIncidentEngine
        from src.protocols.runtime.compliance.dora._373_resilience import ResilienceTestingEngine
        from src.protocols.runtime.compliance.dora._374_third_party import ThirdPartyRiskEngine

        state = DORACoordinationState(
            entity_id="entity-001",
            ict_risk_engine=ICTRiskEngine("entity-001"),
            incident_engine=DORAIncidentEngine("entity-001"),
            resilience_engine=ResilienceTestingEngine("entity-001"),
            third_party_engine=ThirdPartyRiskEngine("entity-001"),
            overall_risk_score=10,
            critical_findings_open=0,
            incidents_active=0,
            tlpt_cycle_days_remaining=1000,
        )
        self.assertEqual(state.entity_id, "entity-001")
        self.assertEqual(state.overall_risk_score, 10)


class TestDORAComplianceCoordinator(unittest.TestCase):
    def setUp(self):
        self.coord = DORAComplianceCoordinator(entity_id="entity-001")

    def test_initialization(self):
        self.assertIsNotNone(self.coord.ict_risk)
        self.assertIsNotNone(self.coord.incident)
        self.assertIsNotNone(self.coord.resilience)
        self.assertIsNotNone(self.coord.third_party)

    def test_get_coordination_state(self):
        state = self.coord.get_coordination_state()
        self.assertEqual(state.entity_id, "entity-001")
        self.assertEqual(state.overall_risk_score, 0)  # No risks registered yet

    def test_get_dora_attestation_summary(self):
        summary = self.coord.get_dora_attestation_summary()
        self.assertEqual(summary["entity_id"], "entity-001")
        self.assertEqual(summary["attestation_type"], "DORA_COMPLIANCE_COORDINATION")
        self.assertEqual(summary["overall_risk_score"], 0)
        self.assertEqual(summary["ict_risk_registered_count"], 0)
        self.assertEqual(summary["third_party_providers_registered"], 0)


if __name__ == "__main__":
    unittest.main()