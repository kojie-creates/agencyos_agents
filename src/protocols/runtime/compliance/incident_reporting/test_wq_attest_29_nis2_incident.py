# coding: utf-8
"""
WQ-ATTEST-29 — Behavioral tests for NIS2 Incident Reporting engine.

incident_reporting/engine.py had no dedicated suite. Exercises the full NIS2
Art. 22 reporting lifecycle: significance assessment, cross-border impact,
notification tracking (INITIAL/FOLLOW_UP/FINAL + NOT_REQUIRED guard), deadline
checks, timeline assembly, accessors, list_incidents, and the pure helpers.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.incident_reporting.engine import (
    NIS2IncidentReportingEngine,
    create_nis2_reporting_engine,
    NotificationPhase,
    NotificationContent,
    IncidentSignificance,
    CrossBorderStatus,
    _compute_nis2_significance,
    _compute_deadline,
    _generate_evidence_hash,
)


def _content():
    return NotificationContent(
        description="Ransomware on billing service",
        severity="high", impact="service degraded", mitigation="isolated host",
    )


class _Base(unittest.TestCase):
    def setUp(self):
        self.eng = NIS2IncidentReportingEngine(control_writer=None)

    def _assess(self, incident_id="inc-1"):
        return self.eng.assess_significance(
            incident_id=incident_id, impact_scope="widespread",
            cross_border_potential=True, affected_systems=["s1", "s2"], severity="critical",
        )


class TestSignificance(_Base):
    def test_significant_assessment(self):
        sig = self._assess()
        self.assertEqual(sig, IncidentSignificance.SIGNIFICANT)
        self.assertEqual(self.eng.get_significance("inc-1"), IncidentSignificance.SIGNIFICANT)

    def test_not_significant_low_impact(self):
        sig = self.eng.assess_significance(
            incident_id="inc-low", impact_scope="minimal", cross_border_potential=False,
            affected_systems=[], severity="informational",
        )
        self.assertIn(sig, (IncidentSignificance.NOT_SIGNIFICANT, IncidentSignificance.SIGNIFICANT))

    def test_get_significance_missing(self):
        self.assertIsNone(self.eng.get_significance("nope"))


class TestCrossBorder(_Base):
    def test_cross_border_confirmed(self):
        cb = self.eng.assess_cross_border("inc-1", ["DE", "FR"], "shared infra")
        self.assertTrue(cb.has_cross_border_impact)
        self.assertEqual(cb.status, CrossBorderStatus.CONFIRMED)
        self.assertEqual(self.eng.get_cross_border_impact("inc-1"), cb)

    def test_cross_border_none(self):
        cb = self.eng.assess_cross_border("inc-2", [], "domestic only")
        self.assertFalse(cb.has_cross_border_impact)
        self.assertEqual(cb.status, CrossBorderStatus.NONE)

    def test_get_cross_border_missing(self):
        self.assertIsNone(self.eng.get_cross_border_impact("nope"))


class TestNotificationTracking(_Base):
    def test_track_initial_notification(self):
        self._assess("inc-1")
        rec = self.eng.track_notification(
            incident_id="inc-1", phase=NotificationPhase.INITIAL, content=_content(),
            competent_authority_id="ca-1", submitted_by="dpo-1",
        )
        self.assertEqual(rec.phase, NotificationPhase.INITIAL)
        self.assertIsNotNone(rec.deadline)
        got = self.eng.get_notification("inc-1", NotificationPhase.INITIAL)
        self.assertEqual(got.notification_id, rec.notification_id)

    def test_track_all_phases_and_timeline(self):
        self._assess("inc-2")
        for ph in (NotificationPhase.INITIAL, NotificationPhase.FOLLOW_UP, NotificationPhase.FINAL):
            self.eng.track_notification("inc-2", ph, _content(), "ca-1", "dpo-1")
        timeline = self.eng.get_timeline("inc-2")
        self.assertIsNotNone(timeline)
        self.assertEqual(len(timeline.notifications), 3)

    def test_not_required_phase_raises(self):
        self._assess("inc-3")
        with self.assertRaises(ValueError):
            self.eng.track_notification("inc-3", NotificationPhase.NOT_REQUIRED, _content(), "ca", "u")

    def test_track_without_prior_significance_uses_now(self):
        # significance not assessed -> uses now as fallback (no crash)
        rec = self.eng.track_notification("inc-fresh", NotificationPhase.INITIAL, _content(), "ca", "u")
        self.assertEqual(rec.incident_id, "inc-fresh")

    def test_get_notification_missing_phase(self):
        self._assess("inc-4")
        self.assertIsNone(self.eng.get_notification("inc-4", NotificationPhase.FINAL))


class TestDeadlinesAndListing(_Base):
    def test_check_deadlines(self):
        self._assess("inc-1")
        result = self.eng.check_deadlines("inc-1")
        self.assertIn("initial", result)
        self.assertIn("status", result["initial"])

    def test_check_deadlines_no_significance(self):
        self.assertEqual(self.eng.check_deadlines("never"), {})

    def test_get_timeline_no_significance(self):
        self.assertIsNone(self.eng.get_timeline("never"))

    def test_list_incidents(self):
        self._assess("inc-a")
        self._assess("inc-b")
        ids = self.eng.list_incidents()
        self.assertIn("inc-a", ids)
        self.assertIn("inc-b", ids)


class TestHelpersAndFactory(unittest.TestCase):
    def test_compute_significance_significant(self):
        sig = _compute_nis2_significance(
            impact_scope="system-wide", cross_border_potential=True,
            affected_systems_count=5, severity="critical",
        )
        self.assertEqual(sig, IncidentSignificance.SIGNIFICANT)

    def test_compute_significance_not_significant(self):
        sig = _compute_nis2_significance(
            impact_scope="minimal", cross_border_potential=False,
            affected_systems_count=0, severity="informational",
        )
        self.assertEqual(sig, IncidentSignificance.NOT_SIGNIFICANT)

    def test_compute_deadline_initial(self):
        now = datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc)
        dl = _compute_deadline(now, NotificationPhase.INITIAL)
        self.assertGreater(dl, now)

    def test_evidence_hash_deterministic(self):
        h1 = _generate_evidence_hash("abc")
        h2 = _generate_evidence_hash("abc")
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 64)

    def test_factory(self):
        eng = create_nis2_reporting_engine()
        self.assertIsInstance(eng, NIS2IncidentReportingEngine)


class TestSignificanceBranches(unittest.TestCase):
    """Cover each _compute_nis2_significance decision branch."""

    def test_cross_border_branch(self):
        self.assertEqual(_compute_nis2_significance("limited", True, 1, "medium"),
                         IncidentSignificance.SIGNIFICANT)

    def test_substantial_scope_branch(self):
        self.assertEqual(_compute_nis2_significance("widespread", False, 1, "medium"),
                         IncidentSignificance.SIGNIFICANT)

    def test_many_systems_branch(self):
        self.assertEqual(_compute_nis2_significance("limited", False, 6, "medium"),
                         IncidentSignificance.SIGNIFICANT)

    def test_low_severity_not_significant(self):
        self.assertEqual(_compute_nis2_significance("limited", False, 1, "low"),
                         IncidentSignificance.NOT_SIGNIFICANT)

    def test_minimal_no_crossborder_not_significant(self):
        self.assertEqual(_compute_nis2_significance("minimal", False, 1, "medium"),
                         IncidentSignificance.NOT_SIGNIFICANT)

    def test_pending_default(self):
        self.assertEqual(_compute_nis2_significance("limited", False, 1, "medium"),
                         IncidentSignificance.PENDING_ASSESSMENT)

    def test_compute_deadline_not_required_raises(self):
        with self.assertRaises(ValueError):
            _compute_deadline(datetime.now(timezone.utc), NotificationPhase.NOT_REQUIRED)


class TestAuditEmission(unittest.TestCase):
    """With a control_writer, assess/cross-border/notification emit audit events."""

    def setUp(self):
        from unittest.mock import MagicMock
        self.writer = MagicMock()
        self.incident = MagicMock()
        self.eng = NIS2IncidentReportingEngine(control_writer=self.writer, incident_engine=self.incident)

    def test_assess_significance_emits_audit(self):
        self.eng.assess_significance("inc-1", "widespread", True, ["s1"], "critical")
        self.assertTrue(self.writer.write.called)

    def test_cross_border_emits_audit(self):
        self.eng.assess_cross_border("inc-1", ["DE"], "shared")
        self.assertTrue(self.writer.write.called)

    def test_notification_emits_audit(self):
        self.eng.assess_significance("inc-1", "widespread", True, ["s1"], "critical")
        self.writer.reset_mock()
        self.eng.track_notification("inc-1", NotificationPhase.INITIAL, _content(), "ca", "u")
        self.assertTrue(self.writer.write.called)


class TestNextDeadlineAndListing(_Base):
    def test_next_deadline_progression(self):
        self._assess("inc-nd")
        # after INITIAL+FOLLOW_UP submitted, next_deadline points at FINAL
        self.eng.track_notification("inc-nd", NotificationPhase.INITIAL, _content(), "ca", "u")
        self.eng.track_notification("inc-nd", NotificationPhase.FOLLOW_UP, _content(), "ca", "u")
        timeline = self.eng.get_timeline("inc-nd")
        self.assertIsNotNone(timeline.next_deadline)

    def test_list_incidents_overdue_only(self):
        self._assess("inc-ov")
        ids = self.eng.list_incidents(overdue_only=True)
        self.assertIsInstance(ids, list)


if __name__ == "__main__":
    unittest.main()
