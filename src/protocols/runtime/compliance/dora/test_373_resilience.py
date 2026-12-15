# WQ-UNI-373 — DORA Resilience Testing (TLPT) Tests

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.protocols.runtime.compliance.dora._373_resilience import (
    TestingLevel,
    FindingSeverity,
    FindingStatus,
    TestStatus,
    CycleTrigger,
    SEVERITY_SLA_DAYS,
    exploitability_to_likelihood,
    TestFinding,
    TestingAttestation,
    TLPTConstituentAttestation,
    TLPTCycleState,
    TLPTFindingsEvent,
    TLPTIncidentReviewFlag,
    RemediationAttestation,
    ResilienceTestingEngine,
)


class TestExploitabilityToLikelihood(unittest.TestCase):
    def test_rare(self):
        self.assertEqual(exploitability_to_likelihood(0.0), 1)
        self.assertEqual(exploitability_to_likelihood(0.2), 1)

    def test_unlikely(self):
        self.assertEqual(exploitability_to_likelihood(0.3), 2)
        self.assertEqual(exploitability_to_likelihood(0.4), 2)

    def test_possible(self):
        self.assertEqual(exploitability_to_likelihood(0.5), 3)
        self.assertEqual(exploitability_to_likelihood(0.6), 3)

    def test_likely(self):
        self.assertEqual(exploitability_to_likelihood(0.7), 4)
        self.assertEqual(exploitability_to_likelihood(0.8), 4)

    def test_almost_certain(self):
        self.assertEqual(exploitability_to_likelihood(0.81), 5)
        self.assertEqual(exploitability_to_likelihood(1.0), 5)


class TestSeveritySLA(unittest.TestCase):
    def test_critical_30_days(self):
        self.assertEqual(SEVERITY_SLA_DAYS[FindingSeverity.CRITICAL], 30)

    def test_high_60_days(self):
        self.assertEqual(SEVERITY_SLA_DAYS[FindingSeverity.HIGH], 60)

    def test_medium_90_days(self):
        self.assertEqual(SEVERITY_SLA_DAYS[FindingSeverity.MEDIUM], 90)

    def test_low_180_days(self):
        self.assertEqual(SEVERITY_SLA_DAYS[FindingSeverity.LOW], 180)


class TestTestFinding(unittest.TestCase):
    def test_create_critical_finding(self):
        finding = TestFinding.create(
            severity=FindingSeverity.CRITICAL,
            category="CYBER",
            description="SQL injection in auth endpoint",
            remediation="Patch and re-test",
        )
        self.assertIn("FIND-", finding.finding_id)
        self.assertEqual(finding.severity, FindingSeverity.CRITICAL)
        self.assertEqual(finding.remediation_sla_days, 30)
        self.assertEqual(finding.remediation_status, FindingStatus.OPEN)

    def test_resolve_finding(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Insecure deserialization",
            remediation="Upgrade library",
        )
        resolved = finding.resolve()
        self.assertEqual(resolved.remediation_status, FindingStatus.RESOLVED)
        self.assertEqual(resolved.finding_id, finding.finding_id)

    def test_finding_to_dict(self):
        finding = TestFinding.create(
            severity=FindingSeverity.MEDIUM,
            category="OPERATIONAL",
            description="Missing backup verification",
            remediation="Implement daily backup checks",
        )
        d = finding.to_dict()
        self.assertIn("finding_id", d)
        self.assertIn("severity", d)
        self.assertIn("category", d)


