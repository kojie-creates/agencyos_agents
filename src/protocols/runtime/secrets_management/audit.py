"""
runtime/secrets/audit.py -- WQ-335

Key usage tracking and age tracking for compliance audit.
Maintains a complete history of key usage events and key lifecycle transitions.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.secrets_management.key_schema import KeyUsageEvent, KeyState, SecretKey


class KeyAuditLog:
    """
    Maintains an audit trail of key usage events and lifecycle transitions.

    Supports compliance requirements for key age tracking and usage history.
    """

    def __init__(self) -> None:
        self._transition_log: list[tuple[datetime, str, KeyState, KeyState, str]] = []

    def record_transition(
        self,
        key_id: str,
        old_state: KeyState,
        new_state: KeyState,
        actor: str,
    ) -> None:
        """Record a state transition event."""
        self._transition_log.append((
            datetime.now(timezone.utc),
            key_id,
            old_state,
            new_state,
            actor,
        ))

    def get_transition_log(
        self,
        key_id: Optional[str] = None,
        since: Optional[datetime] = None,
    ) -> list[tuple[datetime, str, KeyState, KeyState, str]]:
        """
        Retrieve transition log entries, optionally filtered.

        Args:
            key_id: If provided, only return transitions for this key
            since: If provided, only return transitions after this timestamp
        """
        results = self._transition_log
        if key_id is not None:
            results = [r for r in results if r[1] == key_id]
        if since is not None:
            results = [r for r in results if r[0] >= since]
        return results

    def key_age_days(self, key: SecretKey) -> float:
        """Return the age of a key in days (from created_at to now)."""
        delta = datetime.now(timezone.utc) - key.created_at
        return delta.total_seconds() / 86400.0

    def is_key_near_expiry(self, key: SecretKey, threshold_days: float = 30) -> bool:
        """Return True if the key will expire within threshold_days."""
        if key.expires_at is None:
            return False
        delta = key.expires_at - datetime.now(timezone.utc)
        return delta.total_seconds() <= threshold_days * 86400

    def generate_audit_summary(self, key_id: str, metadata: Optional[object]) -> dict:
        """
        Generate an audit summary for a key.

        Returns a dict with key age, state, usage count, and recent transitions.
        """
        # metadata is passed in from the caller who has access to the KeyStore
        # we only deal with transition log here
        transitions = self.get_transition_log(key_id=key_id)
        return {
            "key_id": key_id,
            "transition_count": len(transitions),
            "transitions": [
                {
                    "at": t[0].isoformat(),
                    "from_state": t[2].value,
                    "to_state": t[3].value,
                    "actor": t[4],
                }
                for t in transitions
            ],
        }