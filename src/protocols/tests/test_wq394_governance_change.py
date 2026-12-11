"""
test_wq394_governance_change.py — Engineering test pass for WQ-394.

Validates InMemoryChangeStore and ChangeApprovalWorkflow implementations.

Coverage:
  - Submit a proposal -> returns proposal with a proposal_id
  - Approve a proposal -> returns VersionedChange
  - Reject a proposal -> cannot be re-decided
  - Approve with empty approved_by -> raises ValueError
  - list_pending returns only undecided proposals
  - get_changes_for_rule returns only changes for that rule_id
"""

from __future__ import annotations

import tempfile
import os

import pytest

from src.protocols.runtime.governance_change import (
    InMemoryChangeStore,
    ChangeApprovalWorkflow,
    ChangeKind,
    ApprovalStatus,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _SpyLog:
    """
    Spy wrapping a real ImmutableEventLog instance.

    Delegates every append_event() call to a real ImmutableEventLog backed by a
    temporary file so the full interface contract is exercised. Also records
    each call for in-test assertions.
    """

    def __init__(self, log_path: str):
        self._inner = ImmutableEventLog(log_path)
        self.calls: list[dict] = []

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        event_id: str | None = None,
        *,
        ai_system_id: str = "test-system",
    ) -> str:
        self.calls.append(
            {
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": sequence,
                "event_type": event_type,
                "payload": payload,
            }
        )
        return self._inner.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            event_id=event_id,
        )

    # Convenience alias used by existing assertion helpers (e.g. event_log.events)
    @property
    def events(self) -> list[dict]:
        return self.calls


@pytest.fixture()
def store():
    return InMemoryChangeStore()


@pytest.fixture()
def event_log(tmp_path):
    return _SpyLog(str(tmp_path / "test_events.jsonl"))


@pytest.fixture()
def workflow(store, event_log):
    return ChangeApprovalWorkflow(event_log=event_log, change_store=store)


def _submit(workflow, rule_id="GOV-R001"):
    return workflow.submit(
        kind=ChangeKind.rule_update,
        proposed_by="actor-1",
        justification="Test justification",
        proposed_content={"field": "value"},
        rule_id=rule_id,
    )


# ---------------------------------------------------------------------------
# submit
# ---------------------------------------------------------------------------


def test_submit_returns_proposal_with_id(workflow):
    """submit() returns a ChangeProposal with a non-empty proposal_id."""
    proposal = _submit(workflow)
    assert proposal.proposal_id
    assert len(proposal.proposal_id) == 36  # UUID4 format


def test_submit_stores_proposal(workflow, store):
    """submit() stores the proposal so get_proposal can retrieve it."""
    proposal = _submit(workflow)
    retrieved = store.get_proposal(proposal.proposal_id)
    assert retrieved is not None
    assert retrieved.proposal_id == proposal.proposal_id


def test_submit_emits_event(workflow, event_log):
    """submit() emits governance_change_submitted event."""
    _submit(workflow)
    assert any(e["event_type"] == "governance_change_submitted" for e in event_log.events)


def test_submit_raises_on_empty_proposed_by(workflow):
    """submit() raises ValueError when proposed_by is empty."""
    with pytest.raises(ValueError, match="proposed_by"):
        workflow.submit(
            kind=ChangeKind.rule_update,
            proposed_by="",
            justification="reason",
            proposed_content={},
            rule_id="GOV-R001",
        )


def test_submit_raises_on_empty_justification(workflow):
    """submit() raises ValueError when justification is empty."""
    with pytest.raises(ValueError, match="justification"):
        workflow.submit(
            kind=ChangeKind.rule_update,
            proposed_by="actor-1",
            justification="",
            proposed_content={},
            rule_id="GOV-R001",
        )


