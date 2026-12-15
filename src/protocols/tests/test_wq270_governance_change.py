"""
test_wq270_governance_change.py — QA Tester pass for WQ-270.

Validates the governance change approval workflow implemented in
runtime/rule_engine/approval.py.

Success criteria covered:
  - Every rule has version history (each lifecycle transition is stored)
  - Every change has an approver and reason (ApprovalRecord fields populated)
  - Decisions can be traced to the rule version at time of execution
    (build_rule_gate_input_state includes rule_version_ref)
"""

from __future__ import annotations

import tempfile
import os
import pytest

from src.protocols.runtime.rule_engine.approval import (
    ApprovalRequest,
    ApprovalWorkflow,
    RuleApproverContext,
    build_rule_gate_input_state,
)
from src.protocols.runtime.rule_engine.lifecycle import RuleLifecycleState
from src.protocols.runtime.rule_engine.version_store import RuleVersionStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_store(tmp_path):
    """A RuleVersionStore backed by a temp file — no shared state between tests."""
    history_file = str(tmp_path / "rule_version_history.json")
    return RuleVersionStore(history_path=history_file)


@pytest.fixture()
def workflow(tmp_store):
    """ApprovalWorkflow with standard allowed-role sets."""
    return ApprovalWorkflow(
        store=tmp_store,
        allowed_approver_roles={"governance_officer", "policy_admin"},
        allowed_activator_roles={"release_manager", "governance_officer"},
    )


def _approver_ctx(
    actor_id: str = "officer-1",
    role: str = "governance_officer",
    status: str = "active",
) -> RuleApproverContext:
    return RuleApproverContext(
        actor_id=actor_id,
        authority_basis="granted",
        context_scope=role,
        revocation_status=status,
    )


def _request(
    rule_id: str = "GOV-R001",
    version: str = "1.0.0",
    from_state: str = "draft",
    to_state: str = "approved",
    requesting_actor_id: str = "author-1",
    reason: str = "Initial governance rule.",
) -> ApprovalRequest:
    return ApprovalRequest(
        rule_id=rule_id,
        version=version,
        from_state=from_state,
        to_state=to_state,
        requesting_actor_id=requesting_actor_id,
        requested_at="2026-04-12T00:00:00+00:00",
        reason=reason,
    )


# ---------------------------------------------------------------------------
# submit_draft
# ---------------------------------------------------------------------------

def test_submit_draft_creates_draft_entry(workflow, tmp_store):
    """submit_draft writes a DRAFT entry to the store."""
    entry = workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    assert entry.lifecycle_state == RuleLifecycleState.DRAFT
    history = tmp_store.get_history("GOV-R001")
    assert len(history) == 1
    assert history[0].lifecycle_state == RuleLifecycleState.DRAFT


def test_submit_draft_records_author(workflow, tmp_store):
    """submit_draft populates the author field on the version entry."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-99")
    history = tmp_store.get_history("GOV-R001")
    assert history[0].author == "author-99"


def test_submit_draft_no_authority_check_required(workflow):
    """Any caller may submit a draft — no PermissionError raised."""
    # No authority context required for draft submission
    entry = workflow.submit_draft("GOV-R002", "1.0.0")
    assert entry.lifecycle_state == RuleLifecycleState.DRAFT


# ---------------------------------------------------------------------------
# approve
# ---------------------------------------------------------------------------

def test_approve_transitions_draft_to_approved(workflow, tmp_store):
    """approve() writes an APPROVED entry after a DRAFT."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    req = _request()
    ctx = _approver_ctx()
    record = workflow.approve(req, ctx)

    assert record.decision == "approved"
    assert record.to_state == RuleLifecycleState.APPROVED.value

    history = tmp_store.get_history("GOV-R001")
    states = [e.lifecycle_state for e in history]
    assert RuleLifecycleState.APPROVED in states


def test_approve_record_carries_approver_and_reason(workflow):
    """ApprovalRecord must include approving_actor_id and reason."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    req = _request(reason="Compliance update Q2")
    ctx = _approver_ctx(actor_id="officer-7")
    record = workflow.approve(req, ctx)

    assert record.approving_actor_id == "officer-7"
    assert record.reason == "Compliance update Q2"


def test_approve_record_carries_approval_id(workflow):
    """ApprovalRecord must have a non-empty approval_id."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    record = workflow.approve(_request(), _approver_ctx())
    assert record.approval_id
    assert record.approval_id.startswith("apr_")


def test_approve_raises_permission_error_on_revoked_authority(workflow):
    """approve() must raise PermissionError when revocation_status != 'active'."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    ctx = _approver_ctx(status="revoked")
    with pytest.raises(PermissionError, match="revocation_status"):
        workflow.approve(_request(), ctx)


def test_approve_raises_permission_error_on_wrong_role(workflow):
    """approve() must raise PermissionError when context_scope not in allowed_approver_roles."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    ctx = _approver_ctx(role="intern")
    with pytest.raises(PermissionError, match="intern"):
        workflow.approve(_request(), ctx)


def test_approve_stores_approver_in_version_entry(workflow, tmp_store):
    """The version entry written during approve must carry approver identity."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    ctx = _approver_ctx(actor_id="officer-42")
    workflow.approve(_request(), ctx)

    history = tmp_store.get_history("GOV-R001")
    approved_entries = [e for e in history if e.lifecycle_state == RuleLifecycleState.APPROVED]
    assert len(approved_entries) == 1
    assert approved_entries[0].approver == "officer-42"
    assert approved_entries[0].decided_at is not None


# ---------------------------------------------------------------------------
# activate
# ---------------------------------------------------------------------------

def test_activate_transitions_approved_to_active(workflow, tmp_store):
    """activate() writes an ACTIVE entry after APPROVED."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    workflow.approve(_request(), _approver_ctx())
    req_act = _request(from_state="approved", to_state="active")
    ctx_act = _approver_ctx(role="release_manager")
    record = workflow.activate(req_act, ctx_act)

    assert record.decision == "activated"
    assert record.to_state == RuleLifecycleState.ACTIVE.value

    current = tmp_store.get_current_version("GOV-R001")
    assert current is not None
    assert current.lifecycle_state == RuleLifecycleState.ACTIVE


