"""
runtime/retention/schema.py

Frozen dataclasses and enumerations for the data retention and deletion policy
engine (WQ-273, WQ-348).

Design constraints:
- All classes are immutable (frozen=True).
- `deletion_id`, `hold_id`, and `soft_delete_id` are UUID4 strings generated at
  construction time.
- `to_dict()` on each record type produces a plain-dict representation safe for
  JSON serialisation and event-log emission.
- This module has zero runtime dependencies beyond the standard library.

WQ-348 additions:
- ``SoftDeleteRecord`` — audit record emitted when an object is logically deleted
  (two-phase: soft-delete then permanent purge).  Objects in soft-deleted state
  remain in storage but are excluded from live queries.
- ``DeletionPhase`` enum — distinguishes ``soft`` (logical) from ``hard`` (permanent
  archival/purge) deletion phases, used in ``DeletionRecord`` and event payloads.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class DeletionPhase(str, Enum):
    """Phase of a deletion lifecycle operation.

    ``soft`` indicates a logical deletion: the object is marked as deleted and
    excluded from live queries but has not yet been physically removed from
    storage.  ``hard`` indicates a permanent purge or archival — the object is
    moved to cold storage and is no longer accessible via normal query paths.
    """

    soft = "soft"
    hard = "hard"


class DataCategory(str, Enum):
    """Categories of data objects that the retention engine manages.

    Each value maps to a distinct object type stored in the runtime.  The
    string value is used as the canonical identifier in serialised records.
    """

    audit_log = "audit_log"
    causal_trace = "causal_trace"
    report = "report"
    decision_chain = "decision_chain"
    snapshot = "snapshot"
    attribution = "attribution"
    # WQ-UNI-492: client evidence documents uploaded during EVF intake
    client_evidence_document = "client_evidence_document"


class RetentionUnit(str, Enum):
    """Unit of time used to express a retention duration.

    `days` is the smallest granularity supported; `years` maps to calendar
    years when computing expiry dates.
    """

    days = "days"
    years = "years"


# ---------------------------------------------------------------------------
# RetentionPolicy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RetentionPolicy:
    """Declares how long objects of a given category must be retained.

    Attributes:
        policy_id:            Stable identifier for this policy record.
        category:             The ``DataCategory`` this policy governs.
        retain_for:           Duration expressed in ``unit`` units.
        unit:                 ``RetentionUnit`` qualifier for ``retain_for``.
        legal_hold_override:  When True, a legal hold on an object in this
                              category blocks deletion even after the retention
                              window expires.  Must always be True for any
                              category subject to regulatory obligations.
    """

    policy_id: str
    category: DataCategory
    retain_for: int
    unit: RetentionUnit
    legal_hold_override: bool
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain-dict representation suitable for JSON serialisation."""
        return {
            "policy_id": self.policy_id,
            "category": self.category.value,
            "retain_for": self.retain_for,
            "unit": self.unit.value,
            "legal_hold_override": self.legal_hold_override,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# DeletionRecord
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeletionRecord:
    """Immutable audit record written after a deletion operation completes.

    Attributes:
        deletion_id:          UUID4 string, auto-generated if not supplied.
        category:             Category of the deleted objects.
        object_ids:           Tuple of object identifiers that were deleted.
        deleted_at:           ISO-8601 UTC timestamp of the deletion.
        policy_id:            Identifier of the ``RetentionPolicy`` that
                              authorised the deletion.
        operator:             Identity of the caller that triggered deletion.
        legal_hold_bypassed:  True only when deletion proceeded despite a
                              hold — this must only occur via an explicit
                              privileged override path that is not yet
                              implemented.
    """

    category: DataCategory
    object_ids: tuple[str, ...]
    deleted_at: str
    policy_id: str
    operator: str
    legal_hold_bypassed: bool
    deletion_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain-dict representation suitable for JSON serialisation."""
        return {
            "deletion_id": self.deletion_id,
            "category": self.category.value,
            "object_ids": list(self.object_ids),
            "deleted_at": self.deleted_at,
            "policy_id": self.policy_id,
            "operator": self.operator,
            "legal_hold_bypassed": self.legal_hold_bypassed,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# SoftDeleteRecord  (WQ-348)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SoftDeleteRecord:
    """Immutable audit record written when an object is logically (soft) deleted.

    A soft-deleted object is excluded from live queries but remains in storage
    until a subsequent ``purge_expired`` or ``permanent_purge`` call promotes
    it to the archive tier (producing a ``DeletionRecord`` with
    ``phase=DeletionPhase.hard``).

    Attributes:
        soft_delete_id:   UUID4 string, auto-generated if not supplied.
        category:         Category of the soft-deleted objects.
        object_ids:       Tuple of object identifiers marked as deleted.
        soft_deleted_at:  ISO-8601 UTC timestamp when the soft-delete occurred.
        policy_id:        Identifier of the ``RetentionPolicy`` that authorised
                          the operation.
        operator:         Identity of the caller that triggered the soft-delete.
        reason:           Optional free-text justification (e.g. "user request",
                          "GDPR right-to-erasure").
    """

    category: DataCategory
    object_ids: tuple[str, ...]
    soft_deleted_at: str
    policy_id: str
    operator: str
    reason: Optional[str] = None
    soft_delete_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain-dict representation suitable for JSON serialisation."""
        return {
            "soft_delete_id": self.soft_delete_id,
            "category": self.category.value,
            "object_ids": list(self.object_ids),
            "soft_deleted_at": self.soft_deleted_at,
            "policy_id": self.policy_id,
            "operator": self.operator,
            "reason": self.reason,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# LegalHold
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LegalHold:
    """Immutable record representing an active or released legal hold.

    A hold placed on one or more object IDs within a category prevents
    ``DeletionEngine`` from deleting those objects.  Releasing a hold sets
    ``released_at``; a new ``LegalHold`` instance is returned rather than
    mutating the original.

    Attributes:
        hold_id:      UUID4 string, auto-generated if not supplied.
        category:     Category the hold applies to.
        object_ids:   Tuple of object identifiers under hold.
        held_by:      Identity of the principal that placed the hold.
        held_at:      ISO-8601 UTC timestamp when the hold was placed.
        reason:       Free-text justification for the hold.
        released_at:  ISO-8601 UTC timestamp of release, or None if active.
    """

    category: DataCategory
    object_ids: tuple[str, ...]
    held_by: str
    held_at: str
    reason: str
    released_at: Optional[str]
    hold_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain-dict representation suitable for JSON serialisation."""
        return {
            "hold_id": self.hold_id,
            "category": self.category.value,
            "object_ids": list(self.object_ids),
            "held_by": self.held_by,
            "held_at": self.held_at,
            "reason": self.reason,
            "released_at": self.released_at,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class LegalHoldActiveError(Exception):
    """Raised when a deletion is attempted on an object that is under a legal hold.

    This exception MUST NOT be swallowed by any calling layer.  It propagates
    to the API boundary where the caller receives a 409 Conflict response.

    Attributes:
        hold_id:   Identifier of the active ``LegalHold`` blocking deletion.
        object_id: Identifier of the specific object that is held.
    """

    def __init__(self, hold_id: str, object_id: str) -> None:
        self.hold_id = hold_id
        self.object_id = object_id
        super().__init__(
            f"Object '{object_id}' is under legal hold '{hold_id}' and cannot be deleted."
        )
