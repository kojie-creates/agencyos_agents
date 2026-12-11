# WQ-UNI-372 — DORA Incident Classification & Reporting Tests

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.protocols.runtime.compliance.dora._372_incident import (
    classify_incident,
    requires_dpia,
    IncidentClassification,
    DPIAResult,
    NotificationStage,
    NotificationComplianceStatus,
    NotificationDeadline,
    RCARecord,
    IncidentRecord,
    TLPTIncidentReviewFlag,
    IncidentOccurrenceAttestation,
    DPIAInvocation,
    DPIAResponse,
    DPIAEngineStub,
    DORAIncidentEngine,
    MAJOR_THRESHOLDS,
)


class TestClassificationThresholds(unittest.TestCase):
    def test_major_threshold_clients(self):
        result = classify_incident(1, 0, 0, [])
        self.assertEqual(result, IncidentClassification.MAJOR)

    def test_major_threshold_downtime(self):
        result = classify_incident(0, 4.0, 0, [])
        self.assertEqual(result, IncidentClassification.MAJOR)

    def test_major_threshold_financial(self):
        result = classify_incident(0, 0, 500_000, [])
        self.assertEqual(result, IncidentClassification.MAJOR)

    def test_major_threshold_cross_border(self):
        result = classify_incident(0, 0, 0, ["DE", "FR", "IT"])
        self.assertEqual(result, IncidentClassification.MAJOR)

    def test_significant_below_major(self):
        result = classify_incident(0, 1.0, 1000, [])
        self.assertEqual(result, IncidentClassification.SIGNIFICANT)

    def test_other_below_threshold(self):
        result = classify_incident(0, 0, 0, [])
        self.assertEqual(result, IncidentClassification.OTHER)

    def test_just_below_major_downtime(self):
        result = classify_incident(0, 3.99, 0, [])
        self.assertEqual(result, IncidentClassification.SIGNIFICANT)


class TestRequiresDPIA(unittest.TestCase):
    def test_major_requires_dpia(self):
        self.assertTrue(requires_dpia(IncidentClassification.MAJOR))

    def test_significant_no_dpia(self):
        self.assertFalse(requires_dpia(IncidentClassification.SIGNIFICANT))

    def test_other_no_dpia(self):
        self.assertFalse(requires_dpia(IncidentClassification.OTHER))


class TestNotificationDeadline(unittest.TestCase):
    def test_initial_deadline_4h(self):
        now = "2026-04-20T10:00:00Z"
        deadline = NotificationDeadline.create_initial(now)
        self.assertEqual(deadline.stage, NotificationStage.INITIAL)
        self.assertTrue(deadline.required)

    def test_intermediate_deadline_72h(self):
        now = "2026-04-20T10:00:00Z"
        deadline = NotificationDeadline.create_intermediate(now)
        self.assertEqual(deadline.stage, NotificationStage.INTERMEDIATE)

    def test_final_deadline_30d(self):
        now = "2026-04-20T10:00:00Z"
        deadline = NotificationDeadline.create_final(now)
        self.assertEqual(deadline.stage, NotificationStage.FINAL)

    def test_mark_sent_compliant(self):
        deadline = NotificationDeadline.create_initial("2026-04-20T10:00:00Z")
        # Sent 2 hours before deadline = compliant
        sent = deadline.mark_sent("2026-04-20T12:00:00Z")
        self.assertEqual(sent.compliance_status, NotificationComplianceStatus.COMPLIANT)
        self.assertIsNone(sent.late_by_minutes)

    def test_mark_sent_late(self):
        deadline = NotificationDeadline.create_initial("2026-04-20T10:00:00Z")
        # Sent 1 hour after deadline = late
        sent = deadline.mark_sent("2026-04-20T15:00:00Z")
        self.assertEqual(sent.compliance_status, NotificationComplianceStatus.LATE)
        self.assertIsNotNone(sent.late_by_minutes)
        self.assertGreater(sent.late_by_minutes, 0)

    def test_deadline_to_dict(self):
        deadline = NotificationDeadline.create_initial("2026-04-20T10:00:00Z")
        d = deadline.to_dict()
        self.assertIn("stage", d)
        self.assertIn("deadline", d)
        self.assertIn("compliance_status", d)


