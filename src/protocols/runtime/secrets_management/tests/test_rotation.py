"""
runtime/secrets/tests/test_rotation.py -- WQ-335

Unit tests for RotationScheduler.
"""

import pytest
from datetime import datetime, timedelta, timezone

from src.protocols.runtime.secrets_management.rotation_scheduler import RotationScheduler
from src.protocols.runtime.secrets_management.key_schema import SecretKey, KeyState


class TestRotationScheduler:
    """Tests for the rotation scheduler."""

    def setup_method(self):
        self.scheduler = RotationScheduler(
            rotation_threshold_days=90,
            expiry_warning_days=30,
        )

    def test_check_rotation_candidates_finds_old_active_keys(self):
        old_key = SecretKey(
            key_id="key-old",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=100),
        )
        new_key = SecretKey(
            key_id="key-new",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=10),
        )

        candidates = self.scheduler.check_rotation_candidates([old_key, new_key])
        assert len(candidates) == 1
        assert candidates[0].key_id == "key-old"

    def test_check_rotation_candidates_ignores_non_active_keys(self):
        revoked_key = SecretKey(
            key_id="key-revoked",
            key_type="symmetric",
            state=KeyState.REVOKED,
            created_at=datetime.now(timezone.utc) - timedelta(days=100),
        )

        candidates = self.scheduler.check_rotation_candidates([revoked_key])
        assert len(candidates) == 0

    def test_check_expiring_keys(self):
        expiring_soon = SecretKey(
            key_id="key-expiring",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=60),
            expires_at=datetime.now(timezone.utc) + timedelta(days=20),
        )
        not_expiring = SecretKey(
            key_id="key-fresh",
            key_type="symmetric",
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc) - timedelta(days=60),
            expires_at=datetime.now(timezone.utc) + timedelta(days=60),
        )

        candidates = self.scheduler.check_expiring_keys([expiring_soon, not_expiring])
        assert len(candidates) == 1
        assert candidates[0].key_id == "key-expiring"