def test_activate_raises_permission_error_on_wrong_role(workflow):
    """activate() must raise PermissionError when context_scope not in allowed_activator_roles."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    workflow.approve(_request(), _approver_ctx())
    ctx = _approver_ctx(role="policy_admin")  # allowed to approve, not activate
    with pytest.raises(PermissionError):
        workflow.activate(_request(from_state="approved", to_state="active"), ctx)


def test_activate_raises_permission_error_on_revoked(workflow):
    """activate() must raise PermissionError when authority is revoked."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    workflow.approve(_request(), _approver_ctx())
    ctx = _approver_ctx(role="release_manager", status="pending_revocation")
    with pytest.raises(PermissionError):
        workflow.activate(_request(from_state="approved", to_state="active"), ctx)


# ---------------------------------------------------------------------------
# reject
# ---------------------------------------------------------------------------

def test_reject_does_not_advance_lifecycle(workflow, tmp_store):
    """reject() does not write a new version entry — state stays at DRAFT."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    ctx = _approver_ctx()
    record = workflow.reject(_request(), ctx)

    assert record.decision == "rejected"
    assert record.to_state == record.from_state  # state unchanged

    history = tmp_store.get_history("GOV-R001")
    # Only the DRAFT entry should exist — no APPROVED added on rejection
    assert all(e.lifecycle_state == RuleLifecycleState.DRAFT for e in history)


def test_reject_requires_active_authority(workflow):
    """reject() must raise PermissionError when revocation_status != 'active'."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    ctx = _approver_ctx(status="revoked")
    with pytest.raises(PermissionError):
        workflow.reject(_request(), ctx)


def test_reject_accepts_approver_roles(workflow):
    """Either approver or activator role may reject."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    ctx_approver = _approver_ctx(role="governance_officer")
    record = workflow.reject(_request(), ctx_approver)
    assert record.decision == "rejected"


def test_reject_accepts_activator_roles(workflow):
    """Activator roles may also reject."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    ctx_activator = _approver_ctx(role="release_manager")
    record = workflow.reject(_request(), ctx_activator)
    assert record.decision == "rejected"


# ---------------------------------------------------------------------------
# Version history (success criterion: every rule has version history)
# ---------------------------------------------------------------------------

def test_full_lifecycle_produces_three_history_entries(workflow, tmp_store):
    """DRAFT → APPROVED → ACTIVE writes three distinct version entries."""
    workflow.submit_draft("GOV-R001", "1.0.0", author_id="author-1")
    workflow.approve(_request(), _approver_ctx())
    workflow.activate(
        _request(from_state="approved", to_state="active"),
        _approver_ctx(role="release_manager"),
    )
    history = tmp_store.get_history("GOV-R001")
    assert len(history) == 3
    states = [e.lifecycle_state for e in history]
    assert RuleLifecycleState.DRAFT in states
    assert RuleLifecycleState.APPROVED in states
    assert RuleLifecycleState.ACTIVE in states


def test_version_history_distinct_rules_are_independent(workflow, tmp_store):
    """Different rule_ids maintain independent histories."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    workflow.submit_draft("GOV-R002", "1.0.0")
    assert len(tmp_store.get_history("GOV-R001")) == 1
    assert len(tmp_store.get_history("GOV-R002")) == 1


def test_to_dict_is_json_serialisable(workflow):
    """ApprovalRecord.to_dict() must return JSON-serialisable output."""
    import json
    workflow.submit_draft("GOV-R001", "1.0.0")
    record = workflow.approve(_request(), _approver_ctx())
    d = record.to_dict()
    # Must not raise
    json.dumps(d)
    assert d["decision"] == "approved"
    assert d["approving_actor_id"]
    assert d["reason"]


# ---------------------------------------------------------------------------
# build_rule_gate_input_state (decision traceable to rule version)
# ---------------------------------------------------------------------------

def test_rule_gate_input_state_includes_version_ref_when_active(workflow, tmp_store):
    """input_state carries rule_version_ref after a rule is activated."""
    workflow.submit_draft("GOV-R001", "1.0.0")
    workflow.approve(_request(), _approver_ctx())
    workflow.activate(
        _request(from_state="approved", to_state="active"),
        _approver_ctx(role="release_manager"),
    )
    input_state = build_rule_gate_input_state(
        gate_name="consent_gate",
        bind_point="pre_action",
        turn_number=3,
        rule_id="GOV-R001",
        store=tmp_store,
    )
    assert "rule_version_ref" in input_state
    assert input_state["rule_version_ref"]["rule_id"] == "GOV-R001"
    assert input_state["rule_version_ref"]["version"] == "1.0.0"
    assert input_state["rule_version_ref"]["lifecycle_state"] == RuleLifecycleState.ACTIVE.value


def test_rule_gate_input_state_omits_version_ref_when_no_active_version(tmp_store):
    """input_state omits rule_version_ref when no ACTIVE version exists."""
    input_state = build_rule_gate_input_state(
        gate_name="consent_gate",
        bind_point="pre_action",
        turn_number=1,
        rule_id="UNKNOWN-RULE",
        store=tmp_store,
    )
    assert "rule_version_ref" not in input_state
    assert input_state["gate_name"] == "consent_gate"
    assert input_state["turn_number"] == 1