class TestRCARecord(unittest.TestCase):
    def test_rca_created_for_major(self):
        rca = RCARecord.create("INC-001", IncidentClassification.MAJOR)
        self.assertTrue(rca.required)
        self.assertEqual(rca.attestation_status, "MISSING")

    def test_rca_not_required_for_other(self):
        rca = RCARecord.create("INC-002", IncidentClassification.OTHER)
        self.assertFalse(rca.required)
        self.assertEqual(rca.attestation_status, "N/A")

    def test_rca_to_dict(self):
        rca = RCARecord.create("INC-001", IncidentClassification.MAJOR)
        d = rca.to_dict()
        self.assertIn("rca_id", d)
        self.assertIn("incident_id", d)


class TestIncidentRecord(unittest.TestCase):
    def test_create_major_incident(self):
        incident = IncidentRecord.create(
            entity_id="entity-001",
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=["DE", "FR"],
            affected_ict_systems=["core-banking", "payments"],
        )
        self.assertEqual(incident.initial_classification, IncidentClassification.MAJOR)
        self.assertTrue(incident.dpia_required)
        self.assertEqual(len(incident.notification_state), 3)
        self.assertEqual(len(incident.classification_history), 1)

    def test_create_other_incident(self):
        incident = IncidentRecord.create(
            entity_id="entity-001",
            clients_affected=0,
            downtime_hours=0,
            financial_loss_eur=0,
            cross_border_indicators=[],
            affected_ict_systems=["admin-tool"],
        )
        self.assertEqual(incident.initial_classification, IncidentClassification.OTHER)
        self.assertFalse(incident.dpia_required)

    def test_mark_notification_sent(self):
        incident = IncidentRecord.create(
            entity_id="entity-001",
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=["DE", "FR"],
            affected_ict_systems=["core-banking"],
        )
        updated = incident.mark_notification_sent(NotificationStage.INITIAL, "2026-04-20T14:00:00Z")
        self.assertEqual(len(updated.notification_state), 3)
        initial_ns = next(ns for ns in updated.notification_state if ns.stage == NotificationStage.INITIAL)
        self.assertIsNotNone(initial_ns.sent_at)

    def test_mark_dpia_result(self):
        incident = IncidentRecord.create(
            entity_id="entity-001",
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=[],
            affected_ict_systems=["core-banking"],
        )
        updated = incident.mark_dpia_result(DPIAResult.REQUIRED)
        self.assertEqual(updated.dpia_result, DPIAResult.REQUIRED)

    def test_incident_to_dict(self):
        incident = IncidentRecord.create(
            entity_id="entity-001",
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=[],
            affected_ict_systems=["core-banking"],
        )
        d = incident.to_dict()
        self.assertIn("incident_id", d)
        self.assertIn("initial_classification", d)
        self.assertIn("notification_state", d)
        self.assertIn("rca", d)


class TestTLPTIncidentReviewFlag(unittest.TestCase):
    def test_flag_triggers_review(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-001",
            exploitability=0.95,
            severity="CRITICAL",
            affected_systems=["core-banking"],
            recommended_review=True,
        )
        self.assertTrue(flag.should_trigger_incident_review())

    def test_low_exploitability_no_trigger(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-002",
            exploitability=0.5,
            severity="CRITICAL",
            affected_systems=["core-banking"],
            recommended_review=True,
        )
        self.assertFalse(flag.should_trigger_incident_review())

    def test_medium_severity_no_trigger(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-003",
            exploitability=0.9,
            severity="MEDIUM",
            affected_systems=["core-banking"],
            recommended_review=True,
        )
        self.assertFalse(flag.should_trigger_incident_review())


class TestDPIAInvocation(unittest.TestCase):
    def test_create_dpia_invocation(self):
        invocation = DPIAInvocation.create(
            incident_id="INC-001",
            incident_classification=IncidentClassification.MAJOR,
            affected_systems=["core-banking"],
            client_impact_scope=10,
            downtime_duration_hours=6.0,
            estimated_financial_impact_eur=750_000,
            cross_border_indicators=["DE", "FR"],
        )
        self.assertIn("DPIA-INV-", invocation.invocation_id)
        self.assertEqual(invocation.trigger, "DORA_ARTICLE9_MAJOR_INCIDENT")
        self.assertEqual(invocation.input_data["incident_classification"], "major")

    def test_invocation_to_dict(self):
        invocation = DPIAInvocation.create(
            incident_id="INC-001",
            incident_classification=IncidentClassification.MAJOR,
            affected_systems=["core-banking"],
            client_impact_scope=10,
            downtime_duration_hours=6.0,
            estimated_financial_impact_eur=750_000,
            cross_border_indicators=[],
        )
        d = invocation.to_dict()
        self.assertIn("invocation_id", d)
        self.assertIn("trigger", d)


