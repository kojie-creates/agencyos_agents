"""
runtime/secrets/rotation_scheduler.py -- WQ-335

Scheduled rotation trigger. Checks keys approaching expiry or rotation window
and initiates rotation procedures.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from src.protocols.runtime.secrets_management.key_schema import SecretKey, KeyState


class RotationScheduler:
    """
    Schedules and triggers key rotation based on age and expiry thresholds.

    Does not主动 rotate -- it provides check_rotation_candidates() to find
    keys that should be rotated, and rotate_if_due() to execute rotation.
    """

    def __init__(
        self,
        rotation_threshold_days: int = 90,
        expiry_warning_days: int = 30,
    ) -> None:
        self._rotation_threshold_days = rotation_threshold_days
        self._expiry_warning_days = expiry_warning_days

    def check_rotation_candidates(
        self,
        keys: list[SecretKey],
    ) -> list[SecretKey]:
        """
        Return keys that are due for rotation based on age.

        Considers only ACTIVE keys. Ignores keys with no expiry (rotation only
        triggered by age or explicit schedule).
        """
        candidates = []
        now = datetime.now(timezone.utc)
        for key in keys:
            if key.state != KeyState.ACTIVE:
                continue
            age_days = (now - key.created_at).total_seconds() / 86400
            if age_days >= self._rotation_threshold_days:
                candidates.append(key)
        return candidates

    def check_expiring_keys(
        self,
        keys: list[SecretKey],
    ) -> list[SecretKey]:
        """
        Return keys that will expire within expiry_warning_days.
        """
        candidates = []
        now = datetime.now(timezone.utc)
        warning_window = now + timedelta(days=self._expiry_warning_days)
        for key in keys:
            if key.state not in (KeyState.ACTIVE, KeyState.PREACTIVE):
                continue
            if key.expires_at and key.expires_at <= warning_window:
                candidates.append(key)
        return candidates