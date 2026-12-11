"""
test_wq288_approval_chain.py — QA Tester pass for WQ-288.

Validates ApprovalChainRecord emission in ChangeApprovalWorkflow.

Success criteria covered:
  - submit(), approve(), and reject() each call _emit_chain_record()
  - Events land in the log with event_type="governance_approval_chain_step"
  - Each emitted payload contains: decision_id, actor_id, role, step, timestamp
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.governance_change.approval_workflow import ChangeApprovalWorkflow
from src.protocols.runtime.governance_change.change_store import InMemoryChangeStore
from src.protocols.runtime.governance_change.schema import ChangeKind


# ---------------------------------------------------------------------------
# Minimal stub event log — records all appended events in memory
# ---------------------------------------------------------------------------


class _StubEventLog:
    def __init__(self):
        self.events: list[dict] = []

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        ai_system_id: str = "test-system",
    ) -> None:
        self.events.append({"event_type": event_type, "payload": payload})


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def event_log():
    return _StubEventLog()


@pytest.fixture()
def store():
    return InMemoryChangeStore()


@pytest.fixture()
def workflow(event_log, store):
    return ChangeApprovalWorkflow(event_log=event_log, change_store=store)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _chain_events(event_log: _StubEventLog) -> list[dict]:
    """Return only governance_approval_chain_step events."""
    return [
        e for e in event_log.events
        if e["event_type"] == "governance_approval_chain_step"
    ]


def _required_fields_present(payload: dict) -> None:
    for field in ("decision_id", "actor_id", "role", "step", "timestamp"):
        assert field in payload, f"missing field: {field!r}"
        assert payload[field], f"field must be non-empty: {field!r}"


# ---------------------------------------------------------------------------
# Tests — submit()
# ---------------------------------------------------------------------------


def test_submit_emits_chain_record(workflow, event_log):
    proposal = workflow.submit(
        kind=ChangeKind.rule_update,
        proposed_by="alice",
        justification="Fix rule",
        proposed_content={"rule": "v2"},
        rule_id="GOV-R001",
        actor_role="governance_submitter",
    )

    chain = _chain_events(event_log)
    assert len(chain) == 1, "submit() must emit exactly one chain record"

    payload = chain[0]["payload"]
    _required_fields_present(payload)
    assert payload["decision_id"] == proposal.proposal_id
    assert payload["step"] == "submit"
    assert payload["actor_id"] == "alice"
    assert payload["role"] == "governance_submitter"


# ---------------------------------------------------------------------------
# Tests — approve()
# ---------------------------------------------------------------------------


def test_approve_emits_chain_record(workflow, event_log):
    proposal = workflow.submit(
        kind=ChangeKind.rule_update,
        proposed_by="alice",
        justification="Fix rule",
        proposed_content={"rule": "v2"},
        rule_id="GOV-R001",
        actor_role="governance_submitter",
    )
    # Clear events so we can isolate approve() emission
    event_log.events.clear()

    workflow.approve(
        proposal_id=proposal.proposal_id,
        approved_by="bob",
        notes="LGTM",
        actor_role="governance_approver",
    )

    chain = _chain_events(event_log)
    assert len(chain) == 1, "approve() must emit exactly one chain record"

    payload = chain[0]["payload"]
    _required_fields_present(payload)
    assert payload["decision_id"] == proposal.proposal_id
    assert payload["step"] == "approve"
    assert payload["actor_id"] == "bob"
    assert payload["role"] == "governance_approver"


# ---------------------------------------------------------------------------
# Tests — reject()
# ---------------------------------------------------------------------------


def test_reject_emits_chain_record(workflow, event_log):
    proposal = workflow.submit(
        kind=ChangeKind.rule_update,
        proposed_by="alice",
        justification="Fix rule",
        proposed_content={"rule": "v2"},
        rule_id="GOV-R001",
        actor_role="governance_submitter",
    )
    event_log.events.clear()

    workflow.reject(
        proposal_id=proposal.proposal_id,
        approved_by="carol",
        notes="Not aligned",
        actor_role="governance_approver",
    )

    chain = _chain_events(event_log)
    assert len(chain) == 1, "reject() must emit exactly one chain record"

    payload = chain[0]["payload"]
    _required_fields_present(payload)
    assert payload["decision_id"] == proposal.proposal_id
    assert payload["step"] == "reject"
    assert payload["actor_id"] == "carol"
    assert payload["role"] == "governance_approver"


# ---------------------------------------------------------------------------
# Tests — full lifecycle produces three chain records
# ---------------------------------------------------------------------------


def test_full_lifecycle_chain_records_accumulate(event_log, store):
    """submit + approve on one proposal produces two chain records total."""
    wf = ChangeApprovalWorkflow(event_log=event_log, change_store=store)

    proposal = wf.submit(
        kind=ChangeKind.policy_update,
        proposed_by="alice",
        justification="Policy update",
        proposed_content={"policy": "v3"},
        policy_id="POL-001",
        actor_role="governance_submitter",
    )
    wf.approve(
        proposal_id=proposal.proposal_id,
        approved_by="bob",
        actor_role="governance_approver",
    )

    chain = _chain_events(event_log)
    assert len(chain) == 2
    steps = [e["payload"]["step"] for e in chain]
    assert steps == ["submit", "approve"]
