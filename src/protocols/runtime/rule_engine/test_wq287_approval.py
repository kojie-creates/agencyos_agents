"""
Unit tests for WQ-287: Governance Rule Lifecycle & Versioning

Covers:
- Approved transition (DRAFT → APPROVED → ACTIVE)
- Rejected transition (state unchanged)
- Unauthorized role rejection (PermissionError)
- Version store entry shape after approval
- RuleVersionEntry backward compatibility (old entries without approver/decided_at)
- seed_version_store populates approver and decided_at
- build_rule_gate_input_state includes rule_version_ref for ACTIVE rules
"""

from __future__ import annotations

import os
import tempfile

import pytest

from src.protocols.runtime.rule_engine.lifecycle import RuleLifecycleState, LifecycleTransitionError
from src.protocols.runtime.rule_engine.version_store import RuleVersionEntry, RuleVersionStore
from src.protocols.runtime.rule_engine.approval import (
    ApprovalRequest,
    ApprovalRecord,
    ApprovalWorkflow,
    RuleApproverContext,
    build_rule_gate_input_state,
)
from src.protocols.runtime.rule_engine.registry import seed_version_store


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_store() -> RuleVersionStore:
    """Return an in-memory (temp-file-backed) RuleVersionStore for testing."""
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    os.unlink(tmp.name)  # Let store create it fresh
    return RuleVersionStore(history_path=tmp.name)


def make_workflow(
    store: RuleVersionStore,
    approver_roles: set[str] | None = None,
    activator_roles: set[str] | None = None,
) -> ApprovalWorkflow:
    return ApprovalWorkflow(
        store=store,
        allowed_approver_roles=approver_roles or {"governance_admin", "rule_owner"},
        allowed_activator_roles=activator_roles or {"governance_admin"},
    )


def make_approver_context(
    actor_id: str = "actor_001",
    context_scope: str = "governance_admin",
    revocation_status: str = "active",
) -> RuleApproverContext:
    return RuleApproverContext(
        actor_id=actor_id,
        authority_basis="granted",
        context_scope=context_scope,
        revocation_status=revocation_status,
    )


def make_request(
    rule_id: str = "GOV-R001",
    version: str = "2.0.0",
    from_state: str = RuleLifecycleState.DRAFT.value,
    to_state: str = RuleLifecycleState.APPROVED.value,
    requesting_actor_id: str = "author_001",
    reason: str = "New rule version",
) -> ApprovalRequest:
    from datetime import datetime, timezone
    return ApprovalRequest(
        rule_id=rule_id,
        version=version,
        from_state=from_state,
        to_state=to_state,
        requesting_actor_id=requesting_actor_id,
        requested_at=datetime.now(timezone.utc).isoformat(),
        reason=reason,
    )


# ---------------------------------------------------------------------------
# Tests: RuleVersionEntry backward compatibility
# ---------------------------------------------------------------------------

class TestRuleVersionEntryBackwardCompatibility:
    def test_entry_without_approver_and_decided_at_loads(self):
        """Existing entries without approver/decided_at must still deserialise cleanly."""
        from src.protocols.runtime.rule_engine.version_store import _entry_from_dict
        d = {
            "rule_id": "GOV-R001",
            "version": "1.0.0",
            "lifecycle_state": "ACTIVE",
            "timestamp": "2026-04-11T00:00:00+00:00",
            "author": None,
        }
        entry = _entry_from_dict(d)
        assert entry.rule_id == "GOV-R001"
        assert entry.approver is None
        assert entry.decided_at is None

    def test_entry_with_approver_and_decided_at_loads(self):
        from src.protocols.runtime.rule_engine.version_store import _entry_from_dict
        d = {
            "rule_id": "GOV-R002",
            "version": "1.0.0",
            "lifecycle_state": "APPROVED",
            "timestamp": "2026-04-12T00:00:00+00:00",
            "author": "author_x",
            "approver": "approver_y",
            "decided_at": "2026-04-12T01:00:00+00:00",
        }
        entry = _entry_from_dict(d)
        assert entry.approver == "approver_y"
        assert entry.decided_at == "2026-04-12T01:00:00+00:00"


# ---------------------------------------------------------------------------
# Tests: seed_version_store
# ---------------------------------------------------------------------------

class TestSeedVersionStore:
    def test_seed_populates_approver_and_decided_at(self):
        store = make_store()
        seed_version_store(store)
        for rule_id in ["GOV-R001", "GOV-R002", "GOV-R003"]:
            history = store.get_history(rule_id)
            assert len(history) >= 1
            entry = history[0]
            assert entry.approver == "system_seed", f"{rule_id} missing approver"
            assert entry.decided_at is not None, f"{rule_id} missing decided_at"

    def test_seed_is_idempotent(self):
        store = make_store()
        seed_version_store(store)
        seed_version_store(store)
        history = store.get_history("GOV-R001")
        assert len(history) == 1


# ---------------------------------------------------------------------------
# Tests: submit_draft
# ---------------------------------------------------------------------------