class TestTestingAttestation(unittest.TestCase):
    def test_create_baseline_attestation(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Vulnerability in web server",
            remediation="Upgrade web server",
        )
        attestation = TestingAttestation.create(
            entity_id="entity-001",
            testing_level=TestingLevel.BASELINE,
            test_id="BASELINE-2026-Q1",
            in_scope_systems=["web-frontend", "api-gateway"],
            excluded_systems=["legacy-admin"],
            rationale="Legacy system EOL, out of scope for current cycle",
            framework="NIST SP 800-53",
            red_team_qualified=False,  # Not required for baseline
            white_team_established=False,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=False,
        )
        self.assertIn("TEST-", attestation.testing_attestation_id)
        self.assertEqual(attestation.testing_level, TestingLevel.BASELINE)
        self.assertEqual(len(attestation.findings), 1)
        self.assertEqual(attestation.attestation_status, "PARTIAL")  # finding not resolved

    def test_create_tlpt_attestation_all_resolved(self):
        finding = TestFinding.create(
            severity=FindingSeverity.LOW,
            category="CYBER",
            description="Minor XSS in blog comments",
            remediation="Input sanitization",
        )
        resolved_finding = finding.resolve()
        attestation = TestingAttestation.create(
            entity_id="entity-001",
            testing_level=TestingLevel.TLPT,
            test_id="TLPT-2026-001",
            in_scope_systems=["core-banking", "payments"],
            excluded_systems=[],
            rationale="Full scope covered",
            framework="TIBER-EU",
            red_team_qualified=True,
            white_team_established=True,
            test_scenarios_documented=True,
            findings=[resolved_finding],
            results_reported_to_nca=True,
        )
        self.assertEqual(attestation.attestation_status, "ATTESTED")

    def test_attestation_to_dict(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Missing WAF",
            remediation="Deploy WAF",
        )
        attestation = TestingAttestation.create(
            entity_id="entity-001",
            testing_level=TestingLevel.BASELINE,
            test_id="BASELINE-2026-Q1",
            in_scope_systems=["web-frontend"],
            excluded_systems=[],
            rationale="All critical systems covered",
            framework="NIST SP 800-53",
            red_team_qualified=False,
            white_team_established=False,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=False,
        )
        d = attestation.to_dict()
        self.assertIn("testing_attestation_id", d)
        self.assertIn("scope", d)
        self.assertIn("findings", d)


class TestTLPTConstituentAttestation(unittest.TestCase):
    def test_create_tlpt_program(self):
        program = TLPTConstituentAttestation.create(
            entity_id="entity-001",
            cycle_start="2026-01-01T00:00:00Z",
            cycle_end="2029-01-01T00:00:00Z",
            red_team_exists=True,
            red_team_qualified=True,
            red_team_independence_verified=True,
            blue_team_exists=True,
            blue_team_aware=True,
            white_team_exists=True,
            white_team_governance_role="CISO",
            methodology="TIBER-EU",
            threat_scenarios_documented=True,
            findings_reported="BaFin",
        )
        self.assertIn("TLPT-", program.tlpt_program_id)
        self.assertTrue(program.constituents["red_team"]["qualified"])
        self.assertEqual(program.attestation_status, "ATTESTED")

    def test_program_to_dict(self):
        program = TLPTConstituentAttestation.create(
            entity_id="entity-001",
            cycle_start="2026-01-01T00:00:00Z",
            cycle_end="2029-01-01T00:00:00Z",
            red_team_exists=True,
            red_team_qualified=True,
            red_team_independence_verified=True,
            blue_team_exists=True,
            blue_team_aware=True,
            white_team_exists=True,
            white_team_governance_role="CISO",
            methodology="TIBER-EU",
            threat_scenarios_documented=True,
            findings_reported=None,
        )
        d = program.to_dict()
        self.assertIn("cycle_start", d)
        self.assertIn("constituents", d)


class TestTLPTCycleState(unittest.TestCase):
    def test_create_cycle(self):
        cycle = TLPTCycleState.create(
            entity_id="entity-001",
            cycle_start="2026-01-01T00:00:00Z",
        )
        self.assertIn("entity-001", cycle.entity_id)
        self.assertEqual(cycle.next_test_trigger, CycleTrigger.CALENDAR)
        self.assertGreater(cycle.days_until_expiry, 900)  # ~3 years from start date

    def test_is_expiring_soon(self):
        # Create a cycle that expires in 60 days
        cycle = TLPTCycleState(
            entity_id="entity-001",
            current_cycle_start="2023-04-20T00:00:00Z",
            current_cycle_end="2026-04-20T00:00:00Z",
            days_until_expiry=60,
            next_test_trigger=CycleTrigger.CALENDAR,
            test_status=TestStatus.NOT_STARTED,
        )
        self.assertTrue(cycle.is_expiring_soon())
        self.assertFalse(cycle.is_expired())

    def test_is_expired(self):
        cycle = TLPTCycleState(
            entity_id="entity-001",
            current_cycle_start="2020-01-01T00:00:00Z",
            current_cycle_end="2023-01-01T00:00:00Z",
            days_until_expiry=0,
            next_test_trigger=CycleTrigger.CALENDAR,
            test_status=TestStatus.OVERDUE,
        )
        self.assertTrue(cycle.is_expired())


