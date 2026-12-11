# coding: utf-8
"""
WQ-UNI-411 — Tests for UCL-021 ANPD Notification Deadline Check.

Tests verify:
  1. Violation emits when deadline has passed and ANPD not filed (anpd_notification_required=True)
  2. Compliant path (filed OR deadline not yet passed OR not required) does NOT emit violation
  3. None writer does not crash
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.lgpd.breach_notification import (
    check_anpd_notification_deadline,
    ANPD_NOTIFICATION_WINDOW_HOURS,
    UCL021_CONTROL_ID,
    UCL021_VIOLATION_TYPE,
    UCL021_RULE_ID,
)


class MockControlWriter:
    """Minimal mock matching ControlViolationWriter interface."""

    def __init__(self):
        self.written = []

    def write(self, violation, trace_id, turn_number, sequence):
        self.written.append({
            "violation": violation,
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
        })


class TestCheckAnpdNotificationDeadline(unittest.TestCase):
    """Tests for check_anpd_notification_deadline."""

    def test_violation_emits_when_deadline_passed_and_not_filed(self):
        """
        When anpd_notification_required=True and the 72-hour window has
        elapsed without anpd_filed_at being recorded, a UCL-021 violation
        must be emitted.
        """
        writer = MockControlWriter()
        # reported_at is 80 hours ago (well past the 72-hour window)
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=80)
        ).isoformat()

        result = check_anpd_notification_deadline(
            incident_id="incident-001",
            system_id="system-001",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=True,
            trace_id="trace-001",
            control_writer=writer,
            turn_number=1,
            sequence=1,
        )

        self.assertFalse(result)  # Violation was emitted, not compliant
        self.assertEqual(len(writer.written), 1)

        violation = writer.written[0]["violation"]
        self.assertEqual(violation.control_id, UCL021_CONTROL_ID)
        self.assertEqual(violation.violation_type, UCL021_VIOLATION_TYPE)
        self.assertEqual(violation.rule_id, UCL021_RULE_ID)
        self.assertEqual(violation.actor_id, "system-001")
        self.assertFalse(violation.blocked)

    def test_no_violation_when_anpd_filed(self):
        """
        When anpd_filed_at is not None, the notification was filed — compliant,
        no violation is emitted regardless of whether the window has passed.
        """
        writer = MockControlWriter()
        # reported_at is 100 hours ago (deadline long passed)
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=100)
        ).isoformat()
        # But ANPD was filed 20 hours ago
        filed_at = (
            datetime.now(timezone.utc) - timedelta(hours=20)
        ).isoformat()

        result = check_anpd_notification_deadline(
            incident_id="incident-002",
            system_id="system-002",
            reported_at=reported_at,
            anpd_filed_at=filed_at,
            anpd_notification_required=True,
            trace_id="trace-002",
            control_writer=writer,
            turn_number=1,
            sequence=1,
        )

        self.assertTrue(result)  # Compliant
        self.assertEqual(len(writer.written), 0)

    def test_no_violation_when_deadline_not_yet_passed(self):
        """
        When within the 72-hour window (deadline not yet passed) and not yet filed,
        no violation is emitted — the window is still open.
        """
        writer = MockControlWriter()
        # reported_at is 24 hours ago (well within the 72-hour window)
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=24)
        ).isoformat()

        result = check_anpd_notification_deadline(
            incident_id="incident-003",
            system_id="system-003",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=True,
            trace_id="trace-003",
            control_writer=writer,
            turn_number=1,
            sequence=1,
        )

        self.assertTrue(result)  # Compliant — deadline not yet passed
        self.assertEqual(len(writer.written), 0)

    def test_no_violation_when_notification_not_required(self):
        """
        When anpd_notification_required=False, no violation is emitted
        regardless of elapsed time or filing status.
        """
        writer = MockControlWriter()
        # reported_at is 100 hours ago (deadline long passed)
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=100)
        ).isoformat()

        result = check_anpd_notification_deadline(
            incident_id="incident-004",
            system_id="system-004",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=False,
            trace_id="trace-004",
            control_writer=writer,
            turn_number=1,
            sequence=1,
        )

        self.assertTrue(result)  # Compliant — not required
        self.assertEqual(len(writer.written), 0)

    def test_none_writer_does_not_crash(self):
        """
        When control_writer is None, no exception is raised and no violation
        is emitted — the function returns False to signal breach without crashing.
        """
        # reported_at is 80 hours ago (deadline passed)
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=80)
        ).isoformat()

        # Must not raise
        result = check_anpd_notification_deadline(
            incident_id="incident-005",
            system_id="system-005",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=True,
            trace_id="trace-005",
            control_writer=None,  # None writer
            turn_number=1,
            sequence=1,
        )

        self.assertFalse(result)  # Breach detected, no crash

    def test_deadline_exactly_at_boundary(self):
        """
        When now_dt equals deadline_dt exactly (at the boundary), the window
        has not yet been exceeded — no violation emitted.
        """
        writer = MockControlWriter()

        # Use now_fn to precisely control the "current time"
        # reported_at is 72 hours before the controlled "now"
        controlled_now = datetime(2026, 4, 22, 12, 0, 0, tzinfo=timezone.utc)
        reported_at = (controlled_now - timedelta(hours=72)).isoformat()

        result = check_anpd_notification_deadline(
            incident_id="incident-006",
            system_id="system-006",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=True,
            trace_id="trace-006",
            control_writer=writer,
            turn_number=1,
            sequence=1,
            now_fn=lambda: controlled_now.isoformat(),
        )

        self.assertTrue(result)  # Compliant — deadline exactly reached, not exceeded
        self.assertEqual(len(writer.written), 0)

    def test_one_second_past_deadline_emits_violation(self):
        """
        When the window has exceeded by even one second, the violation is emitted.
        """
        writer = MockControlWriter()
        # reported_at is 72 hours and 1 second ago
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=72, seconds=1)
        ).isoformat()

        result = check_anpd_notification_deadline(
            incident_id="incident-007",
            system_id="system-007",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=True,
            trace_id="trace-007",
            control_writer=writer,
            turn_number=1,
            sequence=1,
        )

        self.assertFalse(result)  # Violation emitted
        self.assertEqual(len(writer.written), 1)

    def test_ownership_basis_is_non_speculative(self):
        """
        Verify the violation record has a non-speculative ownership_basis
        per consequence_ownership_contract.md §4.
        """
        writer = MockControlWriter()
        reported_at = (
            datetime.now(timezone.utc) - timedelta(hours=80)
        ).isoformat()

        check_anpd_notification_deadline(
            incident_id="incident-008",
            system_id="system-008",
            reported_at=reported_at,
            anpd_filed_at=None,
            anpd_notification_required=True,
            trace_id="trace-008",
            control_writer=writer,
            turn_number=1,
            sequence=1,
        )

        self.assertEqual(len(writer.written), 1)
        violation = writer.written[0]["violation"]
        self.assertTrue(len(violation.ownership_basis) > 0)
        self.assertFalse("derived from" in violation.ownership_basis.lower())
        self.assertFalse("assumed" in violation.ownership_basis.lower())
        self.assertFalse("likely" in violation.ownership_basis.lower())


# ---------------------------------------------------------------------------
# WQ-ATTEST-15: compute_severity + BreachIncidentIntake coverage (breach 45% -> >=90%)
# Real behavior: severity mapping, intake construction/validation, deadline + to_dict.
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.lgpd.breach_notification import (  # noqa: E402
    compute_severity, BreachSeverity, BreachCategory, BreachIncidentIntake,
    BreachClassificationError, BreachIncidentConstructionError,
)


def _valid_intake(**over):
    kw = dict(
        incident_id="inc-1", system_id="sys-1", breach_description="leak",
        data_subject_count=5, breach_categories=(BreachCategory.DATA_LEAK,),
        likely_harm_to_subjects="high", anpd_notification_required=True,
        data_subject_notification_required=True, causal_context={"trace": "x"},
        trace_id="t-1", reported_at="2026-06-15T00:00:00+00:00", reported_by="DPO",
        consequence_owner="DPO", accountable_role="Privacy Officer",
        ownership_basis="role_descriptions.md: DPO owns breach response",
    )
    kw.update(over)
    return BreachIncidentIntake(**kw)


class TestComputeSeverity(unittest.TestCase):
    def test_all_harm_levels_map(self):
        self.assertEqual(compute_severity("critical"), BreachSeverity.CRITICAL)
        self.assertEqual(compute_severity("high"), BreachSeverity.HIGH)
        self.assertEqual(compute_severity("medium"), BreachSeverity.MEDIUM)
        self.assertEqual(compute_severity("low"), BreachSeverity.LOW)
        self.assertEqual(compute_severity("none"), BreachSeverity.NEGLIGIBLE)

    def test_invalid_harm_raises(self):
        with self.assertRaises(BreachClassificationError):
            compute_severity("catastrophic")


class TestBreachIncidentIntake(unittest.TestCase):
    def test_valid_construction(self):
        intake = _valid_intake()
        self.assertEqual(intake.incident_id, "inc-1")
        self.assertEqual(intake.likely_harm_to_subjects, "high")

    def test_anpd_deadline_is_reported_plus_72h(self):
        intake = _valid_intake(reported_at="2026-06-15T00:00:00+00:00")
        # anpd_deadline() is a method returning reported_at + 72h
        self.assertTrue(intake.anpd_deadline().startswith("2026-06-18T00:00:00"))

    def test_to_dict_serializes_fields(self):
        d = _valid_intake().to_dict()
        self.assertEqual(d["incident_id"], "inc-1")
        self.assertEqual(d["system_id"], "sys-1")

    def test_empty_incident_id_raises(self):
        with self.assertRaises(BreachIncidentConstructionError):
            _valid_intake(incident_id="")

    def test_no_breach_categories_raises(self):
        with self.assertRaises(BreachIncidentConstructionError):
            _valid_intake(breach_categories=())

    def test_invalid_harm_level_raises(self):
        with self.assertRaises(BreachClassificationError):
            _valid_intake(likely_harm_to_subjects="catastrophic")

    def test_missing_ownership_basis_raises(self):
        with self.assertRaises(BreachIncidentConstructionError):
            _valid_intake(ownership_basis="")


class _MockEventLog:
    """Minimal ImmutableEventLog stand-in: records appended events."""
    def __init__(self):
        self.events = []

    def append_event(self, *, trace_id, turn_number, sequence, event_type, payload,
                     region="BR", jurisdiction="BR", ai_system_id=None, event_id=None):
        eid = event_id or f"evt-{len(self.events)}"
        self.events.append({"event_id": eid, "event_type": event_type,
                            "payload": payload, "trace_id": trace_id})
        return eid

    def get_events(self, trace_id=None):
        return list(self.events)


class TestBreachEmitFunctions(unittest.TestCase):
    """WQ-ATTEST-15: event-emitting breach functions (record/obligations/followup/dpo/filed)."""

    def test_emit_breach_obligations_appends_event(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import emit_breach_obligations
        log = _MockEventLog()
        eid = emit_breach_obligations(
            incident_id="inc-1", severity=BreachSeverity.HIGH,
            anpd_notification_required=True, data_subject_notification_required=True,
            anpd_deadline="2026-06-18T00:00:00+00:00",
            data_subject_deadline="2026-06-20T00:00:00+00:00",
            trace_id="t-1", event_log=log, consequence_owner="DPO",
        )
        self.assertTrue(eid)
        self.assertTrue(any(e["event_type"] == "breach_notification_obligations_declared"
                            for e in log.events))

    def test_schedule_and_complete_followup(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import schedule_followup, complete_followup
        log = _MockEventLog()
        sid = schedule_followup(
            incident_id="inc-1", followup_type="anpd_filing",
            due_at="2026-06-18T00:00:00+00:00", assigned_to="DPO",
            event_log=log, trace_id="t-1",
        )
        self.assertTrue(sid)
        self.assertTrue(log.events)
        cid = complete_followup(
            incident_id="inc-1", followup_type="anpd_filing",
            outcome="filed", completed_by="DPO", event_log=log, trace_id="t-1",
        )
        self.assertTrue(cid)

    # route_to_dpo delegates to emit_dpo_escalation_trigger (dpo_contact.py) — exercised
    # in dpo_contact's own suite (WQ-ATTEST-15 dpo engine), not re-mocked here.

    def test_record_breach_incident_appends_event(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import record_breach_incident
        log = _MockEventLog()
        eid = record_breach_incident(intake=_valid_intake(), event_log=log)
        self.assertTrue(eid)
        self.assertTrue(log.events)

    def test_emit_data_subject_notification_delivered(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            emit_data_subject_notification_delivered)
        log = _MockEventLog()
        eid = emit_data_subject_notification_delivered(
            incident_id="inc-1", delivery_channel="email",
            delivered_at="2026-06-17T00:00:00+00:00", delivered_by="DPO",
            data_subject_count=5, acknowledgement_rate=0.8, trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertTrue(log.events)

    def test_emit_breach_evidence_redacted(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import emit_breach_evidence_redacted
        log = _MockEventLog()
        eid = emit_breach_evidence_redacted(
            incident_id="inc-1", item_id="ev-1", redaction_basis="pii",
            trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertTrue(log.events)

    def test_check_overdue_followups_no_events_returns_empty(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import check_overdue_followups
        log = _MockEventLog()
        overdue = check_overdue_followups(event_log=log)
        self.assertEqual(overdue, [])

    def test_record_anpd_filed_appends_event(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import record_anpd_filed
        log = _MockEventLog()
        eid = record_anpd_filed(
            incident_id="inc-1", package_id="pkg-1", anpd_protocol_number="ANPD-2026-001",
            filed_at="2026-06-17T00:00:00+00:00", filed_by="DPO", trace_id="t-1",
            event_log=log,
        )
        self.assertTrue(eid)
        self.assertTrue(log.events)

    def test_emit_breach_obligations_for_intake(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import emit_breach_obligations_for_intake
        log = _MockEventLog()
        eid = emit_breach_obligations_for_intake(
            intake=_valid_intake(), event_log=log,
            data_subject_deadline="2026-06-20T00:00:00+00:00",
        )
        self.assertTrue(eid)
        self.assertTrue(any(e["event_type"] == "breach_notification_obligations_declared"
                            for e in log.events))

    def test_record_classification_review_requested(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import record_classification_review_requested
        log = _MockEventLog()
        eid = record_classification_review_requested(
            incident_id="inc-1", original_severity="HIGH", requested_severity="CRITICAL",
            reason="new evidence of broader exposure", trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertTrue(any(e["event_type"] == "breach_classification_review_requested"
                            for e in log.events))


# ---------------------------------------------------------------------------
# WQ-ATTEST-15: evidence pack assembly + ANPDBreachPackage + engine wrapper
# (covers 519-672 package post_init/to_dict, 817-866 assemble, 1867+ engine)
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.lgpd.breach_notification import (  # noqa: E402
    assemble_breach_evidence_pack, BreachEvidenceItem, BreachEvidenceType,
    BreachEvidenceAssemblyError, ANPDBreachPackage, LGPDArt48BreachEngine,
    emit_anpd_package_assembled,
)


def _evidence_item(evidence_type):
    """Build a valid BreachEvidenceItem for the given type."""
    return BreachEvidenceItem(
        item_id=f"ev-{evidence_type}",
        evidence_type=evidence_type,
        description=f"{evidence_type} item",
        content_ref=f"ref://{evidence_type}",
        generated_at="2026-06-15T00:00:00+00:00",
        validity_start="2026-06-15T00:00:00+00:00",
        validity_end="2026-09-15T00:00:00+00:00",
    )


class TestEvidencePackAssembly(unittest.TestCase):
    """assemble_breach_evidence_pack + ANPDBreachPackage real behavior."""

    def test_assemble_negligible_pack_happy(self):
        # NEGLIGIBLE requires: INCIDENT_REPORT, CAUSAL_TRACE, DATA_AFFECTED, FOLLOWUP_LOG
        items = [_evidence_item(t) for t in
                 ("INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG")]
        pack = assemble_breach_evidence_pack(
            incident_id="inc-1", severity=BreachSeverity.NEGLIGIBLE, system_id="sys-1",
            evidence_items=items, causal_trace_ref="trace-ref", trace_id="t-1",
            assembled_at="2026-06-15T00:00:00+00:00", system_name="Sys One",
            breach_description="minor", data_subject_count=1,
            breach_categories=("DATA_LEAK",), likely_harm_assessment="none",
            consequence_owner="DPO", accountable_role="Privacy Officer",
            ownership_basis="role_descriptions.md",
        )
        self.assertEqual(pack.incident_id, "inc-1")
        self.assertEqual(pack.severity, "NEGLIGIBLE")
        # integrity hash computed in __post_init__
        self.assertEqual(len(pack.integrity_hash), 64)
        # to_dict serializes nested evidence items
        d = pack.to_dict()
        self.assertEqual(d["incident_id"], "inc-1")
        self.assertEqual(len(d["evidence_items"]), 4)
        self.assertEqual(d["assembled_by"], "OBEXGATE")

    def test_assemble_missing_evidence_raises(self):
        # NEGLIGIBLE needs 4 types; provide only one -> missing-type error
        items = [_evidence_item("INCIDENT_REPORT")]
        with self.assertRaises(BreachEvidenceAssemblyError):
            assemble_breach_evidence_pack(
                incident_id="inc-2", severity=BreachSeverity.NEGLIGIBLE, system_id="sys-2",
                evidence_items=items, causal_trace_ref="r", trace_id="t-2",
            )

    def test_evidence_item_invalid_type_raises(self):
        with self.assertRaises(BreachEvidenceAssemblyError):
            BreachEvidenceItem(
                item_id="ev-x", evidence_type="NOT_A_TYPE", description="d",
                content_ref="ref://x", generated_at="2026-06-15T00:00:00+00:00",
                validity_start="2026-06-15T00:00:00+00:00",
                validity_end="2026-09-15T00:00:00+00:00",
            )

    def test_evidence_item_empty_content_ref_raises(self):
        with self.assertRaises(BreachEvidenceAssemblyError):
            BreachEvidenceItem(
                item_id="ev-y", evidence_type="INCIDENT_REPORT", description="d",
                content_ref="", generated_at="2026-06-15T00:00:00+00:00",
                validity_start="2026-06-15T00:00:00+00:00",
                validity_end="2026-09-15T00:00:00+00:00",
            )

    def test_package_empty_id_raises(self):
        with self.assertRaises(BreachEvidenceAssemblyError):
            ANPDBreachPackage(
                package_id="", incident_id="inc-1", severity="LOW", system_id="s",
                system_name="", breach_description="", data_subject_count=0,
                breach_categories=(), likely_harm_assessment="",
                evidence_items=(), causal_trace_ref="r",
                assembled_at="2026-06-15T00:00:00+00:00",
            )

    def test_emit_anpd_package_assembled_event(self):
        items = [_evidence_item(t) for t in
                 ("INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG")]
        pack = assemble_breach_evidence_pack(
            incident_id="inc-3", severity=BreachSeverity.NEGLIGIBLE, system_id="sys-3",
            evidence_items=items, causal_trace_ref="r", trace_id="t-3",
        )
        log = _MockEventLog()
        eid = emit_anpd_package_assembled(package=pack, event_log=log, trace_id="t-3")
        self.assertTrue(eid)
        self.assertTrue(any(e["event_type"] == "breach_anpd_package_assembled"
                            for e in log.events))


class TestLGPDArt48BreachEngine(unittest.TestCase):
    """Engine wrapper: construct + check_deadline delegates to deadline check."""

    def test_check_deadline_violation(self):
        writer = MockControlWriter()
        engine = LGPDArt48BreachEngine(control_writer=writer)
        reported_at = (datetime.now(timezone.utc) - timedelta(hours=80)).isoformat()
        ok = engine.check_deadline(
            incident_id="inc-1", system_id="sys-1", reported_at=reported_at,
            anpd_filed_at=None, anpd_notification_required=True, trace_id="t-1",
        )
        self.assertFalse(ok)
        self.assertEqual(len(writer.written), 1)

    def test_check_deadline_compliant(self):
        writer = MockControlWriter()
        engine = LGPDArt48BreachEngine(control_writer=writer)
        reported_at = (datetime.now(timezone.utc) - timedelta(hours=10)).isoformat()
        ok = engine.check_deadline(
            incident_id="inc-2", system_id="sys-2", reported_at=reported_at,
            anpd_filed_at=None, anpd_notification_required=True, trace_id="t-2",
        )
        self.assertTrue(ok)
        self.assertEqual(len(writer.written), 0)


# ---------------------------------------------------------------------------
# WQ-ATTEST-15: check_overdue_followups with real attribute-access events
# (covers 1601-1654 scheduled-event scan, overdue emit, completed-skip)
# ---------------------------------------------------------------------------

class _Event:
    """Event object with attribute access matching ImmutableEventLog records."""
    def __init__(self, event_type, payload):
        self.event_type = event_type
        self.payload = payload


class _AttrEventLog:
    """Event log returning attribute-access event objects from get_events()."""
    def __init__(self, events):
        self._events = events
        self.appended = []

    def get_events(self):
        return list(self._events)

    def append_event(self, **kw):
        self.appended.append(kw)
        return "evt-overdue"


class TestCheckOverdueFollowups(unittest.TestCase):
    def test_overdue_followup_emits_and_returns_error(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import check_overdue_followups
        # scheduled 48h before "now", never completed -> overdue (>=24h)
        scheduled = _Event("breach_followup_scheduled", {
            "incident_id": "inc-1", "followup_type": "anpd_filing",
            "due_at": "2026-06-13T00:00:00+00:00",
        })
        log = _AttrEventLog([scheduled])
        errors = check_overdue_followups(
            event_log=log, now_fn=lambda: "2026-06-15T00:00:00+00:00",
        )
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].followup_type, "anpd_filing")
        self.assertTrue(errors[0].escalation_triggered)
        self.assertTrue(any(kw["event_type"] == "breach_followup_overdue"
                            for kw in log.appended))

    def test_completed_followup_not_overdue(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import check_overdue_followups
        scheduled = _Event("breach_followup_scheduled", {
            "incident_id": "inc-1", "followup_type": "anpd_filing",
            "due_at": "2026-06-13T00:00:00+00:00",
        })
        completed = _Event("breach_followup_completed", {
            "incident_id": "inc-1", "followup_type": "anpd_filing",
        })
        log = _AttrEventLog([scheduled, completed])
        errors = check_overdue_followups(
            event_log=log, now_fn=lambda: "2026-06-15T00:00:00+00:00",
        )
        self.assertEqual(errors, [])

    def test_within_window_not_overdue(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import check_overdue_followups
        # due 10h before now -> under 24h, not overdue
        scheduled = _Event("breach_followup_scheduled", {
            "incident_id": "inc-1", "followup_type": "anpd_filing",
            "due_at": "2026-06-14T14:00:00+00:00",
        })
        log = _AttrEventLog([scheduled])
        errors = check_overdue_followups(
            event_log=log, now_fn=lambda: "2026-06-15T00:00:00+00:00",
        )
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()