class TestDPIAResponse(unittest.TestCase):
    def test_create_not_required(self):
        response = DPIAResponse.create_not_required("DPIA-INV-001", "No systemic impact.")
        self.assertEqual(response.dpia_result, DPIAResult.NOT_REQUIRED)

    def test_create_required(self):
        response = DPIAResponse.create_required(
            "DPIA-INV-001",
            "Systemic impact confirmed.",
            "Conduct full DPIA assessment.",
        )
        self.assertEqual(response.dpia_result, DPIAResult.REQUIRED)


class TestDPIAEngineStub(unittest.TestCase):
    def setUp(self):
        self.engine = DPIAEngineStub()

    def test_invoke_systemic_incident(self):
        invocation = DPIAInvocation.create(
            incident_id="INC-001",
            incident_classification=IncidentClassification.MAJOR,
            affected_systems=["core-banking", "payments", "atm", "mobile", "web", "api"],
            client_impact_scope=50,
            downtime_duration_hours=6.0,
            estimated_financial_impact_eur=750_000,
            cross_border_indicators=["DE", "FR", "IT"],
        )
        response = self.engine.invoke(invocation)
        self.assertEqual(response.dpia_result, DPIAResult.REQUIRED)

    def test_invoke_non_systemic_incident(self):
        invocation = DPIAInvocation.create(
            incident_id="INC-002",
            incident_classification=IncidentClassification.MAJOR,
            affected_systems=["admin-tool"],
            client_impact_scope=1,
            downtime_duration_hours=5.0,
            estimated_financial_impact_eur=10_000,
            cross_border_indicators=[],
        )
        response = self.engine.invoke(invocation)
        self.assertEqual(response.dpia_result, DPIAResult.NOT_REQUIRED)


class TestDORAIncidentEngine(unittest.TestCase):
    def setUp(self):
        self.engine = DORAIncidentEngine(entity_id="entity-001", authority="BAFИН")

    def test_create_major_incident(self):
        incident, dpia_inv, occ_att = self.engine.create_incident(
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=["DE"],
            affected_ict_systems=["core-banking"],
        )
        self.assertEqual(incident.initial_classification, IncidentClassification.MAJOR)
        self.assertIsNotNone(dpia_inv)
        self.assertIsNotNone(occ_att)
        self.assertIsNotNone(incident.dpia_result)

    def test_create_other_incident_no_dpia(self):
        incident, dpia_inv, occ_att = self.engine.create_incident(
            clients_affected=0,
            downtime_hours=0,
            financial_loss_eur=0,
            cross_border_indicators=[],
            affected_ict_systems=["admin-tool"],
        )
        self.assertEqual(incident.initial_classification, IncidentClassification.OTHER)
        self.assertIsNone(dpia_inv)
        self.assertIsNone(occ_att)

    def test_mark_notification_sent(self):
        incident, _, _ = self.engine.create_incident(
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=[],
            affected_ict_systems=["core-banking"],
        )
        updated = self.engine.mark_notification_sent(
            incident.incident_id,
            NotificationStage.INITIAL,
            "2026-04-20T14:00:00Z",
        )
        self.assertIsNotNone(updated)
        initial_ns = next(ns for ns in updated.notification_state if ns.stage == NotificationStage.INITIAL)
        self.assertIsNotNone(initial_ns.sent_at)

    def test_evaluate_tlpt_flag_creates_incident(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-001",
            exploitability=0.95,
            severity="CRITICAL",
            affected_systems=["core-banking"],
            recommended_review=True,
        )
        creates_incident, incident = self.engine.evaluate_tlpt_flag(flag)
        self.assertTrue(creates_incident)
        self.assertIsNotNone(incident)
        self.assertEqual(incident.initial_classification, IncidentClassification.MAJOR)

    def test_evaluate_tlpt_flag_no_trigger(self):
        flag = TLPTIncidentReviewFlag(
            finding_id="FIND-002",
            exploitability=0.5,
            severity="LOW",
            affected_systems=["admin-tool"],
            recommended_review=True,
        )
        creates_incident, incident = self.engine.evaluate_tlpt_flag(flag)
        self.assertFalse(creates_incident)
        self.assertIsNone(incident)

    def test_get_incident(self):
        incident, _, _ = self.engine.create_incident(
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=[],
            affected_ict_systems=["core-banking"],
        )
        retrieved = self.engine.get_incident(incident.incident_id)
        self.assertEqual(retrieved.incident_id, incident.incident_id)

    def test_outbound_attestations(self):
        self.engine.create_incident(
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=[],
            affected_ict_systems=["core-banking"],
        )
        attestations = self.engine.get_outbound_attestations()
        self.assertEqual(len(attestations), 1)
        self.assertEqual(attestations[0].classification, IncidentClassification.MAJOR)

    def test_classify_incident_method(self):
        result = self.engine.classify_incident(
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=750_000,
            cross_border_indicators=[],
        )
        self.assertEqual(result, IncidentClassification.MAJOR)


