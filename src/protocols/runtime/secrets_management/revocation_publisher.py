"""
runtime/secrets/revocation_publisher.py -- WQ-335

Publishes revocation events to all registered enforcement points.
When a key is revoked, all enforcement points must be notified
so they can invalidate the key on their next validation cycle.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

from src.protocols.runtime.secrets_management.key_schema import RevocationEvent, KeyState


class RevocationPublisher:
    """
    Fan-out publisher for revocation events.

    Enforcement points register callbacks that are invoked when a key is revoked.
    Propagation is eventual consistency -- enforcement points receive the event
    and invalidate on their next validation cycle (no blocking call required).
    """

    def __init__(self) -> None:
        self._subscribers: list[Callable[[RevocationEvent], None]] = []

    def subscribe(self, callback: Callable[[RevocationEvent], None]) -> None:
        """Register an enforcement point callback to receive revocation events."""
        self._subscribers.append(callback)

    def publish(self, key_id: str, revoked_by: str, reason: str) -> RevocationEvent:
        """
        Publish a revocation event for key_id.

        Returns a RevocationEvent with a unique propagation_id for deduplication.
        All registered subscribers are notified immediately.
        """
        event = RevocationEvent(
            key_id=key_id,
            revoked_at=datetime.now(timezone.utc),
            revoked_by=revoked_by,
            reason=reason,
            propagation_id=f"rev-{uuid.uuid4().hex[:12]}",
        )
        for subscriber in self._subscribers:
            try:
                subscriber(event)
            except Exception:
                # Subscribers should handle errors internally; we don't block on subscriber failures
                pass
        return event

    def revoke(
        self,
        key_id: str,
        revoked_by: str,
        reason: str,
        state_getter: Optional[Callable[[str], Optional[KeyState]]] = None,
    ) -> RevocationEvent:
        """
        Convenience method: revoke a key and publish the event.

        If a state_getter is provided, verifies the key is not already in a terminal state
        before publishing.
        """
        if state_getter:
            state = state_getter(key_id)
            if state in (KeyState.REVOKED, KeyState.EXPIRED):
                raise ValueError(f"Key {key_id} already in terminal state {state.value}")
        return self.publish(key_id, revoked_by, reason)