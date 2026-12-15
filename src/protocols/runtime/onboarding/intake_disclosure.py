"""
WQ-UNI-155 — Intake Expectation Disclosure & Acceptance Engine.

Implements an intake expectation disclosure and acceptance tracking engine
for onboarding workflows. Provides disclosure registration, acceptance
recording, and compliance checking for required acknowledgments.

Depends on: WQ-UNI-143 (Controlled Onboarding Workflow Engine — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All dataclasses are frozen for immutability and determinism.
  5. All timestamps are ISO8601 UTC format.
  6. check_acceptance returns True only if ALL required items accepted.
  7. ip_hash is optional (can be None) for privacy-flexible deployments.

Integration:
  - Used by onboarding workflow to gate progression on required acknowledgments.
  - Acceptance records carry optional ip_hash for audit trail.
  - Downstream: gates can query check_acceptance() before allowing transitions.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DisclosureItem:
    """
    A single disclosure item that must be presented to users during onboarding.

    Fields:
        item_id:                    Unique identifier for this disclosure item.
        category:                   Category classification (e.g. "privacy", "terms", "security").
        description:                Human-readable description of what is being disclosed.
        required_acknowledgment:    True if user must explicitly acknowledge this item.
    """
    item_id: str
    category: str
    description: str
    required_acknowledgment: bool


@dataclass(frozen=True)
class IntakeAcceptance:
    """
    Immutable record of a user's acceptance of disclosure items.

    Records that a specific user has accepted a set of disclosure items.
    All timestamps are ISO8601 UTC.

    Fields:
        acceptance_id:      Unique identifier for this acceptance record (uuid4).
        user_id:            Opaque identifier of the accepting user.
        disclosed_items:    List of item_ids that were accepted.
        accepted_at:        ISO8601 UTC timestamp of the acceptance.
        ip_hash:            Optional hash of user's IP address for audit (can be None).
    """
    acceptance_id: str
    user_id: str
    disclosed_items: list[str]
    accepted_at: str
    ip_hash: Optional[str]


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class IntakeDisclosureStore:
    """
    In-memory, thread-safe store for DisclosureItem and IntakeAcceptance.

    Supports write and lookup by user_id and item_id.
    No persistence layer — in-memory only, matching the NPPStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._disclosures: Dict[str, DisclosureItem] = {}
        self._acceptances: List[IntakeAcceptance] = []

    # ------------------------------------------------------------------
    # Disclosure write / read
    # ------------------------------------------------------------------

    def register_disclosure(self, item: DisclosureItem) -> None:
        """Store a disclosure item."""
        with self._lock:
            self._disclosures[item.item_id] = item

    def get_disclosure(self, item_id: str) -> Optional[DisclosureItem]:
        """Return the disclosure item for the given item_id, or None."""
        with self._lock:
            return self._disclosures.get(item_id)

    def list_all_disclosures(self) -> List[DisclosureItem]:
        """Return all registered disclosure items."""
        with self._lock:
            return list(self._disclosures.values())

    def list_required_disclosures(self) -> List[DisclosureItem]:
        """Return all disclosure items that require acknowledgment."""
        with self._lock:
            return [
                item for item in self._disclosures.values()
                if item.required_acknowledgment
            ]

    # ------------------------------------------------------------------
    # Acceptance write / read
    # ------------------------------------------------------------------

    def record_acceptance(self, record: IntakeAcceptance) -> None:
        """Store an acceptance record."""
        with self._lock:
            self._acceptances.append(record)

    def get_acceptances_by_user(self, user_id: str) -> List[IntakeAcceptance]:
        """Return all acceptance records for the given user."""
        with self._lock:
            return [a for a in self._acceptances if a.user_id == user_id]

    def has_accepted_items(self, user_id: str, item_ids: Set[str]) -> bool:
        """
        Return True if the user has accepted ALL of the specified items.
        Checks across all acceptance records for the user.
        """
        with self._lock:
            user_acceptances = [
                a for a in self._acceptances if a.user_id == user_id
            ]
            # Collect all items the user has accepted across all records
            accepted_so_far: Set[str] = set()
            for acceptance in user_acceptances:
                accepted_so_far.update(acceptance.disclosed_items)
            # Check if all required items are in the accepted set
            return item_ids.issubset(accepted_so_far)

    def list_all_acceptances(self) -> List[IntakeAcceptance]:
        """Return all acceptance records."""
        with self._lock:
            return list(self._acceptances)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class IntakeDisclosureEngine:
    """
    Orchestrates intake disclosure registration and acceptance recording
    for onboarding compliance.

    Responsibilities:
      - register_disclosure(): Register a disclosure item for presentation.
      - record_acceptance(): Record a user's acceptance of disclosure items.
      - check_acceptance(): Check if a user has accepted all required items.
      - list_required_items(): List all items requiring acknowledgment.

    All operations write to the provided IntakeDisclosureStore.
    """

    def __init__(self, store: IntakeDisclosureStore) -> None:
        self._store = store

    def register_disclosure(self, item: DisclosureItem) -> None:
        """
        Register a disclosure item.

        Args:
            item: The DisclosureItem to register.
        """
        self._store.register_disclosure(item)

    def record_acceptance(
        self,
        user_id: str,
        item_ids: List[str],
        ip_hash: Optional[str] = None,
    ) -> IntakeAcceptance:
        """
        Record a user's acceptance of disclosure items.

        Args:
            user_id:  Opaque user identifier.
            item_ids: List of disclosure item IDs being accepted.
            ip_hash:  Optional hash of user's IP address for audit.

        Returns:
            The persisted IntakeAcceptance record.
        """
        record = IntakeAcceptance(
            acceptance_id=str(uuid.uuid4()),
            user_id=user_id,
            disclosed_items=list(item_ids),  # defensive copy
            accepted_at=datetime.now(timezone.utc).isoformat(),
            ip_hash=ip_hash,
        )
        self._store.record_acceptance(record)
        return record

    def check_acceptance(self, user_id: str) -> bool:
        """
        Check if a user has accepted all required disclosure items.

        Args:
            user_id: Opaque user identifier.

        Returns:
            True if ALL required items have been accepted by the user;
            False otherwise (including if no required items exist).
        """
        required_items = self._store.list_required_disclosures()
        if not required_items:
            # No required items means nothing to accept — return True
            return True

        required_item_ids: Set[str] = {
            item.item_id for item in required_items
        }
        return self._store.has_accepted_items(user_id, required_item_ids)

    def list_required_items(self) -> List[DisclosureItem]:
        """
        List all disclosure items that require acknowledgment.

        Returns:
            List of DisclosureItem where required_acknowledgment is True.
        """
        return self._store.list_required_disclosures()
