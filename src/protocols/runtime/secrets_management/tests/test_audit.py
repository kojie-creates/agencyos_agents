"""
runtime/secrets/tests/test_audit.py -- WQ-335

Unit tests for KeyAuditLog.
"""

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.secrets_management.audit import KeyAuditLog
from src.protocols.runtime.secrets_management.key_schema import KeyState, SecretKey


class TestKeyAuditLog:
    """Tests for the key audit log."""

    def setup_method(self):
        self.log = KeyAuditLog()

    def test_record_transition(self):
        self.log.record_transition(
            "key-001",
            KeyState.PREACTIVE,
            KeyState.ACTIVE,
            "test-user",
        )
        entries = self.log.get_transition_log(key_id="key-001")
        assert len(entries) == 1
        assert entries[0][1] == "key-001"
        assert entries[0][2] == KeyState.PREACTIVE
        assert entries[0][3] == KeyState.ACTIVE

    def test_filter_by_key_id(self):
        self.log.record_transition("key-001", KeyState.PREACTIVE, KeyState.ACTIVE, "user")
        self.log.record_transition("key-002", KeyState.PREACTIVE, KeyState.ACTIVE, "user")

        entries = self.log.get_transition_log(key_id="key-001")
        assert len(entries) == 1
        assert entries[0][1] == "key-001"

    def test_filter_by_since(self):
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        self.log.record_transition("key-001", KeyState.PREACTIVE, KeyState.ACTIVE, "user")

        entries = self.log.get_transition_log(since=old_time)
        assert len(entries) >= 1

    def test_key_age_days(self):
        old_key = SecretKey(
            key_id="key-old",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=10),
        )
        age = self.log.key_age_days(old_key)
        assert 9.5 < age < 10.5

    def test_is_key_near_expiry(self):
        key_expiring_soon = SecretKey(
            key_id="key-soon",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=60),
            expires_at=datetime.now(timezone.utc) + timedelta(days=20),
        )
        key_not_expiring = SecretKey(
            key_id="key-far",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=60),
            expires_at=datetime.now(timezone.utc) + timedelta(days=60),
        )

        assert self.log.is_key_near_expiry(key_expiring_soon, threshold_days=30) is True
        assert self.log.is_key_near_expiry(key_not_expiring, threshold_days=30) is False

    def test_generate_audit_summary(self):
        self.log.record_transition("key-001", KeyState.PREACTIVE, KeyState.ACTIVE, "user")
        summary = self.log.generate_audit_summary("key-001", None)
        assert summary["key_id"] == "key-001"
        assert summary["transition_count"] == 1