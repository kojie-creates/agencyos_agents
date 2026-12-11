from __future__ import annotations
import pytest
from src.protocols.runtime.rule_engine.lifecycle import RuleLifecycleState
from src.protocols.runtime.rule_engine.version_store import RuleVersionStore
from src.protocols.runtime.rule_engine.approval import ApprovalRequest, ApprovalRecord, ApprovalWorkflow, RuleApproverContext, build_rule_gate_input_state


@pytest.fixture()
def store(tmp_path):
    return RuleVersionStore(history_path=str(tmp_path / "rule_version_history.json"))


@pytest.fixture()
def workflow(store):
    return ApprovalWorkflow(
        store=store,
        allowed_approver_roles={"governance_admin", "rule_owner"},
        allowed_activator_roles={"governance_admin"},
    )


def _ctx(actor_id="approver-1", role="governance_admin", revoked=False):
    return RuleApproverContext(
        actor_id=actor_id, authority_basis="granted",
        context_scope=role,
        revocation_status="revoked" if revoked else "active",
    )


def _req(rule_id="TEST-R001", version="2.0.0", from_state="DRAFT", to_state="APPROVED", requester="author-1"):
    return ApprovalRequest(
        rule_id=rule_id, version=version,
        from_state=from_state, to_state=to_state,
        requesting_actor_id=requester,
        requested_at="2026-04-12T10:00:00+00:00",
        reason="test",
    )