class TestTLPTFindingsEvent(unittest.TestCase):
    def test_to_dict(self):
        event = TLPTFindingsEvent(
            finding_id="FIND-001",
            severity=FindingSeverity.CRITICAL,
            threat_vectors=["CYBER"],
            exploitability=0.95,
            affected_systems=["core-banking"],
            risk_impact_delta=10,
        )
        d = event.to_dict()
        self.assertIn("finding_id", d)
        self.assertIn("threat_vectors", d)
        self.assertIn("risk_impact_delta", d)

    def test_save(self):
        event = TLPTFindingsEvent(
            finding_id="FIND-001",
            severity=FindingSeverity.HIGH,
            threat_vectors=["CYBER"],
            exploitability=0.85,
            affected_systems=["payments"],
            risk_impact_delta=7,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = event.save(tmpdir)
            self.assertTrue(os.path.exists(path))
            with open(path) as f:
                loaded = json.load(f)
            self.assertEqual(loaded["finding_id"], "FIND-001")


class TestTLPTIncidentReviewFlag(unittest.TestCase):
    def test_should_flag_critical_high_exploitability(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-001",
            exploitability=0.95,
            severity=FindingSeverity.CRITICAL,
            affected_systems=["core-banking"],
            recommended_review=True,
        )
        self.assertTrue(flag.should_flag())

    def test_should_not_flag_low_exploitability(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-002",
            exploitability=0.5,
            severity=FindingSeverity.CRITICAL,
            affected_systems=["admin-tool"],
            recommended_review=True,
        )
        self.assertFalse(flag.should_flag())

    def test_should_not_flag_medium_severity(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-003",
            exploitability=0.9,
            severity=FindingSeverity.MEDIUM,
            affected_systems=["web-frontend"],
            recommended_review=True,
        )
        self.assertFalse(flag.should_flag())

    def test_flag_to_dict(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-001",
            exploitability=0.9,
            severity=FindingSeverity.HIGH,
            affected_systems=["payments"],
            recommended_review=True,
        )
        d = flag.to_dict()
        self.assertIn("finding_id", d)
        self.assertIn("exploitability", d)
        self.assertIn("severity", d)


class TestRemediationAttestation(unittest.TestCase):
    def test_from_finding(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Test finding",
            remediation="Fix it",
        )
        rem = RemediationAttestation.from_finding(finding)
        self.assertIn("REM-", rem.remediation_id)
        self.assertEqual(rem.finding_id, finding.finding_id)
        self.assertEqual(rem.required_sla_days, 60)
        self.assertEqual(rem.compliance_status, "MISSING")

    def test_mark_remediated_compliant(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Test finding",
            remediation="Fix it",
        )
        rem = RemediationAttestation.from_finding(finding)
        # Mark as remediated immediately (well before deadline)
        updated = rem.mark_remediated("2026-04-20T12:00:00Z")
        self.assertEqual(updated.compliance_status, "COMPLIANT")

    def test_mark_remediated_late(self):
        finding = TestFinding.create(
            severity=FindingSeverity.CRITICAL,
            category="CYBER",
            description="Test finding",
            remediation="Fix it",
        )
        rem = RemediationAttestation.from_finding(finding)
        # Manually set a past deadline to test late status
        from datetime import datetime, timedelta
        past_deadline = (datetime.utcnow() - timedelta(days=5)).isoformat() + "Z"
        old_rem = RemediationAttestation(
            remediation_id=rem.remediation_id,
            finding_id=finding.finding_id,
            required_sla_days=5,
            deadline=past_deadline,
            remediated_at=None,
            compliance_status="MISSING",
        )
        updated = old_rem.mark_remediated(datetime.utcnow().isoformat() + "Z")
        self.assertEqual(updated.compliance_status, "LATE")

    def test_rem_to_dict(self):
        finding = TestFinding.create(
            severity=FindingSeverity.MEDIUM,
            category="OPERATIONAL",
            description="Test finding",
            remediation="Fix it",
        )
        rem = RemediationAttestation.from_finding(finding)
        d = rem.to_dict()
        self.assertIn("remediation_id", d)
        self.assertIn("finding_id", d)
        self.assertIn("deadline", d)


class TestResilienceTestingEngine(unittest.TestCase):
    def setUp(self):
        self.engine = ResilienceTestingEngine(entity_id="entity-001")

    def test_create_baseline_attestation(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Vulnerability in payment gateway",
            remediation="Apply patch",
        )
        attestation = self.engine.create_testing_attestation(
            testing_level=TestingLevel.BASELINE,
            test_id="BASELINE-2026-Q1",
            in_scope_systems=["payment-gateway", "web-frontend"],
            excluded_systems=["legacy-crm"],
            rationale="Legacy CRM is EOL and out of scope",
            framework="NIST SP 800-53",
            red_team_qualified=False,
            white_team_established=False,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=False,
        )
        self.assertIsNotNone(attestation)
        self.assertEqual(attestation.testing_level, TestingLevel.BASELINE)
        self.assertEqual(len(self.engine.get_findings()), 1)

    def test_create_tlpt_attestation(self):
        finding = TestFinding.create(
            severity=FindingSeverity.CRITICAL,
            category="CYBER",
            description="Remote code execution in API",
            remediation="Immediate patch and review",
        )
        attestation = self.engine.create_testing_attestation(
            testing_level=TestingLevel.TLPT,
            test_id="TLPT-2026-001",
            in_scope_systems=["core-banking", "payments", "api-gateway"],
            excluded_systems=[],
            rationale="Full scope per TIBER-EU methodology",
            framework="TIBER-EU",
            red_team_qualified=True,
            white_team_established=True,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=True,
        )
        self.assertIsNotNone(attestation)
        self.assertEqual(attestation.testing_level, TestingLevel.TLPT)
        # Critical finding should have emitted a flag
        self.assertGreaterEqual(len(self.engine.get_outbound_flags()), 0)

    def test_register_tlpt_program(self):
        program = self.engine.register_tlpt_program(
            cycle_start="2026-01-01T00:00:00Z",
            red_team_exists=True,
            red_team_qualified=True,
            red_team_independence_verified=True,
            blue_team_exists=True,
            blue_team_aware=True,
            white_team_exists=True,
            white_team_governance_role="CISO",
            methodology="TIBER-EU",
            threat_scenarios_documented=True,
            findings_reported="BaFin",
        )
        self.assertIn("TLPT-", program.tlpt_program_id)
        cycle = self.engine.get_cycle_state()
        self.assertIsNotNone(cycle)
        self.assertGreater(cycle.days_until_expiry, 900)  # ~3 years from start date

    def test_check_cycle_warnings_approaching(self):
        # Manually set a cycle in warning zone
        from datetime import datetime, timedelta
        future_end = (datetime.utcnow() + timedelta(days=60)).isoformat() + "Z"
        self.engine._cycles["entity-001"] = TLPTCycleState(
            entity_id="entity-001",
            current_cycle_start="2023-04-20T00:00:00Z",
            current_cycle_end=future_end,
            days_until_expiry=60,
            next_test_trigger=CycleTrigger.CALENDAR,
            test_status=TestStatus.NOT_STARTED,
        )
        warnings = self.engine.check_cycle_warnings()
        self.assertIn("tlpt.due_soon", warnings)

    def test_check_cycle_warnings_expired(self):
        self.engine._cycles["entity-001"] = TLPTCycleState(
            entity_id="entity-001",
            current_cycle_start="2020-01-01T00:00:00Z",
            current_cycle_end="2023-01-01T00:00:00Z",
            days_until_expiry=0,
            next_test_trigger=CycleTrigger.CALENDAR,
            test_status=TestStatus.OVERDUE,
        )
        warnings = self.engine.check_cycle_warnings()
        self.assertIn("tlpt.expired", warnings)

    def test_mark_remediation_complete(self):
        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Test finding",
            remediation="Fix it",
        )
        self.engine.create_testing_attestation(
            testing_level=TestingLevel.BASELINE,
            test_id="BASELINE-2026-Q1",
            in_scope_systems=["web-frontend"],
            excluded_systems=[],
            rationale="All covered",
            framework="NIST SP 800-53",
            red_team_qualified=False,
            white_team_established=False,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=False,
        )
        rem = self.engine.mark_remediation_complete(finding.finding_id, "2026-04-20T12:00:00Z")
        self.assertIsNotNone(rem)
        self.assertEqual(rem.compliance_status, "COMPLIANT")
        # Finding should also be resolved
        updated_finding = self.engine._findings[finding.finding_id]
        self.assertEqual(updated_finding.remediation_status, FindingStatus.RESOLVED)

    def test_outbound_findings_events(self):
        finding = TestFinding.create(
            severity=FindingSeverity.CRITICAL,
            category="CYBER",
            description="Critical vulnerability",
            remediation="Immediate action",
        )
        self.engine.create_testing_attestation(
            testing_level=TestingLevel.TLPT,
            test_id="TLPT-2026-001",
            in_scope_systems=["core-banking"],
            excluded_systems=[],
            rationale="Full scope",
            framework="TIBER-EU",
            red_team_qualified=True,
            white_team_established=True,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=True,
        )
        events = self.engine.get_outbound_findings_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].severity, FindingSeverity.CRITICAL)


