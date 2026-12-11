"""
runtime/secrets/tests/test_key_lifecycle.py -- WQ-335

Unit tests for KeyLifecycleManager.
"""

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager, KeyLifecycleError
from src.protocols.runtime.secrets_management.key_schema import KeyState


class TestKeyLifecycleManager:
    """Tests for the key lifecycle state machine."""

    def setup_method(self):
        self.manager = KeyLifecycleManager(grace_period_seconds=86400)

    def test_create_key_in_preactive_state(self):
        key = self.manager.create_key("key-001", "symmetric")
        assert key.state == KeyState.PREACTIVE
        assert key.key_id == "key-001"
        assert key.key_type == "symmetric"

    def test_activate_key(self):
        key = self.manager.create_key("key-001", "symmetric")
        activated = self.manager.activate_key("key-001")
        assert activated.state == KeyState.ACTIVE

    def test_cannot_activate_already_active_key(self):
        self.manager.create_key("key-001", "symmetric")
        self.manager.activate_key("key-001")
        with pytest.raises(KeyLifecycleError):
            self.manager.activate_key("key-001")

    def test_start_rotation_keeps_old_key_active(self):
        """Zero-downtime rotation: old key stays ACTIVE while new key is activated."""
        self.manager.create_key("old-key", "symmetric")
        self.manager.activate_key("old-key")

        new_key, plan = self.manager.start_rotation(
            new_key_id="new-key",
            key_type="symmetric",
            superseded_key_ids=["old-key"],
            created_by="test-user",
        )

        assert new_key.state == KeyState.ACTIVE
        old_key = self.manager.get_key("old-key")
        assert old_key.state == KeyState.ACTIVE  # still active during overlap

    def test_complete_rotation_decommissions_old_key(self):
        self.manager.create_key("old-key", "symmetric")
        self.manager.activate_key("old-key")

        new_key, plan = self.manager.start_rotation(
            new_key_id="new-key",
            key_type="symmetric",
            superseded_key_ids=["old-key"],
            created_by="test-user",
        )

        self.manager.complete_rotation(plan.plan_id)
        old_key = self.manager.get_key("old-key")
        assert old_key.state == KeyState.DECOMMISSIONED

    def test_revoke_key_immediately(self):
        self.manager.create_key("key-001", "symmetric")
        self.manager.activate_key("key-001")

        revoked = self.manager.revoke_key("key-001")
        assert revoked.state == KeyState.REVOKED

    def test_revoke_from_decommissioned(self):
        """A key can be revoked from DECOMMISSIONED state."""
        # Manually transition to DECOMMISSIONED via rotation then revoke
        self.manager.create_key("key-001", "symmetric")
        self.manager.activate_key("key-001")
        new_key, plan = self.manager.start_rotation(
            "new-key", "symmetric", ["key-001"], "test"
        )
        self.manager.complete_rotation(plan.plan_id)
        # Now key-001 is DECOMMISSIONED
        key_001 = self.manager.get_key("key-001")
        assert key_001.state == KeyState.DECOMMISSIONED
        # Revoke it
        revoked = self.manager.revoke_key("key-001")
        assert revoked.state == KeyState.REVOKED

    def test_is_key_valid_returns_true_for_active_key(self):
        self.manager.create_key("key-001", "symmetric", expires_at=datetime.now(timezone.utc) + timedelta(days=30))
        self.manager.activate_key("key-001")
        assert self.manager.is_key_valid("key-001") is True

    def test_is_key_valid_returns_false_for_revoked_key(self):
        self.manager.create_key("key-001", "symmetric")
        self.manager.activate_key("key-001")
        self.manager.revoke_key("key-001")
        assert self.manager.is_key_valid("key-001") is False

    def test_multiple_active_keys_during_rotation(self):
        """During rotation window, multiple keys can be ACTIVE."""
        self.manager.create_key("key-a", "symmetric")
        self.manager.activate_key("key-a")

        _, plan1 = self.manager.start_rotation("key-b", "symmetric", ["key-a"], "user")
        _, plan2 = self.manager.start_rotation("key-c", "symmetric", ["key-b"], "user")

        active = self.manager.get_active_keys()
        active_ids = {k.key_id for k in active}
        assert "key-a" in active_ids
        assert "key-b" in active_ids
        assert "key-c" in active_ids