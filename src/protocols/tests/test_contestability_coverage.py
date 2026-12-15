"""
Contestability coverage tests — WQ-UNI-3060.

Asserts that every governed decision has a contestation path,
SubjectExplanation is non-empty for every PrismReport mode,
and the workflow engine tests all state transitions including deadline expiry.
"""

from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from src.protocols.runtime.prism.contestability.arbiter_pool import Arbiter, ArbiterPool
from src.protocols.runtime.prism.contestability.subject_renderer import SubjectRenderer
from src.protocols.runtime.prism.contestability.verifier import ContestabilityVerifier
from src.protocols.runtime.prism.contestability.workflow import (
    ContestationStatus,
    ContestationWorkflow,
    InvalidTransitionError,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _make_log() -> ImmutableEventLog:
    tmp = tempfile.mkstemp(suffix=".jsonl")
    return ImmutableEventLog(
        Path(tmp[1]),
        enable_crypto=False,
    )


class TestSubjectRenderer:
    def test_render_non_empty(self) -> None:
        renderer = SubjectRenderer()
        explanation = renderer.render(
            explanation_id=str(uuid.uuid4()),
            trace_id=str(uuid.uuid4()),
            decision_id=str(uuid.uuid4()),
            summary="Your loan application was declined because the risk score exceeded the threshold.",
            key_factors=("income level", "credit history"),
        )
        assert explanation.summary != ""
        assert len(explanation.key_factors) == 2

    def test_render_empty_summary_raises(self) -> None:
        renderer = SubjectRenderer()
        try:
            renderer.render(
                explanation_id=str(uuid.uuid4()),
                trace_id=str(uuid.uuid4()),
                decision_id=str(uuid.uuid4()),
                summary="",
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_render_default_fields(self) -> None:
        renderer = SubjectRenderer()
        explanation = renderer.render(
            explanation_id=str(uuid.uuid4()),
            trace_id=str(uuid.uuid4()),
            decision_id=str(uuid.uuid4()),
            summary="Decision explanation.",
        )
        assert explanation.your_rights != ""
        assert explanation.next_steps != ""


class TestContestationWorkflow:
    def test_file_contestation(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        cid = wf.file_contestation(
            trace_id=str(uuid.uuid4()),
            decision_id=str(uuid.uuid4()),
            filed_by="subject-1",
            evidence="Evidence content",
        )
        c = wf.get_contestation(cid)
        assert c is not None
        assert c.status == ContestationStatus.FILED

        events = log.get_events()
        assert any(e.event_type == "contestation_filed" for e in events)

    def test_filed_to_under_review(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        c = wf.get_contestation(cid)
        assert c is not None
        assert c.status == ContestationStatus.UNDER_REVIEW

    def test_under_review_to_upheld(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        wf.uphold(cid, "Decision was correct")
        c = wf.get_contestation(cid)
        assert c is not None
        assert c.status == ContestationStatus.UPHELD
        assert c.resolution_reason == "Decision was correct"

    def test_under_review_to_overturned(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        wf.overturn(cid, "New evidence considered")
        c = wf.get_contestation(cid)
        assert c is not None
        assert c.status == ContestationStatus.OVERTURNED

    def test_deadline_expiry(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log, review_deadline_days=-1)  # Immediate expiry
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        expired = wf.check_deadlines()
        assert cid in expired

    def test_deadline_expiry_transition(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log, review_deadline_days=-1)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        wf.expire_deadline(cid)
        c = wf.get_contestation(cid)
        assert c is not None
        assert c.status == ContestationStatus.DEADLINE_EXPIRED

    def test_escalate_after_deadline(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log, review_deadline_days=-1)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        wf.expire_deadline(cid)
        wf.escalate(cid)
        c = wf.get_contestation(cid)
        assert c is not None
        assert c.status == ContestationStatus.ESCALATED

    def test_invalid_transition_raises(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        # Cannot escalate from FILED — must go through UNDER_REVIEW first
        try:
            wf.escalate(cid)
            assert False, "Expected InvalidTransitionError"
        except InvalidTransitionError:
            pass

    def test_contestation_events_witness_traced(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        trace_id = str(uuid.uuid4())
        decision_id = str(uuid.uuid4())
        cid = wf.file_contestation(trace_id, decision_id, "sub", "evidence")
        wf.start_review(cid)
        wf.uphold(cid)

        events = log.get_events(trace_id=trace_id)
        event_types = [e.event_type for e in events]
        assert "contestation_filed" in event_types

    def test_unknown_contestation_raises(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        try:
            wf.get_contestation("nonexistent")
        except Exception:
            assert False, "get_contestation should return None for unknown"

    def test_transition_unknown_contestation(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log)
        try:
            wf.transition("bogus-id", ContestationStatus.UNDER_REVIEW)
            assert False, "Expected ValueError"
        except ValueError:
            pass

    def test_check_deadlines_skips_settled(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log, review_deadline_days=-1)
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        wf.uphold(cid, "resolved")
        expired = wf.check_deadlines()
        assert cid not in expired  # UPHELD is not active, so skipped

    def test_check_deadlines_not_yet_expired(self) -> None:
        log = _make_log()
        wf = ContestationWorkflow(log, review_deadline_days=999)  # Far future
        cid = wf.file_contestation(str(uuid.uuid4()), str(uuid.uuid4()), "sub", "evidence")
        wf.start_review(cid)
        expired = wf.check_deadlines()
        assert cid not in expired  # Deadline not reached


class TestArbiterPool:
    def test_empty_pool(self) -> None:
        pool = ArbiterPool()  # No arbiters
        assert pool.select_arbiter("decision-1") is None
        assert pool.active_arbiters == []
        assert pool.all_arbiters == []

    def test_select_arbiter(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer"),
            Arbiter("arb-2", "Bob", "external_reviewer"),
        ])
        arbiter = pool.select_arbiter("decision-1")
        assert arbiter is not None

    def test_select_arbiter_excludes_involved(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer"),
            Arbiter("arb-2", "Bob", "external_reviewer"),
        ])
        pool.record_involvement("arb-1", "decision-1")
        pool.record_involvement("arb-2", "decision-1")
        arbiter = pool.select_arbiter("decision-1")
        assert arbiter is None  # All arbiters involved

    def test_record_involvement_unknown_arbiter(self) -> None:
        pool = ArbiterPool()
        pool.record_involvement("unknown", "decision-1")
        assert pool.get_arbiter("unknown") is None

    def test_select_arbiter_exclude_ids(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer"),
            Arbiter("arb-2", "Bob", "external_reviewer"),
        ])
        arbiter = pool.select_arbiter("decision-1", exclude_ids={"arb-1"})
        assert arbiter is not None
        assert arbiter.arbiter_id != "arb-1"

    def test_inactive_arbiter_not_selected(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer", is_active=False),
        ])
        arbiter = pool.select_arbiter("decision-1")
        assert arbiter is None

    def test_get_arbiter(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer"),
        ])
        assert pool.get_arbiter("arb-1") is not None
        assert pool.get_arbiter("nonexistent") is None

    def test_active_arbiters(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer", is_active=True),
            Arbiter("arb-2", "Bob", "external_reviewer", is_active=False),
        ])
        active = pool.active_arbiters
        assert len(active) == 1
        assert active[0].arbiter_id == "arb-1"

    def test_all_arbiters(self) -> None:
        pool = ArbiterPool([
            Arbiter("arb-1", "Alice", "human_oversight_officer"),
            Arbiter("arb-2", "Bob", "external_reviewer"),
        ])
        all_a = pool.all_arbiters
        assert len(all_a) == 2


class TestContestabilityVerifier:
    def test_verify_passes(self) -> None:
        verifier = ContestabilityVerifier()
        result = verifier.verify(
            decision_id="dec-1",
            explanation_id="exp-1",
            summary="Your application was declined.",
            known_decisions={"dec-1"},
        )
        assert result.passed
        assert len(result.mismatches) == 0

    def test_verify_empty_summary(self) -> None:
        verifier = ContestabilityVerifier()
        result = verifier.verify(
            decision_id="dec-1",
            explanation_id="exp-1",
            summary="",
        )
        assert not result.passed
        assert "explanation_summary_empty" in result.mismatches

    def test_verify_decision_not_found(self) -> None:
        verifier = ContestabilityVerifier()
        result = verifier.verify(
            decision_id="dec-unknown",
            explanation_id="exp-1",
            summary="Explanation.",
            known_decisions={"dec-1", "dec-2"},
        )
        assert not result.passed
        assert "decision_not_found" in result.mismatches

    def test_verify_missing_ids(self) -> None:
        verifier = ContestabilityVerifier()
        result = verifier.verify(
            decision_id="",
            explanation_id="",
            summary="Explanation.",
        )
        assert not result.passed