class TestIncidentOccurrenceAttestation(unittest.TestCase):
    def test_attestation_to_dict(self):
        att = IncidentOccurrenceAttestation(
            incident_id="INC-001",
            classification=IncidentClassification.MAJOR,
            affected_ict_systems=["core-banking"],
            materialization_timestamp="2026-04-20T10:00:00Z",
            initial_risk_delta=10,
        )
        d = att.to_dict()
        self.assertIn("incident_id", d)
        self.assertIn("classification", d)

    def test_attestation_save(self):
        att = IncidentOccurrenceAttestation(
            incident_id="INC-001",
            classification=IncidentClassification.MAJOR,
            affected_ict_systems=["core-banking"],
            materialization_timestamp="2026-04-20T10:00:00Z",
            initial_risk_delta=10,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = att.save(tmpdir)
            self.assertTrue(os.path.exists(path))
            with open(path) as f:
                loaded = json.load(f)
            self.assertEqual(loaded["incident_id"], "INC-001")


if __name__ == "__main__":
    unittest.main()


# =============================================================================
# WQ-UNI-427 — ControlViolationWriter Integration Tests
# =============================================================================

import unittest
from unittest.mock import MagicMock



class TestDORAIncidentControlViolationIntegration(unittest.TestCase):
    """Test ControlViolationWriter integration in DORAIncidentEngine."""

    def test_violation_path_major_incident_emits_record(self):
        """MAJOR incident emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = DORAIncidentEngine(entity_id="entity-001", control_writer=mock_writer)

        incident, dpia_inv, occ_att = engine.create_incident(
            clients_affected=5,
            downtime_hours=6.0,
            financial_loss_eur=600_000,
            cross_border_indicators=["DE", "FR"],
            affected_ict_systems=["core-banking"],
        )

        self.assertEqual(incident.initial_classification.value, "major")
        mock_writer.write.assert_called_once()
        record = mock_writer.write.call_args.kwargs["violation"]
        self.assertEqual(record.control_id, "UCL-037b")
        self.assertEqual(record.violation_type, "dora_incident_violation")
        self.assertEqual(record.blocked, False)

    def test_compliant_path_other_incident_no_emit(self):
        """OTHER incident does NOT emit ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = DORAIncidentEngine(entity_id="entity-001", control_writer=mock_writer)

        incident, dpia_inv, occ_att = engine.create_incident(
            clients_affected=0,
            downtime_hours=0,
            financial_loss_eur=0,
            cross_border_indicators=[],
            affected_ict_systems=["internal-tool"],
        )

        self.assertEqual(incident.initial_classification.value, "other")
        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = DORAIncidentEngine(entity_id="entity-001", control_writer=None)

        # Should not raise
        incident, dpia_inv, occ_att = engine.create_incident(
            clients_affected=10,
            downtime_hours=8.0,
            financial_loss_eur=1_000_000,
            cross_border_indicators=["DE", "FR", "IT"],
            affected_ict_systems=["payment-gateway"],
        )

        self.assertIsNotNone(incident)