class TestApproveTransition:
    def test_returns_approved_record(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        record = workflow.approve(_req(), _ctx())
        assert isinstance(record, ApprovalRecord)
        assert record.decision == "approved"
        assert record.approval_id.startswith("apr_")
        assert record.approving_actor_id == "approver-1"

    def test_writes_approved_entry_with_approver(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx(actor_id="appr-42"))
        history = store.get_history("TEST-R001")
        approved = [e for e in history if e.lifecycle_state == RuleLifecycleState.APPROVED]
        assert len(approved) == 1
        assert approved[0].approver == "appr-42"
        assert approved[0].decided_at is not None


class TestActivateTransition:
    def test_returns_activated_record(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx())
        record = workflow.activate(_req(from_state="APPROVED", to_state="ACTIVE"), _ctx(actor_id="act-1"))
        assert record.decision == "activated"
        assert record.to_state == "ACTIVE"
        assert record.approving_actor_id == "act-1"

    def test_rule_is_current_after_activation(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx())
        workflow.activate(_req(from_state="APPROVED", to_state="ACTIVE"), _ctx(actor_id="act-1"))
        current = store.get_current_version("TEST-R001")
        assert current is not None
        assert current.lifecycle_state == RuleLifecycleState.ACTIVE
        assert current.approver == "act-1"


class TestRejectTransition:
    def test_returns_rejected_record(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        record = workflow.reject(_req(), _ctx())
        assert record.decision == "rejected"
        assert record.from_state == record.to_state

    def test_does_not_write_new_entry(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        before = len(store.get_history("TEST-R001"))
        workflow.reject(_req(), _ctx())
        assert len(store.get_history("TEST-R001")) == before

    def test_rule_owner_may_reject(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        record = workflow.reject(_req(), _ctx(role="rule_owner"))
        assert record.decision == "rejected"


class TestUnauthorizedRole:
    def test_approve_rejects_unknown_role(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        with pytest.raises(PermissionError) as exc:
            workflow.approve(_req(), _ctx(role="viewer"))
        assert "viewer" in str(exc.value)
        assert "approve" in str(exc.value)

    def test_activate_rejects_rule_owner(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx())
        with pytest.raises(PermissionError) as exc:
            workflow.activate(_req(from_state="APPROVED", to_state="ACTIVE"), _ctx(role="rule_owner"))
        assert "rule_owner" in str(exc.value)


class TestRevokedAuthority:
    def test_approve_blocked_when_revoked(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        with pytest.raises(PermissionError) as exc:
            workflow.approve(_req(), _ctx(revoked=True))
        assert "not active" in str(exc.value)

    def test_activate_blocked_when_pending(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx())
        ctx = RuleApproverContext(actor_id="x", authority_basis="granted",
                                  context_scope="governance_admin",
                                  revocation_status="pending_revocation")
        with pytest.raises(PermissionError) as exc:
            workflow.activate(_req(from_state="APPROVED", to_state="ACTIVE"), ctx)
        assert "not active" in str(exc.value)


class TestVersionEntryShape:
    def test_approved_has_approver_and_decided_at(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx(actor_id="appr-42"))
        history = store.get_history("TEST-R001")
        approved = next(e for e in history if e.lifecycle_state == RuleLifecycleState.APPROVED)
        assert approved.approver == "appr-42"
        assert approved.decided_at is not None

    def test_draft_has_no_approver(self, workflow, store):
        entry = workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        assert entry.approver is None
        assert entry.decided_at is None

    def test_active_has_approver_and_decided_at(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx())
        workflow.activate(_req(from_state="APPROVED", to_state="ACTIVE"), _ctx(actor_id="act-99"))
        current = store.get_current_version("TEST-R001")
        assert current.approver == "act-99"
        assert current.decided_at is not None


class TestRuleVersionRef:
    def test_ref_present_when_active_exists(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        workflow.approve(_req(), _ctx())
        workflow.activate(_req(from_state="APPROVED", to_state="ACTIVE"), _ctx(actor_id="act-1"))
        inp = build_rule_gate_input_state("g", "bp", 3, "TEST-R001", store)
        assert "rule_version_ref" in inp
        ref = inp["rule_version_ref"]
        assert ref["rule_id"] == "TEST-R001"
        assert ref["version"] == "2.0.0"
        assert ref["lifecycle_state"] == "ACTIVE"

    def test_baseline_fields_always_present(self, store):
        inp = build_rule_gate_input_state("my_gate", "entry", 1, "NONE", store)
        assert inp["gate_name"] == "my_gate"
        assert inp["bind_point"] == "entry"
        assert inp["turn_number"] == 1

    def test_ref_absent_when_no_active_version(self, store):
        inp = build_rule_gate_input_state("g", "bp", 0, "NONE", store)
        assert "rule_version_ref" not in inp


class TestApprovalRecordToDict:
    def test_has_all_required_keys(self, workflow, store):
        workflow.submit_draft("TEST-R001", "2.0.0", author_id="author-1")
        record = workflow.approve(_req(), _ctx())
        d = record.to_dict()
        required = {"approval_id", "rule_id", "version", "from_state", "to_state",
                    "requesting_actor_id", "approving_actor_id", "requested_at",
                    "decided_at", "decision", "reason"}
        assert required.issubset(d.keys())
        assert d["approval_id"].startswith("apr_")


class TestFullHappyPath:
    def test_draft_to_approved_to_active(self, workflow, store):
        workflow.submit_draft("FULL-R001", "1.0.0", author_id="user-a")
        approve_record = workflow.approve(
            ApprovalRequest(rule_id="FULL-R001", version="1.0.0",
                            from_state="DRAFT", to_state="APPROVED",
                            requesting_actor_id="user-a",
                            requested_at="2026-04-12T10:00:00+00:00",
                            reason="Ready"),
            _ctx(actor_id="approver-a", role="rule_owner"),
        )
        assert approve_record.decision == "approved"
        activate_record = workflow.activate(
            ApprovalRequest(rule_id="FULL-R001", version="1.0.0",
                            from_state="APPROVED", to_state="ACTIVE",
                            requesting_actor_id="user-a",
                            requested_at="2026-04-12T10:05:00+00:00",
                            reason="Activating"),
            _ctx(actor_id="activator-b"),
        )
        assert activate_record.decision == "activated"
        current = store.get_current_version("FULL-R001")
        assert current.lifecycle_state == RuleLifecycleState.ACTIVE
        assert current.approver == "activator-b"
        states = [e.lifecycle_state.value for e in store.get_history("FULL-R001")]
        assert states == ["DRAFT", "APPROVED", "ACTIVE"]
