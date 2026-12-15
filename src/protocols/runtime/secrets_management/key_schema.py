"""
runtime/secrets/key_schema.py -- WQ-335

Canonical dataclasses for secrets management.
All dataclasses are frozen -- records are immutable once declared.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class KeyState(str, Enum):
    """
    Lifecycle states for a secret key.

    PREACTIVE    -- Key generated but not yet installed as valid
    ACTIVE       -- Key is valid and can be used for operations
    DECOMMISSIONED -- Key is retired but not yet revoked (grace period for in-flight ops)
    REVOKED      -- Key is explicitly invalidated; no operations permitted
    EXPIRED      -- Key passed its expiry date; terminal state
    """

    PREACTIVE = "preactive"
    ACTIVE = "active"
    DECOMMISSIONED = "decommissioned"
    REVOKED = "revoked"
    EXPIRED = "expired"


@dataclass(frozen=True)
class SecretKey:
    """
    A single secret key record.

    Fields
    ------
    key_id          : Stable opaque identifier (never the key material itself)
    key_type        : e.g. "symmetric", "asymmetric-public", "asymmetric-private"
    state           : Current KeyState
    created_at      : UTC timestamp of key creation
    expires_at      : Optional UTC expiry timestamp
    rotated_from    : Optional key_id of predecessor (for rotation chain)
    rotation_plan_id: Optional ID of the rotation plan that created this key
    """

    key_id: str
    key_type: str
    state: KeyState
    created_at: datetime
    expires_at: Optional[datetime] = None
    rotated_from: Optional[str] = None
    rotation_plan_id: Optional[str] = None


@dataclass(frozen=True)
class KeyUsageEvent:
    """
    A single key usage event for audit and age tracking.

    Fields
    ------
    key_id    : Identifier of the key used
    used_at   : UTC timestamp of usage
    used_by   : Actor or service identity
    operation : Type of operation (e.g. "encrypt", "sign", "decrypt")
    """

    key_id: str
    used_at: datetime
    used_by: str
    operation: str


@dataclass(frozen=True)
class RevocationEvent:
    """
    A key revocation event for propagation to enforcement points.

    Fields
    ------
    key_id        : Identifier of the revoked key
    revoked_at    : UTC timestamp of revocation
    revoked_by    : Identity of actor who triggered revocation
    reason        : Human-readable revocation reason
    propagation_id: Unique event ID for deduplication across enforcement points
    """

    key_id: str
    revoked_at: datetime
    revoked_by: str
    reason: str
    propagation_id: str


@dataclass(frozen=True)
class KeyRotationPlan:
    """
    A plan for rotating from one or more active keys to a new key.

    Fields
    ------
    plan_id          : Unique identifier for this rotation plan
    new_key_id       : key_id of the new key being installed
    superseded_key_ids: Tuple of key_ids being superseded
    grace_period_seconds: How long to wait after activation before revoking old keys
    created_at       : UTC timestamp of plan creation
    created_by       : Identity that initiated the plan
    """

    plan_id: str
    new_key_id: str
    superseded_key_ids: tuple[str, ...]
    grace_period_seconds: int
    created_at: datetime
    created_by: str


@dataclass
class KeyMetadata:
    """
    Mutable metadata for a key (usage count, last used, etc.).
    Not frozen because it is updated in-place during normal operation.
    """

    key_id: str
    usage_count: int = 0
    last_used_at: Optional[datetime] = None
    last_operation: Optional[str] = None
    _usage_log: list[KeyUsageEvent] = field(default_factory=list)

    def record_usage(self, event: KeyUsageEvent) -> None:
        """Record a usage event and update counters."""
        self.usage_count += 1
        self.last_used_at = event.used_at
        self.last_operation = event.operation
        self._usage_log.append(event)

    def get_usage_log(self) -> list[KeyUsageEvent]:
        """Return a copy of the usage log."""
        return list(self._usage_log)