def test_submit_raises_when_no_rule_or_policy(workflow):
    """submit() raises ValueError when both rule_id and policy_id are None."""
    with pytest.raises(ValueError):
        workflow.submit(
            kind=ChangeKind.rule_update,
            proposed_by="actor-1",
            justification="reason",
            proposed_content={},
        )


# ---------------------------------------------------------------------------
# approve
# ---------------------------------------------------------------------------


def test_approve_returns_versioned_change(workflow):
    """approve() returns a VersionedChange with a non-empty change_id."""
    proposal = _submit(workflow)
    vc = workflow.approve(proposal.proposal_id, approved_by="approver-1")
    assert vc.change_id
    assert vc.proposal.proposal_id == proposal.proposal_id
    assert vc.approval.status == ApprovalStatus.approved
    assert vc.approval.approved_by == "approver-1"


def test_approve_emits_event(workflow, event_log):
    """approve() emits governance_change_approved event."""
    proposal = _submit(workflow)
    workflow.approve(proposal.proposal_id, approved_by="approver-1")
    assert any(e["event_type"] == "governance_change_approved" for e in event_log.events)


def test_approve_version_tag_is_set(workflow):
    """approve() sets a non-empty version_tag on the VersionedChange."""
    proposal = _submit(workflow)
    vc = workflow.approve(proposal.proposal_id, approved_by="approver-1")
    assert vc.version_tag
    # Tag includes rule_id segment
    assert "GOV-R001" in vc.version_tag


def test_approve_with_empty_approved_by_raises(workflow):
    """approve() raises ValueError when approved_by is empty."""
    proposal = _submit(workflow)
    with pytest.raises(ValueError, match="approved_by"):
        workflow.approve(proposal.proposal_id, approved_by="")


def test_approve_unknown_proposal_raises(workflow):
    """approve() raises ValueError for unknown proposal_id."""
    with pytest.raises(ValueError, match="not found"):
        workflow.approve("nonexistent-id", approved_by="approver-1")


def test_approve_already_approved_raises(workflow):
    """approve() raises ValueError when proposal is already approved."""
    proposal = _submit(workflow)
    workflow.approve(proposal.proposal_id, approved_by="approver-1")
    with pytest.raises(ValueError, match="already decided"):
        workflow.approve(proposal.proposal_id, approved_by="approver-2")


# ---------------------------------------------------------------------------
# reject
# ---------------------------------------------------------------------------


def test_reject_returns_change_approval_with_rejected_status(workflow):
    """reject() returns a ChangeApproval with status=rejected."""
    proposal = _submit(workflow)
    approval = workflow.reject(proposal.proposal_id, approved_by="rejector-1")
    assert approval.status == ApprovalStatus.rejected
    assert approval.proposal_id == proposal.proposal_id


def test_reject_emits_event(workflow, event_log):
    """reject() emits governance_change_rejected event."""
    proposal = _submit(workflow)
    workflow.reject(proposal.proposal_id, approved_by="rejector-1")
    assert any(e["event_type"] == "governance_change_rejected" for e in event_log.events)


def test_reject_then_approve_raises(workflow):
    """Cannot approve a proposal that has already been rejected."""
    proposal = _submit(workflow)
    workflow.reject(proposal.proposal_id, approved_by="rejector-1")
    with pytest.raises(ValueError, match="already decided"):
        workflow.approve(proposal.proposal_id, approved_by="approver-1")


def test_reject_then_reject_again_raises(workflow):
    """Cannot reject a proposal that has already been rejected."""
    proposal = _submit(workflow)
    workflow.reject(proposal.proposal_id, approved_by="rejector-1")
    with pytest.raises(ValueError, match="already decided"):
        workflow.reject(proposal.proposal_id, approved_by="rejector-2")


def test_reject_with_empty_approved_by_raises(workflow):
    """reject() raises ValueError when approved_by is empty."""
    proposal = _submit(workflow)
    with pytest.raises(ValueError, match="approved_by"):
        workflow.reject(proposal.proposal_id, approved_by="")


