"""
WQ-UNI-3462 — Tests for NIST AI RMF G5.1 + G5.2 External Feedback Module.

Architect design: team/handoffs/WQ-UNI-3462_architect_design.md
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from src.protocols.runtime.compliance.nist.ai_rmf_external_feedback import (
    ChannelInactiveError,
    ChannelType,
    Complaint,
    ComplainantType,
    FeedbackChannel,
    InvalidTransitionError,
    ResolutionStatus,
    UnknownComplaintError,
    list_channels,
    list_complaints,
    record_complaint,
    register_channel,
    reset_registry,
    scan_sla_breaches,
    transition_status,
)


class FakeControlViolationWriter:
    """Captures write() calls for assertion."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def write(self, *, violation, trace_id, turn_number, sequence) -> None:
        self.calls.append(
            {
                "violation": violation,
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": sequence,
            }
        )


def _utc(year=2026, month=5, day=20, hour=12, minute=0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


class TestFeedbackModule(unittest.TestCase):
    def setUp(self) -> None:
        reset_registry()

    def tearDown(self) -> None:
        reset_registry()

    # 1
    def test_register_channel_minimal(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="feedback@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        self.assertIsInstance(ch, FeedbackChannel)
        self.assertTrue(ch.active)
        self.assertEqual(ch.system_id, "sys-A")
        self.assertEqual(ch.channel_type, ChannelType.PUBLIC_EMAIL)
        self.assertEqual(ch.sla_response_hours, 24)
        self.assertTrue(ch.channel_id)  # non-empty
        self.assertIsNotNone(ch.opened_at.tzinfo)
        self.assertEqual(list_channels("sys-A"), [ch])

    # 2
    def test_record_complaint_happy_path(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.WEB_FORM,
            contact_method="https://example.org/feedback",
            sla_response_hours=48,
            owner="Ombudsman",
        )
        c = record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="The model declined my appeal without rationale.",
        )
        self.assertIsInstance(c, Complaint)
        self.assertEqual(c.resolution_status, ResolutionStatus.OPEN)
        self.assertIsNone(c.resolved_at)
        self.assertIsNotNone(c.received_at.tzinfo)
        self.assertEqual(list_complaints("sys-A"), [c])

    # 3
    def test_record_complaint_no_active_channel_emits_violation(self) -> None:
        # Register an INACTIVE channel for the system. Then register a second
        # active channel for a *different* system to use as the channel_id
        # carrier (record_complaint requires an active channel to file
        # through, but the violation triggers when the target system itself
        # has no active channel).
        register_channel(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="dead@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
            active=False,
        )
        carrier = register_channel(
            system_id="sys-other",
            channel_type=ChannelType.WEB_FORM,
            contact_method="https://example.org/feedback",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        writer = FakeControlViolationWriter()
        record_complaint(
            channel_id=carrier.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.ADVOCACY_GROUP,
            complaint_text="No working channel for sys-A.",
            violation_writer=writer,
        )
        self.assertEqual(len(writer.calls), 1)
        v = writer.calls[0]["violation"]
        self.assertEqual(v.control_id, "UCL-NIST-G5")
        self.assertIn("g5-1", v.rule_id)
        self.assertEqual(v.actor_id, "sys-A")

    # 4
    def test_state_machine_valid_path_open_to_resolved(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.WEB_FORM,
            contact_method="https://example.org/feedback",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        c = record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="Issue.",
        )
        in_review = transition_status(c.complaint_id, ResolutionStatus.IN_REVIEW)
        self.assertEqual(in_review.resolution_status, ResolutionStatus.IN_REVIEW)
        self.assertIsNone(in_review.resolved_at)

        now = _utc()
        resolved = transition_status(
            c.complaint_id, ResolutionStatus.RESOLVED, now=now
        )
        self.assertEqual(resolved.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(resolved.resolved_at, now)

    # 5
    def test_state_machine_escalated_path(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.REGULATORY_LIAISON,
            contact_method="regulator@example.org",
            sla_response_hours=72,
            owner="Ombudsman",
        )
        c = record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.REGULATOR,
            complaint_text="Regulator inquiry.",
        )
        transition_status(c.complaint_id, ResolutionStatus.IN_REVIEW)
        escalated = transition_status(c.complaint_id, ResolutionStatus.ESCALATED)
        self.assertEqual(escalated.resolution_status, ResolutionStatus.ESCALATED)
        self.assertIsNone(escalated.resolved_at)

        now = _utc()
        resolved = transition_status(
            c.complaint_id, ResolutionStatus.RESOLVED, now=now
        )
        self.assertEqual(resolved.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(resolved.resolved_at, now)

    # 6
    def test_state_machine_invalid_transition_raises(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="feedback@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        c = record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="Issue.",
        )
        # OPEN -> RESOLVED directly is invalid
        with self.assertRaises(InvalidTransitionError):
            transition_status(c.complaint_id, ResolutionStatus.RESOLVED)

        # Move to IN_REVIEW then ESCALATED
        transition_status(c.complaint_id, ResolutionStatus.IN_REVIEW)
        transition_status(c.complaint_id, ResolutionStatus.ESCALATED)
        # ESCALATED -> REJECTED is invalid
        with self.assertRaises(InvalidTransitionError):
            transition_status(c.complaint_id, ResolutionStatus.REJECTED)

        # Move ESCALATED -> RESOLVED (terminal)
        transition_status(c.complaint_id, ResolutionStatus.RESOLVED)
        # RESOLVED -> anything raises
        with self.assertRaises(InvalidTransitionError):
            transition_status(c.complaint_id, ResolutionStatus.IN_REVIEW)

    # 7
    def test_sla_breach_detected(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.IN_APP_FORM,
            contact_method="in-app",
            sla_response_hours=1,
            owner="Ombudsman",
        )
        now = _utc()
        received = now - timedelta(hours=2)
        record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="Past SLA.",
            received_at=received,
        )
        writer = FakeControlViolationWriter()
        emitted = scan_sla_breaches(now=now, violation_writer=writer)
        self.assertEqual(len(emitted), 1)
        self.assertEqual(len(writer.calls), 1)
        v = writer.calls[0]["violation"]
        self.assertEqual(v.control_id, "UCL-NIST-G5")
        self.assertIn("g5-2", v.rule_id)
        self.assertEqual(v.actor_id, "sys-A")

    # 8
    def test_sla_not_breached_after_transition(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.IN_APP_FORM,
            contact_method="in-app",
            sla_response_hours=1,
            owner="Ombudsman",
        )
        now = _utc()
        received = now - timedelta(hours=2)
        c = record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="Past SLA but moved to IN_REVIEW.",
            received_at=received,
        )
        transition_status(c.complaint_id, ResolutionStatus.IN_REVIEW)
        writer = FakeControlViolationWriter()
        emitted = scan_sla_breaches(now=now, violation_writer=writer)
        self.assertEqual(emitted, [])
        self.assertEqual(writer.calls, [])


class TestValidationGuards(unittest.TestCase):
    """Extra guard tests to keep coverage at 100% over the module."""

    def setUp(self) -> None:
        reset_registry()

    def tearDown(self) -> None:
        reset_registry()

    def test_register_channel_rejects_bad_inputs(self) -> None:
        kwargs = dict(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="feedback@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        with self.assertRaises(TypeError):
            register_channel(**{**kwargs, "channel_type": "public_email"})  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            register_channel(**{**kwargs, "contact_method": " "})
        with self.assertRaises(ValueError):
            register_channel(**{**kwargs, "sla_response_hours": 0})
        with self.assertRaises(ValueError):
            register_channel(**{**kwargs, "owner": ""})
        with self.assertRaises(ValueError):
            register_channel(**{**kwargs, "system_id": ""})
        naive = datetime(2026, 5, 20, 12, 0)
        with self.assertRaises(ValueError):
            register_channel(**{**kwargs, "opened_at": naive})

    def test_record_complaint_rejects_bad_inputs(self) -> None:
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.WEB_FORM,
            contact_method="https://example.org/feedback",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        base = dict(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="text",
        )
        with self.assertRaises(TypeError):
            record_complaint(**{**base, "complainant_type": "end_user"})  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            record_complaint(**{**base, "complaint_text": ""})
        with self.assertRaises(ValueError):
            record_complaint(**{**base, "system_id": ""})
        with self.assertRaises(ValueError):
            record_complaint(**{**base, "channel_id": ""})
        with self.assertRaises(ValueError):
            record_complaint(
                **{**base, "received_at": datetime(2026, 5, 20, 12, 0)}
            )

    def test_record_complaint_unknown_and_inactive_channel(self) -> None:
        from src.protocols.runtime.compliance.nist.ai_rmf_external_feedback import (
            UnknownChannelError,
        )

        with self.assertRaises(UnknownChannelError):
            record_complaint(
                channel_id="missing",
                system_id="sys-A",
                complainant_type=ComplainantType.END_USER,
                complaint_text="x",
            )

        inactive = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="dead@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
            active=False,
        )
        with self.assertRaises(ChannelInactiveError):
            record_complaint(
                channel_id=inactive.channel_id,
                system_id="sys-A",
                complainant_type=ComplainantType.END_USER,
                complaint_text="x",
            )

    def test_transition_status_guards(self) -> None:
        with self.assertRaises(UnknownComplaintError):
            transition_status("missing", ResolutionStatus.IN_REVIEW)
        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="x@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        c = record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="x",
        )
        with self.assertRaises(TypeError):
            transition_status(c.complaint_id, "in_review")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            transition_status(
                c.complaint_id,
                ResolutionStatus.IN_REVIEW,
                now=datetime(2026, 5, 20, 12, 0),
            )

    def test_scan_skips_complaint_whose_channel_disappeared(self) -> None:
        from src.protocols.runtime.compliance.nist import ai_rmf_external_feedback as mod

        ch = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.IN_APP_FORM,
            contact_method="in-app",
            sla_response_hours=1,
            owner="Ombudsman",
        )
        now = _utc()
        record_complaint(
            channel_id=ch.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="orphan",
            received_at=now - timedelta(hours=2),
        )
        # Simulate channel disappearance from registry (defensive guard path).
        mod._CHANNELS.pop(ch.channel_id)
        writer = FakeControlViolationWriter()
        emitted = scan_sla_breaches(now=now, violation_writer=writer)
        self.assertEqual(emitted, [])
        self.assertEqual(writer.calls, [])

    def test_list_filters_and_scan_skips_unknown_channel(self) -> None:
        ch1 = register_channel(
            system_id="sys-A",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="a@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        ch2 = register_channel(
            system_id="sys-B",
            channel_type=ChannelType.PUBLIC_EMAIL,
            contact_method="b@example.org",
            sla_response_hours=24,
            owner="Ombudsman",
        )
        record_complaint(
            channel_id=ch1.channel_id,
            system_id="sys-A",
            complainant_type=ComplainantType.END_USER,
            complaint_text="a",
        )
        record_complaint(
            channel_id=ch2.channel_id,
            system_id="sys-B",
            complainant_type=ComplainantType.END_USER,
            complaint_text="b",
        )
        self.assertEqual(len(list_channels()), 2)
        self.assertEqual(len(list_channels("sys-A")), 1)
        self.assertEqual(len(list_complaints()), 2)
        self.assertEqual(len(list_complaints("sys-B")), 1)

        # scan with no writer returns []
        self.assertEqual(scan_sla_breaches(), [])
        # scan with writer but no breaches yet
        writer = FakeControlViolationWriter()
        self.assertEqual(
            scan_sla_breaches(violation_writer=writer), []
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
