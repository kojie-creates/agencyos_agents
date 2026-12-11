"""
runtime/retention/hold_registry.py

Registry for legal holds that block deletion of data objects (WQ-273).

Design constraints:
- Constructor injection: ``event_log`` is passed in; no global acquisition.
- Event log writes are fire-and-forget: a failure to write a hold event MUST
  NOT raise to the caller.  Log the exception internally and continue.
- ``place_hold`` and ``release_hold`` each write a structured event to the
  event log describing the operation and the resulting ``LegalHold`` state.
- ``is_on_hold`` is a synchronous predicate used by ``DeletionEngine`` before
  every deletion; it must never raise.
- Holds are keyed by ``hold_id`` (UUID4).  Multiple holds may apply to the
  same ``object_id`` within a category; ``is_on_hold`` returns True if any
  active hold covers that object.
"""

from __future__ import annotations

import logging
from typing import Iterable

from src.protocols.runtime.retention.schema import DataCategory, LegalHold

logger = logging.getLogger(__name__)


class LegalHoldRegistry:
    """Manages placement, release, and query of legal holds on data objects.

    Args:
        event_log: An ``ImmutableEventLog``-compatible instance used for
                   fire-and-forget audit writes.  Must expose an ``append``
                   method that accepts a dict payload.

    Usage::

        registry = LegalHoldRegistry(event_log=_EVENT_LOG)
        hold = registry.place_hold(
            category=DataCategory.audit_log,
            object_ids=("obj-1", "obj-2"),
            held_by="compliance-team",
            reason="Litigation hold — case #42",
        )
        registry.is_on_hold(DataCategory.audit_log, "obj-1")  # True
        registry.release_hold(hold.hold_id, released_by="compliance-team")
    """

    def __init__(self, event_log) -> None:
        """Initialise the registry with an injected event log.

        Args:
            event_log: Writable event log for hold audit events.
        """
        self._event_log = event_log
        self._holds: dict[str, LegalHold] = {}

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def place_hold(
        self,
        category: DataCategory,
        object_ids: Iterable[str],
        held_by: str,
        reason: str,
    ) -> LegalHold:
        """Place a legal hold on a set of objects within a category.

        Creates a new ``LegalHold`` record, stores it in the registry, and
        writes an audit event to the event log (fire-and-forget).

        Args:
            category:   The ``DataCategory`` the hold applies to.
            object_ids: Iterable of object identifiers to hold.
            held_by:    Identity of the principal placing the hold.
            reason:     Free-text justification.

        Returns:
            The newly created ``LegalHold``.
        """
        from datetime import datetime, timezone
        import uuid as _uuid

        hold = LegalHold(
            category=category,
            object_ids=tuple(object_ids),
            held_by=held_by,
            held_at=datetime.now(timezone.utc).isoformat(),
            reason=reason,
            released_at=None,
        )
        self._holds[hold.hold_id] = hold
        try:
            self._event_log.append({
                "event_type": "legal_hold_placed",
                "hold_id": hold.hold_id,
                "category": category.value,
                "object_ids": list(hold.object_ids),
                "held_by": held_by,
                "held_at": hold.held_at,
                "reason": reason,
            })
        except Exception as exc:
            logger.warning("LegalHoldRegistry.place_hold: event log write failed: %s", exc)
        return hold

    def release_hold(self, hold_id: str, released_by: str) -> LegalHold:
        """Release an active legal hold.

        Looks up the hold by ``hold_id``, sets ``released_at`` to the current
        UTC timestamp, replaces the stored record with the updated frozen
        instance, and writes an audit event (fire-and-forget).

        Args:
            hold_id:     UUID4 string identifying the hold to release.
            released_by: Identity of the principal releasing the hold.

        Returns:
            The updated ``LegalHold`` with ``released_at`` populated.

        Raises:
            KeyError: If no hold with ``hold_id`` exists in the registry.
        """
        from datetime import datetime, timezone
        import dataclasses

        if hold_id not in self._holds:
            raise KeyError(f"No hold found with hold_id={hold_id!r}")

        existing = self._holds[hold_id]
        released_at = datetime.now(timezone.utc).isoformat()
        updated = dataclasses.replace(existing, released_at=released_at)
        self._holds[hold_id] = updated
        try:
            self._event_log.append({
                "event_type": "legal_hold_released",
                "hold_id": hold_id,
                "released_by": released_by,
                "released_at": released_at,
            })
        except Exception as exc:
            logger.warning("LegalHoldRegistry.release_hold: event log write failed: %s", exc)
        return updated

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def is_on_hold(self, category: DataCategory, object_id: str) -> bool:
        """Return True if any active hold covers ``object_id`` in ``category``.

        An active hold is one where ``released_at`` is None.

        Args:
            category:  Category to check.
            object_id: Specific object identifier to test.

        Returns:
            True if at least one active hold covers this object; False otherwise.
        """
        for hold in self._holds.values():
            if (
                hold.category == category
                and hold.released_at is None
                and object_id in hold.object_ids
            ):
                return True
        return False

    def find_hold_id(self, category: DataCategory, object_id: str) -> str | None:
        """Return the hold_id of the first active hold covering object_id in category.

        Args:
            category:  Category to check.
            object_id: Specific object identifier to test.

        Returns:
            The hold_id string of the covering hold, or None if no active hold applies.
        """
        for hold in self._holds.values():
            if (
                hold.category == category
                and hold.released_at is None
                and object_id in hold.object_ids
            ):
                return hold.hold_id
        return None