# ---------------------------------------------------------------------------
# list_pending
# ---------------------------------------------------------------------------


def test_list_pending_returns_only_undecided(workflow, store):
    """list_pending() excludes proposals that have been approved or rejected."""
    p1 = _submit(workflow, rule_id="GOV-R001")
    p2 = _submit(workflow, rule_id="GOV-R002")
    p3 = _submit(workflow, rule_id="GOV-R003")

    workflow.approve(p1.proposal_id, approved_by="approver-1")
    workflow.reject(p2.proposal_id, approved_by="rejector-1")

    pending = store.list_pending()
    pending_ids = {p.proposal_id for p in pending}
    assert p3.proposal_id in pending_ids
    assert p1.proposal_id not in pending_ids
    assert p2.proposal_id not in pending_ids


def test_list_pending_empty_initially(store):
    """list_pending() returns empty list when no proposals submitted."""
    assert store.list_pending() == []


def test_list_pending_all_pending_when_none_decided(workflow, store):
    """list_pending() returns all proposals when none have been decided."""
    p1 = _submit(workflow, rule_id="GOV-R001")
    p2 = _submit(workflow, rule_id="GOV-R002")
    pending_ids = {p.proposal_id for p in store.list_pending()}
    assert p1.proposal_id in pending_ids
    assert p2.proposal_id in pending_ids


# ---------------------------------------------------------------------------
# get_changes_for_rule
# ---------------------------------------------------------------------------


def test_get_changes_for_rule_returns_only_matching_rule(workflow, store):
    """get_changes_for_rule() returns only changes for the specified rule_id."""
    p1 = _submit(workflow, rule_id="GOV-R001")
    p2 = _submit(workflow, rule_id="GOV-R002")
    p3 = _submit(workflow, rule_id="GOV-R001")

    workflow.approve(p1.proposal_id, approved_by="approver-1")
    workflow.approve(p2.proposal_id, approved_by="approver-1")
    workflow.approve(p3.proposal_id, approved_by="approver-1")

    changes_r001 = store.get_changes_for_rule("GOV-R001")
    changes_r002 = store.get_changes_for_rule("GOV-R002")

    assert len(changes_r001) == 2
    assert len(changes_r002) == 1
    assert all(c.proposal.rule_id == "GOV-R001" for c in changes_r001)
    assert all(c.proposal.rule_id == "GOV-R002" for c in changes_r002)


def test_get_changes_for_rule_empty_when_no_changes(store):
    """get_changes_for_rule() returns empty list for unknown rule_id."""
    assert store.get_changes_for_rule("GOV-UNKNOWN") == []


def test_get_changes_for_rule_rejected_not_included(workflow, store):
    """Rejected proposals do not produce VersionedChange records."""
    p = _submit(workflow, rule_id="GOV-R001")
    workflow.reject(p.proposal_id, approved_by="rejector-1")
    assert store.get_changes_for_rule("GOV-R001") == []


# ---------------------------------------------------------------------------
# _emit fire-and-forget — log failure must not propagate
# ---------------------------------------------------------------------------


def test_emit_does_not_raise_on_log_failure(store):
    """_emit silences exceptions from event_log.append_event()."""

    class _BrokenLog:
        def append_event(self, trace_id, turn_number, sequence, event_type, payload, event_id=None, *, ai_system_id: str = "test-system"):
            raise RuntimeError("disk full")

    workflow = ChangeApprovalWorkflow(event_log=_BrokenLog(), change_store=store)
    # Should not raise even though the log always fails
    proposal = workflow.submit(
        kind=ChangeKind.rule_update,
        proposed_by="actor-1",
        justification="reason",
        proposed_content={},
        rule_id="GOV-R001",
    )
    # approve should also not raise due to log failure
    vc = workflow.approve(proposal.proposal_id, approved_by="approver-1")
    assert vc.change_id
