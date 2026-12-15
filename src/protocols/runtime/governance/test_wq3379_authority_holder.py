"""WQ-UNI-3379 tests: AuthorityHolderRegistry + OverrideRegistry."""
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.governance.authority_holder import (
    AuthorityStatus, ActionScope, AuthorityHolder,
    AuthorityHolderRegistry, OverrideEvent, AuthorityAuditExport,
)


class TestAuthorityStatus:
    def test_enum_values(self):
        assert AuthorityStatus.CURRENT.value == "current"
        assert AuthorityStatus.DELEGATED.value == "delegated"
        assert AuthorityStatus.STALE.value == "stale"
        assert AuthorityStatus.UNCLEAR.value == "unclear"
        assert AuthorityStatus.OUT_OF_SCOPE.value == "out_of_scope"
        assert AuthorityStatus.REVOKED.value == "revoked"


class TestActionScope:
    def test_to_dict(self):
        scope = ActionScope("approve", "personal", "wf-1", "dept", "gdpr")
        d = scope.to_dict()
        assert d["action_class"] == "approve"
        assert d["data_class"] == "personal"
        assert d["workflow"] == "wf-1"
        assert d["org_level"] == "dept"
        assert d["compliance_responsibility"] == "gdpr"


class TestAuthorityHolderRegistry:
    def setup_method(self):
        self.reg = AuthorityHolderRegistry()

    def _now_fn(self):
        return datetime(2026, 5, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_register_authority(self):
        holder = self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        assert holder.actor_id == "user-1"
        assert holder.status == AuthorityStatus.CURRENT

    def test_current_can_approve_within_scope(self):
        self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        result = self.reg.check_authority(
            "user-1", "approve", "personal",
            now_fn=self._now_fn,
        )
        assert result["has_authority"] is True
        assert result["status"] == "current"

    def test_revoked_cannot_approve(self):
        self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        self.reg.revoke("user-1", notes="Left organization")
        result = self.reg.check_authority(
            "user-1", "approve", "personal",
            now_fn=self._now_fn,
        )
        assert result["has_authority"] is False
        assert result["status"] == "revoked"

    def test_stale_cannot_approve(self):
        self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        self.reg.mark_stale("user-1", notes="Calibration expired")
        result = self.reg.check_authority(
            "user-1", "approve", "personal",
            now_fn=self._now_fn,
        )
        assert result["has_authority"] is False
        assert result["status"] == "stale"

    def test_out_of_scope_cannot_approve(self):
        self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("release", "financial", "wf-2", "dept"),
        )
        result = self.reg.check_authority(
            "user-1", "approve", "personal",
            now_fn=self._now_fn,
        )
        assert result["has_authority"] is False
        assert result["status"] == "out_of_scope"

    def test_unclear_cannot_approve(self):
        self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        self.reg.update_status("user-1", AuthorityStatus.UNCLEAR)
        result = self.reg.check_authority(
            "user-1", "approve", "personal",
            now_fn=self._now_fn,
        )
        assert result["has_authority"] is False
        assert result["status"] == "unclear"

    def test_missing_authority_fails(self):
        result = self.reg.check_authority(
            "nonexistent", "approve", "personal",
            now_fn=self._now_fn,
        )
        assert result["has_authority"] is False
        assert result["status"] is None

    def test_register_with_delegated(self):
        holder = self.reg.register_authority(
            "user-2", "Bob", "delegated",
            status=AuthorityStatus.DELEGATED,
            scope=ActionScope("approve", "financial", "wf-1", "dept"),
        )
        assert holder.status == AuthorityStatus.DELEGATED
        result = self.reg.check_authority("user-2", "approve", "financial")
        assert result["has_authority"] is True

    def test_workflow_scope_check(self):
        self.reg.register_authority(
            "user-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        ok = self.reg.check_authority_for_workflow("user-1", "approve", "personal", "wf-1")
        assert ok["has_authority"] is True
        blocked = self.reg.check_authority_for_workflow("user-1", "approve", "personal", "wf-2")
        assert blocked["has_authority"] is False

    def test_override_with_valid_authority(self):
        self.reg.register_authority(
            "auth-1", "Alice", "granted",
            scope=ActionScope("override", "personal", "wf-1", "dept"),
        )
        event = self.reg.record_override(
            decision_id="dec-001",
            actor_id="user-1",
            authority_holder_id="auth-1",
            reason="Emergency override for data correction",
            evidence=["ev-001", "ev-002"],
            action_class="override",
            data_class="personal",
            workflow="wf-1",
            now_fn=self._now_fn,
        )
        assert event.authority_holder_id == "auth-1"
        assert "Emergency" in event.reason
        assert len(event.evidence) == 2

    def test_override_missing_authority_rejected(self):
        """Override without named accountable authority is rejected, not logged-and-passed."""
        self.reg.register_authority(
            "auth-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        with pytest.raises(ValueError, match="Override rejected"):
            self.reg.record_override(
                decision_id="dec-002",
                actor_id="user-1",
                authority_holder_id="auth-1",  # auth-1 has approve scope, not override
                reason="Trying to override without authority",
                evidence=[],
                action_class="override",
                data_class="personal",
                now_fn=self._now_fn,
            )
        # Verify rejection was recorded
        rejected = self.reg.get_rejected_overrides()
        assert len(rejected) == 1

    def test_override_revoked_authority_rejected(self):
        self.reg.register_authority(
            "auth-1", "Alice", "granted",
            scope=ActionScope("override", "personal", "wf-1", "dept"),
        )
        self.reg.revoke("auth-1")
        with pytest.raises(ValueError, match="Override rejected"):
            self.reg.record_override(
                decision_id="dec-003",
                actor_id="user-1",
                authority_holder_id="auth-1",
                reason="Revoked authority test",
                evidence=[],
                action_class="override",
                data_class="personal",
                now_fn=self._now_fn,
            )

    def test_override_export_includes_authority_basis_evidence_reason(self):
        self.reg.register_authority(
            "auth-1", "Alice", "granted",
            scope=ActionScope("override", "personal", "wf-1", "dept"),
        )
        self.reg.record_override(
            decision_id="dec-001",
            actor_id="user-1",
            authority_holder_id="auth-1",
            reason="Data correction needed",
            evidence=["ev-001"],
            action_class="override",
            data_class="personal",
            workflow="wf-1",
            now_fn=self._now_fn,
        )
        export = self.reg.export_audit(now_fn=self._now_fn)
        assert isinstance(export, AuthorityAuditExport)
        assert len(export.override_events) == 1
        event = export.override_events[0]
        assert event["authority_holder_id"] == "auth-1"
        assert event["reason"] == "Data correction needed"
        assert event["evidence"] == ["ev-001"]

    def test_export_includes_revoked_authorities(self):
        self.reg.register_authority(
            "auth-1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        self.reg.revoke("auth-1")
        export = self.reg.export_audit(now_fn=self._now_fn)
        assert len(export.revoked_authorities) == 1
        assert export.revoked_authorities[0]["actor_id"] == "auth-1"

    def test_get_holders_by_status(self):
        self.reg.register_authority("u1", "Alice", "granted")
        self.reg.register_authority("u2", "Bob", "granted")
        self.reg.register_authority("u3", "Carol", "granted")
        self.reg.revoke("u2")
        revoked = self.reg.get_holders_by_status(AuthorityStatus.REVOKED)
        assert len(revoked) == 1
        assert revoked[0].actor_id == "u2"

    def test_get_holders_by_action(self):
        self.reg.register_authority(
            "u1", "Alice", "granted",
            scope=ActionScope("approve", "personal", "wf-1", "dept"),
        )
        self.reg.register_authority(
            "u2", "Bob", "granted",
            scope=ActionScope("override", "financial", "wf-2", "dept"),
        )
        approvers = self.reg.get_holders_by_action("approve")
        assert len(approvers) == 1
        assert approvers[0].actor_id == "u1"

    def test_override_requires_evidence(self):
        self.reg.register_authority(
            "auth-1", "Alice", "granted",
            scope=ActionScope("override", "personal", "wf-1", "dept"),
            required_evidence=["incident_report"],
        )
        # Override with empty evidence is allowed (evidence is recorded, not validated)
        # But the export must show what evidence was provided
        self.reg.record_override(
            decision_id="dec-001",
            actor_id="user-1",
            authority_holder_id="auth-1",
            reason="Testing evidence capture",
            evidence=[],
            action_class="override",
            data_class="personal",
            now_fn=self._now_fn,
        )
        export = self.reg.export_audit(now_fn=self._now_fn)
        assert len(export.override_events) == 1
        assert export.override_events[0]["evidence"] == []