class TestSubmitDraft:
    def test_submit_draft_creates_draft_entry(self):
        store = make_store()
        wf = make_workflow(store)
        entry = wf.submit_draft("GOV-NEW-001", "1.0.0", author_id="author_001")
        assert entry.lifecycle_state == RuleLifecycleState.DRAFT
        assert entry.author == "author_001"
        assert entry.approver is None
        assert entry.decided_at is None
        history = store.get_history("GOV-NEW-001")
        assert len(history) == 1

    def test_submit_draft_without_author(self):
        store = make_store()
        wf = make_workflow(store)
        entry = wf.submit_draft("GOV-NEW-002", "1.0.0")
        assert entry.author is None


# ---------------------------------------------------------------------------
# Tests: approve
# ---------------------------------------------------------------------------

class TestApprove:
    def test_approve_transitions_draft_to_approved(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R010", "2.0.0", author_id="author_001")
        request = make_request(rule_id="GOV-R010", version="2.0.0")
        ctx = make_approver_context()
        record = wf.approve(request, ctx)

        assert isinstance(record, ApprovalRecord)
        assert record.decision == "approved"
        assert record.rule_id == "GOV-R010"
        assert record.version == "2.0.0"
        assert record.approving_actor_id == "actor_001"
        assert record.approval_id.startswith("apr_")

    def test_approve_writes_approved_entry_to_store(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R011", "2.0.0", author_id="author_001")
        request = make_request(rule_id="GOV-R011", version="2.0.0")
        ctx = make_approver_context(actor_id="approver_x")
        wf.approve(request, ctx)

        history = store.get_history("GOV-R011")
        approved_entries = [e for e in history if e.lifecycle_state == RuleLifecycleState.APPROVED]
        assert len(approved_entries) == 1
        ae = approved_entries[0]
        assert ae.approver == "approver_x"
        assert ae.decided_at is not None
        assert ae.author == "author_001"

    def test_approve_raises_on_revoked_authority(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R012", "2.0.0")
        request = make_request(rule_id="GOV-R012", version="2.0.0")
        ctx = make_approver_context(revocation_status="revoked")
        with pytest.raises(PermissionError, match="not active"):
            wf.approve(request, ctx)

    def test_approve_raises_on_wrong_role(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R013", "2.0.0")
        request = make_request(rule_id="GOV-R013", version="2.0.0")
        ctx = make_approver_context(context_scope="random_role")
        with pytest.raises(PermissionError, match="not authorised"):
            wf.approve(request, ctx)


# ---------------------------------------------------------------------------
# Tests: activate
# ---------------------------------------------------------------------------

class TestActivate:
    def _setup_approved(self, rule_id: str = "GOV-R020") -> tuple[RuleVersionStore, ApprovalWorkflow]:
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft(rule_id, "2.0.0", author_id="author_001")
        request = make_request(rule_id=rule_id, version="2.0.0")
        ctx = make_approver_context()
        wf.approve(request, ctx)
        return store, wf

    def test_activate_transitions_approved_to_active(self):
        store, wf = self._setup_approved("GOV-R020")
        request = make_request(
            rule_id="GOV-R020",
            version="2.0.0",
            from_state=RuleLifecycleState.APPROVED.value,
            to_state=RuleLifecycleState.ACTIVE.value,
        )
        ctx = make_approver_context(actor_id="activator_001")
        record = wf.activate(request, ctx)

        assert record.decision == "activated"
        assert record.approving_actor_id == "activator_001"

    def test_activate_writes_active_entry_to_store(self):
        store, wf = self._setup_approved("GOV-R021")
        request = make_request(
            rule_id="GOV-R021",
            version="2.0.0",
            from_state=RuleLifecycleState.APPROVED.value,
            to_state=RuleLifecycleState.ACTIVE.value,
        )
        ctx = make_approver_context(actor_id="activator_002")
        wf.activate(request, ctx)

        active = store.get_current_version("GOV-R021")
        assert active is not None
        assert active.lifecycle_state == RuleLifecycleState.ACTIVE
        assert active.approver == "activator_002"
        assert active.decided_at is not None

    def test_activate_raises_on_wrong_role(self):
        store, wf = self._setup_approved("GOV-R022")
        request = make_request(
            rule_id="GOV-R022",
            version="2.0.0",
            from_state=RuleLifecycleState.APPROVED.value,
            to_state=RuleLifecycleState.ACTIVE.value,
        )
        # rule_owner can approve but cannot activate
        ctx = make_approver_context(context_scope="rule_owner")
        with pytest.raises(PermissionError, match="not authorised"):
            wf.activate(request, ctx)


# ---------------------------------------------------------------------------
# Tests: reject
# ---------------------------------------------------------------------------

class TestReject:
    def test_reject_returns_rejected_record(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R030", "2.0.0")
        request = make_request(rule_id="GOV-R030", version="2.0.0")
        ctx = make_approver_context(actor_id="rejector_001")
        record = wf.reject(request, ctx)

        assert record.decision == "rejected"
        assert record.approving_actor_id == "rejector_001"
        assert record.from_state == record.to_state  # state unchanged

    def test_reject_does_not_advance_lifecycle_state(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R031", "2.0.0")
        request = make_request(rule_id="GOV-R031", version="2.0.0")
        ctx = make_approver_context()
        wf.reject(request, ctx)

        history = store.get_history("GOV-R031")
        # Only the DRAFT entry should exist — reject does not write a new entry
        assert len(history) == 1
        assert history[0].lifecycle_state == RuleLifecycleState.DRAFT

    def test_reject_raises_on_revoked_authority(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R032", "2.0.0")
        request = make_request(rule_id="GOV-R032", version="2.0.0")
        ctx = make_approver_context(revocation_status="revoked")
        with pytest.raises(PermissionError, match="not active"):
            wf.reject(request, ctx)


# ---------------------------------------------------------------------------
# Tests: Full DRAFT → APPROVED → ACTIVE pipeline
# ---------------------------------------------------------------------------

class TestFullPipeline:
    def test_full_lifecycle_transitions(self):
        store = make_store()
        wf = make_workflow(store)

        # Submit DRAFT
        wf.submit_draft("GOV-R040", "3.0.0", author_id="author_x")

        # DRAFT → APPROVED
        approve_req = make_request(rule_id="GOV-R040", version="3.0.0")
        approver_ctx = make_approver_context(actor_id="approver_y")
        approve_record = wf.approve(approve_req, approver_ctx)
        assert approve_record.decision == "approved"

        # APPROVED → ACTIVE
        activate_req = make_request(
            rule_id="GOV-R040",
            version="3.0.0",
            from_state=RuleLifecycleState.APPROVED.value,
            to_state=RuleLifecycleState.ACTIVE.value,
        )
        activator_ctx = make_approver_context(actor_id="activator_z")
        activate_record = wf.activate(activate_req, activator_ctx)
        assert activate_record.decision == "activated"

        # Version store reflects ACTIVE
        active = store.get_current_version("GOV-R040")
        assert active is not None
        assert active.lifecycle_state == RuleLifecycleState.ACTIVE
        assert active.approver == "activator_z"

        # History has DRAFT, APPROVED, ACTIVE entries
        history = store.get_history("GOV-R040")
        states = [e.lifecycle_state for e in history]
        assert RuleLifecycleState.DRAFT in states
        assert RuleLifecycleState.APPROVED in states
        assert RuleLifecycleState.ACTIVE in states


# ---------------------------------------------------------------------------
# Tests: build_rule_gate_input_state
# ---------------------------------------------------------------------------

class TestBuildRuleGateInputState:
    def test_includes_rule_version_ref_when_active(self):
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R050", "1.0.0")
        approve_req = make_request(rule_id="GOV-R050", version="1.0.0")
        wf.approve(approve_req, make_approver_context())
        activate_req = make_request(
            rule_id="GOV-R050",
            version="1.0.0",
            from_state=RuleLifecycleState.APPROVED.value,
            to_state=RuleLifecycleState.ACTIVE.value,
        )
        wf.activate(activate_req, make_approver_context())

        input_state = build_rule_gate_input_state(
            gate_name="provenance_check",
            bind_point="step_entry",
            turn_number=5,
            rule_id="GOV-R050",
            store=store,
        )
        assert input_state["gate_name"] == "provenance_check"
        assert input_state["bind_point"] == "step_entry"
        assert input_state["turn_number"] == 5
        assert "rule_version_ref" in input_state
        ref = input_state["rule_version_ref"]
        assert ref["rule_id"] == "GOV-R050"
        assert ref["version"] == "1.0.0"
        assert ref["lifecycle_state"] == "ACTIVE"

    def test_omits_rule_version_ref_when_no_active_version(self):
        store = make_store()
        input_state = build_rule_gate_input_state(
            gate_name="provenance_check",
            bind_point="step_entry",
            turn_number=1,
            rule_id="GOV-R-NONEXISTENT",
            store=store,
        )
        assert "rule_version_ref" not in input_state

    def test_baseline_fields_always_present(self):
        store = make_store()
        input_state = build_rule_gate_input_state(
            gate_name="my_gate",
            bind_point="my_bind",
            turn_number=0,
            rule_id="GOV-R-NONEXISTENT",
            store=store,
        )
        assert "gate_name" in input_state
        assert "bind_point" in input_state
        assert "turn_number" in input_state


# ---------------------------------------------------------------------------
# Tests: ApprovalRecord.to_dict
# ---------------------------------------------------------------------------

class TestApprovalRecordSerialization:
    def test_to_dict_is_json_serializable(self):
        import json
        store = make_store()
        wf = make_workflow(store)
        wf.submit_draft("GOV-R060", "1.0.0")
        request = make_request(rule_id="GOV-R060", version="1.0.0")
        ctx = make_approver_context()
        record = wf.approve(request, ctx)
        d = record.to_dict()
        # Must not raise
        serialized = json.dumps(d)
        assert "approval_id" in serialized
        assert "approved" in serialized
