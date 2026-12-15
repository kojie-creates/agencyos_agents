"""
runtime/secrets/key_lifecycle.py -- WQ-335

State machine logic and rotation protocol for secrets management.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from src.protocols.runtime.secrets_management.key_schema import (
    KeyState,
    SecretKey,
    KeyRotationPlan,
    KeyUsageEvent,
)


class KeyLifecycleError(Exception):
    """Raised when a lifecycle transition is invalid or not permitted."""
    pass


class KeyLifecycleManager:
    """
    Manages key lifecycle transitions and the rotation protocol.

    Enforces:
    - Valid state transitions only
    - Zero-downtime rotation (old key stays ACTIVE until new key is confirmed)
    - Immediate revocation
    """

    def __init__(
        self,
        grace_period_seconds: int = 86400,  # default 24h
    ) -> None:
        self._grace_period_seconds = grace_period_seconds
        self._keys: dict[str, SecretKey] = {}
        self._rotation_plans: dict[str, KeyRotationPlan] = {}

    def create_key(
        self,
        key_id: str,
        key_type: str,
        expires_at: Optional[datetime] = None,
        rotated_from: Optional[str] = None,
        rotation_plan_id: Optional[str] = None,
    ) -> SecretKey:
        """
        Create a new key in PREACTIVE state.
        """
        if key_id in self._keys:
            raise KeyLifecycleError(f"Key {key_id} already exists")
        key = SecretKey(
            key_id=key_id,
            key_type=key_type,
            state=KeyState.PREACTIVE,
            created_at=datetime.now(timezone.utc),
            expires_at=expires_at,
            rotated_from=rotated_from,
            rotation_plan_id=rotation_plan_id,
        )
        self._keys[key_id] = key
        return key

    def activate_key(self, key_id: str) -> SecretKey:
        """
        Transition a key from PREACTIVE to ACTIVE.
        """
        key = self._get_key(key_id)
        if key.state != KeyState.PREACTIVE:
            raise KeyLifecycleError(
                f"Cannot activate key {key_id}: state is {key.state.value}, expected preactive"
            )
        return self._transition(key_id, KeyState.ACTIVE)

    def start_rotation(
        self,
        new_key_id: str,
        key_type: str,
        superseded_key_ids: list[str],
        created_by: str,
        expires_at: Optional[datetime] = None,
    ) -> tuple[SecretKey, KeyRotationPlan]:
        """
        Start a rotation: create new key, keep old keys ACTIVE during overlap.

        Returns (new_key, rotation_plan).
        Old keys remain ACTIVE during the rotation window.
        """
        plan_id = f"rotation-{uuid.uuid4().hex[:12]}"
        plan = KeyRotationPlan(
            plan_id=plan_id,
            new_key_id=new_key_id,
            superseded_key_ids=tuple(superseded_key_ids),
            grace_period_seconds=self._grace_period_seconds,
            created_at=datetime.now(timezone.utc),
            created_by=created_by,
        )
        self._rotation_plans[plan_id] = plan

        new_key = self.create_key(
            key_id=new_key_id,
            key_type=key_type,
            expires_at=expires_at,
            rotated_from=superseded_key_ids[0] if len(superseded_key_ids) == 1 else None,
            rotation_plan_id=plan_id,
        )
        activated_key = self.activate_key(new_key_id)
        return activated_key, plan

    def complete_rotation(self, plan_id: str) -> list[SecretKey]:
        """
        Complete a rotation: transition superseded keys to DECOMMISSIONED.
        """
        plan = self._rotation_plans.get(plan_id)
        if not plan:
            raise KeyLifecycleError(f"Rotation plan {plan_id} not found")

        transitioned = []
        for key_id in plan.superseded_key_ids:
            key = self._get_key(key_id)
            if key.state != KeyState.ACTIVE:
                raise KeyLifecycleError(
                    f"Cannot decommission {key_id}: state is {key.state.value}, expected active"
                )
            transitioned.append(self._transition(key_id, KeyState.DECOMMISSIONED))

        return transitioned

    def revoke_key(self, key_id: str) -> SecretKey:
        """
        Immediately revoke a key. Can be called from any non-terminal state.
        """
        key = self._get_key(key_id)
        if key.state in (KeyState.REVOKED, KeyState.EXPIRED):
            raise KeyLifecycleError(
                f"Key {key_id} already in terminal state {key.state.value}"
            )
        return self._transition(key_id, KeyState.REVOKED)

    def expire_key(self, key_id: str) -> SecretKey:
        """
        Expire a key (called when expires_at is reached).
        """
        key = self._get_key(key_id)
        if key.state == KeyState.EXPIRED:
            return key
        return self._transition(key_id, KeyState.EXPIRED)

    def get_active_keys(self) -> list[SecretKey]:
        """Return all keys currently in ACTIVE state."""
        return [k for k in self._keys.values() if k.state == KeyState.ACTIVE]

    def get_key(self, key_id: str) -> Optional[SecretKey]:
        """Return a key by ID, or None if not found."""
        return self._keys.get(key_id)

    def get_rotation_plan(self, plan_id: str) -> Optional[KeyRotationPlan]:
        """Return a rotation plan by ID."""
        return self._rotation_plans.get(plan_id)

    def is_key_valid(self, key_id: str) -> bool:
        """True if the key is in a valid (ACTIVE or PREACTIVE) state for operations."""
        key = self._keys.get(key_id)
        if key is None:
            return False
        if key.state not in (KeyState.ACTIVE, KeyState.PREACTIVE):
            return False
        if key.expires_at and datetime.now(timezone.utc) > key.expires_at:
            return False
        return True

    def _get_key(self, key_id: str) -> SecretKey:
        if key_id not in self._keys:
            raise KeyLifecycleError(f"Key {key_id} not found")
        return self._keys[key_id]

    def _transition(self, key_id: str, new_state: KeyState) -> SecretKey:
        old_key = self._keys[key_id]
        new_key = SecretKey(
            key_id=old_key.key_id,
            key_type=old_key.key_type,
            state=new_state,
            created_at=old_key.created_at,
            expires_at=old_key.expires_at,
            rotated_from=old_key.rotated_from,
            rotation_plan_id=old_key.rotation_plan_id,
        )
        self._keys[key_id] = new_key
        return new_key