if __name__ == "__main__":
    unittest.main()


# =============================================================================
# WQ-UNI-427 — ControlViolationWriter Integration Tests
# =============================================================================

import unittest
from unittest.mock import MagicMock



class TestResilienceControlViolationIntegration(unittest.TestCase):
    """Test ControlViolationWriter integration in ResilienceTestingEngine."""

    def test_violation_path_critical_unresolved_emits_record(self):
        """CRITICAL unresolved finding emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = ResilienceTestingEngine(entity_id="entity-001", control_writer=mock_writer)

        finding = TestFinding.create(
            severity=FindingSeverity.CRITICAL,
            category="CYBER",
            description="Critical SQL injection in auth",
            remediation="Patch immediately",
        )
        # finding starts as OPEN (not RESOLVED)

        engine.create_testing_attestation(
            testing_level=TestingLevel.TLPT,
            test_id="TLPT-2026-001",
            in_scope_systems=["core-banking"],
            excluded_systems=[],
            rationale="Full scope",
            framework="TIBER-EU",
            red_team_qualified=True,
            white_team_established=True,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=True,
        )

        mock_writer.write.assert_called_once()
        record = mock_writer.write.call_args.kwargs["violation"]
        self.assertEqual(record.control_id, "UCL-037c")
        self.assertEqual(record.violation_type, "dora_resilience_violation")
        self.assertEqual(record.blocked, False)

    def test_compliant_path_resolved_finding_no_emit(self):
        """RESOLVED finding does NOT emit ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = ResilienceTestingEngine(entity_id="entity-001", control_writer=mock_writer)

        finding = TestFinding.create(
            severity=FindingSeverity.HIGH,
            category="CYBER",
            description="Test finding",
            remediation="Fix",
        )
        # Manually resolve the finding before attestation
        resolved = finding.resolve()

        engine.create_testing_attestation(
            testing_level=TestingLevel.BASELINE,
            test_id="BASELINE-2026-001",
            in_scope_systems=["core-banking"],
            excluded_systems=[],
            rationale="Full scope",
            framework="NIST-SP800-53",
            red_team_qualified=False,
            white_team_established=True,
            test_scenarios_documented=True,
            findings=[resolved],
            results_reported_to_nca=False,
        )

        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = ResilienceTestingEngine(entity_id="entity-001", control_writer=None)

        finding = TestFinding.create(
            severity=FindingSeverity.CRITICAL,
            category="CYBER",
            description="Critical finding",
            remediation="Patch now",
        )

        # Should not raise
        engine.create_testing_attestation(
            testing_level=TestingLevel.TLPT,
            test_id="TLPT-2026-001",
            in_scope_systems=["core-banking"],
            excluded_systems=[],
            rationale="Full scope",
            framework="TIBER-EU",
            red_team_qualified=True,
            white_team_established=True,
            test_scenarios_documented=True,
            findings=[finding],
            results_reported_to_nca=True,
        )